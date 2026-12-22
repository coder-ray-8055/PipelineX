"""Security boundaries for the supported single API runtime."""
import asyncio
import os
import re
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

from backend.core import config
from backend.engines.data_intelligence.loader import DatasetError


def production():
    mode = os.getenv("PIPELINEX_ENV", "development")
    if mode not in {"development", "production"}:
        raise ValueError("PIPELINEX_ENV must be development or production.")
    return mode == "production"


def origins():
    default = "" if production() else "http://localhost:5173,http://127.0.0.1:5173"
    values = [value.strip().rstrip("/") for value in os.getenv("BACKEND_CORS_ORIGINS", default).split(",") if value.strip()]
    if not values:
        raise ValueError("Configure explicit browser origins.")
    for value in values:
        try:
            parsed = urlsplit(value)
            valid = (parsed.scheme in ({"https"} if production() else {"http", "https"})
                     and parsed.hostname and parsed.username is None and parsed.password is None
                     and not parsed.path and not parsed.query and not parsed.fragment
                     and re.fullmatch(r"[A-Za-z0-9.-]+(?::[0-9]{1,5})?", parsed.netloc))
            parsed.port  # Reject malformed ports.
        except ValueError:
            valid = False
        if not valid or (not production() and parsed.hostname not in {"localhost", "127.0.0.1"}):
            raise ValueError("Configure valid explicit browser origins for the selected environment.")
    return values


def allowed_hosts():
    if not production():
        return ["localhost", "127.0.0.1"]
    if os.getenv("PIPELINEX_LOCAL_HTTP", "0") == "1":
        raise ValueError("Local HTTP authentication is unavailable in production.")
    values = [value.strip() for value in os.getenv("PIPELINEX_ALLOWED_HOSTS", "").split(",") if value.strip()]
    if not values or any(not re.fullmatch(r"[A-Za-z0-9.-]+", value) for value in values):
        raise ValueError("Configure explicit production API hostnames.")
    return values


class RequestRates:
    """Bound fixed-window admission state by the global request budget."""

    def __init__(self):
        self.lock = Lock()
        self.window = -1
        self.counts = {}

    def check(self, key, maximum):
        window = int(monotonic() // 60)
        with self.lock:
            if window != self.window:
                self.window = window
                self.counts.clear()
            count = self.counts.get(key, 0)
            if count >= maximum:
                raise DatasetError("Too many requests. Wait briefly before trying again.", 429)
            self.counts[key] = count + 1


rates = RequestRates()


def account_admission(owner, write):
    name = "WRITE" if write else "READ"
    rates.check(("account", owner, name), config.limit(f"API_ACCOUNT_{name}_PER_MINUTE", 180 if write else 600))


class RequestSecurity:
    """Apply request admission, bounded JSON bodies and uniform response headers."""

    def __init__(self, app):
        self.app = app
        self.active = 0
        self.lock = Lock()

    async def __call__(self, scope, receive, send):
        tracked = (scope["type"] == "http" and scope.get("path", "").startswith("/api/")
                   and scope.get("path") != "/api/health" and scope.get("method") != "OPTIONS")
        if not tracked:
            await self.handle(scope, receive, send)
            return
        with self.lock:
            admitted = self.active < config.limit("API_MAX_CONCURRENT_REQUESTS", 32)
            if admitted:
                self.active += 1
        try:
            await self.handle(scope, receive, send, over_capacity=not admitted)
        finally:
            if admitted:
                with self.lock:
                    self.active -= 1

    async def handle(self, scope, receive, send, over_capacity=False):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path, method = scope.get("path", ""), scope.get("method", "")
        api = path.startswith("/api/")

        async def secured_send(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["Referrer-Policy"] = "no-referrer"
                if api:
                    headers["Cache-Control"] = "no-store"
                    headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
                if production():
                    headers["Strict-Transport-Security"] = "max-age=31536000"
                if message["status"] == 429:
                    headers["Retry-After"] = "60"
            await send(message)

        async def reject(status, detail):
            await JSONResponse({"detail": detail}, status)(scope, receive, secured_send)

        if over_capacity:
            await reject(429, "The workspace is busy. Wait briefly before trying again.")
            return

        if api and path != "/api/health" and method != "OPTIONS":
            if len(scope.get("query_string", b"")) > config.limit("API_QUERY_MAX_BYTES", 32768):
                await reject(414, "The request address is too large.")
                return
            source = (scope.get("client") or ("unknown",))[0]
            try:
                rates.check(("global",), config.limit("API_GLOBAL_PER_MINUTE", 6000))
                rates.check(("source", source), config.limit("API_SOURCE_PER_MINUTE", 2000))
            except DatasetError as error:
                await reject(error.status, str(error))
                return
            if method in {"POST", "PUT", "PATCH", "DELETE"}:
                headers = Headers(scope=scope)
                upload = method == "POST" and path.rstrip("/") == "/api/datasets"
                batch = method == "POST" and path.endswith("/predictions/batch/preview")
                maximum = (config.UPLOAD_BYTES + 65536 if upload else
                           config.limit("PREDICTION_MAX_UPLOAD_BYTES", 10_000_000) + 65536 if batch else
                           config.limit("API_JSON_MAX_BYTES", 1_000_000))
                # Multipart routes retain the parser's existing streaming limits and cleanup.
                length = headers.get("content-length")
                if length is not None:
                    if not re.fullmatch(r"[0-9]{1,12}", length):
                        await reject(400, "The request length is invalid.")
                        return
                    if int(length) > maximum:
                        await reject(413, "This request is too large.")
                        return
                if not (upload or batch):
                    body = bytearray()
                    try:
                        async with asyncio.timeout(config.limit("API_BODY_TIMEOUT_SECONDS", 30)):
                            while True:
                                message = await receive()
                                if message["type"] == "http.disconnect":
                                    return
                                chunk = message.get("body", b"")
                                if len(body) + len(chunk) > maximum:
                                    await reject(413, "This request is too large.")
                                    return
                                body.extend(chunk)
                                if not message.get("more_body"):
                                    break
                    except TimeoutError:
                        await reject(408, "The request took too long to upload.")
                        return
                    delivered = False

                    async def replay():
                        nonlocal delivered
                        if delivered:
                            return await receive()
                        delivered = True
                        return {"type": "http.request", "body": bytes(body), "more_body": False}

                    await self.app(scope, replay, secured_send)
                    return
        await self.app(scope, receive, secured_send)

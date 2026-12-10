from backend.main import app, health_check, local_cors_origins


def test_health_endpoint_returns_service_status() -> None:
    assert health_check() == {"status": "ok", "service": "PipelineX API"}
    assert any(
        route.path == "/api/health" and "GET" in route.methods
        for route in app.routes
    )


def test_health_endpoint_has_local_cors_policy() -> None:
    assert local_cors_origins() == [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

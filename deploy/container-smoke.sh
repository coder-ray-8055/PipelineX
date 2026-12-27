#!/usr/bin/env bash
set -euo pipefail
# Docker-enabled isolated runner only. Never use an existing application project.
if [[ "${CI:-}" != true ]]; then
    echo 'Run this verification on an isolated CI host.' >&2
    exit 2
fi
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$root"
secret_dir=$(mktemp -d)
project="pipelinex-smoke-${GITHUB_RUN_ID:-$$}-${GITHUB_RUN_ATTEMPT:-1}"
export PIPELINEX_DATABASE=pipelinex_smoke PIPELINEX_BROWSER_ORIGIN=https://localhost:8443
export PIPELINEX_ALLOWED_HOSTS=localhost PIPELINEX_HTTPS_PORT=8443
export MONGO_ROOT_PASSWORD_FILE="$secret_dir/root" MONGO_APP_PASSWORD_FILE="$secret_dir/app"
export MONGO_KEYFILE="$secret_dir/keyfile" PIPELINEX_TLS_CERT_FILE="$secret_dir/cert.pem" PIPELINEX_TLS_KEY_FILE="$secret_dir/key.pem"
compose=(docker compose -p "$project" -f compose.yaml)
cleanup() {
    "${compose[@]}" down --volumes --remove-orphans || true
    sudo rm -rf -- "$secret_dir"
}
trap cleanup EXIT
umask 077
openssl rand -hex 32 > "$MONGO_ROOT_PASSWORD_FILE"
openssl rand -hex 32 > "$MONGO_APP_PASSWORD_FILE"
openssl rand -base64 48 > "$MONGO_KEYFILE"
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=localhost -addext subjectAltName=DNS:localhost -keyout "$PIPELINEX_TLS_KEY_FILE" -out "$PIPELINEX_TLS_CERT_FILE" 2>/dev/null
# Bind-mounted secret files must be readable by the intended container user.
sudo chown 10001:10001 "$MONGO_APP_PASSWORD_FILE"
sudo chown 101:101 "$PIPELINEX_TLS_KEY_FILE"
chmod 0644 "$PIPELINEX_TLS_CERT_FILE"
"${compose[@]}" config --quiet
"${compose[@]}" up -d --build --wait --wait-timeout 180
curl --fail --silent --show-error --cacert "$PIPELINEX_TLS_CERT_FILE" https://localhost:8443/healthz
curl --fail --silent --show-error --cacert "$PIPELINEX_TLS_CERT_FILE" https://localhost:8443/api/health | python3 -c 'import json,sys; assert json.load(sys.stdin)["status"] == "ok"'
"${compose[@]}" exec -T backend python -c "import os,urllib.request; assert os.getuid()==10001; urllib.request.urlopen('http://localhost:8000/readyz').close()"
"${compose[@]}" exec -T frontend sh -c 'test "$(id -u)" = 101'
"${compose[@]}" ps

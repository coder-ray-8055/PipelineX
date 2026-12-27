#!/usr/bin/env bash
set -euo pipefail
# Execute on an approved deployment host with a private environment file.
if [[ $# != 3 || ! "$1" =~ ^(staging|production)$ || ! -f "$2" || ! "$3" =~ ^https:// ]]; then
    echo 'Usage: release.sh staging|production ENV_FILE HTTPS_ORIGIN' >&2
    exit 2
fi
stage=$1
env_file=$(realpath "$2")
origin=${3%/}
if [[ "$stage" == production && "${PIPELINEX_PRODUCTION_APPROVED:-}" != yes ]]; then
    echo "Production requires explicit release approval." >&2
    exit 2
fi
cd "$(dirname "${BASH_SOURCE[0]}")/.."
compose=(docker compose --project-name "pipelinex-$stage" --env-file "$env_file" -f compose.yaml -f deploy/compose.release.yaml)
"${compose[@]}" config --format json | python -c 'import json,re,sys; s=json.load(sys.stdin)["services"]; assert all(re.fullmatch(r"[^\s@]+@sha256:[0-9a-f]{64}",s[n]["image"]) for n in ("backend","frontend")), "Use immutable image digests"'
"${compose[@]}" pull backend frontend
"${compose[@]}" up -d --no-build --wait --wait-timeout 180
curl --fail --silent --show-error --max-time 15 "$origin/healthz" >/dev/null
curl --fail --silent --show-error --max-time 15 "$origin/api/health" | python -c 'import json,sys; assert json.load(sys.stdin)["status"] == "ok"'
"${compose[@]}" exec -T backend python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/readyz', timeout=5).close()"
echo 'Release health checks passed.'

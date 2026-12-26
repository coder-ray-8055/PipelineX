# PipelineX production configuration

## Supported topology

One HTTPS frontend proxy, one FastAPI process with its existing in-process dispatcher and ML slot, and one authenticated MongoDB replica-set primary. The Compose stack is designed for isolated, single-host verification. Public release requires the outstanding gates in the verification report.

```mermaid
flowchart LR
  Browser -->|"HTTPS loopback :8443"| Frontend["Nginx, static React"]
  Frontend -->|"/api/* HTTP internal"| API["FastAPI / Uvicorn, one worker"]
  API --> Worker["Existing dispatcher and ML engines"]
  API --> DB["MongoDB replica set"]
  Init["One-shot Mongo initializer"] --> DB
  DB --> Metadata[(mongo_data / mongo_config)]
  Worker --> Artifacts[(artifacts)]
```

The browser uses same-origin requests. Vite's `VITE_API_BASE_URL` is a build-time value; the image sets it to the empty string. No backend credentials belong in Vite variables. MongoDB and the API have no published host ports. The default published port is loopback only.

## Configuration reference

The development `.env.example` remains usable locally. Create a separate ignored `.env.production` with the following values and adjust the HTTPS origin and certificate as a unit.

```dotenv
PIPELINEX_DATABASE=pipelinex_local15f
PIPELINEX_BROWSER_ORIGIN=https://localhost:8443
PIPELINEX_ALLOWED_HOSTS=localhost
PIPELINEX_HTTPS_PORT=8443
MONGO_ROOT_PASSWORD_FILE=./deploy/secrets/mongo-root
MONGO_APP_PASSWORD_FILE=./deploy/secrets/mongo-app
MONGO_KEYFILE=./deploy/secrets/mongo-keyfile
PIPELINEX_TLS_CERT_FILE=./deploy/secrets/tls-cert.pem
PIPELINEX_TLS_KEY_FILE=./deploy/secrets/tls-key.pem
BACKEND_MEMORY_LIMIT=4g
BACKEND_CPU_LIMIT=2
MONGO_MEMORY_LIMIT=1500m
MONGO_CPU_LIMIT=1.5
FRONTEND_MEMORY_LIMIT=128m
FRONTEND_CPU_LIMIT=0.5
LOG_LEVEL=INFO
```

Generate independent random root and application password files (at least 32 random bytes encoded as hex) and a MongoDB keyfile (for example 48 random bytes encoded as base64). Supply a certificate and key from a trusted local CA with a localhost SAN. Keep the entire secrets directory private and Git-ignored. For bind-mounted Compose secrets, configure filesystem ownership/ACLs so runtime UID 10001 can read the app password and UID 101 can read the TLS key, with only the necessary principals granted access. Root password and keyfile are mounted only where needed. Compose file secrets use local file mounts and their permissions depend on the runtime and host. Do not publish the files or use placeholder credentials.

| Setting | Container behavior |
|---|---|
| PIPELINEX_ENV / PIPELINEX_LOCAL_HTTP | production / 0, secure cookies and HTTPS origins required |
| PIPELINEX_ALLOWED_HOSTS | Explicit hostname allowlist including localhost for internal readiness |
| PIPELINEX_MONGO_PASSWORD_FILE | Application password file read at runtime; URI assembled for the internal replica set |
| PIPELINEX_MONGO_URI | Existing direct authenticated URI option for non-Compose deployments |
| DATASET_STORAGE | Explicit absolute private volume path /var/lib/pipelinex/datasets |
| LOG_LEVEL | INFO by default, configurable; access logs disabled in the proxy and Uvicorn |
| VITE_API_BASE_URL | Empty at frontend build time in Compose |
| API_* and DATASET_* | Existing limits in .env.example and engine configuration; use explicit Compose overrides for tuning |
| Request and job deadlines | Existing bounded API/ML configuration; proxy read timeout 600 s |
| Temporary storage | Bounded /tmp tmpfs, Matplotlib cache and runtime temporary files |
| Worker count | Exactly one Uvicorn worker and existing dispatcher, enforced by image command |
| Authentication | Existing random opaque server-side sessions and Argon2id; no JWT signing secret is required |
| External assistant | Disabled in Compose |

Production host/origin validation runs at app import. Startup additionally requires an authenticated database and explicit absolute private storage. Existing migration version 4 and account checks remain in use. Mongo initialization creates the dedicated database user with database-scoped readWrite and dbAdmin roles for collection and index migrations. It does not rotate existing credentials. MongoDB recommends X.509 for production replica-set member authentication. The keyfile and single-node stack are a local verification topology requiring further public deployment assessment.

## Startup (Docker-enabled host)

Use a fresh Compose project name and dedicated secret paths. Verify the configured certificate with the browser trust store first.

```powershell
docker compose --env-file .env.production -p pipelinex15f-local config --quiet
docker compose --env-file .env.production -p pipelinex15f-local build
docker compose --env-file .env.production -p pipelinex15f-local up -d
docker compose --env-file .env.production -p pipelinex15f-local ps
docker compose --env-file .env.production -p pipelinex15f-local logs --tail 100 backend mongo-init
curl.exe --fail https://localhost:8443/healthz
curl.exe --fail https://localhost:8443/api/health
docker compose --env-file .env.production -p pipelinex15f-local exec backend python -c "import urllib.request; print(urllib.request.urlopen('http://localhost:8000/readyz').read().decode())"
```

The first startup initializes MongoDB, waits for a primary, and then applies API migrations and reconciles existing operation receipts before readiness. Open https://localhost:8443 in a trusted browser. A proxy health check measures the frontend only. API liveness is /api/health and internal readiness is /readyz (dispatcher, primary, and writable private storage).

## Persistence and backups

Named volumes retain MongoDB metadata and authentication state, replica-set configuration/keyfile, and all artifacts under DATASET_STORAGE. The latter includes original files, worksheet versions, profiles, preparation/feature artifacts, model pipelines, evaluation and SHAP results, pipeline state, prediction receipts and exports. Job and experiment metadata remain in MongoDB. The API hostname is fixed to preserve the existing dispatcher ownership scope across recreation. /tmp is disposable. No host-side dataset is mounted.

For a consistent backup, stop frontend and backend gracefully, confirm the dispatcher stopped, and keep MongoDB running. Use MongoDB Database Tools to dump only the dedicated application database with authenticated access. Use an access-controlled tool configuration file to supply credentials privately. Archive the artifacts volume read-only, preserving numeric ownership and permissions. Store the database dump, artifact archive, SHA-256 manifest, dependency versions and encrypted credential/TLS backup together. Do not include any private data in Git. Restart the original project after the backup completes.

Restore into a **fresh isolated project and empty named volumes**. Initialize MongoDB with the intended separate credentials, restore the dedicated database with mongorestore, restore the artifact archive as UID 10001, and verify archive checksums before bringing up the API. Match the database name, stable runtime hostname, artifact path and engine versions of the source. Check model reload, original file checksums, account isolation and exact saved receipts with synthetic records. A clean shutdown removes the runtime ownership record. An interrupted record requires the existing exclusive ownership and recovery checks. Never delete a runtime record just to force startup. Backup/restore execution requires a Docker-enabled verification host.

Example artifact archive and restore commands in a Bash shell (binary-safe redirects). Use an encrypted, access-controlled backup directory outside the repository, and substitute the actual Compose environment paths. The database dump must be taken during the same stopped-API interval.

```bash
docker compose --env-file .env.production -p pipelinex15f-local stop frontend backend
docker compose --env-file .env.production -p pipelinex15f-local run --rm --no-deps -T --entrypoint tar backend -cf - -C /var/lib/pipelinex/datasets . > /secure-backup/artifacts.tar
# The generated root password is hexadecimal. A temporary tool config keeps it out of command arguments.
docker compose --env-file .env.production -p pipelinex15f-local exec -T mongo sh -c 'umask 077; cfg=$(mktemp); trap "rm -f $cfg" EXIT; printf "password: \"%s\"\n" "$(cat /run/secrets/mongo_root_password)" > "$cfg"; mongodump --config "$cfg" --username pipelinex_root --authenticationDatabase admin --db pipelinex_local15f --archive' > /secure-backup/database.archive
sha256sum /secure-backup/artifacts.tar /secure-backup/database.archive
# Prepare a separate project with empty volumes, matching database name and
# independent credential files. Initialize mongo and mongo-init before restoring.
docker compose --env-file .env.restore -p pipelinex15f-restore exec -T mongo sh -c 'umask 077; cfg=$(mktemp); trap "rm -f $cfg" EXIT; printf "password: \"%s\"\n" "$(cat /run/secrets/mongo_root_password)" > "$cfg"; mongorestore --config "$cfg" --username pipelinex_root --authenticationDatabase admin --nsInclude "pipelinex_local15f.*" --archive' < /secure-backup/database.archive
docker compose --env-file .env.restore -p pipelinex15f-restore run --rm --no-deps -T --entrypoint tar backend -xf - -C /var/lib/pipelinex/datasets < /secure-backup/artifacts.tar
```

Verify the installed Database Tools support the selected config and archive options before use. These examples assume the generated hexadecimal password format and have not been exercised against containers.

## Troubleshooting and operational limits

- Missing secrets or invalid origin: fix the ignored configuration and ensure files are readable by the applicable runtime UID.
- MongoDB initializer failure: inspect its logs for auth/primary mismatch. Preserve existing volumes and validate credentials. Avoid deleting or reinitializing existing replica sets.
- API readiness failure: inspect startup, storage permissions, database primary, free space, and dispatcher state. Review saved receipts before restarting the backend.
- Browser TLS failure: verify the trusted local certificate, hostname and configured HTTPS origin. Keep secure cookies enabled.
- Resource limits are provisional Compose service-level memory and CPU controls. Verify enforcement via container inspection and stats. Docker Desktop also has a host VM budget. A 330-second stop grace period allows the existing dispatcher to finish, but forced interruption may leave an ambiguous receipt. Recovery must never automatically repeat an ambiguous fit.
- MongoDB uses a single local primary. This topology requires production database TLS, backup/restore and capacity evaluation before public release.

References: [MongoDB replica-set authentication](https://www.mongodb.com/docs/manual/tutorial/deploy-replica-set-with-keyfile-access-control/) and [Compose service configuration](https://docs.docker.com/reference/compose-file/services/).

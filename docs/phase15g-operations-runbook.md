# Phase 15G operations runbook

Use the private environment and file-based credentials in [15F configuration](phase15f-production-configuration.md). Set absolute secret file paths, dedicated project and database names, HTTPS origin and allowed hosts. No credential values belong in command output or release artifacts. Use trusted certificates with the expected hostname. Keep MongoDB and backend unexposed and the frontend loopback-bound. Operators must approve any public ingress separately.

## Container verification on an approved isolated host

Use a new Compose project and synthetic data. These commands remain pending runtime verification.

```sh
docker compose -p pipelinex-verify --env-file /private/verify.env config --quiet
docker compose -p pipelinex-verify --env-file /private/verify.env build
docker compose -p pipelinex-verify --env-file /private/verify.env up -d --wait
docker compose -p pipelinex-verify --env-file /private/verify.env ps
curl --fail --cacert /private/ca.pem https://localhost:8443/healthz
curl --fail --cacert /private/ca.pem https://localhost:8443/api/health
docker compose -p pipelinex-verify --env-file /private/verify.env exec -T backend python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/readyz').close()"
docker compose -p pipelinex-verify --env-file /private/verify.env exec backend id
docker compose -p pipelinex-verify --env-file /private/verify.env exec frontend id
docker stats --no-stream
```

Verify startup logs (avoid sharing raw logs), secure sessions, private filesystem permissions, no host Mongo/API ports, resource enforcement, TLS and security headers. Exercise synthetic regression/classification workflows, compare identical dataset hashes, partitions, seeds, folds, metrics, predictions and SHAP outputs against native fixtures. Document numeric tolerances before comparing. Restart and then recreate the test services without deleting volumes. Compare account, artifact and exposure records after each transition. Scan both image OS layers and installed dependencies using a maintained image scanner on the approved host. Stop the test stack with `docker compose ... stop`.

## Release and rollback

Prepare a trusted file with the same settings as 15F plus `PIPELINEX_BACKEND_IMAGE` and `PIPELINEX_FRONTEND_IMAGE` containing registry names followed by `@sha256:` and their 64-character digests. Keep separate staging and production files. After release approval and a verified backup, run `bash deploy/release.sh staging /private/staging.env https://localhost:8443`. For production, use the approved production env file and set `PIPELINEX_PRODUCTION_APPROVED=yes` for the invocation. The script validates image digests, pulls only the two application images, starts the stack and checks proxy, API and internal readiness. A nonzero exit stops the release procedure. Inspect `compose ps` and privately review `compose logs --tail 100 backend mongo mongo-init frontend`. Do not repeat ambiguous ML fits. Review persistent job receipts. No automatic rollback is attempted because a schema or artifact compatibility change may require coordinated restoration.

Keep a previous immutable image manifest and its matching config. For rollback, stop new submissions, drain active jobs, stop the backend, then use the previous approved manifest with the release script if metadata/artifacts remain compatible. Otherwise restore a coordinated backup into a separate isolated stack first. Confirm exact model reload, ownership and evaluation ledger integrity before switching traffic. Never remove production volumes as a rollback shortcut.

## Backup and restoration

Quiesce job submissions and wait for active work to reach a confirmed durable boundary. Stop the backend to prevent changes during export. Use MongoDB Database Tools with an authorized backup identity and credentials provided securely through a private configuration file, and create an archive plus a filesystem archive of the matching artifacts volume. Record the image digests, database/schema version, archive checksums and storage layout, encrypt the backup, and store off-host with restricted access. Restart the original runtime and verify readiness. Restore into a new project/database and new artifact volume, preserve the scope references, run migrations only when compatible and verify the synthetic account, worksheet bytes, job receipts, models and exposure ledger. Do not restore over user data. Backup/restore and image rollback have not been executed in this environment.

The local host does not expose mongodump or mongorestore on PATH. A separate approved host with MongoDB Database Tools is required for the restoration exercise.

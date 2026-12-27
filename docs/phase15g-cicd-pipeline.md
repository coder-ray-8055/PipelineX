# Phase 15G CI/CD

`.github/workflows/ci.yml` runs on pull requests, main pushes and manual dispatch. Read-only contents permissions, cancellation of superseded CI runs, pinned action references, Python 3.13.7, Node 22.18.0, manifest-based pip cache and lockfile-based npm cache keep the build predictable. Checkout credentials are not persisted. The regression job provisions a signed MongoDB 8.2 package on an ephemeral runner, then runs isolated backend tests, native authenticated production startup/restart, configuration checks, frontend tests, build and production Playwright. Existing R31 assertions and axe scans run with the browser workflows. Synthetic reports and build output have seven-day retention. Python and npm advisory checks form a separate required security job. Pillow is expected to block that job until remediation. A failed scanner also blocks release. Python transitive dependencies are resolved from the existing pins, so byte-identical dependency resolution across dates remains unverified.

The release workflow has only contents/actions read access, a main-only manual dispatch and a successful exact-SHA CI prerequisite. It runs the isolated Compose smoke script, then tags the smoke-tested images and builds an archive with a checksum. Docker runtime and actual hosted execution remain pending. It has no registry write token and no automated deployment. A future authorized publishing step can use scoped package-write access and immutable image tags in GHCR. Production promotion requires explicit approval in the release process and the guarded local script. Configure environment protections or an equivalent independently enforced approval mechanism before enabling automated deployment. Branch protection and the remote workflows have not been verified.

Pinned actions: checkout v4.2.2, setup-python v5.6.0, setup-node v4.4.0, upload-artifact v4.6.2. Local policy validation parses YAML and checks pins, permissions, timeouts and credential persistence. It does not execute Actions. Review the pinned commits against official releases before enabling hosted workflows. Benchmark scripts remain manual and separate from routine CI.

## Reproduce locally

From the repository root with the project virtual environment active and an isolated MongoDB binary available:

```sh
python -m scripts.run_ci_backend -q --junitxml=reports/backend.xml
python -m scripts.verify_phase15f_local
python scripts/check_container_config.py
python scripts/check_ci_config.py
python -m pip check
node --check deploy/mongo-init.js
bash -n deploy/mongo-entrypoint.sh
bash -n deploy/release.sh
cd frontend
npm test
npm run build
npm ls --depth=0
```

For browser verification set `PIPELINEX_E2E_PRODUCTION=1`, `PIPELINEX_E2E_VERIFY=1` and, on Linux, `PIPELINEX_E2E_BROWSER=chromium`. Install the browser using `npx playwright install chromium` on an approved host when needed. Run `npx playwright test` and repeat the mobile case using `npx playwright test -g "classification workflow on mobile" --repeat-each=2`. The existing Chromium CDP diagnostics are engine-specific. Firefox and WebKit require an adapted compatibility harness.


On an approved publishing host, retrieve the exact successful candidate archive from the reviewed run and verify its provenance and image scanning results. Authenticate to GHCR separately using a scoped credential via a safe credential store. After explicit publication approval, set PIPELINEX_PUBLISH_APPROVED=yes and run bash deploy/publish-candidate.sh COMMIT_SHA /private/candidate-directory. It validates the archive checksum, loads the two candidate images, pushes SHA tags to the proposed registry and prints immutable digest references. Publication remains unexecuted. Record the returned digest pair for both environments.

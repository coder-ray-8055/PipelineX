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

## Hosted CI correction

The first published CI run [52066191222](https://github.com/coder-ray-8055/PipelineX/actions/runs/52066191222) failed at MongoDB installation with an HTTP 404 for `server-8.2.asc` and APT `NO_PUBKEY 41DE058A4E7DCA05`. MongoDB's official release announcement clarifies that the 8.2 packages use the 8.0 signing key. The workflow now downloads `server-8.0.asc`, uses the matching keyring with the 8.2 Noble package repository and explicitly enables pipeline failure handling. Signature verification, the isolated replica-set test runner and authenticated production probe remain required. [MongoDB release guidance](https://www.mongodb.com/community/forums/t/mongodb-8-2-0-is-released/328889) and [official Ubuntu key installation instructions](https://www.mongodb.com/docs/v8.0/tutorial/install-mongodb-on-ubuntu/).

Local verification downloaded the vendor key and the 8.2 Noble InRelease metadata. GPG reported fingerprint 4B0752C1BCA238C0B4EE14DC41DE058A4E7DCA05 and a good signature from the MongoDB 8.0 Release Signing Key. The hosted APT installation remains the independent runtime check.

The correction's fresh local backend regression returned 195 passed and one existing Windows symlink skip (90.94 seconds). The native production authentication, migrations, readiness, graceful restart and persistence probe passed. Local CI YAML and Bash syntax validation and pip consistency also passed.

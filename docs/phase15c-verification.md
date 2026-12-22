# Milestone 15C verification

## Accepted checkpoint

Before changing production code, the approved 15A/15B files were reviewed, staged separately from the intentionally modified sample CSV, committed and pushed to `origin/main`. Previous HEAD was `c845e4c2029d40f410e1d0544d4e1123a0dd93e7`; new local and remote HEAD was independently verified as `f2c0e5d3e99aa5c054209f51a6c51853bd3e5f8c`, ahead/behind 0/0. Commit message: `test: complete Phase 15A audit and Phase 15B end-to-end testing`. The checkpoint contains 23 intended files, 1,662 insertions and three deletions. No 15C code is included in that commit.

## Reproduction

Use the isolation and coverage steps in [15A baseline](phase15a-baseline.md) and [15B verification](phase15b-verification.md), selecting a new MongoDB replica-set instance and private output directory. Keep `PIPELINEX_ENV=development`, use synthetic test accounts and disable external assistance. Python 3.13 is supported. Bootstrap the project virtual environment with the patched installer, then install the locked project dependencies and development coverage tools. Do not replace existing ML artifact dependency versions without a compatibility audit.

```powershell
backend/.venv/Scripts/python.exe -m pip install --only-binary=:all: pip==26.2
backend/.venv/Scripts/python.exe -m pip install --only-binary=:all: -r backend/requirements-dev.txt
backend/.venv/Scripts/python.exe -m pytest backend/tests -q --tb=short --cov=backend --cov-branch --cov-config=backend/.coveragerc --cov-report=term
backend/.venv/Scripts/python.exe -m pip check
cd frontend
npm ci
npm test
npm run build
npm ls --all
npm audit --json
npx playwright test
```

For an independent Python advisory check, create an audit-tool virtual environment outside production dependencies and run `pip-audit --path <project-backend-venv-site-packages> --format json`. The executed audit used pip-audit 2.10.1 and the backend's installed CPython 3.13 site-packages. Local results are under ignored `storage/datasets/phase15c-audit/`.

## Regression results

The initial full suite exposed a regression from introducing a shared storage path guard: Windows spawn workers imported the default storage configuration rather than pytest's process-local override. Sixteen tests involving optimized model fitting, explanation, prediction and export failed before publication. The correction explicitly binds child JSON output to the server-created private working directory, which the parent validates against the configured storage root. It preserves the new containment guard. The full rerun passed **188 tests**, one new symlink-specific test was skipped because ordinary Windows permissions disallowed link creation. All previously accepted 180 backend tests passed. A separate real Windows directory-junction probe executed in isolated test storage and confirmed rejection before model loading. The junction was removed afterward.

An additional deterministic admission test exercised concurrent-request rejection, source and global quotas, malformed Content-Length, oversized queries and release of the admission slot. It passed in a separate isolated execution, with coverage appended to the full run. Total unique backend results: **189 passed, one skipped**. The existing frontend suite passed **30 tests**; the Vite production build transformed 3,079 modules and completed in 1.05 seconds. Python and npm dependency consistency checks passed.

| Coverage | 15B | 15C full run plus focused admission test |
|---|---:|---:|
| Python statements | 89.03% (6,687/7,511) | 89.03% (6,865/7,711) |
| Python branches | 73.93% (1,798/2,432) | 73.98% (1,857/2,510) |
| Combined | 85.34% | 85.33% |

The denominator increased from 100 to 101 production Python modules. The security additions therefore changed the measurement; a slightly lower combined percentage does not indicate a test failure. The provisional 75% branch target remains below target and the actual route coverage limits are recorded in the inventory.

Node imported-module coverage was 93.26% lines, 78.30% branches and 83.00% functions (15B: 93.26/78.80/83.00%). The added production same-origin branch is outside Node's ordinary development import environment; the production build completed, but the live HTTPS production frontend is a 15F deployment check.

## Security evidence

- The 118-route OpenAPI inventory was evaluated against unauthenticated, foreign-account and malformed object identifiers where applicable. Cross-account dataset writes and downloads, project changes and deletion, background job operations, assistant conversations and foreign dataset context were denied. Own-account resources remained readable; original synthetic bytes were unchanged, and no denied job executed.
- Authentication tests confirmed Argon2id storage, opaque session revocation, invalid/expired cookies, rejection of NoSQL-shaped credential input, 429 attempt limits, CSRF rejection and generic redacted validation responses. Login uses opaque cookies; JWT signature validation is not applicable.
- Bounded JSON and multipart protection, low-disk admission, private path escape rejection, artifact checksum mismatch, unsupported files and invalid encoding were exercised. Existing optimized-model and fitted-export round trips passed the full suite. A real symlink file could not be created in the sandbox; a separate Windows directory-junction probe established actual link rejection.
- Assistant tests covered read-only behavior, owned context, minimized external request payload, choice validation, oversized provider response rejection and local fallback. No live paid provider was called and no real user information was used.
- A standalone ASGI production-profile probe confirmed HSTS, exact configured HTTPS origin, rejection of an incorrect Host, and disabled `/docs` and `/openapi.json`. This did not create a TLS socket, public endpoint or production database. Real TLS, proxy and deployment verification remain future gates.

## Advisory and hygiene evidence

PyMongo 4.15.5 and pip 25.2 initially generated 17 advisory records (including scanner duplicates). Updated the project-only environment to PyMongo 4.18.3 and pip 26.2, and changed the pinned PyMongo requirement. Re-audit reported no known Python advisories; the npm advisory service reported zero entries. No ML algorithm or dependency was upgraded. The audit-tool environment and reports are ignored. A targeted secret-pattern scan found no confirmed secrets in tracked source, the staged checkpoint or bundle; a CSS `mask-` property triggered a false positive. The sample CSV remained unchanged, SHA-256 `523141a94c4fbe9634fdbddc5e31440966679a1536b8482520c557c92c13e70f`.

## Browser verification

The first full hardened browser run passed desktop regression, mobile classification and dataset edge cases. Its fourth scenario observed an unexpected `interrupted` state while starting a paused workflow. The job reported uncertainty and did not automatically refit. A focused retry in an isolated runtime passed all cancellation, retry, network-loss and restart assertions. Test-only diagnostic traceback capture was added to make any recurrence attributable without logging private production information. The root cause of that transient interruption was not established; no production fix was attributed to it. The final fresh full browser repeat passed **all four scenarios (1.8 minutes)**, including the initially interrupted scenario. Failure evidence remains preserved in ignored storage.

The final browser run verified real regression/classification, account isolation, dataset limits, cancellation, lost-response retry without duplicate fitting and restart recovery. All scenarios had zero uncaught page errors. Authentication 401s and deliberate transport interruptions were expected, navigation cancelled some requests, and the known favicon 404 remains a 15E presentation finding. Browser coverage measured 146,820 of 383,218 transformed character positions (**38.31%**) across 30 observed application modules (15B: 38.37%). Final inspection found zero matching audit processes and zero abandoned browser private/database directories.

## Acceptance recommendation

**PASS for the supported single-runtime security scope.** The complete backend rerun plus the focused admission test passed 189 unique tests, with one Windows symbolic-link creation skip independently supplemented by the actual junction probe. Thirty frontend tests and all four final Playwright scenarios passed, for **223 passing automated cases and one skipped case**. Build, Python and npm consistency/advisory checks, production-profile ASGI checks and Git diff checks passed. No confirmed unresolved Critical or High application security finding was identified within the audited scope. The transient paused-workflow interruption, account registration enumeration signal, exhaustive nested edge coverage, live provider behavior, exact disk quotas, real TLS and production infrastructure remain explicitly documented limitations. A public deployment has not been verified.

The sample CSV remains the only pre-existing unrelated working-tree modification. HEAD stays `f2c0e5d3e99aa5c054209f51a6c51853bd3e5f8c`. All 15C implementation, tests and documentation remain uncommitted and unpushed for review. Phase 15 is still in progress. Milestone 15D requires explicit approval.

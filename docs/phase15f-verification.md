# Phase 15F verification

## Baseline and environment

Branch main, HEAD and remote main were independently verified at `eaa2c066ee2ed7435e17026fa06dd76b2554f3c3`, ahead/behind 0/0. The only original working-tree modification was examples/sample-sales.csv, SHA-256 `523141a94c4fbe9634fdbddc5e31440966679a1536b8482520c557c92c13e70f`. Existing accepted baseline: 192 backend tests, 36 frontend tests, five production browser scenarios, and three recovery repeats.

Windows 11 build 26200, AMD64 Family 25 Model 117, six physical / twelve logical CPU cores, 15.23 GiB RAM. Python 3.13.7 and Node 22.18.0. The `docker version` and `docker compose version` commands both failed because the executable was unavailable. The standard Docker Desktop binary path was absent. `wsl --list --running` reported WSL was not installed. No usable container runtime was found.

## Local functional and configuration verification

| Command or scenario | Result |
|---|---|
| `backend/.venv/Scripts/python.exe -m pytest backend/tests -q --tb=short` (isolated dedicated MongoDB replica set) | 195 passed, 1 existing Windows symlink skip |
| `npm test` (frontend) | 36 passed |
| `npm run build` with empty VITE_API_BASE_URL | PASS, 1.18 s reported build |
| `backend/.venv/Scripts/python.exe -m pip check` | PASS |
| `npm ls --all --depth=0` | PASS |
| `backend/.venv/Scripts/python.exe scripts/check_container_config.py` | Static YAML, topology and configuration assertions passed |
| `node --check deploy/mongo-init.js` | Syntax passed |
| Git Bash `bash -n deploy/mongo-entrypoint.sh` | Syntax passed |
| `backend/.venv/Scripts/python.exe -m scripts.verify_phase15f_local` | Real native authenticated MongoDB, application credential, migrations, readiness, graceful restart and persistence of synthetic records/bytes passed |
| `PIPELINEX_E2E_PRODUCTION=1 PIPELINEX_E2E_VERIFY=1 npx playwright test` (PowerShell environment variables set separately) | 5 passed, final run 2.4 minutes |

Final regression count is 236 unique passing test cases (195 backend + 36 frontend + 5 browser), one existing skip and zero unexpected failures. The earlier successful run of 194 backend and five browser cases was repeated after the final production validation adjustment, giving 435 passing suite executions across both rounds. Static checks and the native production probe are additional verification executions.

The final production-build browser suite retained the real regression and classification workflow assertions, including source byte checksums, preparation and grouping boundaries, fitted-model reload, exact evaluation metrics, SHAP, prediction and export results, account isolation, and cancellation/network interruption/API restart recovery. Each initial and restarted API was checked against /readyz. The final run repeated 175 responsive observations and 39 axe scans with zero reported violations and 13 incomplete findings. All five scenarios recorded zero uncaught page errors and console warnings. Evidence is in the ignored `storage/datasets/phase15f/final-browser` folder.

The local native probe generated separate temporary credentials, created a real authenticated replica-set primary, exercised the exact database-scoped readWrite/dbAdmin roles and verified the application's access to the dedicated database and denial of access to a different database. The real FastAPI lifespan applied migration 4, started the dispatcher, and readiness returned 200. After a graceful native Mongo restart and a new app lifespan the synthetic record and private artifact were still present. Test storage is private and ignored. This establishes the local production configuration and role behavior. The Compose initializer and Linux volume permissions require live verification.

The frontend same-origin build measured 393,922 bytes of initial JavaScript including runtime and 129,100 gzip bytes using Node gzipSync. The existing 160 kB budget is met on this non-containerized build. Container build timing, image sizes, readiness time, resource consumption, production capacity and containerized payload remain unmeasured.

## Required container checks

| Check | Result |
|---|---|
| Compose YAML parse and structural invariants | PASS (static) |
| Docker Compose config validation and interpolation | BLOCKED, Docker unavailable |
| Backend and frontend image builds and size | BLOCKED |
| Mongo-init / Nginx startup and health | BLOCKED |
| Container TLS, CSP, UID and resource enforcement | BLOCKED |
| Containerized functional ML verification/equivalence | BLOCKED |
| Container recreation, persistent volumes and backup restoration | BLOCKED |
| OS/base-image vulnerability scan | BLOCKED |

## Security audit

pip-audit 2.10.1 scanned the installed backend environment and reported one advisory, CVE-2026-137940 in Pillow 13.0.0. The vendor's affected range includes 13.0.0 and names 13.1.0 as fixed. `pip install --dry-run --only-binary=:all: Pillow==13.1.0` returned no matching distribution from the configured index. The application accepts spreadsheets and source search found only a chart-output test importing PIL. No production image arithmetic or TIFF upload path was found. Preserve R27 and reassess compatible wheels before release. See [vendor advisory](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9).

npm 10.9.3 `npm audit --json --omit=dev` returned zero known production dependency advisories. These host dependency checks do not measure the Linux images. The Docker build context excludes private storage, secrets, .env files, local environments and node_modules. The proposed application runtime containers use non-root UIDs, read-only filesystem roots, private mounted credentials and restricted port exposure.

## Release gates

All nine existing gates remain open and block final acceptance until resolved or formally assessed.

| Gate | Current evidence and remaining work |
|---|---|
| Pillow advisory | Confirmed affected package; compatible patch unavailable, retest when available |
| Historical workflow interruption | Root cause remains unknown, repeat under realistic workload and lifecycle conditions |
| Expensive workflow performance | Prior limited benchmark repetition only; repeat production-shaped runs |
| Production capacity and concurrency | Proposed Compose limits only; measure actual enforcement and workloads |
| Firefox | Pending |
| WebKit | Pending |
| Lighthouse and throttled performance | Pending |
| Manual accessibility | 13 incomplete automated findings from 15E remain open |
| Login timing regression | Saved benchmark variability; representative repeat pending |

R30 additionally requires real Docker image builds and containerized acceptance as detailed above.

## Recommendation

CONDITIONAL PASS for the implemented configuration and verified native runtime only. Full 15F containerization acceptance is blocked by the absent Docker runtime. The Docker artifacts are ready for validation on a suitable host. No pilot deployment, container image, or containerized model-equivalence result has been verified. Git diff checks passed, the original sample checksum matches, and all implementation changes remain unstaged and uncommitted for review.

## GitHub checkpoint verification

The user conditionally accepted the implementation on the previous evidence. Fresh verification passed 195 backend tests (one existing Windows skip), 36 frontend tests, the production build, native authenticated production verification and graceful persistence probe, static container checks, initializer and launcher syntax, and Python/npm consistency. The browser suite passed four of five scenarios. Mobile classification failed the Workspace setup accessibility assertion at 390 CSS pixels. Axe reported serious `aria-prohibited-attr` on the progress div, which has an aria-label without an applicable role. The identical markup exists in the published baseline (frontend/src/pages/Workspace.jsx, line 47). This is a confirmed pre-existing accessibility defect, outside the approved 24-file implementation scope.

Checkpoint totals are 235 unique passing regression cases, one failed and one skipped. Fresh pip-audit again reported only Pillow CVE-2026-137940; npm production audit reported zero advisories. Docker, Compose and WSL remain unavailable. Publication is held pending resolution of the newly observed accessibility failure. Evidence is in the ignored `storage/datasets/phase15f/checkpoint/browser` folder.

## R31 correction and final publishing verification

With explicit user approval, the Workspace setup indicator now exposes a named progressbar with a valid range, the current step clamped to the existing step count, and task-specific value text for all three steps and completion. Existing layout, step navigation and visual calculations are preserved. The real desktop and mobile workflows assert the role, accessible name, range and value text at every stage. Existing axe and functional assertions remain active.

Final verification passed 195 backend tests (one existing Windows skip), 36 frontend tests, five production Playwright scenarios and two additional mobile classification repetitions. There were 236 unique passing regression tests and 238 passing executions in this final set, with zero unexpected failures. The complete frontend build, Python/npm dependency consistency, native authenticated production verification with graceful restart/persistence, static Compose structure and both launcher syntax checks passed. The full browser suite recorded 175 responsive observations and 39 axe scans with zero violations and 13 incomplete findings. The mobile Workspace setup scan recorded 25 passing rules, zero violations and zero incomplete findings in all three final mobile executions. Both mobile repeats passed every workflow and accessibility assertion without browser errors or warnings. Evidence is in the ignored `storage/datasets/phase15f/r31` directory.

R31 is resolved for the verified Chromium workflow. The nine prior release gates remain active, including the thirteen earlier incomplete accessibility findings. The 15F conditional acceptance and Docker-runtime verification boundary remain in force.

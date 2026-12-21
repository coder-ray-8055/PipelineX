# Milestone 15A — Verified system and regression baseline

## Checkpoint and scope

Verified branch `main`, local HEAD/local tracking ref/remote `refs/heads/main` all `c845e4c2029d40f410e1d0544d4e1123a0dd93e7`. The remote was read using `git ls-remote`, with no change to repository references. The accepted Phase 14 working tree was unchanged except for the intentional unstaged `examples/sample-sales.csv`. Its SHA-256 before and after testing was `523141a94c4fbe9634fdbddc5e31440966679a1536b8482520c557c92c13e70f`. No new runtime dependency, production code or configuration change was made in 15A. The new coverage tools, configuration, inventory/fixture scripts and documentation are development-only.

The official project progress remains 15/16 phases (93.75%). Phase 15A is the completed baseline milestone, subject to user acceptance; 15B–15H require subsequent approval.

## Exact environment

| Item | Observed |
|---|---|
| OS | Windows 11 NT 10.0.26200, AMD64 |
| Processor | AMD Ryzen 5 8645HS, 12 logical processors |
| Physical memory | 16,357,158,912 bytes (approximately 15.23 GiB) |
| Python | 3.13.7, project backend virtual environment |
| pip | 25.2 |
| Pytest / pytest-cov / coverage.py | 9.2.0 / 7.0.0 / 7.13.0 |
| Node / npm / Git | 22.18.0 / 10.9.3 / 2.50.1.windows.1 |
| MongoDB / PyMongo | 8.2.6 / 4.15.5, real isolated writable single-member replica set `pipelinex15a` |
| FastAPI / Pydantic / Starlette / Uvicorn | 0.166.0 / 2.14.4 / 1.10.0 / 0.56.0 |
| Pandas / NumPy / SciPy / OpenPyXL | 2.3.3 / 2.3.5 / 1.18.1 / 3.1.5 |
| scikit-learn / SHAP / Joblib / Matplotlib | 1.7.2 / 0.54.1 / 1.6.0 / 3.10.8 |
| React / React DOM / Vite | 19.3.1 / 19.3.1 / 8.4.2 |
| Other frontend direct packages | Tailwind and @tailwindcss/vite 4.3.5, @vitejs/plugin-react 6.3.1, @xyflow/react 12.10.0, Lucide 1.89.0, Motion 15.0.2, React Router 7.18.7, Recharts 3.7.0 |
| Frontend lock SHA-256 | `7f2ad6792a4919e8343c59f8a8465f92e19d80de471787af5bf62b2b6aa5dd15` |

All observed Python package versions are in [phase15a-python-dependencies.txt](phase15a-python-dependencies.txt), a Windows environment snapshot (including transitive packages and coverage tools, not a new production lock). The committed frontend `package-lock.json` is unchanged and records resolved package versions. The captured `npm ls --all --json` and pip freeze are retained in the ignored baseline directory.

Compatibility was verified by the existing Python/Node environment, successful wheel-only dry run and install of `pytest-cov==7.0.0` and `coverage==7.13.0` (CPython 3.13 Windows x64 coverage wheel), writable MongoDB replica-set primary, real transaction-backed regression tests and Vite build. The Python consistency check returned `No broken requirements found`; npm reported a complete dependency tree with no errors. No pip/Node/system upgrade or ML package modification occurred. Docker was unavailable on the command path in the planning audit and is reserved for 15F.

## Reproduction commands (Windows PowerShell)

From the repository root, use a fresh, private local test replica-set directory and the currently installed compatible MongoDB server. Run a separate terminal for MongoDB. Choose a different unused loopback port if 27039 is occupied, and use the same port in the connection strings. Reuse an existing initialized *audit-only* replica set only after checking its identity; never initiate or rewrite the development/production MongoDB configuration.

```powershell
backend/.venv/Scripts/python.exe -m pip install --only-binary=:all: -r backend/requirements-dev.txt
New-Item -ItemType Directory -Force storage/database/phase15a-baseline
& 'C:/Program Files/MongoDB/Server/8.2/bin/mongod.exe' --dbpath 'storage/database/phase15a-baseline' --replSet pipelinex15a --bind_ip 127.0.0.1 --port 27039 --logpath 'storage/database/phase15a-baseline/mongodb.log' --logappend
```

In the test terminal, initialize the dedicated replica set once and verify the primary. This creates isolated test state only.

```powershell
backend/.venv/Scripts/python.exe -c "from pymongo import MongoClient; c=MongoClient('mongodb://127.0.0.1:27039/?directConnection=true'); print(c.admin.command('replSetInitiate',{'_id':'pipelinex15a','members':[{'_id':0,'host':'127.0.0.1:27039'}]})['ok'])"
backend/.venv/Scripts/python.exe -c "from pymongo import MongoClient; c=MongoClient('mongodb://127.0.0.1:27039/?replicaSet=pipelinex15a',serverSelectionTimeoutMS=5000); h=c.admin.command('hello'); print(h['setName'], h['isWritablePrimary'], c.server_info()['version'])"
```

Run the existing suite against the verified isolated replica set, with the existing test fixture creating a random `pipelinex13_test_*` database on it. Artifact paths are generally overridden via pytest's temporary directory fixture; the default storage path is also isolated here. Tests use synthetic records/accounts, local assistant and explicit mocks for the external provider. No development database or user dataset is part of the test run.

```powershell
New-Item -ItemType Directory -Force storage/datasets/phase15a-baseline
$env:PIPELINEX_MONGO_URI='mongodb://127.0.0.1:27039/?replicaSet=pipelinex15a'
$env:PIPELINEX_DATABASE='pipelinex_15a_baseline'
$env:DATASET_STORAGE=(Join-Path (Resolve-Path storage/datasets/phase15a-baseline) 'isolated-storage')
$env:BACKEND_CORS_ORIGINS='http://localhost:5173,http://127.0.0.1:5173'
$env:PIPELINEX_LOCAL_HTTP='0'
$env:ASSISTANT_EXTERNAL_ENABLED='false'
$env:ASSISTANT_API_KEY=''
$env:COVERAGE_FILE=(Join-Path (Resolve-Path storage/datasets/phase15a-baseline) '.coverage-final')
backend/.venv/Scripts/python.exe -m pytest backend/tests -q --tb=short --cov=backend --cov-branch --cov-config=backend/.coveragerc --cov-report=term-missing --cov-report=json:storage/datasets/phase15a-baseline/backend-coverage-final.json --junitxml=storage/datasets/phase15a-baseline/backend-junit-final.xml --durations=15
backend/.venv/Scripts/python.exe -m pip check
backend/.venv/Scripts/python.exe -m pip freeze --all
backend/.venv/Scripts/python.exe scripts/generate_api_inventory.py storage/datasets/phase15a-baseline/backend-coverage-final.json docs/phase15a-api-inventory.md
```

Frontend commands (from the `frontend` directory, using the existing local locked dependencies; run `npm ci` there for a fresh checkout):

```powershell
node --test --experimental-test-coverage --test-coverage-include='src/**/*.js' --test-coverage-include='src/**/*.jsx' --test-coverage-exclude='**/*.test.js'
npm run build
npm ls --all --json
```

Stop the audit MongoDB process after testing. Keep test reports, generated fixtures and database files in the existing ignored storage directories. The audit does not delete these files or any user data. Production containers, paid hosting and browser E2E execution are outside 15A.

## Actual regression and build results

| Check | Actual |
|---|---|
| Backend first coverage run | 178 tests passed, 134.80 s; thread coverage was incomplete |
| Backend corrected full suite | **178 passed**, 0 failures, 0 errors, 0 skipped, **147.53 s** (JUnit suite time 147.335 s) |
| Frontend full coverage suite | **30 passed**, 0 fail/skip, **349.16 ms** runner duration |
| Total | **208 passed**, matches accepted checkpoint |
| Production build | PASS, 1.67 s, 3,079 modules transformed |
| Python dependency consistency | PASS |
| Full npm dependency tree | PASS |
| Git diff check | PASS, routine LF-to-CRLF warning for excluded original CSV |
| Fixture reproducibility | 16 files generated twice, manifests and all hashes identical; key numerical/shape invariants verified |
| API inventory | 118 method/path pairs, exact match with runtime `app.openapi()`; four default framework GET/HEAD routes also identified |

There were no pytest warning summaries, failed frontend tests or Vite warning lines. The initial coverage run counted thread-pool handler work incorrectly because only multiprocessing concurrency was enabled. The corrected `.coveragerc` enables both `thread` and `multiprocessing`, and a full fresh test run was executed. Its results alone constitute the official backend coverage baseline. No production source changed between runs. The slowest corrected test was the actual background adapter/workflow integration at 17.16 s; other slow tests included optimized batch workflows (10.37 s regression, 9.98 s classification). They motivate measuring child startup and integration overhead, not a production latency claim.

## Actual backend coverage (corrected configuration)

| Area | Covered / total statements | Statement coverage | Covered / total branches | Branch coverage |
|---|---:|---:|---:|---:|
| API | 575 / 626 | 91.85% | 41 / 62 | 66.13% |
| Core | 15 / 16 | 93.75% | 1 / 2 | 50.00% |
| Database | 108 / 123 | 87.80% | 17 / 20 | 85.00% |
| Engines | 2,245 / 2,539 | 88.42% | 902 / 1,160 | 77.76% |
| Main lifecycle/middleware | 105 / 122 | 86.07% | 21 / 26 | 80.77% |
| Pipeline | 201 / 248 | 81.05% | 82 / 120 | 68.33% |
| Schemas | 771 / 772 | 99.87% | 3 / 4 | 75.00% |
| Services | 2,390 / 2,810 | 85.05% | 604 / 922 | 65.51% |
| Workers | 201 / 255 | 78.82% | 81 / 116 | 69.83% |
| **Total** | **6,611 / 7,511** | **88.02%** | **1,752 / 2,432** | **72.04%** |

Combined coverage (statements and branches) is **84.11%**. The JSON report covers all 100 identified production Python source files, excluding tests and the virtual environment. It records 900 uncovered statements and 680 missing branches. Coverage of normal spawned processes is enabled; abrupt termination can prevent a child from flushing coverage, so treat worker failure paths conservatively.

Prioritized coverage gaps, beyond the route inventory:

| Module | Statements / branches | Priority test focus |
|---|---|---|
| `services/assistant_context.py` | 48.31% / 26.39% | Evidence for actual EDA, preparation, optimized, evaluation and SHAP results; scope and tamper rejection |
| `services/assistant_service.py` | 75.49% / 47.37% | Pending, rate-limit, consent/retry and deletion races |
| `services/model_artifact_service.py` | 57.69% / 0.00% | Both model-options aliases, valid and incompatible artifact rejection paths |
| `workers/dispatcher.py` | 70.00% / 55.26% | Running loop/start/close and failure/reconciliation over actual HTTP lifespan |
| `services/recovery_service.py` | 57.14% / 70.00% | Startup quarantine, incomplete deletion and failed metadata publication |
| `services/auth_service.py` | 90.99% / 65.62% | Rate/expiry/revocation edge conditions, concurrent auth and proxy handling |
| `engines/prediction/schema.py` | 67.69% / 50.00% | Unsupported types, feature dependency mismatch, explicit categories |
| `engines/prediction/validation.py` | 69.67% / 58.33% | Invalid data, missing/unseen values, malformed batch, bounds |
| `engines/eda/chart_exporter.py` | 67.16% / 45.83% | PNG/SVG output, Unicode/labels, unsupported config and error paths |
| `services/legacy_import_service.py` | 65.00% / 65.38% | Quarantine and unsafe source/path refusal; administrative local operation |

The API and authorization inventory reports 86 route entries with covered body lines, 25 with uncovered body lines, seven one-line handlers whose completion cannot be inferred from line coverage; the two options aliases share one handler. A denied request may exercise authorization middleware while skipping a handler; a covered handler is not proof that its complete authorization contract was tested. The separate [API inventory](phase15a-api-inventory.md) contains all route signatures, method/auth/ownership/CSRF, request-size and rate policy, family evidence and gaps. Runtime verification compared the generated source route pair set to `app.openapi()['paths']`, matching exactly 118. Direct inspection of `app.routes` only sees some routes due to FastAPI's included-router representation, so OpenAPI comparison was used.

## Actual frontend coverage and build

Node's native experimental coverage recorded **93.26% lines, 78.80% branches, 83.00% functions** across 14 imported application JavaScript helper/service modules. There are 51 application JS/JSX modules (18 JS, 33 JSX). The remaining 37, including all 33 JSX modules, are outside the reported denominator. This is not full-frontend coverage. Actual render, interaction and UI paths require the planned Playwright suite in 15B. Assistant service functions were especially under-exercised (11.11% function coverage); jobs helper lines 91.03%, branches 82.14%, functions 69.23%; pipeline graph branches 53.57%; explanation plan branches 61.54%; API helper lines 77.78%. Prioritize rendering and transport cases in the testing strategy rather than adding artificial helper calls.

Build artifacts measured by Vite: main application JS 472.22 kB raw/149.09 kB gzip, ScatterChart 352.77/100.78 kB, pipeline workspace 195.16/60.18 kB, main stylesheet 25.90/7.09 kB. Source-level performance and resource risks are listed in the [risk register](phase15a-risk-register.md); the [measurement methodology](phase15a-performance-methodology.md) defines future workload metrics and provisional release budgets. These sizes and build durations are measured; backend response-time, CPU, memory, browser loading, dependency vulnerabilities and production performance are unmeasured in this milestone.

## Artifacts and follow-up

Local ignored evidence under `storage/datasets/phase15a-baseline`: `backend-coverage-final.json`, `backend-coverage-final.txt`, `backend-junit-final.xml`, preliminary coverage files, `frontend-coverage.txt`, `frontend-build.txt`, `npm-tree.json`, `python-dependencies.txt`, `fixtures-a/manifest.json`, `fixtures-b/manifest.json`. Database files are under `storage/database/phase15a-baseline`. This evidence is local and should not be staged. Reproduce it using the commands above. The committed strategy, API inventory, environment snapshot and risk/performance documentation provide durable summaries.

Milestone 15A meets the defined baseline, environment, coverage, route inventory, deterministic fixture, measurement and risk-register gates. Future milestone 15B may begin only with explicit approval. No security fixes, performance optimizations, containers, commits, pushes or deployments are part of 15A.

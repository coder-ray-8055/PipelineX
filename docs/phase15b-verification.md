# Milestone 15B real-application verification

## Reproduction

The suite uses synthetic fixtures produced by `scripts/generate_verification_fixtures.py`. It starts a dedicated MongoDB replica set, real FastAPI server and Vite frontend on loopback ports. Every test account, upload, model and conversation belongs to the isolated runtime. External assistance is disabled. The test-only ASGI entry point `scripts.e2e_test_runtime:app` provides bounded fault injection around job execution. It is not a deployment entry point.

Prerequisites are the existing Python 3.13 backend environment, MongoDB 8.2 (or a compatible installed replica-set binary), Node.js, npm and Microsoft Edge. On another platform, set `PIPELINEX_E2E_PYTHON`, `PIPELINEX_E2E_MONGOD` or `PIPELINEX_E2E_BROWSER` as needed. Install frontend dependencies using the lockfile.

```powershell
cd frontend
npm ci
npx playwright test
npm test
node --test --experimental-test-coverage --test-coverage-include='src/**/*.js' --test-coverage-include='src/**/*.jsx' --test-coverage-exclude='**/*.test.js'
npm run build
npm ls --all
```

The browser runner creates a fresh `storage/datasets/phase15a-baseline/e2e-*` directory per worker. It shuts down its child processes and removes the private storage and database directories after normal completion. Synthetic fixtures and server logs remain for audit evidence. Test results, browser event logs, imported JavaScript coverage ranges, failure screenshots and traces are under `storage/datasets/phase15a-baseline/playwright-results`. A later run replaces this results directory. These paths are Git-ignored.

For backend regression and coverage, follow the isolated replica-set commands in [the 15A baseline](phase15a-baseline.md), selecting a fresh database and output directory for the 15B run. Keep the same coverage configuration, synthetic accounts and source denominator. Run `git diff --check` and the sample CSV SHA-256 check from the repository root.

## Classification assertion root cause

The fitted estimator uses typed category keys, such as `["str", "high"]`, to retain class identity. Preprocessing encodes the labels, evaluation retains the exact keys, and the prediction interface supplies both the readable label `high` and the exact `class_key`. The model export preserves the fitted pipeline and input schema, including the class key/label map and probability order. The original browser assertion compared the human-readable value with the estimator's encoded value. Both results were correct. The corrected assertion independently decodes the typed key, checks schema and manifest class order against the reloaded model, then verifies raw keys, readable labels and each probability. No production mapping change was necessary.

The runtime recovery test also observes connection refusal during its deliberately induced API downtime. Expected transport events are scoped to the exact restart interval and known jobs endpoint. Unrelated HTTP and JavaScript errors still fail the diagnostic assertions.

## Test boundaries

Browser scenarios use the actual application and persisted artifacts. They reproduce complete regression and classification flows, account access denial, dataset boundaries, group isolation and controlled job interruptions. Numerical checks use saved fold scores, held-out observations, SHAP reconstruction, the original fixture and independent reload of the locally generated model package. Test wrappers inject only the explicitly documented interruption boundaries. Existing engine tests retain responsibility for additional mathematical and schema invariants.

Browser coverage is based on executed character ranges in Vite-served application JavaScript modules observed by Playwright. It is a distinct denominator from Node helper coverage and Python statement/branch coverage; it is not a whole-application statement coverage measurement.

```powershell
cd ..
New-Item -ItemType Directory -Force storage/datasets/phase15b-final
backend/.venv/Scripts/python.exe scripts/summarize_browser_coverage.py storage/datasets/phase15a-baseline/playwright-results storage/datasets/phase15b-final/browser-coverage-summary.json
```

The summarizer merges executed ranges across scenarios by exact transformed source identity. Nested zero-count V8 blocks override broader executed ranges. Inline source map metadata is excluded from the denominator. Only observed application sources are measured.

## Backend and frontend regression results

The final isolated backend run passed **180 tests** in 144.67 seconds. The existing Node suite passed **30 tests**. Vite production build passed (3,079 transformed modules, 1.63 seconds). `pip check`, the npm dependency tree check and `git diff --check` passed. Git emitted existing Windows line-ending conversion notices.

| Coverage denominator | 15A | 15B |
|---|---:|---:|
| Python statements (7,511) | 88.02% | 89.03% |
| Python branches (2,432) | 72.04% | 73.93% |
| Python combined | 84.11% | 85.34% |
| Node imported application lines | 93.26% | 93.26% |
| Node imported application branches | 78.80% | 78.80% |
| Node imported application functions | 83.00% | 83.00% |

Prioritized statement/branch coverage improved in assistant context (48.31/26.39% to 84.75/72.22%), assistant service (75.49/47.37% to 84.31/60.53%), recovery (57.14/70.00% to 74.29/90.00%) and model artifact service (57.69/0.00% to 100/100%). Model artifact coverage had two real branch outcomes, both initially missed; incompatible/tampered model source rejection and compatible options now cover both. Dispatcher remains 70.00/55.26% in the pytest denominator; Playwright separately exercises its real lifespan, cancellation, retries and restart. The provisional 75% branch coverage target remains 1.07 percentage points away. Remaining per-handler, adverse production security and infrastructure tests are documented in the risk register.

## Observed numerical and recovery results

The coverage-enabled desktop and mobile runs each used 64 synthetic records with 48 training and 16 held-out records. Baseline mean fold scores and the optimized fold identities were checked against saved artifact reports. The held-out metrics were independently recomputed from the persisted prediction rows.

| Result | Regression | Classification |
|---|---:|---:|
| Held-out MAE / balanced accuracy | 0.000940122875 | 0.9375 |
| Optimized validation score | 0.00144930457 MAE | 1.0 |
| Batch prediction row 1 | 159.001111588 | high (0.9898810445) |
| Batch prediction row 2 | 37.000493317 | low (0.9891327327) |
| Global SHAP maximum additivity error | 5.68e-14 | 1.78e-15 |
| Local SHAP maximum additivity error | 1.95e-14 | 8.88e-16 |

The exported model bytes matched the selected model checksum and reproduced batch values/probability order after local reload. SHAP references excluded the held-out records. The saved assistant response referenced the actual leading validation result. Uploaded fixture checksums matched the server's preserved originals.

Job evidence showed queued cancellation with zero attempts, running cancellation requested then a successful in-process computation, safe failed-job retry with two attempts, paused workflow cancellation, and lost submission/result responses recovered with one attempt. Exactly three successful model artifacts existed before restarting. The interrupted fit remained `interrupted`, rejected retry, and left the model artifact list unchanged. The completed result remained readable after the real API restart.

The 100,000-record profile initially passed in the complete suite. A later repeat exceeded the default 12-second HTTP request timeout, so only large profiling requests now use a 45-second bounded test budget. This timing signal belongs in 15D performance profiling. Supported production data limits and algorithms were untouched.

## Final browser verification and verdict

The final complete Playwright run passed **4/4 scenarios** (2.5 minutes) using real Edge browser automation at 1440 × 900 and 390 × 844. The classification split was stratified, with 24 records of each class in training and eight of each in the held-out partition. All four scenarios returned zero uncaught page errors. Auth-related 401 responses, navigation-aborted requests and the deliberate transport interruptions were captured. A non-blocking `/favicon.ico` 404 was independently identified by console source location and registered for 15E. No unexpected business API failure remained in the final run.

V8 measured 147,043 executed character positions of 383,187 transformed source character positions (**38.37%**) across 30 observed application modules. Unobserved modules are outside this denominator. The final complete run used one source revision per observed module. Evidence is in the ignored `storage/datasets/phase15b-final/playwright-final` and `browser-coverage-final.json` paths. The intermediary coverage-enabled run's large-profile timeout and screenshot/trace remain in the default results folder for diagnosis. A focused bounded-timeout repeat passed before the final full run.

The interrupted desktop update left two earlier synthetic browser runtime directories behind. After confirming no associated processes remained, only the isolated MongoDB and private storage subdirectories were removed; fixtures and logs were retained. Final checks found zero matching audit processes and zero abandoned browser private/database directories. The sample CSV remained byte-identical (SHA-256 `523141a94c4fbe9634fdbddc5e31440966679a1536b8482520c557c92c13e70f`). Git HEAD remained `c845e4c2029d40f410e1d0544d4e1123a0dd93e7`; no staging, commit or push occurred.

**Acceptance recommendation: PASS for Milestone 15B.** 180 backend, 30 Node and four browser scenarios passed (214 total). The required workflow, numerical, ownership, recovery and source-integrity gates were verified with actual saved results. Broader adversarial security, exhaustive UI/route coverage, production resource budgets, container/deployment readiness, provider integration with a live paid service and accessibility refinements remain outside this milestone. No production-code fixes were made. Phase 15 remains in progress; 15C requires explicit approval.

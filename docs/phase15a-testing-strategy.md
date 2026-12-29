# Milestone 15A — Testing strategy and fixture contract

## Scope and release gates

This strategy is based on the accepted Phase 14 checkpoint `c845e4c2029d40f410e1d0544d4e1123a0dd93e7`. Milestone 15A establishes the baseline and test design. New application end-to-end scenarios, security fixes, performance changes, containers and deployment are reserved for separately approved milestones. Keep original uploads, exact worksheet and split identities, fitted pipeline provenance, cross-validation isolation and the held-out exposure ledger intact throughout verification.

## Regression matrix

The named files below are under `backend/tests` and `frontend/tests` or `frontend/src/services`. They establish existing family coverage, while the subsequent requirements are intended for the approved future milestones.

| Phase | Existing backend / frontend evidence | Additional verification and priority |
|---|---|---|
| 0 Foundation | `test_health.py`, `test_datasets_api.py`, `api.test.js` | P0 real lifecycle, readiness, proxy and dependency outages (15B, 15F) |
| 1 Website | `workspaceChoices.test.js`, accepted manual browser checks | P1 browser navigation, keyboard, responsive and reduced motion (15B, 15E) |
| 2 Intelligence | `test_data_intelligence.py`, `test_datasets_api.py` | P0 malformed/chunked/large uploads and workbook expansion (15B, 15C) |
| 3 Cleaning | `test_cleaning.py`, `test_cleaning_api.py`, `cleaningPlan.test.js` | P0 preview approval, restore, source checksum, unsafe lineage and export (15B, 15C) |
| 4 EDA | `test_eda.py`, `test_eda_api.py`, `exploration.test.js` | P0 target relationships blocked, version switching; P1 chart/download UI (15B) |
| 5 Preparation | `test_preprocessing.py`, `test_preprocessing_api.py`, `test_preprocessing_refinement.py`, `preparationPlan.test.js` | P0 deterministic group isolation and held-out mutation invariance in whole workflow (15B) |
| 6 Engineering | `test_features.py`, `test_feature_api.py`, `featurePlan.test.js` | P0 derivation/proxy detection, sparse limits and exact lineage with inference (15B, 15D) |
| 7 AutoML | `test_automl.py`, `test_automl_api.py`, `autoMLPlan.test.js` | P0 live concurrent job/direct request, fold invariance, failure and artifact integrity (15B) |
| 8 Optimization | `test_optimization.py`, `test_optimization_api.py`, `optimizationPlan.test.js` | P0 child timeout, cleanup and real restart; P1 live trial progress (15B) |
| 9 Evaluation | `test_evaluation.py`, `test_evaluation_api.py`, `evaluationPlan.test.js` | P0 confirm exact candidate, exposure/reuse acknowledgement, reload without new exposure (15B) |
| 10 XAI | `test_explainability.py`, `test_explainability_api.py`, `explanationPlan.test.js` | P0 both tasks and exact training reference, additivity; P1 global/local rendering (15B) |
| 11 Orchestrator | `test_pipeline_graph.py`, `test_pipeline_api.py`, `pipelineGraph.test.js` | P0 live resume, stale graph rejection, approval boundaries and ambiguous outcome (15B) |
| 12 Prediction/export | `test_prediction.py`, `test_prediction_api.py` | P0 true download/reload, unknown categories, formula-safe exports and cross-user access (15B, 15C) |
| 13 Accounts/tracking | `test_auth.py`, `test_ownership_api.py`, `test_experiment_api.py`, `test_lifecycle.py`, `api.test.js` | P0 full route authorization matrix, HTTPS/proxy, session expiry, transactional recovery and backup restore (15B, 15C, 15F/G) |
| 14 Jobs/assistant | `test_jobs.py`, `test_jobs_api.py`, `test_job_recovery.py`, `test_assistant.py`, `test_assistant_api.py`, `jobs.test.js` | P0 live claim/cancel/retry/restart and safety of external payload, P1 conversation rendering (15B, 15C) |

P0 is necessary for the release's correctness, security or operational safety. P1 covers important user experience and maintainability. The actual coverage baseline and route evidence are recorded separately. Test meaningful outcomes and negative paths; avoid padding coverage with trivial assertions. An uncovered line or branch is a prompt for review, not proof of a defect.

## Deterministic fixtures

Generate fixtures using the existing Python standard library and OpenPyXL from the project root:

```powershell
backend/.venv/Scripts/python.exe scripts/generate_verification_fixtures.py storage/datasets/phase15a-baseline/fixtures-a
```

The generator uses seed 42 and writes to a **new** directory under the ignored `storage/datasets/phase15a-baseline` folder. It refuses existing directories and paths outside this area. A manifest records byte length, SHA-256 and expected outcomes. The Excel ZIP timestamps and metadata timestamps are fixed, and CSV records use UTF-8 and fixed newline format. Two generated directories were compared in 15A, and their manifests and all file hashes matched. Row/column counts, workbook sheet names, regression identity, missing/repeated counts, class frequencies, group counts, high-cardinality count and large numerical mean were independently verified from the generated data. These checks validate the fixtures themselves. Application end-to-end execution of the new fixtures is planned for 15B.

| Fixture | Shape (records × columns) | Expected invariant or response |
|---|---|---|
| `regression.csv` | 64 × 4 | `answer = 3*x + 2*z + 5`; first 10, last 199 |
| `classification.csv` | 64 × 4 | 32 high, 32 low; target is categorical |
| `mixed-problems.csv` | 8 × 7 | 12 missing cells, 2 repeated rows, constant 7, all-empty column, Unicode and leading zeros |
| `duplicates-groups.csv` | 64 × 4 | 32 exact pairs, 32 groups; no group crosses any partition/fold |
| `leakage-proxies.csv` | 64 × 4 | Quantity × unit price reconstructs answer; post-event total equals answer. Confirm review/blocking in preparation or feature engineering |
| `missing-target.csv` | 16 × 2 | 2 missing labels; verify explicit policy and no label imputation |
| `wide.csv` | 120 × 150 | Column limit boundary; deterministic values |
| `high-cardinality.csv` | 120 × 3 | 90 category values; preserve meaningful identifier zeros |
| `large-profile.csv` | 100,000 × 10 | 1,000,000 cells; `value_0` mean 49,999.5 |
| `large-model.csv` | 10,000 × 50 | 500,000 cells; 5,000 of each class |
| `multi-sheet.xlsx` | two sheets with 16 records each | `Numbers`: x, answer; `Labels`: x, Unicode category, class. Verify sheet isolation |
| `too-wide.csv` | 1 × 151 | Reject above column limit (413) |
| `empty.csv` | empty | Reject before publication |
| `ragged.csv` | inconsistent row width | Reject before publication |
| `malformed.xlsx` | invalid archive | Reject with user-friendly error |
| `unsupported.txt` | text with CSV-like content | Reject unsupported extension |

For Phase 15B, add held-out-only mutation variants and test synthetic archive edge cases using bounded safe fixtures. Independently check exact deterministic dataset statistics, label membership, duplicate-group isolation, model metric formulas, fold assignments and prediction probability order. Derive expected values from fixture formulas or independent reference calculations. Avoid asserting ML accuracy from descriptive associations. Repeat a fitted model's training-only or synthetic predictions after artifact reload within a tolerance chosen for the supported dtype and estimator; never tune using the held-out results.

## Execution design for Phase 15B

Use an isolated replica-set database and private temporary storage for integration tests. Real HTTP and browser tests will start FastAPI with lifespan enabled, use fresh user accounts and upload synthetic bytes. Test two accounts for read/write/download denial on each resource family, correct status codes and preserved original SHA-256. Keep browser credentials temporary and use the approved local assistant with external calls disabled/mocked. Observe job progress, cancellation and restart via actual state transitions. Test deliberate disconnect and ambiguous publication, and verify unchanged model/receipt identity upon recovery. Test regression and classification through prediction and export, including workbook worksheet boundaries, history persistence, invalid configuration, extreme values and feature name integrity.

Use the Node test runner for pure helpers and Playwright for rendered component and real server scenarios in 15B. Exercise login, logout, project navigation, upload, all critical steps, error/loading/empty states, saved report links, mobile controls, keyboard and reduced-motion. Capture console errors and unexpected HTTP failures while distinguishing expected 4xx security/validation responses. Screenshots and logs should contain synthetic data only and remain ignored. No private datasets are needed.

## Proposed release gates

15B implementation and reproduction details are recorded in [the real-application verification report](phase15b-verification.md). The Playwright suite tests real persisted synthetic data through the existing production application, with a dedicated test-only interruption wrapper and explicit network-failure assertions. The 75% backend branch target is provisional; the correctness and critical-path gates take precedence over artificial coverage inflation.

- Existing 208-test checkpoint passes, and every added critical P0 test passes. No unresolved P0 defect, unauthorized access or loss of source/split/provenance is accepted.
- Backend statement and branch coverage must not regress from the corrected 15A measured baseline without a documented reason. Provisional suite goals of 85% statements and 75% branches guide prioritization, with explicit gates on security and data-integrity scenarios even if aggregate percentages are higher or lower. Do not write low-value tests simply to hit a number.
- Frontend helper coverage should not regress. React component coverage must be assessed by a real browser suite in 15B; Node imported-module percentages do not measure the UI.
- All route families require documented method-level ownership/approval tests and actual live startup/health/restart checks. Production acceptance additionally requires the security, performance, deployment and restoration gates recorded in the risk register and measurement plan.

## Open release checklist following 15D

- [ ] Re-audit Pillow CVE-2026-137940 and apply a compatible patched dependency when available. The 15D assessment found no production ImageMath use or TIFF upload endpoint.
- [ ] Investigate the historical spontaneous paused-workflow interruption (R26). Its root cause remains unknown despite successful subsequent recovery checks.
- [ ] Repeat expensive end-to-end benchmarks under representative workloads to establish reliable resource and latency budgets.
- [ ] Verify production capacity and concurrent workloads while ML training is active, including memory, CPU, storage and recovery limits.

See the [risk register](phase15a-risk-register.md) and [15D verification report](phase15d-verification.md) for evidence and outstanding release boundaries.

## 15E follow-up

- [ ] Complete manual accessibility verification, including all 13 incomplete automated axe findings, keyboard workflows, contrast, assistive technology and chart/table interpretation.
- [ ] Verify Firefox compatibility.
- [ ] Verify WebKit compatibility.
- [ ] Measure Lighthouse, throttled and warm-cache loading, and representative expensive-component rendering.
- [ ] Further assess the observed login timing regressions under representative conditions.

The [15E verification report](phase15e-verification.md) distinguishes measured browser results and outstanding release checks. The four open 15D release items remain active. All nine items must be resolved or formally assessed before milestone 15H acceptance.

## 15F follow-up

- [ ] On a Docker-enabled host validate Compose with real interpolation and build both images, check hashes and scan their installed OS and Python/npm dependencies.
- [ ] Verify TLS, CSP, allowed host/origin behavior, production authentication, least-privilege credentials, readiness and container resource enforcement.
- [ ] Exercise representative real containerized workflows, exact model reload and numerical equivalence, graceful and forced restart, recreation, persisted volumes, and backup restore with isolated data.

Milestone 15F is conditionally accepted for the verified native production configuration. All existing release gates remain active, including containerized resource and performance measurements, volume ownership and backup restoration. Actual container runtime verification is mandatory before full containerization acceptance. See [15F verification](phase15f-verification.md).

- [x] R31 resolved for the verified Chromium workflow. The progressbar semantics, full browser regression and two additional mobile repeats passed. The pre-existing manual accessibility gate and thirteen incomplete automated findings remain open.

## 15G follow-up

- [ ] Execute hosted CI at the reviewed checkpoint and confirm regression, security and report retention behavior.
- [ ] Execute the manual candidate workflow on a Docker-enabled runner after CI is green. Scan images, verify containerized ML equivalence, persistence, restoration and resource limits.
- [ ] Validate staging promotion, rollback and release approvals on an authorized deployment host.

See [15G CI/CD](phase15g-cicd-pipeline.md). All earlier release gates remain active.

Actual verification evidence and the full release gate matrix are recorded in [15G verification](phase15g-verification.md).

## 15H verification

The [15H final acceptance report](phase15h-final-acceptance.md) records the fresh full local regression, security audit, production browser checks and smoke performance results. Hosted CI regression passed at the 15G correction, with the Python security job failing. All release gates remain active pending resolution or approved release assessment.

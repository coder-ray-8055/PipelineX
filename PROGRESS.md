# Progress

## Phase 0 — Project foundation and architecture

**Status: Complete**

- [x] Inspect project files and check for an existing project report (none found; directory was empty).
- [x] Record Python, Node.js, npm, and Git versions.
- [x] Add React/Vite frontend source with a temporary API connectivity check.
- [x] Add a minimal FastAPI health route and local-only configurable CORS.
- [x] Add initial contributor, architecture, roadmap, design, and change documentation.
- [x] Install pinned dependencies in the frontend and local backend virtual environment.
- [x] Initialize Git, run frontend/backend, and verify build, tests, and browser-to-API connectivity.

**Environment observed:** Python 3.13.7, Node.js 22.18.0, npm 10.9.3, Git 2.50.1.windows.1. Python launcher lists no managed installs; `python` is available directly.

**Verification:** Vite production build succeeded; backend tests passed (2/2); FastAPI returned `{"status":"ok","service":"PipelineX API"}` over localhost; the browser displayed `Backend · ok · PipelineX API` with no console warnings or errors. No project report was present. The local virtual environment is under `backend/.venv` and is ignored by Git.

**Run command note:** the API was verified without Uvicorn's auto-reloader; the plain server command in the README is the verified Windows command.

## Phase 1 — Modern website UI and user experience

**Status: Complete**

- Built the responsive homepage, workspace setup, documentation, about page, and custom 404.
- Added plain-language workflow copy, illustrative previews, keyboard controls, and browser-local preference storage.
- Preserved the FastAPI health endpoint and verified it from the development-only diagnostics route.
- Verified the production build, two frontend unit tests, two backend tests, and browser interactions. Home and workspace had no horizontal overflow at 320, 390, 768, and 1440 CSS pixels.
- Captured desktop homepage and mobile workspace screenshots in browser verification. Reduced motion is implemented in CSS and Motion, with no separate browser emulation run.

Phase 1 initially shipped a preferences-only workspace.


## Phase 2 — Data Intelligence Engine

**Status: Complete**

- Added CSV and XLSX upload, worksheet selection, source preservation, descriptive analysis, quality estimates, issues and recommendations, column exploration, paginated preview, and deletion.
- Verified Python 3.13.7 wheel compatibility before installing pinned spreadsheet dependencies.
- Browser walkthroughs passed for the synthetic CSV and a multi-sheet workbook, including session restore and health diagnostics. The overview had no page overflow at 320, 390, 768, and 1440 CSS pixels. The table scrolls within its own panel.
- The browser tool exposes viewport controls but no reduced-motion preference override. Reduced motion browser emulation remains pending.

Phase 2 shipped the original spreadsheet overview.

Final verification on Python 3.13.7 and Node 22.18.0: 20 backend tests passed, 2 frontend tests passed, the Vite production build succeeded, and pip check reported no broken requirements. The synthetic CSV measured 12 records, 8 columns, 96 cells, 2 missing cells, 1 exact repeated record, and a quality estimate of 95.42/100.


## Phase 3 — Smart Cleaning Engine

**Status: Complete**

- Added evidence-based suggestions, ordered reviewable cleaning plans, explicit approval, immutable worksheet versions, comparisons, change history, restoration and CSV/XLSX exports.
- Protects confirmed prediction columns and defers learned rules for future training-only preparation.
- Python 3.13.7 verification: 33 backend tests passed, 5 frontend tests passed, production build succeeded, and pip check found no broken requirements.
- CSV and Excel browser flows passed, including approval, version restore and real downloads. Parsed both downloaded files and checked their contents. No page overflow at 320, 390, 768 or 1440 CSS pixels. Keyboard activation and focus were checked.
- Synthetic sales plan removed 1 repeated record, filled 1 missing note and changed 1 status value. Records changed from 12 to 11, missing entries from 2 to 1, repeats from 1 to 0, and quality estimate from 95.42 to 99.32.
- Captured desktop results and mobile preview in browser output. Browser reduced-motion emulation remains unavailable.

Phase 3 shipped reviewable cleaning and worksheet versions.


## Phase 4 — Automated Data Exploration Engine

**Status: Complete**

- Added read-only exploration of original, active cleaned, and historical worksheet versions, with deterministic findings, chart suggestions, custom explorations and PNG/SVG downloads.
- Enforced prediction target restrictions in the backend and revalidated cached data and charts against current protection. Deferred transformations and original files remain unchanged.
- Verified Matplotlib 3.10.8 for Python 3.13.7 using a wheel-only dry run before installation. Recharts is locked at 3.7.0. The production build loads exploration chart code separately.
- Final verification: 44 backend tests passed, 8 frontend tests passed, production build succeeded, and pip check reported no broken requirements.
- Browser verified original, cleaned, and historical CSV; Excel worksheet selection; both goals; the target warning; keyboard activation and focus; and 320, 390, 768 and 1440 pixel layouts. The 1,500-record scatter fixture rendered 600 points and used all 1,500 pairs for the coefficient.
- Verified downloaded PNG dimensions and parsed the SVG. Captured desktop and mobile screenshots in browser output. Reduced-motion emulation was unavailable in the browser tool.
- Sample sales: 12 original records, 11 after removing one repeated record, 2 original records with missing information, and original revenue min 100, max 1,500, mean 260, median 155.

Phase 4 delivered version-scoped descriptive exploration.


## Phase 5 — Intelligent Preprocessing Engine

**Status: Complete**

- Added explicit answer and task confirmation, repeatable group-aware holdouts, configuration overrides, and training-only scikit-learn preprocessing.
- Added upstream cleaning history checks, source-column lineage, warnings, reusable unfitted specifications, and private fitted previews.
- Verified 54 backend tests, 10 frontend tests, the production build, and pip check. A wheel-only dry run verified Python 3.13.7 before installation.
- Browser smoke check on the synthetic sales CSV produced 9 training records, 3 held-out records, and 19 prepared inputs. Reopened the saved preview after reload and observed no browser warnings or errors. No page overflow at 390 or 1440 CSS pixels.

Phase 5 delivered training-only preparation.

### Phase 5 refinement — verified

- Added training-only date detection, explicit wide-encoding approval, optional category formatting, readable collision-safe feature names, and warnings for extreme answers and possible paired proxies.
- Verified 63 backend tests and 11 frontend tests, the production build, pip check, and the npm dependency tree. Numerical fixtures independently checked fill, scaling, indicator values, and ordinal codes. Tests also checked repeatable group separation and held-out isolation.
- A synthetic 103-record CSV produced 77 training records, 26 held-out records and 3 inputs after category normalization and choosing ordinal encoding. The browser reopened the saved preview after refresh. After a cleaned version was blocked, the original 103-record worksheet and its saved preview were recoverable. Desktop and mobile had no page overflow.
- Status remains complete after refinement.


## Phase 6 — Intelligent Feature Engineering

- The final audit reproduced the 76 training / 26 held-out regression split with the local sales fixture. Browser checks covered six calendar features, Log1p, both range strategies, the four arithmetic transformations, selection and PCA controls, saved preview reopening, and desktop and mobile overflow.
- The audit added regression tests for invalid clock values and missing exact partitions, plus numerical tests for held-out isolation, product-based target copies, bin boundaries, naming collisions, and invalid settings.

**Status: Complete**

- Delivered version-scoped training recommendations, approved derivations, configurable selection, optional PCA, and separately saved specifications and fitted artifacts.
- Phase 6 reuses Phase 5 splits and grouping constraints, repeats the upstream audit, and fits each pipeline stage on training records only.
- Verified 77 backend tests, 13 frontend tests, the production build, pip check, and npm dependency tree. No dependencies were added.
- Browser verified a 21-record synthetic worksheet through saved preparation, approved date extraction, variance filtering, PCA, and reloading the saved feature preview. Input counts were 2 before engineering, 5 after preparation, 3 after selection, and 1 after PCA. There was no page overflow at 320, 390, or 1440 CSS pixels and no browser warnings or errors.

## Phase 7 — AutoML Engine

**Status: Complete**

- Added fixed dummy, linear, and random forest candidates for classification and regression. Shared validation folds preserve related groups and the exact Phase 5 holdout.
- Each fold rebuilds preparation and optional feature engineering from unfitted specifications. Failed candidates are unranked. A leading pipeline is saved only after full training refit and a successful local serialization round trip.
- Added the version-scoped Build a model workspace, fold-score bars, development-score explanations, and saved comparison retrieval and removal.
- Final verification passed 96 backend tests, 15 frontend tests, the production build, Python and npm dependency checks, and `git diff --check`.
- In browser tests on a separate 64-row synthetic worksheet, ridge regression led with validation MAE 0.0070134. The simple classification reference led with 50.00% validation balanced accuracy after feature engineering. A saved result reopened after reload, and the results fit at 390 and 1440 CSS pixels. Deletion was verified through API integration.

## Phase 8 — Hyperparameter Optimization

**Status: Complete**

- Added bounded grid and randomized search for saved linear and random forest candidates. Search reuses the exact AutoML development folds and replays the original score before tuning.
- Added training-only identity verification on new AutoML runs, a spawned worker with a 120-second deadline, and separate verified optimized pipeline artifacts.
- The browser completed regression grid search and classification randomized search on separate synthetic worksheets. Regression development MAE fell to 0.000047166, and classification balanced accuracy rose from 95.83% to 97.92%. Reopening a saved search worked after refresh, and the results fit at 390 and 1440 CSS pixels.
- Final verification passed 107 backend tests, 16 frontend tests, the production build, dependency checks, and `git diff --check`. Automated tests covered worker termination, source deletion, and artifact lifecycle.

## Phase 9 — Model Evaluation

**Status: Complete**

- Added predict-only evaluation of attested baseline and optimized pipelines. The exact held-out partition, model checksum, training fingerprint, and selected settings are verified before loading the fitted model.
- Added classification and regression reports, paginated record predictions, saved report reopening, and a persistent exposure ledger. Overlapping holdouts require acknowledgement and appear as exploratory.
- Browser verification used separate synthetic datasets. The classification baseline reached 100% balanced accuracy on 16 held-out records, and the optimized regression model reached held-out MAE 0.000034967 on 16 records. Saved reopening and desktop/mobile chart layouts passed.
- Final verification passed 120 backend tests, 17 frontend tests, the production build, Python and npm dependency checks, and `git diff --check`. The Windows optimization worker now publishes immutable numbered checkpoints.

## Phase 10 — Explainable AI

**Status: Complete**

- Added global and local training-only explanations for attested baseline and optimized models with SHAP 0.54.1. Ridge and logistic regression use independent Linear SHAP. Forests use interventional Tree SHAP. Fixed dummy models report input-independent outputs.
- Added fitted input lineage, signed grouping, PCA component loadings, and additivity validation for every explained record. Cached reports preserve the exact model identity and reference and explanation samples.
- Browser verification passed for a baseline forest classifier and optimized ridge regression. Each global explanation used all 48 training records in its fixture. The classifier local explanation reconstructed probability 0 for the selected category, and optimized ridge reconstructed 14.00005919 in target units. Report reopening and 390 px and 1440 px layout checks passed.
- Verified Windows and Python 3.13.7 compatibility without changing existing scientific-library pins. Final verification passed 133 backend tests, 18 frontend tests, the production build, Python and npm dependency checks, and Git diff validation.

## Phase 11 — Pipeline Orchestrator and Visual Builder

Complete. The workflow builder uses React Flow with keyboard-accessible list controls and a native canvas fallback. Saved runs pin an exact graph revision and worksheet, validate artifact provenance and resume one stage at a time. Guided controls cover cleaning approval, input columns, feature derivation, model comparison and tuning, held-out report attachment, and training-only explanations.

Verified 141 backend and 23 frontend tests, the production build, dependency checks and Git diff validation. Browser checks included direct approved cleaning, canvas interactions, desktop and mobile ML workflows, report selection, and resuming after refresh with a fitted model already saved. An ambiguous fitting outcome was covered by the backend integration suite.

## Phase 12 — Prediction and Export Engine

**Status: Complete**

- Added verified predict-only individual and CSV batch inference for baseline and optimized classification and regression pipelines. Dynamic inputs include fitted feature derivation dependencies, explicit typed category conversion, missing-value handling, and exact probability ordering.
- Added checksum-bound batch approval, request identity receipts, private prediction history, paginated results and formula-safe CSV export.
- Added complete fitted model ZIP export with exact bytes, lineage, input schema, source requirements and dependency metadata. Verified reload equivalence in a fresh worker using training-only records.
- Integrated prediction and export stages with the React Flow builder, preserving the native canvas fallback. Browser runs generated and reused compatible prediction and export artifacts.
- Browser verification observed baseline regression 157.996593215, optimized regression 157.999965931, baseline classification large, and optimized classification small with 99.13% fitted probability. The generated CSV preserved both input records in order. The verified ZIP downloaded successfully. Desktop and mobile document widths had no horizontal overflow.
- Verified 150 backend tests, 24 frontend tests, the production build, dependency checks and Git diff validation. The final targeted regression and classification tests additionally passed after finite-input error handling was added.

## Phase 13 — Database, Authentication and Experiment Tracking

**Status: Complete**

- Verified an isolated MongoDB 8.2.6 replica-set primary, transaction commit and rollback, two idempotent migrations, validators and indexes.
- Added Argon2id accounts, opaque session cookies, session expiry and revocation, CSRF protection, per-account projects and ownership across all dataset-scoped APIs.
- Added transaction-backed publication reservations, original checksum verification, recorded experiment lineage, matching-context comparisons, metadata reconciliation, trusted legacy import and recoverable deletion.
- Added responsive account, project, experiment history/detail/compare routes and linked existing fitted-model workspaces. Browser checks used the original synthetic sales example and two isolated accounts. The data profile measured 12 records and 95.42 quality, the leading repeated development MAE was 42.667, and one prediction was 150. The reload-verified 7,696-byte model ZIP downloaded. The project persisted across API restart and was removed only after confirmation. Cross-account access returned 404; 1280 px and 390 px layouts had no document overflow.
- Full regression verification passed 160 backend tests and 25 frontend tests (185 total). Additional targeted tests passed after source checksum enforcement. The production build, npm dependency tree, pip check and git diff check passed. The sample CSV retained its expected SHA-256.
- Local deployment remains a single API process. Production HTTPS, distributed execution and operational hardening are outside this checkpoint.

## Phase 14 — AI Assistant and Background Job Processing

**Status: Complete**

- 14A: Migrated MongoDB to schema version 3, added typed jobs, atomic reservations, durable duplicate aliases and deletion protection. Real replica-set concurrency tests passed.
- 14B: Added the exclusive single-process dispatcher and real adapters for AutoML, optimization, evaluation, global and local SHAP, batch prediction, fitted-model export and workflow execution.
- 14C: Added job progress, cancellation, explicit safe retry, verified result retrieval and restart reconciliation. Tests covered publication recovery without refitting, cancellation while fitting, and reaping a spawned child. A running in-process fit can finish before cancellation takes effect.
- 14D: Added a local read-only evidence assistant, scoped worksheet and artifact validation, recommendations, conversations, suggestions and unavailable-information states.
- 14E: Added optional structured OpenAI evidence organization using the standard library. Consent and outgoing-payload tests used mocks. Live paid calls and external data transmission were not performed.
- 14F: Integrated the assistant, contextual panel, Activity views and background submission into existing ML workspaces. The desktop and 400 px mobile browser workflow verified actual saved evidence and a queued model comparison. With 44 synthetic records, quality was 100/100, the saved split contained 33 training and 11 held-out records, and leading development MAE was 1.05572. After restarting the isolated API, one completed job, one fitted model and two conversation messages remained.
- 14G: The independent final acceptance audit corrected retry conflicts, browser request identity retention through result retrieval, assistant topic routing and active-version selection, exact saved-result navigation, and obsolete cancellation messages. Final full verification passed 178 backend tests and 30 frontend tests (208 total), production build, dependency checks and Git diff checks. The original sample CSV SHA-256 matched the approved checkpoint. Actual desktop and 390 px mobile browser verification included saved conversation refresh, API restart, failed optimization, paused workflow cancellation, and exact optimization, evaluation, SHAP and workflow report navigation. Queued and running cancellation were covered by automated integration tests. External provider calls were mocked.

## Phase 15 — Testing, Security, Optimization and Deployment

**Status: In progress — Milestones 15A–15D accepted. Milestone 15E conditionally accepted for the verified local Chromium environment. Milestone 15F conditionally accepted for the verified native production configuration, with Docker verification pending. 15G conditionally accepted for locally verified CI/CD infrastructure. 15H conditionally accepted.**

- 15A: Executed a fresh isolated MongoDB replica-set regression baseline with development-only coverage tools. Final results: 178 backend tests and 30 frontend tests passed (208 total), frontend build passed, and Python/npm dependency and Git checks passed. Corrected backend coverage is 88.02% statements, 72.04% branches and 84.11% combined across 100 production modules. Node's imported-module coverage is 93.26% lines, 78.80% branches and 83.00% functions across 14 modules; full React rendering remains planned for 15B.
- Inventoried 118 business method/path pairs against the runtime OpenAPI contract; recorded authorization, request limits, rate coverage and test evidence. Created 16 deterministic synthetic fixture files twice with matching manifests and independently checked numerical/shape invariants. Documented the reproducible baseline, testing strategy, security/technical-debt register, and future performance methodology with provisional budgets in `docs/phase15a-*`.
- 15B: Verified the existing application through four real Playwright scenarios covering desktop regression, mobile classification, dataset boundaries, account isolation, cancellation, lost responses and API restart. Final results are 180 backend, 30 Node and four Playwright scenarios passed (214 total). Backend coverage improved to 89.03% statements, 73.93% branches and 85.34% combined. Node helper coverage remained unchanged. V8 observed 38.37% of the transformed character positions in 30 loaded application modules; this is separate from whole-frontend coverage. The production build, dependency checks and Git diff check passed. See [15B verification](docs/phase15b-verification.md) for numerical evidence, reproduction commands, test-only corrections and known limitations.
- 15C: Published the accepted 15A/15B checkpoint at `f2c0e5d3e99aa5c054209f51a6c51853bd3e5f8c` before implementation. Added common request/body/time and admission controls, error redaction, private artifact path validation, secure production-profile configuration, disk headroom and bounded provider response handling. Upgraded PyMongo to 4.18.3 and project pip to 26.2; repeat Python/npm advisory checks returned zero findings. Verified all 118 business route families for authentication and applicable parent/resource isolation, 189 unique passing backend cases (188 full run plus one focused admission test), 30 frontend tests and four final browser scenarios (223 total passing; one Windows symlink creation skip with separate real junction rejection). Backend coverage measured 89.03% statements, 73.98% branches and 85.33% combined. Build and dependency checks passed. A transient interrupted paused-workflow observation passed a focused retry and full repeat; its cause remains recorded. See [security audit](docs/phase15c-security-audit.md) and [verification](docs/phase15c-verification.md) for evidence and deployment limitations.
- 15D: Measured synthetic 1k, 10k, 50k and 100k datasets and real isolated ASGI/ML workflows against the accepted commit `2ca24ca2ff674ffbce552c3332d19ac2c3fa002c`. Exact frequency/duplicate identity reuse reduced 100k profile median time from 5.337 to 1.786 s (66.5%) and sampled RSS from 319.5 to 267.2 MiB. A batched owner-qualified job-history lookup and Mongo migration 4 reduced global history median latency from 31.34 to 8.52 ms. Independently matched source bytes, cleaned/EDA results, partitions, feature lineage, validation folds and scores, optimizer trials, held-out metrics and predictions, training-only SHAP and export reload. Final verification passed 192 backend tests, 30 frontend tests and four browser scenarios (226 unique passing), plus three focused recovery repeats; one prior Windows symlink test remained skipped. Backend coverage was 89.12% statements, 74.19% branches and 85.45% combined. The build, dependency consistency and Git checks passed. A new Pillow advisory without an available compatible fixed wheel was recorded; no production image-arithmetic endpoint was found. Historical spontaneous workflow interruption did not recur, but its cause remains unestablished. See [baseline](docs/phase15d-performance-baseline.md), [optimization](docs/phase15d-optimization-report.md) and [verification](docs/phase15d-verification.md).
- Preserved the original sample CSV and ML algorithms. Frontend optimization, production configuration, containerization and deployment remain pending. No Phase 15 completion claim is made.

- 15E: Reduced the initial production JS payload by 16.71% and idle Activity polling by 90%, with scoped cancellation, route loading and accessibility fixes. Verified 192 backend tests, 36 frontend tests and five production browser scenarios (233 unique passing), plus three recovery repeats. All 175 responsive observations and 39 automated accessibility scans passed with documented manual contrast and cross-browser limitations. See [baseline](docs/phase15e-frontend-baseline.md), [optimization](docs/phase15e-frontend-optimization-report.md) and [verification](docs/phase15e-verification.md).

- 15F: Added production credential-file validation, readiness, backend/frontend Dockerfiles, authenticated MongoDB initialization, TLS static proxy and a single-runtime Compose configuration. Native authenticated production startup, scoped migrations and graceful restart/persistence probe passed. Final local regression passed 195 backend, 36 frontend and five production-build browser cases (236 unique passing). Docker and WSL are absent from the verification host. Container builds and containerized workflow, persistence, recovery and image security verification remain pending. See [configuration](docs/phase15f-production-configuration.md), [containerization](docs/phase15f-containerization-report.md) and [verification](docs/phase15f-verification.md).

The approved R31 correction provides valid progressbar semantics and preserves workspace behavior. Final checkpoint verification passed 195 backend, 36 frontend and five browser tests plus two mobile repetitions (236 unique passing, 238 passing executions).

PipelineX has completed **16 of 16 phases (100%)** with **8 of 8 Phase 15 milestones accepted (100%)**, including conditional acceptance of 15E–15H. Docker runtime verification remains pending. Hosted regression passed, and the Python security audit and deployment verification remain open.

Update the README Project Development Status section at each verified development checkpoint so it reflects the latest completed phase.

- 15G: Local delivery infrastructure implemented, including read-only CI, manually dispatched release candidates, isolated container smoke configuration, digest-based release and publication scripts, and operations documentation. Fresh regression passed 195 backend, 36 frontend, five production browser scenarios and two mobile repeats (236 unique, 238 final passing executions, one prior Windows skip). Remote execution, Docker, production promotion and the existing release gates remain pending. See [verification](docs/phase15g-verification.md). Conditionally accepted by the project owner.

- 15H: Final acceptance audit executed. Fresh local regression passed 195 backend tests, 36 frontend tests and five real browser scenarios (236 passing, one existing Windows skip). Fresh Python audit reported one unresolved Pillow advisory and npm audit found zero vulnerabilities. Hosted Linux regression had passed 237 tests at the starting commit. Docker/runtime, restore, cross-browser and production capacity gates remain open. Conditional project-scope acceptance was approved by the owner. See [final acceptance](docs/phase15h-final-acceptance.md).

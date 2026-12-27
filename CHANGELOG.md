# Changelog

## Unreleased

Phase 14 is complete, bringing PipelineX to **15 of 16 phases (93.75%)**.

### Phase 15 — Milestone 15F (conditionally accepted for the verified native production configuration)

- Corrected the pre-existing Workspace setup progressbar accessibility defect (R31), verified during full regression and two additional mobile classification repeats.

- Added production MongoDB credential-file support and lightweight service readiness.
- Added single-runtime Compose orchestration, non-root application images, TLS static frontend, named volumes and an authenticated single-node replica-set initializer.
- Added configuration tests and documented persistent storage, backup/restore, resource limits and outstanding containerized verification. Docker is unavailable locally, so full container acceptance remains pending.

### Phase 15 — Milestone 15E (conditionally accepted for the verified local Chromium environment)

- Deferred private workspace and assistant modules, shared account-scoped Activity polling, and cancelled stale reads and foreground waits while preserving background-job recovery identities.
- Corrected keyboard-accessible prediction tables, Activity labels, responsive chart containment, navigation and favicon.
- Verified 192 backend, 36 frontend and five production browser tests plus three recovery repeats. Initial JS decreased 16.71% and idle polling decreased 90%. Cross-browser, manual accessibility and production performance checks remain documented.

### Phase 15 — Milestone 15D (accepted for the supported local runtime)

- Added repeatable isolated performance tooling for deterministic 1k/10k/50k/100k workloads, sampled CPU/RSS, Mongo execution plans, and exact artifact equivalence checks.
- Reused string frequencies and compact duplicate-row identities in descriptive profiling, and batched active-dataset ownership checks for job history with an additive owner/date index (Mongo migration 4).
- Reduced the measured 100k-row profile median by 66.5% and global job-history median latency by 72.8% on the reference workstation. Preserved exact source and ML results, model settings, provenance and resource limits.
- Verified 192 backend tests, 30 frontend tests, four real browser scenarios and three additional job recovery repeats. The existing Windows symlink skip and remaining advisory, historical interruption and deployment limitations are documented.

### Phase 15 — Milestone 15C (accepted)

- Hardened API request sizes, time budgets, rate and concurrency admission; redacted validation errors and added explicit production origin/host configuration and private-response headers.
- Added private-storage containment, fitted-model and export path validation, disk headroom checks and bounded external evidence-provider responses without changing ML algorithms.
- Updated PyMongo to 4.18.3 and project pip to 26.2; Python and frontend dependency advisory checks returned no known findings at audit time.
- Verified the full existing backend suite plus focused security tests, real desktop/mobile workflows and ownership boundaries across the 118-route inventory. Reported 223 passing automated cases and one Windows symlink creation skip, separately verifying real junction rejection. See the security audit for limits and the transient workflow observation. Public deployment and operational hardening remain pending.

### Phase 14

- Added MongoDB-backed background jobs, owner-scoped status and persistent results, atomic dispatch, safe cancellation and restart reconciliation.
- Integrated the existing AutoML, optimization, evaluation, SHAP, prediction, export and workflow services without changing their ML algorithms.
- Added a read-only local evidence assistant with optional consent-gated external evidence organization, persistent conversations and contextual guidance.
- Added Activity and assistant workspaces, responsive contextual controls and background execution in existing model workspaces.
- Corrected acceptance findings for equivalent active retries, request identities after result transport failures, assistant topic and worksheet selection, exact saved-result navigation, and cancelled job messaging.
- Verified 178 backend and 30 frontend tests (208 total), production build, dependency checks, real desktop/mobile workflows, cancellation and failure states, and API restart persistence. External provider tests were mocked.

### Phase 13

- Added a real MongoDB replica-set metadata store, versioned migrations and transactional publication reservations.
- Added Argon2id accounts, opaque HttpOnly sessions, CSRF validation, single-owner projects and private API ownership enforcement.
- Added durable experiment records, compatible development-score comparison, artifact references, operation history, restart reconciliation, explicit legacy imports and project deletion.
- Added account and project pages, protected routing, experiment inspection and links into existing ML workspaces.
- Verified 160 backend tests and 25 frontend tests, production build, dependency checks, database recovery and desktop/mobile browser workflows.

### Phase 12

- Added single-record and approved batch prediction using the exact verified fitted pipeline.
- Added model-specific input templates, typed category validation, prediction history and safe CSV result exports.
- Added verified fitted model ZIP packages with source and dependency compatibility metadata.
- Integrated prediction and export stages into the visual workflow and retained immutable model provenance.
- Verified 150 backend and 24 frontend tests, production build and real desktop and mobile prediction workflows.

### Phase 11

- Added saved, version-scoped visual workflows with React Flow, keyboard-accessible stage controls and a native canvas fallback.
- Added journaled execution, targeted invalidation and recovery that preserves fitted artifacts.
- Added guided stage settings, exact cleaning-preview approval, compatible held-out report selection, and training-only Global and Local SHAP controls.
- Verified 141 backend and 23 frontend tests, the production build and representative desktop and mobile workflows.

- Established the Phase 0 React/Vite and FastAPI project foundation.
- Added a temporary frontend-to-backend health connectivity indicator.
- Documented architecture, design tokens, roadmap, environment, and local commands.

### Phase 1

- Built the homepage, workspace setup, documentation, about page, and custom 404.
- Added an interactive pipeline illustration and responsive navigation.
- Moved API connectivity feedback to development-only diagnostics.

### Phase 2

- Added real CSV and XLSX upload, Excel worksheet selection, and paginated preview.
- Added descriptive column summaries, transparent data quality estimates, issue checks, and suggestions based on findings.
- Added private local storage of original bytes and analysis with a workspace deletion action.

### Phase 3

- Added evidence-based cleaning suggestions, configurable ordered plans, real previews, and required approval.
- Added worksheet-specific version history, before and after comparisons, restoration, and CSV/XLSX downloads.
- Added prediction column protection and deferred learned rules for future training-only preparation.

### Phase 4

- Added version-aware exploration, data-backed findings, chart recommendations, and configurable interactive charts.
- Added descriptive numerical, category, relationship, group, missing-information, and time summaries with sample and uncertainty disclosures.
- Added bounded private analysis caching and PNG/SVG chart exports using the same measured data.
- Enforced prediction-column protection for current and historical versions and invalidated stale cache access.

### Phase 5

- Added prediction preparation with target confirmation, reproducible holdouts, group-aware separation, and training-only numerical and categorical transformations.
- Added worksheet lineage audits, reviewed input recommendations, and separate unfitted specifications and private fitted previews.

### Phase 6

- Added training-only feature suggestions, date and numerical derivation, configurable statistical or tree-based selection, and optional PCA.
- Added version-scoped feature engineering previews, exact preparation split reuse, source lineage, and separately stored unfitted specifications and fitted artifacts.

### Phase 7

- Added fixed baseline model comparison for classification and regression with reusable, group-aware validation folds.
- Added fold-local fitting, private verified model artifacts, and a version-scoped workspace for comparison scores and saved runs. The held-out partition remains reserved for independent evaluation.

### Phase 8

- Added bounded grid and randomized optimization on the exact saved AutoML folds, with baseline replay and a training-data fingerprint for new comparisons.
- Added a deadline-enforced optimization worker, separate verified model artifacts, and a responsive workspace for trial scores and saved searches.

### Phase 9

- Added predict-only evaluation for attested baseline and optimized models, with classification and regression metrics and original-record predictions.
- Added final model confirmation, original artifact and partition verification, and a private exposure ledger that retains history after report deletion.

### Phase 10

- Added verified, training-only global and local explanations for attested baseline and optimized models. Linear and Tree SHAP, input-independent dummy summaries, and fitted lineage are available with saved report history.

### Phase 15 — Milestone 15G (conditionally accepted)

- Added pinned read-only CI, isolated native backend regression runner, production browser test integration, fail-closed dependency audits and an explicitly dispatched release candidate workflow.
- Added provider-neutral digest-based deployment, isolated container smoke test and operator recovery procedures. Hosted and Docker verification remain pending.
- Isolated production test previews from Vite project command-lock conflicts using the existing unique ports and build directories.

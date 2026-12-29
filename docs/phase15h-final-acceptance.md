# Phase 15H — Final acceptance verification

## Verdict and starting checkpoint

Functional and regression acceptance is supported by fresh local execution and the previously verified Linux hosted run. The owner approved **conditional completion of the planned project scope**. Production release eligibility is **FAIL** while the strict Python vulnerability audit fails and container, restoration, browser and capacity gates remain open. Phase 15 is at 8/8 accepted milestones and the overall project at 16/16 planned phases.

On December 29, 2026, branch `main` and both local and independently fetched remote heads matched `f20600beca705ea3340961b8fe475a40e510e7c2`, ahead/behind 0/0. Both Milestone 15G commits (`4f5609b8a5c08a84dec39850cba359eb65a128ef`, `f20600beca705ea3340961b8fe475a40e510e7c2`) were present. The staging area was empty and the only initial modification was the intentionally preserved sample CSV. Its SHA-256 before and after was `523141a94c4fbe9634fdbddc5e31440966679a1536b8482520c557c92c13e70f`.

## Fresh automated regression evidence

| Check | Result | Evidence |
|---|---|---|
| Backend | 195 passed, 1 skipped, 0 failed, 105.20 s | `storage/datasets/phase15h-backend.xml` |
| Frontend Node regression | 36 passed, 0 failed | `npm test` |
| Production browser suite | 5 passed, 0 failed, 2.7 min | `storage/datasets/phase15h-browser` |
| Frontend production build | PASS, 817 ms | `npm run build` |
| Native production startup and restart | PASS | `python -m scripts.verify_phase15f_local` |
| Dependency consistency | PASS | `pip check`, `npm ls --depth=0` |
| CI and Compose configuration | PASS, static | `scripts/check_ci_config.py`, `scripts/check_container_config.py` |
| Python and JS syntax | PASS | compileall, Node syntax, Bash syntax validation |
| Git diff check | PASS | no whitespace errors |

Total: 236 unique passing tests and 236 passing executions, one skipped, zero failing tests in the fresh regression suites. The skip was `test_symlink_cannot_substitute_fitted_model` because the local filesystem disallows test symlink creation. Hosted Linux run [52066738180](https://github.com/coder-ray-8055/PipelineX/actions/runs/52066738180) previously passed all 196 backend, 36 frontend and five browser cases (237 total) at the starting commit, including the symlink test. It also passed authenticated MongoDB 8.2.12 provisioning and report retention. This is historical hosted evidence and is reported separately. No lint script is configured in frontend package.json, and actionlint was unavailable. The existing syntax and static checks ran successfully. No new production code or tests were required by the fresh results.

## End-to-end and ML audit

The existing real browser fixture starts a dedicated local Mongo replica set, API and production frontend with synthetic data and private storage. It executes desktop regression and mobile classification journeys, numerical result assertions, edge cases, authorization denials, and interruption/restart recovery.

| Workflow | Evidence | Verdict |
|---|---|---|
| Account authentication, projects, session and ownership | Desktop cross-account and CSRF denial, backend authentication and ownership suites | PASS |
| Upload, data intelligence and quality | Source byte hashes, CSV/XLSX edge cases and real profile assertions | PASS |
| Cleaning and version tracking | Real workflow and cleaning API/version tests | PASS |
| Exploratory analysis | Real workflow, chart data, export and target protection tests | PASS |
| Preparation and feature engineering | Confirmed target, persisted split, feature preview and grouped partition assertions | PASS |
| AutoML comparison and optimization | Real fitted artifacts, shared fold scores, exact fold equality | PASS |
| Held-out evaluation | Explicit approval, independent MAE and balanced accuracy calculations | PASS |
| Explainability | Training-only reference records, SHAP additivity and local reconstruction | PASS |
| Predictions and export | Real fitted-model inference, export download and reload assertions | PASS |
| Experiment/assistant history and job persistence | Browser saved results, isolated account denials and backend lifecycle tests | PASS |
| Cancellation, retry and recovery | Controlled failure, lost responses, exact receipts and actual API restart | PASS |

Named backend tests verify train-only fit under held-out extremes, grouped and duplicate isolation, target and proxy validation, training-only engineered transformations, independent fold fitting of binning/selection/PCA, held-out mutation invariance, deterministic fold assignment, evaluation provenance, artifact checksum before load and no-refit prediction compatibility. The full test suite passed those checks. The earlier 15D numerical equivalence evidence remains applicable to the unchanged ML production code. Production-container numerical equivalence remains a release gate.

Verification was automated through pytest, Node and real Chromium Edge Playwright. Comprehensive manual assistive technology, Firefox/WebKit and live staging/production workflows remain unverified. The browser suite reported 170 responsive observations, 39 WCAG-tagged automated accessibility scans with zero violations and 13 incomplete findings. All five scenarios recorded zero uncaught page errors. Browser diagnostics retained expected negative test HTTP responses; the assertions found no unexpected transport or console errors. R31 semantics remain verified.

## Security and dependency decision

Fresh strict `pip-audit==2.10.1 -r backend/requirements.txt` from an isolated ignored audit virtual environment scanned 54 resolved dependencies and returned exit 1, one advisory in one package: Pillow 13.0.0, CVE-2026-137940 / GHSA-rr9w-vmjp-9cg9, with an empty fix-version list. The current official package index lists 13.0.0 as the newest release and the reviewed advisory covers versions through 13.0.0 with no patched release. Matplotlib 3.10.8 requires `pillow>=8` and the only direct PIL import in application sources is a chart-output test. No supported dependency removal or compatible patched distribution is available. Preserve the strict security job and reassess when a supported release ships. [Advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) and [Pillow package metadata](https://pypi.org/project/pillow/).

Fresh `npm audit --audit-level=moderate` reported zero vulnerabilities. The previous hosted security job failed only at the Python advisory step and passed npm audit. No dependency manifest or lockfile was changed. Private JSON audit evidence is in `storage/datasets/phase15h-python-audit.json`. A scanner was installed into ignored test storage only. Source, credential-file handling, scoped auth, request limits, secure cookie and host/origin validation, account isolation and safe artifact loading were covered by existing regression tests. Container OS/base-image findings require actual built-image scans.

## Performance and operations

The three-repeat descriptive benchmark used 1k and 10k deterministic synthetic records on Windows 11 build 26200, Python 3.13.7, 12 logical CPUs and 16,357,158,912 bytes RAM. Median profile duration was 0.024 s and 0.211 s respectively. Peak sampled RSS was 78,872,576 and 161,148,928 bytes respectively. Profile fingerprints exactly matched across repetitions and the 15G benchmark at comparable sizes. Evidence is `storage/datasets/phase15d/phase15h-profile.json`. These local smoke measurements were taken while independent regression suites ran and are unsuitable for a controlled performance comparison. Existing 15D database-query and numerical-equivalence measurements and 15E frontend baseline remain historical evidence. The fresh browser run measured initial JS including the small runtime at 393,944 bytes / 129,124 gzip bytes, meeting the prior 160 kB gzip budget. Median local login heading-ready was 122 ms across three cold samples, and the idle Activity window observed one request. Production capacity, concurrent active ML testing, expensive-workflow repetitions and controlled login/Lighthouse/throttled performance remain open.

Native authenticated database, scoped migrations, readiness, ownership boundaries and graceful restart with persistent synthetic records and artifacts passed. Docker, Compose, mongodump and mongorestore were unavailable on the verification host. Actual image build, Linux runtime isolation, TLS/proxy, image scanning, containerized ML equivalence, resource enforcement, volumes/recreation, restoration and rollback remain unverified. The existing [15F configuration](phase15f-production-configuration.md) and [15G operations runbook](phase15g-operations-runbook.md) document deployment prerequisites, secrets, single-worker execution, private network exposure and coordinated backup/restore procedures. No deployment was performed.

## Outstanding gates and final classification

| Area | Verdict | Remaining requirement |
|---|---|---|
| Functional completeness | PASS | Verified supported local workflows |
| ML correctness | PASS | Preserve existing methodology; container equivalence separate |
| Regression status | PASS | Fresh 236 passing, one platform skip; hosted 237 passing |
| Documentation completeness | CONDITIONAL PASS | Known limitations and operational gates documented |
| Repository hygiene | PASS | Expected local sample modification, ignored generated test data, no secret/config/model outputs added |
| Security readiness | FAIL | Pillow advisory unresolved; strict Python CI gate remains red |
| Deployment readiness | NOT VERIFIED | Container builds/runtime, security, persistence, restoration, recovery and rollback |
| Production release eligibility | FAIL | Resolve security and remaining release gates before release |

All original release requirements remain active: R27 Pillow, R26 historical spontaneous interruption root cause, repeated expensive workflow performance, production capacity and concurrent ML load, Firefox, WebKit, Lighthouse/throttling, comprehensive manual accessibility (13 outstanding findings), and representative login timing. R30 additionally requires Docker image builds and scanning, container security, exact ML equivalence, resource measurements, persistent volume verification and recreation. R13 requires isolated backup restoration and rollback verification. Hosted regression is verified, while the overall hosted CI gate remains failed on the Python audit. Registry publication, staging promotion and production deployment require explicit authorization and verified prerequisite gates.

## Review boundary

The final acceptance work updates documentation only. Recommended commit message after explicit owner approval: `docs: record Phase 15H final acceptance and release readiness audit`. Milestone 15H and all planned implementation phases were conditionally accepted by the owner. Production release remains blocked. No commit, push, tag, image publication or deployment was performed.

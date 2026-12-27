# Phase 15G verification and acceptance

## Checkpoint and scope

Starting branch main, HEAD 532202e449bb30626c2ff3ac7bab468b080d6183. Local origin/main reference matches (0/0). Initial direct remote lookup failed DNS and the user accepted carrying that limitation forward. Docker was unavailable at audit and no Docker execution was repeated. The only pre-existing change was examples/sample-sales.csv; its exact SHA-256 before and after is 523141a94c4fbe9634fdbddc5e31440966679a1536b8482520c557c92c13e70f. No production engine, API or frontend application source was changed. The project owner conditionally accepted the local implementation.

## Implemented delivery infrastructure

- Read-only PR/main/manual CI workflow with isolated Mongo, existing backend/Node tests, native authenticated probe, Linux Chromium production Playwright, build, audit and seven-day synthetic artifact retention.
- Manually dispatched main-branch candidate workflow requires successful CI for the exact SHA, builds and checks Compose on an isolated runner, tags smoke-tested images, archives image IDs and computes SHA-256. The actual workflow remains unexecuted.
- Provider-neutral digest-based release Compose override, guarded operator release and publication scripts, and an isolated CI container smoke script. Staging and production use independent project names and private configuration files. No infrastructure or registry assets were created.
- Local policy checker and native test runner. The E2E preview uses a Vite CLI bypass-lock flag only for an isolated production preview with unique ports and generated build directories. User-facing server configuration is unchanged.

## Actual local verification

| Check | Evidence |
|---|---|
| Backend | 195 passed, 1 skipped, 103.81 s. JUnit `storage/datasets/phase15g/backend.xml`. Skip: filesystem disallows creating test symbolic links. |
| Frontend | 36 passed, 0 failed. Repeated after test harness correction. |
| Production build | Passed. Final same-source build 880 ms, initial JS asset 393.14 kB / 129.99 kB gzip as reported by Vite. |
| Production Playwright | Five real scenarios passed after out-of-sandbox execution in `browser-retry`; subsequent complete post-correction run passed five in 2.5 min in `verified-browser`. |
| Mobile repetition | Two real mobile workflow executions passed in `mobile` (50.8 s and 47.3 s). Two final post-correction mobile repetitions also passed in `verified-mobile` (1.8 min total). |
| Native production | Authenticated MongoDB, scoped roles, schema migrations, ready endpoint, graceful restart and preserved synthetic record and artifact passed. |
| Dependency consistency | pip check and npm ls passed. |
| Configuration | Static Compose configuration, local workflow YAML and permissions, exact-SHA gate, image override, Node syntax, Bash syntax and Git diff checks passed. actionlint unavailable. |
| Vulnerability checks | Pillow 13.0.0 affected per reviewed advisory; no patched version listed. Local pip-audit absent; npm registry DNS ENOTFOUND prevented a fresh advisory count. |
| Containerized equivalence | Blocked by unavailable Docker runtime. Native existing numerical assertions and model reload, classification, regression, SHAP and evaluation passed in the regression suites. |

The original unprivileged Playwright attempt had five Edge process launch failures with Crashpad pipe termination. The same suite succeeded outside the sandbox without app changes. A concurrent repeat then failed three cases before navigation because Vite's command-lock rejected a second preview for the same project; two cases passed. Logs identify the exact competing preview PID and suggest the supported bypass flag. The test-only correction permits separate preview servers while retaining strict unique ports, independent builds and real API/database isolation. The complete corrected suite passed all five scenarios, including desktop regression, mobile classification, edge cases, account isolation, and background cancellation/network interruption/restart. Tests still enforce browser errors, unexpected response failures, numeric persistence, exactly scoped ML artifacts and R31 semantics.

From the corrected full-run artifacts, 39 automated accessibility scans report zero violations (29 workflow scans plus 10 public-page scans). The observed 12 incomplete findings in this run do not close any of the previously documented 13 findings. The artifacts report 170 responsive layout observations (70 + 75 workflow, 25 public route) and zero uncaught browser errors. Expected negative HTTP responses appear in diagnostic records. No browser compatibility claim extends beyond Chromium.

Final regression total is **236 unique passing tests, 238 passing executions** (195 backend, 36 frontend, five complete browser scenarios and two final mobile repetitions), one existing skip and zero failures in the final suites. Earlier environmental attempts and passing repeats are recorded separately.

## Performance and operational evidence

The existing deterministic profiling benchmark ran three repetitions each at 1k, 10k and 100k records. Median profiling durations were 0.021, 0.161 and 1.616 s, with identical profile fingerprints across each size's repeats. The maximum sampled 100k peak RSS was 285,904,896 bytes. Environment: Windows 11 build 26200, 12 logical cores, 16,357,158,912 bytes RAM, Python 3.13.7, Pandas 2.3.3, NumPy 2.3.5. Sampling interval 50 ms. Private evidence: storage/datasets/phase15d/phase15g-profile.json. The browser runs also exercise real workflow repeats and report local frontend loading metrics. These are local measurements, with no production capacity guarantee. Active-ML concurrent workload benchmarks and deployment-shaped capacity measurements remain pending. Native graceful restart is verified; container restart, recreation, backup, restoration, rollback and resource enforcement remain pending. MongoDB Database Tools were absent from PATH.

## Release gate matrix

| Gate | Prior/current state | Evidence and action |
|---|---|---|
| R27 Pillow | Open / open | Reviewed advisory currently lists no patched version. Re-audit and retest on a compatible release. |
| R26 spontaneous historical interruption | Open / open | Controlled recovery passes; historical cause remains unknown. |
| Expensive workflow benchmarks | Open / open | Repeated functional flows and descriptive baseline measured, dedicated deployment workload repetitions still required. |
| Production concurrency and capacity | Open / open | Single-runtime behavior verified locally; production-shaped concurrent ML, memory, CPU and storage measures still required. |
| Firefox | Open / open | Existing harness depends on Chromium CDP; verify engine separately. |
| WebKit | Open / open | Same independent engine requirement. |
| Lighthouse/throttling | Open / open | Local browser timing measured, dedicated Lighthouse and network throttling pending. |
| Manual accessibility | Open / open | Automated scans and R31 pass; all 13 historical incomplete findings require manual review. |
| Login timing | Open / open | Local browser timing evidence available; representative repeat under comparable load still required. |
| R30 image builds and scanning | Open / blocked | Docker absent. Candidate workflow and reproducible runbook supplied. |
| R30 runtime security, persistence, recreation, ML equivalence, resource use | Open / blocked | Requires Docker-enabled approved host and identical native/container fixture comparisons. |
| R13 backup restoration and rollback | Open / blocked | Tools/host and coordinated isolated restoration required. |
| Hosted CI and delivery | Pending / pending | Actual remote DNS unavailable, no hosted execution, registry publication or deployment. |

The project owner conditionally accepted the locally verified CI/CD infrastructure. Release eligibility remains blocked by the outstanding gates. Progress is 7/8 accepted milestones (87.5%), overall 15/16 phases (93.75%). See the deployment architecture, CI/CD and operational runbook for commands.

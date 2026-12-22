# Milestone 15D verification

## Automated and numerical evidence

- Full backend regression on a fresh MongoDB replica set: **192 passed, one skipped** in 129.59 seconds. This includes all previous security tests and three new correctness regressions for repeated values/date counts, typed duplicate identity, and owner-scoped batched history with the original limit and ordering. The existing Windows symbolic-link creation skip remains; 15C separately verified a real directory junction. No test was weakened.
- Frontend helper suite: **30 passed**. Production build succeeded (3,079 modules, 1.01 s). `pip check` and npm dependency-tree checks passed. The newly installed psutil 7.2.2 is a development-only measurement dependency, with a compatible CPython 3.13 Windows wheel.
- Backend coverage: statements **89.12% (6,905/7,748)**, branches **74.19% (1,871/2,522)** and combined **85.45%**. 15C was 89.03%, 73.98% and 85.33% respectively. The changed denominator reflects the measured optimization code. The provisional 75% branch target is still slightly unmet.
- All 12 engine profile runs per source revision passed; parsing fixture and profile output fingerprints were exactly identical across before and after. Real ASGI regression and classification runs reproduced the original partition, grouped split, full feature lineage, folds and scores, optimizer trials and winner, held-out predictions and metrics, SHAP reference rows and contributions, prediction results and verified model reload. All four cleaned versions and EDA outputs matched. No held-out result was used to select a transformation or model. See [the optimization report](phase15d-optimization-report.md).
- The selected measured operations succeeded for all supported fixture sizes. The 50k/100k descriptive-only runs respect the existing ML maximum. Three concurrent-history levels completed 300 owner-filtered requests without leaks or failures. Resource and benchmark limitations are recorded in the baseline and optimization report.

## Additional security observation

The fresh Python advisory scan found one newly reported advisory in existing transitive Pillow 13.0.0 (CVE-2026-137940 / GHSA-rr9w-vmjp-9cg9). The benchmark-only psutil dependency was not flagged. The [vendor advisory](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9) describes a crash when dividing or taking the integer remainder of maliciously crafted mode-I image data, and names 13.1.0 as the patched version. The [OSV entry](https://osv.dev/vulnerability/GHSA-rr9w-vmjp-9cg9) rates severity Medium (5.7). PipelineX accepts CSV/XLSX data, does not expose image arithmetic or TIFF uploads, and source inspection found no production `ImageMath` usage. The only explicit PIL use is a chart-output test. There is no confirmed reachable PipelineX exploit in this scope; track compatibility and advisory re-scan before production release. No unrelated dependency was updated during the 15D comparison.

## Browser verification and reliability

The real Playwright regression suite and repeated cancellation/retry/restart scenario use isolated accounts and runtime storage. The prior 15C transient interrupted workflow is retained as an unresolved historical observation until its cause is established. A repeat passing does not establish a fix.

The full suite passed four scenarios in 1.7 minutes: desktop regression with account denial (39.2 s), mobile classification (34.4 s), large/wide dataset boundaries (7.7 s), and live job interruption (10.6 s). The focused repeat then passed all three additional executions (12.9, 11.4 and 12.4 s, 59.4 s including isolated startup). Each execution checked actual duplicate request identity, queued/running and paused workflow cancellation, retry after controlled slot contention, lost submission/result responses, persistent model artifact counts, actual API restart, and rejection of a retry of an ambiguous interrupted fit. The historical spontaneous paused-workflow interruption did not recur. Its cause is still unknown; no reliability fix is claimed. No uncaught page errors were observed in any execution. Expected auth 401s, deliberate network loss, API restart connection refusals and navigation-aborted requests remained consistent with 15C diagnostics.

Browser transformed-source coverage is unchanged at 38.31% across 30 loaded modules. Node imported-module coverage is unchanged (93.26% lines, 78.30% branches, 83.00% functions). Final process inspection found zero matching audit processes and zero abandoned browser runtime directories. Engine temporary working folders were absent; ignored synthetic artifacts and logs are retained for measurement reproducibility.

The vendor-designated Pillow 13.1.0 wheel was checked with a wheel-only dry run, which returned no matching distribution from the configured package index. The existing package was retained. The advisory is documented for 15H/release re-audit. It does not originate from the new benchmark dependency.

## Reproduction of verification

Follow the separate replica-set setup in [15C verification](phase15c-verification.md), using a fresh isolated 15D database, private storage root and assistant-disabled development configuration. Run from the repository root:

```powershell
backend/.venv/Scripts/python.exe -m pytest backend/tests -q --tb=short --cov=backend --cov-branch --cov-config=backend/.coveragerc --cov-report=term
backend/.venv/Scripts/python.exe -m pip check
git diff --check
Get-FileHash examples/sample-sales.csv -Algorithm SHA256
cd frontend
npm test
npm run build
npm ls --all --depth=0
npx playwright test
npx playwright test --grep 'live job cancellation' --repeat-each=3
```

## Acceptance recommendation

**PASS for local Milestone 15D performance and correctness scope.** The complete regression suite passed 192 backend and 30 frontend cases plus four Playwright scenarios (226 unique passing cases, one known environment-specific skip). Three additional job-workflow repeats passed (229 passing executions including repeats). The measured bottlenecks improved, exact synthetic outputs and source bytes were preserved, all existing security tests passed, frontend build and dependency consistency checks passed. Resource budgets, benchmark sample-size limitations and the newly reported dependency advisory remain documented. Public deployment, production throughput, high concurrency with active training, exhaustive dataset/model combinations and the historical transient job-interruption cause remain unresolved verification boundaries.

Git HEAD stays `2ca24ca2ff674ffbce552c3332d19ac2c3fa002c` on main. The original sample CSV checksum is `523141a94c4fbe9634fdbddc5e31440966679a1536b8482520c557c92c13e70f`. All Milestone 15D implementation, benchmark scripts, tests and documentation remain available for review without staging, committing or pushing. Milestone 15E requires explicit approval.

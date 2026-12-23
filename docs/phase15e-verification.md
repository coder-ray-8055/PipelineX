# Phase 15E verification

## Production comparison

The isolated real production browser baseline and final measurement used the same browser and fixture workflow. Sizes below are bytes from each actual build (the API URL contains a dynamically assigned local port). Timing values are milliseconds, with three samples per route. Percentage changes use the baseline denominator.

| Metric | Before | After | Difference | Change | Assessment |
|---|---:|---:|---:|---:|---|
| Initial JS, including runtime | 473,008 | 393,944 | −79,064 | −16.71% | Improved |
| Initial JS gzip | 148,202 | 129,128 | −19,074 | −12.87% | PASS, below provisional 160 kB budget |
| Total JS | 1,182,754 | 1,191,246 | +8,492 | +0.72% | Small growth from new controls and route boundaries |
| Total JS gzip | 363,818 | 374,920 | +11,102 | +3.05% | Trade-off from separate chunks |
| Largest JS chunk | 472,229 | 393,165 | −79,064 | −16.74% | Improved |
| Initial CSS | 25,926 | 26,530 | +604 | +2.33% | Responsive and fallback styles |
| Initial CSS gzip | 7,057 | 7,198 | +141 | +2.00% | Small growth |
| Total CSS | 41,321 | 41,925 | +604 | +1.46% | Small growth |
| Home heading ready median | 124 | 113 | −11 | −8.87% | Observed improvement |
| Docs heading ready median | 114 | 107 | −7 | −6.14% | Observed improvement |
| Login heading ready median | 116 | 129 | +13 | +11.21% | Observed regression, overlapping range |
| Home FCP / observed LCP median | 100 | 88 | −12 | −12.00% | Observed improvement |
| Docs FCP / observed LCP median | 96 | 80 | −16 | −16.67% | Observed improvement |
| Login FCP / observed LCP median | 96 | 104 | +8 | +8.33% | Observed regression, overlapping range |
| Observed CLS, each route | 0 | 0 | 0 | unavailable | PASS |
| Observed long-task blocking, each route | 0 | 0 | 0 | unavailable | Zero in observed window |
| Resource entries, each route median | 4 | 5 | +1 | +25% | Added valid favicon |
| Median resource transfer, each route | 156,490 | 138,190 | −18,300 | −11.69% | Improved |
| Idle Activity GETs per 10,015 ms | 10 | 1 | −9 | −90% | Improved |
| Lighthouse scores / TBT / render-duration profiles | — | — | — | — | NOT MEASURED |

After heading-ready ranges are Home 109–163, Docs 106–114 and Login 109–131 ms. After FCP/LCP ranges are Home 84–344, Docs 76–92 and Login 84–108 ms. The initial route budget is met. The login timing variation and total compressed bundle growth are documented trade-offs. Unthrottled local timing samples cannot establish production service-level performance.

## Reproduction

From frontend, use the existing isolated MongoDB replica-set and FastAPI runtime with the following commands. Runtime directories and evidence are private and ignored by Git.

```powershell
npm test
npm run build
npm ls --all --depth=0
$env:PIPELINEX_E2E_PRODUCTION='1'
$env:PIPELINEX_E2E_VERIFY='1'
npx playwright test --output ../storage/datasets/phase15e/acceptance --reporter=list
npx playwright test --grep 'live job cancellation' --repeat-each=3 --output ../storage/datasets/phase15e/recovery --reporter=list
```

From the repository root compare the two saved `frontend-performance.json` files using:

```powershell
$before=(Get-ChildItem storage/datasets/phase15e/before -Recurse -Filter frontend-performance.json | Select-Object -First 1).FullName
$after=(Get-ChildItem storage/datasets/phase15e/acceptance -Recurse -Filter frontend-performance.json | Select-Object -First 1).FullName
node scripts/compare_phase15e_results.mjs $before $after
```

The existing backend tests use the isolated MongoDB procedure documented in previous milestone verification. Run `backend/.venv/Scripts/python.exe -m pytest backend/tests -q --tb=short` with the isolated connection and storage environment, followed by `backend/.venv/Scripts/python.exe -m pip check`.

## Final regression results

| Check | Result |
|---|---|
| Backend | 192 passed, 1 Windows symlink skip |
| Frontend Node tests | 36 passed |
| Production Playwright | 5 passed (2.5 minutes) |
| Additional real recovery runs | 3 passed (59.2 seconds) |
| Production build | PASS |
| Python pip check and npm dependency tree | PASS |
| Git diff check and original sample SHA-256 | PASS |

233 unique passing tests and 236 passing executions in the final verification set. The earlier browser measurement attempts and corrective reruns are excluded from these totals.

- The production measurement, desktop regression journey with independent account denial, mobile classification journey, real dataset edge cases and grouped partitions, and cancellation/transport interruption/restart scenarios all passed. They retain independent numerical, source checksum, fitted-model reload and provenance assertions.
- 25 public/account layout observations, 75 regression workflow observations, 70 classification workflow observations and five canvas observations passed at 320, 390, 768, 1024 and 1440 CSS pixels (175 total). All tested page widths matched the viewport bounds. The actual 320px evaluation overflow identified during implementation was corrected.
- 39 WCAG-tagged axe scans (10 public/account, 15 desktop workflow, 14 mobile workflow) reported zero violations. Thirteen scans returned incomplete rule results requiring manual review, primarily color contrast. The workflow audit identified and corrected the active Activity label and prediction table keyboard focus. Keyboard skip link, mobile menu open/Escape/focus restoration, and workspace goal choice worked in the browser. The measurement run emulated reduced motion.
- Browser diagnostics reported zero uncaught page errors and zero console warnings in the five final scenarios. Expected unauthenticated 401, deliberate submission/result loss and recovery-path failures were distinguished from unexpected requests by the existing assertions.
- The favicon was served as SVG with a successful HTTP response, and the declared production asset reference was verified. Firefox and WebKit executables were unavailable. The local browser was Edge Chromium. Comprehensive manual assistive-technology and contrast checks, throttled/warm-cache browser measures and production capacity remain pending.
- The initial isolated baseline attempts experienced API startup timeouts with empty logs, and an application update interrupted a later verification run. The final full suite and three focused recovery repetitions passed. The historical spontaneous workflow interruption remains an open risk.

Evidence, including synthetic screenshots, responsive and accessibility JSON, resource timings and browser diagnostics, is retained in the ignored `storage/datasets/phase15e/acceptance` and `recovery` directories.

## GitHub checkpoint measurement repeat

The saved before/after comparison was independently recalculated. The checkpoint production browser suite also repeated the optimized measurement. Against the saved baseline, initial JS was 393,944 bytes (16.71% smaller), compressed initial JS was 129,119 bytes (12.88% smaller), the largest JS chunk was 393,165 bytes, and median transfer was 138,181 bytes (11.70% smaller). Idle polling again fell from 10 to 1 request per 10,015 ms. Total raw JS and initial CSS matched the earlier optimized build. The 9-byte compressed-entry difference is consistent with the variable local API port.

The fresh heading-ready medians were Home 142 ms, Docs 107 ms and Login 126 ms. Fresh observed FCP/LCP medians were 108, 88 and 100 ms respectively. Home and Login were slower than the saved baseline in this repeat, while Docs was faster. Observed CLS and long-task blocking stayed zero. These small unthrottled local samples reinforce the need for representative timing measurements at release. The saved baseline was reused.

The publishing checkpoint reran the full backend suite (192 passed, one existing Windows skip), 36 frontend tests, five production Playwright scenarios and three recovery repetitions. All 233 unique tests and 236 passing executions succeeded. Production build, Python dependency consistency, npm dependency tree and Git diff checks passed. The fresh browser run again recorded 175 layout observations without overflow and 39 accessibility scans with zero reported violations and 13 incomplete findings. Browser diagnostics recorded zero uncaught page errors and console warnings in the five scenarios. Checkpoint evidence is retained under the ignored `storage/datasets/phase15e/checkpoint` directory.

## Recommendation

Conditionally accepted — implementation complete for the verified local Chromium environment, with outstanding release verification requirements. Verified improvements and all final automated regression tests pass. Cross-browser, complete manual accessibility and production performance evidence remain outstanding. The sample CSV remains at SHA-256 `523141a94c4fbe9634fdbddc5e31440966679a1536b8482520c557c92c13e70f`. See the [release checklist](phase15a-testing-strategy.md#15e-follow-up) for the outstanding acceptance gates.

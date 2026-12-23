# Phase 15E frontend performance baseline

Checkpoint `4c5d21fc0fec180204c9f1693fcb0c660fa98297`, branch main and remote confirmed at the same commit. The staging area was empty and the only local change was the preserved sample CSV (SHA-256 `523141a94c4fbe9634fdbddc5e31440966679a1536b8482520c557c92c13e70f`).

## Architecture and source audit

React 19, Vite 8, React Router, Tailwind 4, Motion, Recharts and React Flow are already installed. Routing and authentication are centralized in App and AuthContext. Dataset, cleaning, preparation, assistant, project and account components are eagerly imported. Feature engineering through prediction/export, the exploration charts and visual builder already have route chunks. The global navigation imports the full Activity and assistant page modules. API requests use authenticated fetch with CSRF and operation identities. Dataset preview uses server pagination, and charts use bounded backend results. No broad table virtualization or indiscriminate memoization is justified by this inspection.

Activity's navigation badge and page each independently request the global job list every two seconds. Polling continues in idle and hidden tabs. Project and experiment effects lack cancellation and can complete out of order. Initial authentication has a Strict Mode mount effect without abort handling. Existing long-running job identity and ambiguous-result handling must be retained. The HTML lacks a favicon reference.

## Static production output, before implementation

Measured with `npm run build` in frontend and Node's default `gzipSync` over emitted files. All sizes in bytes. Vite's displayed compressed sizes use its own compressor settings.

| Metric | Before |
|---|---:|
| Total JS | 1,182,732 |
| Total JS gzip | 363,791 |
| Initial entry JS | 472,207 |
| Initial runtime preload JS | 779 |
| Initial JS including runtime | 472,986 |
| Initial JS gzip including runtime | 148,187 |
| Initial CSS | 25,926 |
| Initial CSS gzip | 7,057 |
| Total CSS | 41,321 |
| Largest chunk | 472,207 |
| Recharts shared chunk | 352,770 |
| Pipeline workspace | 195,165 |

Initial HTML directly referenced one entry, one runtime preload and one stylesheet. The build reported 1.47 seconds on this local run.

The existing provisional budget is initial main JS gzip at most 160 kB and no unexplained route chunk growth above 10%. The local goal is to reduce the public entry and idle Activity request count while preserving active polling and all real behavior. The existing simulated-mobile LCP target is 2.5 seconds. Local unthrottled measurements are separate from that target.

## Browser baseline method

Use the isolated Playwright runtime with a real MongoDB replica set, FastAPI and production Vite preview build. Chromium (Edge channel), 1440 × 900, reduced motion, disabled browser cache, three cold navigation repetitions for each of Home, Documentation and Login. Browser resource timing and performance observers collect FCP, observed LCP, CLS and long-task blocking observed before the sample ends. Layout checks use 320, 390, 768, 1024 and 1440 CSS pixels. Idle Activity requests are counted over a fixed ten-second window.

Reproduction from frontend:

```powershell
$env:PIPELINEX_E2E_PRODUCTION='1'
npx playwright test frontend-performance.spec.js --output ../storage/datasets/phase15e/before --reporter=list
```

The first two isolated API starts timed out with empty API logs before any measurement; they are setup failures. The benchmark harness permits a longer production-mode cold startup observation. The third run passed. Raw observations are retained in the ignored `storage/datasets/phase15e/before` results folder.

| Route | Median heading ready (ms, range) | Median FCP/LCP (ms, range) | Median resource entries/transfer bytes |
|---|---:|---:|---:|
| Home | 124 (113–174) | 100 (92–388) | 4 / 156,490 |
| Docs | 114 (107–116) | 96 (92–104) | 4 / 156,490 |
| Login | 116 (111–134) | 96 (92–108) | 4 / 156,490 |

All nine observations had zero reported layout shift and zero observed long-task blocking during the bounded measurement interval. This observer is a local long-task estimate, not Lighthouse TBT. Cross-origin API transfer sizes are unavailable from Resource Timing and the navigation document is excluded from resource-entry totals. The first Home observation included a favicon request with 0 decoded body bytes.

The authenticated global Activity page generated 10 job-history GETs in 10,015 ms; five pairs had nearly identical timestamps from the badge and page. The 25 public/account layout observations had no page-level overflow or unnamed-control candidates under the limited DOM check. The browser diagnostics contained expected unauthenticated session checks (401) and no uncaught page errors. Lighthouse, cross-browser profiling, warm-cache and full render profiling are distinct measurements and require separate evidence.

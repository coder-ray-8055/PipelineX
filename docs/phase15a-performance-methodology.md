# Milestone 15A — Performance measurement methodology

## Reference environment and measurement boundary

The 15A test host is Windows 11 build 26200, AMD Ryzen 5 8645HS, 12 logical processors, 16,357,158,912 physical memory bytes (approximately 15.23 GiB), Python 3.13.7, Node 22.18.0, MongoDB 8.2.6. The regression and build durations in the baseline are measured test/build times. They are not API latency, process memory, CPU or production capacity benchmarks. No production optimization or profiling claim is made during 15A.

For 15D/15E, record commit and dirty status, OS/architecture, hardware model, logical cores, allocation/cgroup limits, RAM, filesystem, MongoDB replica-set version and connection topology, Python complete packages, npm lock checksum, browser and viewport, worker count, threads, feature/row/cell counts, database/fixture identities and measurement tool version. Run separate measurements on the current workstation and a controlled Linux deployment-shaped environment when authorized. Proposed starting profile is 2 vCPU and 4 GiB API allocation with separate MongoDB, or 2–4 vCPU and 8 GiB total for co-located services. Confirm sizing from measurements, not from this proposal. Keep one API runtime and one expensive ML slot.

## Repeatable procedure

1. Use a fresh dedicated MongoDB replica set and empty private artifact directory for each independent benchmark series. Generate identical fixture manifests with `scripts/generate_verification_fixtures.py`. Seed controlled synthetic accounts and projects, and record authentication/session setup and configuration. Use no private data or live external assistant calls.
2. Start the normal API and frontend, wait until readiness is verified, and record startup/recovery time separately. Record idle process-tree memory/CPU for 30 seconds. Record actual machine load and available memory before each series; do not compare measurements from different environments as if identical.
3. Use monotonic wall-clock timing (`time.perf_counter_ns` or the browser performance API) per request. Collect request start/finish, route template, status, size and operation identity without recording credentials, file contents or private values. Include the whole client round trip; separately instrument server/DB/filesystem phases where approved. Queue wait and actual execution need distinct timestamps.
4. Warm each lightweight route with 10 requests, discard warm-up measurements, then measure at least 200 requests at concurrency 1, 3 and 8. Repeat the series 3 times and record sample count, p50/p95/p99 (nearest rank), minimum/maximum, throughput, error counts and expected rejections. Compare each concurrency level independently. Run authenticated accounts across two isolated projects, with one existing ML operation active in a separate series. Do not treat expected 4xx or intentional cancellation as successful latency samples; report counts.
5. Run each expensive dataset/ML scenario once for warm-up where safe, then at least 5 independent measured runs against separately created source artifacts and exact equivalent configuration. Report median, range, per-run durations and peak RSS/CPU. A tiny sample gives poor tail percentile estimates; publish p95/p99 for API requests with enough observations, and report the observed maximum for expensive jobs instead of claiming a precise tail estimate. Use 10 repetitions when resource/time budget permits. Use development/training-only metrics; independent holdout evaluations belong to distinct synthetic partitions or explicitly acknowledged reuse, never tuning.
6. Sample API process and child process tree memory (RSS/working set) and CPU at 250–500 ms intervals; include MongoDB and reverse proxy metrics separately. Report peak and idle deltas, CPU seconds and normalized average utilization relative to allocated logical CPUs. On Windows use process counters or a separately approved dev measurement tool; Linux use `/proc`, container metrics, or equivalent. Capture disk usage and volume growth before/after. Report sampling resolution because very short peaks may be missed. Stop a run if an admission limit is exceeded; keep failures as evidence.
7. Profile suspected bottlenecks using `cProfile` for scoped CPU work, timing around lock acquisitions and filesystem operations, and MongoDB `explain` or scoped profiling only on the isolated database. Measure before and after any proposed optimization with the same environment/fixture/configuration and compare per-run values. Verify exact outputs and provenance independently. Restore normal settings after profiling.

## Measurement matrix

| Operation | Dataset / scenario | Measurements |
|---|---|---|
| API and queue status | Health, authenticated project/dataset/job GET; 1/3/8 concurrent requests | p50/p95/p99, throughput, DB reads/writes, errors, queue acknowledgement |
| Upload and profile | 64 rows, 1,000 synthetic rows, 10,000 and 100,000 × 10 within 1M cells; XLSX sheet | Request time, parse/profile time, peak RSS, CPU, bytes, source checksum |
| Descriptive analysis | Mixed, wide and large fixtures; actual bounded chart configuration | Chart/cache time, payload bytes, memory and cap enforcement |
| Preparation and engineering | 1k/10k rows; wide categories, optional selection/PCA on eligible matrix | Split/fit/transform time, dense/sparse shape, peak RSS, unchanged lineage |
| AutoML | Classification/regression, small/1k/10k records within cells; 3 candidates, 3 folds | Queue wait, fold/candidate/refit seconds, peak process-tree RSS, CPU, artifact bytes, artifact reload |
| Optimization | Fixed grid, saved folds, 120 s existing deadline | Actual trial/replay/refit duration, cancellation, child cleanup, memory |
| SHAP | Global and local explanation on saved model/training reference | Execution/queue time, memory, additivity and training-only reference |
| Prediction/export | Single, 1k and 10k batch within supported limits; approved export | Validation vs prediction time, reload checks, output bytes, peak RSS |
| Database/filesystem | 1/10/50 synthetic dataset records; artifact histories up to approved quota | Projection/write/read/hash times, index query plans, quota enumeration, global lock wait |
| Queue concurrency | Two accounts, 1 fitting job, 3 and 8 status/request clients | Poll p50/p95/p99, request count, wait vs run, duplicate suppression, cancellation/retry state |
| Frontend | Production build, fresh browser cache and warm cache, desktop 1440×900/mobile 390×844 | Raw/gzip size by chunk, navigation/LCP, requests, render responsiveness and console/network failures |

For 1,000-row workloads use the same documented regression formula extended to x = 1..1,000 with z = x mod 7 and alternating category. Generate it separately under temporary storage. For large model fixtures, verify eligibility/finite labels and approved feature set before fitting. Do not silently narrow input limits or reduce algorithm settings to achieve a target. If a scenario exceeds an existing ML or representation cap, record the rejection and use an applicable supported scenario.

## Provisional release budgets (targets awaiting measurement)

| Signal | Provisional target / release check |
|---|---|
| Authenticated light reads with 3 clients | p95 ≤ 500 ms, p99 ≤ 1,000 ms on the reference deployment under one heavy job; report unloaded and 8-client results too |
| Job submission/status | Acknowledgement p95 ≤ 1 s for normal valid small requests; queued status visible within two seconds of a successful poll; no duplicate fit |
| Sustained memory | Peak aggregate below 80% of the allocated measured profile in representative supported workloads; no OOM, hangs or orphaned child process |
| CPU and resource isolation | Record normalized usage; enforce one expensive slot and ensure unrelated requests remain responsive |
| Existing compute deadlines | Optimization ≤ 120 s or explicit timeout; prediction/explanation ≤ 45 s or explicit timeout, with cleanup. Measure separate workload runtime and queue delays |
| AutoML | Provisional 120 s runtime target for the 1,000-row, three-candidate, three-fold scenario; measure 10k separately and revise budgets based on evidence |
| Profile parsing | Provisional 5 s for 1k rows and 30 s for 100k × 10 on reference host; enforce existing size/row/cell limits |
| Frontend bundle | Initial main JS gzip ≤ 160 kB and route chunks no unexplained >10% growth relative to 15A. Focus on lazy loading, not arbitrary feature removal |
| Browser loading | Median of 5 cold and 5 warm runs; initial LCP ≤ 2.5 s on recorded simulated mobile network/CPU profile as a target; no unexpected JS/network errors |
| Correctness | No regression in exact source bytes, deterministic splits, fitted feature lineage, predictions, evaluation exposure, train-only SHAP or existing numerical expectations |

The 15A build observed main JS 472.22 kB raw / 149.09 kB gzip, chart chunk 352.77/100.78 kB, pipeline workspace 195.16/60.18 kB, and main CSS 25.90/7.09 kB. The budgets are provisional, not a claim that API latency or memory targets have been met. If measurement contradicts a budget, present the evidence and propose a justified optimization or capacity adjustment before final acceptance. No release with uncontrolled resource exhaustion, unsafe concurrency, data loss or leakage.

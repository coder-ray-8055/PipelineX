# Milestone 15D measured optimization

## Decisions

The [baseline](phase15d-performance-baseline.md) measured CPU-heavy descriptive profiling and an owner-wide history query with an avoidable sort and repeated database reads. Both were optimized using existing dependencies and interfaces. CPU profiling and actual MongoDB execution plans preceded implementation.

1. Homogeneous string columns reuse exact frequency counts for type inference, date checking, category frequencies and formatting issues. Numeric mapping reuses parsed values for repeated strings; the original Pandas numerical calculations still receive the same sequence. Mixed spreadsheet values retain separate typed identities. Regex objects are compiled once, and identifier-code scanning is skipped when distinctness makes identifier classification impossible. No parsing grammar or role thresholds changed.
2. Duplicate detection uses raw immutable string/None tuples for CSV-like rows and the original tagged representation for mixed rows. The intermediate profile measured 2.123 s for 100k rows, down from 5.337 s; follow-up profiling still identified per-cell duplicate-key allocation. The final version reduced the median to 1.786 s and sampled process RSS from 319.5 to 267.2 MiB. The 100k cProfile run decreased from 55.37 million calls / 14.357 instrumented seconds to 10.73 million calls / 3.485 instrumented seconds. Profile checksums matched exactly at all four input sizes and repetitions.
3. Job history now projects public fields, takes the same sorted limit as the previous implementation, and batch-checks referenced active datasets by owner. It preserves the original limit-before-filter behavior and resource isolation. Mongo migration 4 adds the measured beneficial `(owner_id, created_at descending)` index. The existing project index remains in place.

No model training algorithm, estimator parameters, search space, seed, split, fold fitting, selection, holdout ledger, SHAP method or artifact compatibility contract was altered. Existing `n_jobs=1`, threadpool limits, one expensive ML slot and child deadlines remain. Repeated parsing/provenance reconstruction was considered, but skipping it or sharing learned artifacts across folds could invalidate source and leakage checks. No dataset/owner cache or model reuse shortcut was introduced. No hard resource cap was changed based on single-host observations.

## MongoDB and after-only concurrent reads

| Scope | Before median (ms) | After median (ms) | Reduction | Before → after keys examined | Before → after server explain (ms) |
|---|---:|---:|---:|---:|---:|
| Global owner history | 31.34 | 8.52 | 72.8% | 2,000 → 50 | 15 → 1 |
| Project history | 29.22 | 9.26 | 68.3% | 50 → 50 | 1 → 1 |

The global winning plan removed the blocking sort; both plans return 50 records before the active-dataset filter. Separate actual ASGI reads of the same synthetic owner history returned 44 visible records. No foreign dataset or internal configuration was returned. The batched dataset lookup replaces up to 50 individual queries with one query, reducing database round trips independently of index performance.

An additional after-only series interleaved two synthetic accounts and verified every response at concurrency 1, 3 and 8 (100 requests each, no active fit). No errors or ownership violations were observed. This is a local ASGI load observation, excluding network transport and MongoDB RSS; the same concurrency series was not executed before changes.

| Concurrent requests | p50 (ms) | p95 (ms) | p99 (ms) | Throughput / s | Observed aggregate RSS (MiB) | CPU utilization, 12 logical CPUs |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 8.53 | 15.97 | 16.89 | 106.3 | 221.3 | 5.26% |
| 3 | 12.48 | 19.34 | 20.26 | 219.1 | 222.0 | 9.42% |
| 8 | 32.04 | 40.28 | 43.28 | 244.1 | 223.2 | 10.81% |

Reproduction: `& scripts/run_phase15d_benchmark.ps1 -Mode mongo -Series after` and `& scripts/run_phase15d_benchmark.ps1 -Mode mongo -Series load-after -Load`.

## Correctness comparison

The comparison script checked original bytes, approved cleaned version values and full EDA results for all four fixture sizes, excluding only independently allocated dataset/analysis IDs and creation timestamps. Regression and classification additionally matched partition indices/groups, feature lineage and transformed previews, baseline fold scores and rankings, trial parameters and scores, chosen optimization result, held-out metrics and per-record predictions, SHAP reference records and contributions, and single prediction output. Both exports reported successful exact-pipeline reload. Run `backend/.venv/Scripts/python.exe -m scripts.compare_phase15d_results <before-private-folder> <after-private-folder>` under the isolated benchmark root.

The table reports real observations, not guaranteed speedups. Positive percentages mean shorter wall-clock duration; negative values are measured regressions. The engine profile table uses 3-run medians; the API workflow table has one measured sequence per size. Differences in the tiny parsing, cached EDA and subprocess-startup observations may include scheduler, filesystem-cache and allocator variation. Parsing implementation was unchanged. No claim of statistical significance is made for one-run comparisons.

## Before-and-after engine benchmarks

| Rows | Operation | Before (s) | After (s) | Reduction | RSS before (MiB) | RSS after (MiB) | CPU before → after (s) | Correctness |
|---:|---|---:|---:|---:|---:|---:|---|---|
| 1,000 | parse | 0.0041 | 0.0056 | -36.0% | 77.3 | 77.0 | 0.016 → 0.016 | Identical input SHA-256 |
| 1,000 | profile | 0.0605 | 0.0231 | 61.9% | 77.5 | 77.1 | 0.062 → 0.031 | Identical output SHA-256 |
| 10,000 | parse | 0.0387 | 0.0319 | 17.5% | 160.9 | 158.0 | 0.031 → 0.031 | Identical input SHA-256 |
| 10,000 | profile | 0.4617 | 0.1399 | 69.7% | 161.0 | 157.3 | 0.469 → 0.141 | Identical output SHA-256 |
| 50,000 | parse | 0.2303 | 0.1894 | 17.8% | 242.0 | 219.3 | 0.219 → 0.203 | Identical input SHA-256 |
| 50,000 | profile | 2.5645 | 0.7960 | 69.0% | 230.5 | 211.9 | 2.547 → 0.781 | Identical output SHA-256 |
| 100,000 | parse | 0.4154 | 0.5066 | -22.0% | 342.6 | 291.7 | 0.422 → 0.500 | Identical input SHA-256 |
| 100,000 | profile | 5.3370 | 1.7856 | 66.5% | 319.5 | 267.2 | 5.344 → 1.781 | Identical output SHA-256 |

## Before-and-after real ASGI workflows

| Rows | Operation | Before (s) | After (s) | Reduction | RSS before (MiB) | RSS after (MiB) | Verification |
|---:|---|---:|---:|---:|---:|---:|---|
| 1,000 | upload | 0.049 | 0.048 | 3.2% | 219.7 | 219.4 | Original bytes equal |
| 1,000 | profile api | 0.135 | 0.078 | 42.4% | 221.7 | 220.3 | Exact profile hash |
| 1,000 | profile api repeat | 0.153 | 0.068 | 55.5% | 221.9 | 220.6 | Expected response in both runs |
| 1,000 | clean review | 0.193 | 0.081 | 58.3% | 222.3 | 222.3 | Expected response in both runs |
| 1,000 | clean preview | 0.273 | 0.157 | 42.6% | 222.3 | 222.3 | Expected response in both runs |
| 1,000 | clean apply | 0.908 | 0.168 | 81.5% | 222.4 | 222.3 | Exact saved values and profile |
| 1,000 | eda cold | 0.164 | 0.119 | 27.7% | 223.0 | 222.9 | Exact report |
| 1,000 | eda warm | 0.037 | 0.037 | 1.1% | 223.0 | 222.9 | Same cached result within run |
| 1,000 | prepare | 0.247 | 0.191 | 22.8% | 223.8 | 223.5 | Exact partition/groups |
| 1,000 | features | 0.223 | 0.175 | 21.6% | 224.2 | 223.5 | Exact lineage and transformed previews |
| 1,000 | automl | 2.073 | 0.937 | 54.8% | 227.5 | 227.1 | Exact folds and scores |
| 1,000 | optimization | 2.820 | 2.458 | 12.8% | 388.5 | 388.5 | Exact trials/scores |
| 1,000 | evaluation confirm | 0.301 | 0.195 | 35.3% | 228.9 | 228.1 | Expected response in both runs |
| 1,000 | evaluation | 1.287 | 0.361 | 72.0% | 229.3 | 228.6 | Exact metrics and held-out rows |
| 1,000 | shap global | 4.117 | 2.349 | 42.9% | 420.1 | 419.2 | Exact reference and contributions |
| 1,000 | prediction schema | 0.225 | 0.119 | 47.1% | 229.3 | 228.7 | Expected response in both runs |
| 1,000 | prediction | 2.255 | 1.743 | 22.7% | 387.3 | 387.3 | Exact prediction result |
| 1,000 | export | 2.541 | 1.847 | 27.3% | 387.8 | 387.5 | Verified reload |
| 1,000 | workflow create | 0.247 | 0.103 | 58.2% | 229.7 | 229.1 | Expected response in both runs |
| 1,000 | workflow validate | 0.241 | 0.102 | 57.8% | 229.7 | 230.1 | Expected response in both runs |
| 1,000 | workflow begin | 0.225 | 0.105 | 53.6% | 229.7 | 229.1 | Expected response in both runs |
| 1,000 | job submit | 0.065 | 0.044 | 32.8% | 229.7 | 229.1 | Expected response in both runs |
| 1,000 | job dispatch | 0.351 | 0.164 | 53.3% | 229.6 | 229.1 | Awaiting approval in both runs |
| 1,000 | job cancel | 0.013 | 0.012 | 6.7% | 229.6 | 229.1 | Successful cancellation |
| 10,000 | upload | 0.078 | 0.072 | 7.4% | 236.3 | 234.1 | Original bytes equal |
| 10,000 | profile api | 0.894 | 0.201 | 77.5% | 247.3 | 237.5 | Exact profile hash |
| 10,000 | profile api repeat | 0.871 | 0.311 | 64.2% | 249.5 | 238.4 | Expected response in both runs |
| 10,000 | clean review | 1.654 | 0.406 | 75.4% | 248.2 | 248.5 | Expected response in both runs |
| 10,000 | clean preview | 2.569 | 0.653 | 74.6% | 250.5 | 242.9 | Expected response in both runs |
| 10,000 | clean apply | 2.185 | 0.752 | 65.6% | 249.8 | 242.2 | Exact saved values and profile |
| 10,000 | eda cold | 0.796 | 0.308 | 61.3% | 248.3 | 241.6 | Exact report |
| 10,000 | eda warm | 0.041 | 0.036 | 10.5% | 248.2 | 240.8 | Same cached result within run |
| 10,000 | prepare | 1.506 | 0.850 | 43.5% | 250.5 | 242.2 | Exact partition/groups |
| 10,000 | features | 1.261 | 0.730 | 42.1% | 249.6 | 242.2 | Exact lineage and transformed previews |
| 10,000 | automl | 5.747 | 4.622 | 19.6% | 250.8 | 243.7 | Exact folds and scores |
| 10,000 | optimization | 6.904 | 5.570 | 19.3% | 419.1 | 411.2 | Exact trials/scores |
| 10,000 | evaluation confirm | 1.646 | 0.789 | 52.0% | 257.2 | 248.0 | Expected response in both runs |
| 10,000 | evaluation | 3.354 | 1.682 | 49.9% | 261.4 | 254.2 | Exact metrics and held-out rows |
| 10,000 | shap global | 3.959 | 3.147 | 20.5% | 449.4 | 439.4 | Exact reference and contributions |
| 10,000 | prediction schema | 0.931 | 0.565 | 39.3% | 261.5 | 268.8 | Expected response in both runs |
| 10,000 | prediction | 3.564 | 2.596 | 27.2% | 416.5 | 409.2 | Exact prediction result |
| 10,000 | export | 3.511 | 2.612 | 25.6% | 416.8 | 409.1 | Verified reload |
| 10,000 | workflow create | 0.672 | 0.276 | 58.9% | 258.0 | 252.2 | Expected response in both runs |
| 10,000 | workflow validate | 0.707 | 0.273 | 61.5% | 258.0 | 250.0 | Expected response in both runs |
| 10,000 | workflow begin | 0.683 | 0.282 | 58.7% | 258.0 | 252.2 | Expected response in both runs |
| 10,000 | job submit | 0.038 | 0.039 | -2.4% | 257.9 | 249.9 | Expected response in both runs |
| 10,000 | job dispatch | 1.291 | 0.491 | 61.9% | 260.1 | 252.1 | Awaiting approval in both runs |
| 10,000 | job cancel | 0.013 | 0.014 | -10.3% | 257.9 | 249.9 | Successful cancellation |
| 50,000 | upload | 0.243 | 0.233 | 3.9% | 276.5 | 276.7 | Original bytes equal |
| 50,000 | profile api | 3.258 | 1.159 | 64.4% | 322.1 | 273.6 | Exact profile hash |
| 50,000 | profile api repeat | 3.262 | 1.086 | 66.7% | 332.5 | 285.0 | Expected response in both runs |
| 50,000 | clean review | 6.689 | 2.381 | 64.4% | 332.9 | 331.5 | Expected response in both runs |
| 50,000 | clean preview | 10.221 | 4.084 | 60.0% | 340.8 | 289.3 | Expected response in both runs |
| 50,000 | clean apply | 10.223 | 4.138 | 59.5% | 340.9 | 291.1 | Exact saved values and profile |
| 50,000 | eda cold | 3.890 | 1.869 | 52.0% | 333.9 | 286.0 | Exact report |
| 50,000 | eda warm | 0.033 | 0.036 | -8.2% | 316.8 | 267.4 | Same cached result within run |
| 100,000 | upload | 0.544 | 0.444 | 18.5% | 361.2 | 330.9 | Original bytes equal |
| 100,000 | profile api | 6.179 | 2.230 | 63.9% | 414.8 | 330.5 | Exact profile hash |
| 100,000 | profile api repeat | 6.176 | 2.305 | 62.7% | 435.8 | 348.6 | Expected response in both runs |
| 100,000 | clean review | 12.622 | 4.748 | 62.4% | 434.6 | 422.3 | Expected response in both runs |
| 100,000 | clean preview | 19.980 | 8.000 | 60.0% | 447.4 | 345.4 | Expected response in both runs |
| 100,000 | clean apply | 20.693 | 8.737 | 57.8% | 447.6 | 343.6 | Exact saved values and profile |
| 100,000 | eda cold | 7.959 | 3.788 | 52.4% | 438.0 | 337.4 | Exact report |
| 100,000 | eda warm | 0.036 | 0.037 | -1.9% | 405.8 | 305.4 | Same cached result within run |

## Aggregate workflow resource observations

Sum of measured stages only; includes sampled subprocess time but excludes database server memory and untimed setup/queries. Storage is the sum of private artifact growth across measured operations.

| Rows | Wall time before → after (s) | Observed CPU before → after (s) | Peak RSS before → after (MiB) | Storage before → after (bytes) |
|---:|---|---|---|---|
| 1,000 | 19.15 → 11.66 | 16.88 → 12.20 | 420.1 → 419.2 | 346,977 → 346,978 |
| 10,000 | 44.87 → 27.28 | 45.08 → 27.72 | 449.4 → 439.4 | 2,626,659 → 2,626,657 |
| 50,000 | 37.82 → 14.99 | 37.47 → 14.83 | 340.9 → 331.5 | 7,621,443 → 7,621,443 |
| 100,000 | 74.19 → 30.29 | 73.73 → 30.11 | 447.6 → 422.3 | 15,286,636 → 15,286,636 |

The one-fit slot, 10,000-row / 500,000-cell model limit, existing bounded upload and dataset row/cell limits, 120 s optimization deadline, prediction/explanation deadlines and Phase 15C admissions remain in force. The largest measured API process-tree peak was below 450 MiB on this synthetic suite; this is not an upper bound on production memory. Retain the deployment sizing and volume quota gates in 15F/15G. No resource limits were reduced to obtain the timings. MongoDB and browser processes were measured separately only by their respective query/browser evidence, not included in the API RSS figures. Benchmark artifacts, including full CPU and response-size records, remain under ignored `storage/datasets/phase15d`.

# Milestone 15D performance baseline

Baseline commit `2ca24ca2ff674ffbce552c3332d19ac2c3fa002c` (main, accepted 15C). The sole pre-existing working-tree modification was `examples/sample-sales.csv`, SHA-256 `523141a94c4fbe9634fdbddc5e31440966679a1536b8482520c557c92c13e70f`. All benchmark inputs are independently generated synthetic records; the original sample and user storage were not used.

## Environment and method

Windows 11 build 26200, AMD Ryzen 5 8645HS, 12 logical processors, 16,357,158,912 bytes physical RAM (15.23 GiB), CPython 3.13.7, pandas 2.3.3, NumPy 2.3.5, scikit-learn 1.7.2, PyMongo 4.18.3, Node 22.18.0, npm 10.9.3, MongoDB 8.2. A dedicated local replica set and private storage are used for each database/workflow run. No external provider calls. Supported single-runtime and one expensive ML slot remain unchanged.

`scripts/benchmark_phase15d.py` produces 1k, 10k, 50k and 100k rows with ten numerical, categorical, identifier, date, missing and answer columns. Regression uses `3*x+2*z+5`, classification a deterministic binary label. Each profile and parsing measurement has three repetitions, with the first observation retained as cold-ish (same process, no machine-cache reset). The workflow suite runs one independent persisted ASGI request sequence per size, including real middleware, database transactions and artifact publication. At 1k regression and 10k classification it runs three candidates with three folds, a two-configuration grid or seeded random search, evaluation, training-only global SHAP, individual prediction, verified export and a paused workflow/job. At 50k/100k the descriptive workflow runs; ML operations are outside the existing 10k-row limit. These ASGI timings exclude TCP transport and browser rendering. Real browser workflow timing is separately observed in Playwright.

The development-only psutil 7.2.2 sampler records wall time, observed process/child CPU seconds, normalized CPU usage across 12 logical cores and peak aggregate resident memory every 50 ms. CPU/memory of short-lived children may be under-sampled; aggregate RSS may count shared pages twice. MongoDB is an independently launched process and excluded from those RSS figures; query execution statistics come directly from the replica-set server. Workflow measurements include private artifact byte changes and API response bytes. Timings are observations on this workstation; no deployment sizing, tail percentile SLA or concurrent-load capacity is inferred. The full planned 200-request/concurrency matrix and five independent expensive-run repetitions were not executed in this baseline; repeated engine runs and a 30-request owner-history comparison prioritize the measured bottlenecks.

## Baseline results

| Rows | Parse median (s) | Profile observations (s) | Profile median (s) | Profile observed CPU median (s) | Profile peak RSS median (MiB) |
|---:|---:|---|---:|---:|---:|
| 1,000 | .0041 | .065/.059/.061 | .0605 | .062 | 77.5 |
| 10,000 | .0387 | .449/.462/.481 | .4617 | .469 | 161.0 |
| 50,000 | .2303 | 2.486/2.564/2.592 | 2.5645 | 2.547 | 230.5 |
| 100,000 | .4154 | 5.327/5.337/5.360 | 5.3370 | 5.344 | 319.5 |

Profiling 100k rows under cProfile (instrumented, not directly comparable to wall time) took 14.357 s and executed 55.37 million calls. `column_profile` accounted for 12.62 s cumulative, `kind` 3.34 s, `number` 3.78 s, regular-expression full matches 3.80 s, and duplicate identity scalars/row construction a material remainder. Category formatting allocated a `Counter` per repeated label. Inspection established redundant work rather than changed statistical requirements. The larger cleaning workflow repeatedly invokes the same profile logic, explaining its measured latency.

| ASGI operation | 1k regression (s) | 10k classification (s) | 50k regression (s) | 100k regression (s) |
|---|---:|---:|---:|---:|
| Upload | .049 | .078 | .243 | .544 |
| Profile | .135 | .894 | 3.258 | 6.179 |
| Profile repeat | .153 | .871 | 3.262 | 6.176 |
| Cleaning review | .193 | 1.654 | 6.689 | 12.622 |
| Cleaning preview | .273 | 2.569 | 10.221 | 19.980 |
| Cleaning apply (rename) | .908 | 2.185 | 10.223 | 20.693 |
| EDA cold | .164 | .796 | 3.890 | 7.959 |
| EDA cached | .037 | .041 | .033 | .036 |
| Preparation | .247 | 1.506 | — | — |
| Feature engineering | .223 | 1.261 | — | — |
| AutoML | 2.073 | 5.747 | — | — |
| Optimization | 2.820 | 6.904 | — | — |
| Evaluation | 1.287 | 3.354 | — | — |
| Global SHAP | 4.117 | 3.959 | — | — |
| Prediction | 2.255 | 3.564 | — | — |
| Fitted export | 2.541 | 3.511 | — | — |
| Paused workflow job dispatch | .351 | 1.291 | — | — |

Peak sampled workflow RSS included 447.6 MiB for 100k cleaning apply and 449.4 MiB for 10k SHAP. The 10k classification workflow did not hit existing timeouts. All baseline workflow operations in the table completed successfully, and original bytes were checked after descriptive operations. Complete raw measurements (including output sizes and CPU observations) are retained in ignored `storage/datasets/phase15d/workflows-before.json` and `profile-before.json`.

## MongoDB baseline

Two synthetic accounts, 2,000 job records and 50 datasets each (six inactive), with oversized irrelevant configuration fields in each job. Thirty timed reads per scope after three warmups. Existing owner-scoped global job history examines 2,000 index keys and uses a blocking sort to return 50 candidate records, then queries each dataset separately before returning 44 authorized active records. Project history examines 50 keys without the sort but retains the per-job lookups. Median ASGI read latency is 31.34 ms global and 29.22 ms project. The server explain observed 15 ms global and 1 ms project. Raw evidence `mongo-before.json`.

## Reproduction

From the repository root, with the existing project virtual environment and MongoDB 8.2 installed:

```powershell
backend/.venv/Scripts/python.exe -m pip install --only-binary=:all: -r backend/requirements-dev.txt
backend/.venv/Scripts/python.exe -m scripts.benchmark_phase15d storage/datasets/phase15d/profile-before.json
& scripts/run_phase15d_benchmark.ps1 -Mode workflows -Series before
& scripts/run_phase15d_benchmark.ps1 -Mode mongo -Series before
```

Run baseline commands against the accepted 15C source; repeat them with the same benchmark tooling and optimized source using distinct output series. The wrapper starts and stops its own MongoDB instance and retains only ignored synthetic benchmark evidence. Never direct it at an existing database or user dataset. No fixture, measurement or generated artifact should be committed.

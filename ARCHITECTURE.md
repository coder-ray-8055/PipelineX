# Architecture

Phase 14, AI Assistant and Background Job Processing, is complete. PipelineX has completed **15 of 16 phases (93.75%)**. Phase 15 requires approval.

## Phase 0 runtime

```text
Browser (React + Vite at 127.0.0.1:5173)
  └── GET /api/health ──> FastAPI (127.0.0.1:8000)
```

The frontend and backend are separate applications. The browser reads its API base URL from `VITE_API_BASE_URL`; the API reads local CORS origins from `BACKEND_CORS_ORIGINS`. CORS permits only configured localhost origins and the API exposes only the health route in this phase.

## Target modular monolith

```text
React web app
  └── FastAPI API and validation schemas
        └── Pipeline orchestrator
              ├── Data profiling, quality, and cleaning engines
              ├── EDA, preprocessing, and feature engines
              ├── AutoML, optimization, evaluation, and explainability engines
              └── Prediction and export services
        └── Persistence and job execution (introduced in later phases)
```

Keep ML/data logic reusable and independent from HTTP and UI concerns. Begin with a modular monolith; introduce persistence and background work only at the roadmap phases that need them. No database, queue, authentication, or ML dependencies are installed in Phase 0.

## Planned repository areas

As their phases arrive, implementation can add `backend/api`, `engines`, `pipeline`, `ml_models`, `database`, `schemas`, `workers`, `services`, `core`, and `utils`; plus frontend `components`, `layouts`, `pages`, `services`, `hooks`, `store`, and `utils`. `notebooks`, `storage`, `examples`, and expanded unit/integration/ML tests are also deferred until there is content to put there. Empty directories are intentionally omitted.

## Phase 2 spreadsheet analysis

The dataset API validates HTTP input and returns Pydantic responses. The dataset service runs bounded analysis in worker threads and serializes filesystem and analysis operations with a single-process lock. It stores one original byte stream, metadata JSON, and the latest profile JSON under storage/datasets/<generated-id>. JSON profile replacement is atomic. Failed writes are cleaned up, and deletion removes that dataset directory. Nothing under this storage tree is served as a static asset. Configure DATASET_STORAGE to use a different private location and keep it out of source control.

| Method | Path | Purpose |
|---|---|---|
| GET | /api/datasets/limits | Active upload and processing bounds |
| POST | /api/datasets | Multipart file upload, optional sheet field |
| GET | /api/datasets/{id} | Saved metadata and worksheet names |
| POST | /api/datasets/{id}/profile | Analyze a selected sheet with an optional workspace goal |
| GET | /api/datasets/{id}/profile | Return the latest saved overview |
| GET | /api/datasets/{id}/preview | Return rows for offset and limit, up to 50 rows |
| DELETE | /api/datasets/{id} | Remove local file and analysis |

The loader enforces byte, row, column, cell, cell text, and archive expansion limits. XLSX loading rejects encrypted entries, active embedded objects, macros, unsafe compression, and XML declarations for entities and DTDs. It reads cached formula results without evaluating formulas or resolving external workbook links. Formulas without a cached result appear missing. CSV cells stay as text to retain source formatting and leading zeros. XLSX leading-zero text and basic zero-only number formats are preserved in the preview. The spreadsheet must have a header and at least one record.

The profiling engine is independent of FastAPI. It counts missing and distinct cells, exact repeated records beyond the first occurrence, role totals, and common values. Empty CSV fields and absent Excel values count as missing. Numeric columns get quartiles, mean, median, sample standard deviation, and skewness when meaningful. Undefined or nonfinite measures become JSON null. Memory usage is an estimate for the parsed table.

Role suggestions retain parsed types separately. Record identifiers require mostly distinct values plus a code-like column name or repeated code pattern. At least 80% parseable date-like entries suggest a date column. The remaining checks distinguish numerical entries, yes/no values, short labels, free text, and mixed or empty columns. Prediction column suggestions exclude likely identifiers and use the selected goal, distinct-value counts, and descriptive name hints. The workspace asks users to confirm a suggested or manually chosen column.

Quality estimates use completeness = 100 × (1 − missing cells / total cells) and uniqueness = 100 × (1 − repeated records / total records). The overall estimate is the weighted average of available dimensions before rounding, using default weights 0.6 and 0.4. Custom nonnegative weights are divided by their sum. Validity and consistency are unavailable without rules defining correct values or formats.

Issue checks flag missing values, repeated rows, constants, possible identifiers, mixed types, extra whitespace, category spelling variants that differ by case or spacing, potential date-format problems, and high cardinality (at least 20 distinct values and at least 80% distinct). For numerical columns with at least eight values, four distinct values and a positive interquartile range, values beyond 1.5 IQR from the quartiles are marked for review. Recommendations map directly to these findings. None of these checks change the source data.

The service is for local, single-user development. It permits configured loopback origins and rejects browser writes from other origins. It has no authorization, quotas across uploads, or multi-process storage coordination. Keep the server bound to loopback. The cell and archive limits bound processing size rather than guaranteeing a wall-clock deadline.

## Phase 3 Smart Cleaning Engine

The planner turns measured profiling findings into deterministic suggestions with alternative methods, parameters, consequences, and deferred-rule flags. Users can start with a suggestion or add a custom operation. Missing values can be filled with a chosen value, average, middle, or most common value. Users can also remove incomplete rows or columns, or leave fields alone. Blank values already parsed as missing follow Phase 2 loading rules. On typed frames, zero, false, and meaningful empty text are preserved.

Operations match whole records or explicitly selected columns, keep first or last occurrences, and can remove manually selected repeated records while retaining at least one per group. Text changes include trimming, collapsing spaces, case changes, and exact user-specified value mappings. Conversion supports numbers, text, Boolean mappings, and explicit date formats. Failed conversions retain their original values. Unusual values can be left unchanged, replaced or removed by record number, bounded by fixed user-selected limits, or clipped using IQR in exploration. Columns can be renamed, removed, and reordered.

The executor runs an ordered plan on a copy and profiles the result using the original 60/40 default. Combined differences count changed surviving cells once, with removals counted separately. Numbered record examples refer to the plan's source. Previews are signed with an in-process key and expire after 30 minutes. A token binds the dataset, sheet, active revision, goal, and exact ordered operation parameters. Applying reevaluates the plan and requires approval plus separate confirmation for removal, selected-column matching, and confirmed prediction-column changes. Editing, restoring, confirming a new prediction column, or restarting the server invalidates existing tokens.

The original version is virtual and resolves to the original bytes and selected worksheet. Cleaned versions contain a typed JSON snapshot, profile, ordered operation specifications, deferred rules, parent ID, and recorded comparison. An atomic per-worksheet manifest tracks the active version and change history under the existing single-process lock. A failed manifest update removes the uncommitted snapshot. Restore changes the active pointer and preserves branches. Audit summaries omit example cell values and redact replacement literals. Approved parameters required for reproducibility are retained in the private version snapshot. Dataset deletion removes all associated versions and history. Existing Phase 2 routes continue to show the original worksheet analysis. Phase 3 version routes expose and modify the active cleaned version.

For prediction goals, average, middle, and most-common fills and learned IQR clipping are saved as deferred specifications. They cannot alter confirmed prediction labels. To add a learned rule, first confirm the prediction column. Future preparation must resolve the version lineage and fit only after splitting, within each training fold. Related and exact duplicate groups must be accounted for during splitting. Quality scores describe available dataset checks and are not evidence of model performance.

| Method | Path beneath /api/datasets/{dataset_id} |
|---|---|
| GET | /cleaning/recommendations |
| POST | /cleaning/target, /cleaning/preview, /cleaning/apply |
| GET | /versions, /versions/{version_id} |
| GET | /versions/{version_id}/profile, /versions/{version_id}/preview |
| GET | /versions/{version_id}/download?format=csv or xlsx |
| POST | /versions/{version_id}/restore |
| GET | /history |

Phase 3 uses the existing restricted hosts, CORS, and private storage. Each plan is limited to 20 operations and a 1 MB JSON request. Existing spreadsheet row, column, cell, and text limits still apply. Defaults allow 10 cleaned versions and 200 change events per worksheet. Downloads are derived exports of one worksheet, with no original workbook formatting, macros, or live formulas. CSV escapes formula-like text; XLSX writes string cells explicitly. Backend load and export are synchronous work performed in worker threads rather than background jobs.

## Phase 4 AutoEDA

The exploration service resolves the requested worksheet and immutable version through the Phase 3 version service. It uses the existing profile for types, missing counts and candidate eligibility, then computes chart statistics on the selected data frame without changing it or running deferred cleaning rules. The engine files separate statistical primitives, chart calculations, recommendations and findings, and noninteractive rendering.

- Numerical summaries include count, missing values, min, max, mean, median, sample variance and standard deviation, quartiles, IQR and skewness where defined. Scaling avoids overflow during common reductions. Unavailable values use JSON null. Histograms use equal-width bins and capped Sturges counts by default. Constant data uses one bin. Box plots show quartiles and the observed range within IQR bounds when that rule is applicable. The existing 1.5 IQR rule requires at least eight observations, four distinct values, and positive IQR. Density curves are omitted.
- Category bars count typed values and calculate percent share among present entries. Values below 5% are flagged as rare. Categories after the display limit are combined in a separately marked group. Automatic category charts omit identifiers and large category sets. The custom category chart allows identifiers by explicit selection.
- Pearson measures linear association. Spearman applies Pearson to average ranks, including ties. Both use only paired valid observations, require at least four complete pairs by default, and return null for constant columns or insufficient pairs. Correlation alone establishes neither causation nor significance. Scatter display sampling uses NumPy seed 42, without replacement, over complete pairs. Statistics use all valid pairs, with counts reported; heatmap cells show pair-specific counts.
- Group charts rank categories by record count and report both group sizes and values used. The engine supports counts, means, medians, totals, extrema, and sample standard deviations. Totals are only offered by explicit selection, and common non-additive column names are rejected. Time charts use the written calendar date, support calendar day, Monday-start week, month or year, and require an explicit day-first or month-first format for ambiguous dates. Empty periods are omitted, and long time series show their latest periods. Grouped box plots are not included.
- Missing-information charts show per-column counts, percentages, and the most frequent aggregated combinations instead of a full record-by-column matrix. The engine does not infer why information is missing. Recommendations prioritize observed missingness, data types, variation, valid pairs, cardinality, and the selected goal. Deterministic findings cite evidence and sample sizes. Neither visual appearance nor large coefficients establish reliability or normality.

| Method | Path beneath /api/datasets/{dataset_id}/versions/{version_id}/eda |
|---|---|
| POST | Base path creates or reuses an exploration for the submitted goal and pair threshold |
| GET | Base path retrieves an exploration by analysis_id |
| GET | /recommendations |
| POST | /charts builds an approved chart configuration for that analysis |
| GET | /charts/{chart_id} |
| GET | /charts/{chart_id}/download?format=png or svg |

Excel requests use the sheet query parameter. Reads after creation identify an analysis_id. Cache identity includes dataset, worksheet, version, goal, minimum pair threshold, policy, configured limits, and engine version. Results are stored atomically under the dataset directory and are removed with the dataset. The defaults are 12 cached analyses per dataset, 2 MB per analysis, 12 charts per analysis, 600 scatter points, 8 heatmap columns, 30 bins, 12 displayed categories or groups, and 60 time periods. Old analyses or custom charts are evicted when their count cap is reached. Exports are generated on demand and capped at 5 MB. Existing worksheet size limits still apply.

The backend protects confirmed prediction columns and conservatively includes historical names recorded in that worksheet's cleaning lineage. Relationship, group and two-column time charts that involve a protected name are blocked. Reads, downloads and custom chart requests revalidate the current protection policy. Descriptive results do not qualify as fitted transformations. A switch to a prediction goal does not make an earlier cleaned or explored version a leakage-safe training input.

Matplotlib renders the stored chart payload on an Agg canvas. SVG uses escaped text and contains no executable content. Downloads use fixed names and are delivered as attachments. Some scripts may need an installed font for complete glyph coverage. The service shares the single-process lock and local prototype security model. It does not provide authentication, public serving, or background processing.

## Phase 5 Intelligent Preprocessing

The preparation API resolves the exact dataset, sheet and version before reading values. The service walks all ancestor snapshots and permits only structural rename and reorder operations. A missing operation record or an unknown method fails the audit. This conservatively blocks global filling, most-common rules, clipping, row selection, and other prior value changes even when a particular rule was deterministic. Saved deferred rules are shown for review and remain unfitted. Users can select corresponding preparation methods. The original column lineage is carried into each generated input.

The workflow confirms the answer and goal, validates labels without filling them, and splits before inferring automatic input roles or fitting. The user may explicitly exclude records without labels. Closely related rows can be linked by a chosen grouping column. Exact matching input rows, including equivalent readable numeric values, are grouped automatically. Group constraints are transitive. When groups exist, a bounded candidate search uses the seed to approximate the requested size and category proportions without splitting groups. Ordinary classification uses stratified holdout when feasible. The actual share and any fallback are reported. This random holdout is not a temporal split. Users with timeline data or hidden relationships must review split suitability.

The sklearn Pipeline wraps a training-only ColumnTransformer. Each input has its own Pipeline for stateless parsing, optional median, mean, most common or fixed filling, one-hot or ordinal coding, and optional standard, min-max or robust scaling. Unseen categories use all-zero indicators or an ordinal value of -1. The target never goes into a transformer; exact target copies and simple repeated label mappings are flagged using training rows only. Name-based warnings are available before preview. No columns are automatically ranked or selected from their relationship to held-out labels. Use input availability and collection history to assess remaining leakage risks.

Each saved preparation contains spec.json, preview.json, and a separate fitted.joblib artifact with the training-fitted transformer and split metadata. The API only returns typed JSON and never loads uploaded pickle/joblib objects. Use build_pipeline(spec["plan"]["features"]) to build a fresh unfitted pipeline. The automatic input types are inferred again inside each fit, including future training folds. Preserve the grouped split metadata when designing future validation. Do not reuse preview state for cross-validation. Dataset deletion removes preparation artifacts. Defaults allow 10 saved previews per dataset, 10 MB per preview, and at most 2,000 estimated encoded inputs. Preview tables show up to 8 rows and 20 inputs.

Successful preparation remembers confirmed answer names in private worksheet storage so descriptive exploration applies its existing prediction-column guard, including recorded rename aliases. Deleting a fitted preview leaves that protection in force until the worksheet dataset is deleted.

| Method | Path beneath /api/datasets/{dataset_id}/versions/{version_id}/preprocessing |
|---|---|
| GET | /recommendations evaluates lineage and provides input suggestions |
| POST | Base path creates a training-only preview |
| GET | Base path lists saved previews for this worksheet version |
| GET | /{run_id} opens a saved preview |
| DELETE | /{run_id} removes the preview and fitted artifact |

Excel requests use the sheet query parameter. The React route is /workspace/data/:datasetId/prepare. All preparation remains local and uses the existing single-process lock and local-origin write protection.

### Phase 5 refinement

Before the split, date and leakage hints use only column names. Automatic date detection then uses populated training values. It recognizes native date/time values and common year-first and unambiguous or ambiguous local date shapes, without choosing a day/month convention for ambiguous values. A column with at least 80% date-like training values requires an explicit decision. A categorical override retains the values as typed labels. Compact digit-only strings are deliberately treated separately from dates.

Trimming and converting text to lowercase or uppercase are opt-in, stateless operations within the sklearn pipeline and use the same rules for training and held-out records. They also participate in matching explicitly normalized duplicate inputs. Missing, empty text, booleans and numeric labels remain distinct where the source parser preserved them. Friendly feature names derive from the fitted encoder and receive deterministic suffixes on collisions. Internally, typed category tokens remain intact.

One-hot encoding requires explicit acceptance when a column contains at least 32 normalized training categories or the estimated total reaches 256 inputs. The 2,000-input estimate remains a hard limit. Rebuild an unfitted pipeline with the saved feature rules and pass the saved allow_high_cardinality option to build_pipeline when needed.

Regression emits a warning for training answers outside outer three-IQR fences when there are at least eight answers, four distinct values, and a positive IQR. Answers remain untouched. Single-column and bounded pair checks use training data only and flag repeated combinations that consistently map to one answer. The pair check reviews up to 12 low-cardinality inputs. Header warnings flag possible post-event information. These checks cannot determine when data became available or find every proxy. Held-out category and value diagnostics describe the preview for review and do not pick or fit preprocessing methods.

## Phase 6 Intelligent Feature Engineering

The version-scoped feature service validates the selected saved preparation and re-audits the worksheet history. Preparation previews retain exact split indexes and groups in private JSON. If this file is missing, recreate the preparation preview so feature engineering can use its exact split. Feature engineering never loads the fitted preparation artifact. It keeps the Phase 5 target, task, worksheet version, grouping constraints and exclusions of unlabeled records.

The composite sklearn pipeline has four stages: raw feature derivation, a freshly built Phase 5 preprocessing pipeline, selection, and optional PCA. Date extraction needs an explicit input format for ambiguous dates and uses Monday = 0 for weekdays. Log1p conservatively accepts nonnegative values. Interactions support addition, subtraction, multiplication and safe division. Invalid dates, unavailable numbers, zero denominators and overflow become missing values. Uniform or quantile range boundaries are learned from training only. Test values outside the training range use the corresponding outer bin. Repeated cut points can reduce the effective number of bins.

Training recommendations flag date-like values, skew, dominant values, record-code patterns, many categories, strong numerical associations and one optional interaction candidate. Correlation suggestions compare up to 24 eligible numerical inputs. Selection supports sklearn VarianceThreshold, an absolute Pearson filter over prepared numerical representations (including encoded indicators), ANOVA F or regression F via SelectKBest, seeded mutual information, and shallow seeded ExtraTrees selection. The ordered correlation filter retains the first surviving input in a redundant pair. Binary prepared inputs are treated as discrete for mutual information. Scores describe associations in training and do not estimate model performance. The tree estimator is used exclusively to score inputs for selection.

The answer and grouping columns cannot be sources. Suspected identifiers, post-event columns, confirmed historical answers, and detected target copies or mappings block the preview until removed or explicitly acknowledged. This training-only check also examines generated values and bounded pairs. It cannot establish where input data came from. Held-out rows only pass through transform. Future cross-validation must call build_feature_pipeline(spec) and fit a fresh instance in each training fold, with the saved grouping constraints respected by the split.

PCA is explicitly enabled and supports a component count or a cumulative training variance share. PCA centers numerical inputs. It does not add scaling beyond the saved preprocessing rules, so review the relative scales of inputs before combining them. Dense-only operations are rejected above two million matrix cells. Pairwise correlation filtering accepts up to 256 prepared inputs. Feature artifacts include the unfitted spec, fitted pipeline, partition, exact source-column lineage, selected and removed features, scores, and preview. Defaults allow ten feature runs per dataset and 12 MB per run. The source worksheet and earlier phase artifacts are not modified by feature runs. The API exposes JSON and does not deserialize uploaded executable artifacts.

| Method | Path beneath /api/datasets/{dataset_id}/versions/{version_id}/features |
|---|---|
| GET | /recommendations?preparation_id=... |
| POST | Base path to create an approved preview |
| GET | Base path to list previews |
| GET | /{run_id} to retrieve a preview |
| DELETE | /{run_id} to delete its artifacts |

For Excel use the sheet query parameter. The React route is /workspace/data/:datasetId/versions/:versionId/features. The service uses the existing single-process local workspace lock and origin protections.

## Phase 7 AutoML Engine

The version-scoped service checks the worksheet lineage, preparation, optional engineered run, and exact saved partition. It projects the saved training rows before validating answer values or passing data to the model engine. The spreadsheet reader may parse the whole sheet to resolve the version and record IDs. Holdout values and answers are never supplied to recommendation, fitting, ranking, scoring, or prediction code in Phase 7.

The comparison engine builds one deterministic fold schedule. Independent classification uses StratifiedKFold and independent regression uses KFold. Saved duplicate or related groups use StratifiedGroupKFold or GroupKFold. A proposed schedule must keep groups together and include all classes on both sides of each classification fold. Infeasible schedules require different settings.

Each candidate fits a fresh composite pipeline per fold. The pipeline combines raw derivation and proxy checks, Phase 5 preparation, optional Phase 6 selection and PCA, and a fixed estimator. Phase 6 risk acknowledgements are not carried forward as permission to train on flagged inputs. The engine ranks only completed candidates by mean balanced accuracy or positive mean absolute error, with candidate ID order resolving ties. Standard deviation describes variation across folds. Development scores are used for selection. Phase 9 owns independent held-out evaluation.

The leader is refitted on the original training partition. Its private run directory contains the specification, exact validation record assignments, training groups, candidate parameters, scores, fit durations, dependency versions, fitted lineage, and selection rationale. The complete fitted pipeline is published only after its own local Joblib round trip reproduces predictions on training rows. No upload or route deserializes a user-provided pickle. The existing dataset deletion lifecycle removes its runs.

Training runs in a FastAPI worker thread outside the dataset storage lock. One comparison per process runs at a time. Limits are three candidates, two to five folds, 10,000 training rows, 500,000 raw training cells, ten saved runs per dataset, 16 MB per run, and the existing feature matrix limits. Forests use 32 trees of depth at most ten with one worker, and the engine caps native training threads through scikit-learn's installed threadpoolctl dependency. The request stays open until the comparison is saved. There is no background queue.

| Method | Path beneath `/api/datasets/{dataset_id}/versions/{version_id}/automl` |
|---|---|
| POST | Base path to compare selected fixed candidates with a saved preparation and optional engineered run |
| GET | Base path to list comparisons |
| GET | `/{run_id}` retrieves scores, fold assignments, and artifact status |
| DELETE | `/{run_id}` removes that comparison and its private artifact |

Use the existing `sheet` query parameter for Excel. The React route uses the same worksheet version and accepts `preparation` and optional `feature` query parameters.

## Phase 8 Hyperparameter Optimization

Optimization starts from a version-scoped completed linear or forest candidate. New AutoML runs save a SHA-256 fingerprint over the ordered development record IDs, typed original cell values and answers, group assignments, schema, and unfitted source specifications. Legacy runs still require identical source specifications, dependency versions, exact fold and group validation, and baseline score replay. The result distinguishes replay from a verified original fingerprint. Missing, changed, or incompatible sources require a fresh AutoML comparison.

Before fitting, the engine validates parameter types and allowed values and enumerates the bounded search. Grid search tries the entire selected grid. Seeded randomized search samples distinct combinations without replacement. Logistic regression varies regularization and optional balanced class weights. Ridge varies regularization with the existing LSQR solver. Random forests vary tree count (16, 32, 64), depth (4, 7, 10), minimum split size (2, 5, 10), minimum leaf size (1, 2, 4), maximum features (square root, base-two logarithm, or all), and optional balanced weights for classification.

The engine uses the original validation record IDs, proves complete validation coverage and group isolation, and checks classification coverage on both sides. Every original score and trial is computed with fresh fold-local pipelines via the Phase 7 training helper. Replay matches use relative tolerance 1e-8 and absolute tolerance 1e-9. Only complete trials are ranked. Ties use canonical parameter order. Positive improvement is tuned minus baseline for balanced accuracy and baseline minus tuned for MAE. These development scores select settings and may overstate independent performance. Phase 9 owns held-out evaluation.

The fit estimate is (trials + 1) × folds + 1. Effective trial limits for 2, 3, 4, and 5 folds are 12, 12, 12, and 10. The 60-fit cap includes replay and refit. Phase 8 shares the process-local Phase 7 training lock. A Windows-compatible spawned worker performs training with one native thread and one estimator worker. The parent enforces the 120-second deadline, terminates and reaps the child, and removes staging files. It reads atomic checkpoint reports to retain completed trials and identify an interrupted trial. Optimization does not hold the shared dataset lock during training.

A run revalidates its sources before publication. A source AutoML run with saved optimization children cannot be deleted until the children are removed. Deleting a dataset removes all of its artifacts. Optimization stages the full pipeline, verifies its own Joblib round trip on training rows, and atomically publishes the result below the source run. Only a clean worker completion can publish a fitted pipeline. Run metadata includes parameter settings, fit estimates, durations, folds, dependencies, fingerprint, lineage, and comparison status. Limits are ten saved optimization runs per dataset and 16 MB per run. The local HTTP request remains open while training runs.

| Method | Path beneath `/api/datasets/{dataset_id}/versions/{version_id}/automl/{source_id}/optimization` |
|---|---|
| GET | `/options` returns available models, parameter values, and fit limits |
| POST | Base path creates a grid or randomized search |
| GET | Base path lists runs, and `/{run_id}` retrieves trial details |
| DELETE | `/{run_id}` removes the run and its fitted artifact |

## Phase 9 Model Evaluation

New preparations write a versioned manifest that binds the exact partition, including the ordered record IDs and groups, to a canonical SHA-256 digest of the held-out worksheet values, types, column order, and target. At training publication, a separate model manifest binds the complete pipeline checksum, training fingerprint, preparation and engineering references, source specification, recorded classes, estimator parameters, dependencies, and run metadata. Legacy files are preserved without retroactive attestation.

The evaluation service resolves the model from private dataset storage. It verifies the preparation, training projection, holdout projection, exact dependency versions, and original pipeline checksum before loading a bounded in-memory file snapshot. Hashing checks consistency with internally published private artifacts. It does not authenticate arbitrary files outside the trusted local storage boundary. The engine receives the held-out input frame without its answer column. It uses the selected pipeline's predict and, when supported and within bounds, predict_proba methods. It verifies learned state stays unchanged and never writes the fitted artifact.

Classification uses the fitted class ordering for the confusion matrix, probabilities, and log loss. Undefined ratios are null. Macro averages omit undefined classes, and weighted averages renormalize over the support of classes with defined metrics. Balanced accuracy is average recall across classes represented in the holdout. An incomplete class set suppresses the development gap. Binary curve metrics use the confirmed positive class. Multiclass ROC AUC and average precision use one-vs-rest and a macro average when all classes are represented. Curves without both outcomes are unavailable. Regression preserves negative R² and reports null for constant targets or fewer than two records. Residual is actual minus predicted. Positive gaps indicate worse held-out performance, measured in percentage points for balanced accuracy or original units for MAE.

The ledger matches original row IDs across all attested structural worksheet versions and preparations within the same dataset and sheet. Confirmation fixes the model checksum, manifest, partition, class setting, and protocol version. Execution rechecks exposure and requires explicit acknowledgement for reuse. One active operation uses the shared training slot, and the prior result remains available independently of that slot. Filesystem locks protect confirmation, lookup, and commit. Reports are visible only after the exposure entry is atomically saved. Deletion leaves a tombstone with minimal scope and row IDs. Failed work before publication releases the process-local lock without recording exposure. A saved exposure cannot be reverted by removing its report. The ledger cannot detect external use or separately uploaded copies.

Limits are 10,000 held-out rows, 100 classes, 500,000 probability cells, 1,000 displayed scatter points, 500 displayed points per curve, ten saved reports per dataset, and 20 MB per report. Probability limits are checked before calling the model. Metrics use all held-out rows. Predictions are stored privately and paginated. Dataset deletion removes the ledger and reports. Deleting a baseline or optimized artifact referenced by a saved report is blocked until the report is removed.

| Method | Path beneath `/api/datasets/{dataset_id}/versions/{version_id}/evaluations` |
|---|---|
| GET | `/options` lists eligible fitted artifacts and overlap counts |
| POST | `/confirmations` locks the selected model and evaluation settings |
| POST | Base path evaluates a confirmed model or returns the saved report |
| GET | Base path lists reports, and `/{report_id}` opens a report |
| GET | `/{report_id}/predictions` pages original record IDs and predictions |
| DELETE | `/{report_id}` removes its report and retains holdout exposure |

## Phase 10 Explainable AI

The service reuses evaluation's model and training provenance checks, stops before projecting the held-out partition, and rejects a requested record outside the original attested training IDs. It checks the original bytes before passing a private model snapshot to a Windows-compatible spawned worker. The worker uses only the fitted pipeline, transforms the two training samples, and checks that the fitted state is unchanged. It reuses the shared training slot and the existing worker termination mechanism. The fit artifact and exposure ledger are untouched.

SHAP 0.54.1 was tested on Windows 11 and Python 3.13.7 with NumPy 2.3.5, SciPy 1.18.1, scikit-learn 1.7.2, and Pandas 2.3.3. Its direct dependencies in this environment include slicer 0.0.8, tqdm 4.70.1, cloudpickle 3.1.3, and packaging 26.4 alongside the existing scientific stack. Current project pins were retained.

Independent Linear SHAP uses the prepared training reference. The engine independently checks each contribution against coefficient times the difference between the prepared value and its reference mean. Ridge uses original target units. For binary logistic regression, the score for the first class has the opposite sign to the fitted decision function. Multiclass uses the requested class's decision score. Probabilities are separate outputs. Interventional Tree SHAP is verified against the actual forest regression prediction or the selected probability column for classification. Fixed dummy models show an input-independent reference and no feature ranking. Randomized dummy strategies are unavailable.

The engine checks output shapes, finite values, probability normalization, fitted input order, and additivity on every explained row. Reconstruction uses relative tolerance 1e-6 and absolute tolerance 1e-8 for log-odds and decision scores or 1e-7 for target units and probability. Global importance is mean absolute contribution across explained rows. Source groups first sum signed per-row contributions and then take the absolute mean for global summaries. Interactions appear once. PCA attribution stays at the component level, and fitted loadings are separate technical context.

Sampling is uniform without replacement in source order, with the recorded model seed for reference rows and the following seed for global explanation rows. Limits are 64 reference records, 128 global records, 512 estimator inputs, 100,000 combined prepared cells including intermediate inputs, and two million intermediate class-output cells. The worker uses one native thread and a 45-second deadline. Reports store no background matrix, use full numerical precision, and cap storage at ten reports per dataset and 8 MB per report. The UI initially shows up to 20 contributions and reconciles local omissions as Other inputs.

Cache identity includes the artifact and manifest, training fingerprint, exact sample record IDs, selected class and scope, algorithm version, and dependency versions. Publication rechecks the source and atomically moves the verified report into private dataset storage. Source model deletion requires removing saved explanations first. Dataset deletion removes the reports. Legacy runs must be recreated from an attested preparation and fitted model for Phase 10.

| Method | Path beneath `/api/datasets/{dataset_id}/versions/{version_id}/explanations` |
|---|---|
| GET | `/options` lists eligible fitted models, and a selected model's paginated original training IDs |
| POST | Base path generates or reopens a global or training-record explanation |
| GET | Base path lists reports, and `/{report_id}` opens a verified saved explanation |
| DELETE | `/{report_id}` removes its saved report |


## Phase 11 Pipeline Orchestrator and Visual Builder

Workflow definitions bind one worksheet version to typed stage dependencies. The API validates the graph, creates an immutable execution snapshot, and records each attempt before dispatching the corresponding engine. Semantic fingerprints exclude canvas coordinates. Changes stale affected descendants while independent branches keep their valid results.

The browser sends one stage at a time. A page exit stops further dispatch. The server can finish the stage already dispatched and persist its receipt. Resume reads receipts and skips completed stages. An ambiguous fit blocks automatic reruns until the user checks and attaches a verified result. The existing ML execution slot and stage-specific leakage checks still govern model fitting.

Cleaning uses the existing preview and approval contract. Evaluation still requires explicit holdout confirmation in its standalone workspace. The builder returns only reports whose worksheet and fitted model provenance match the connected model. Explanation controls retrieve the exact model classes and eligible training records from the explanation service.

Each dataset allows up to 20 saved workflow definitions and 40 execution journals. Removing a workflow definition frees a definition slot and retains its journals for duplicate-fit protection. At the run limit, reopen an existing run or work in a separate dataset workspace. Re-uploading previously evaluated data does not make its holdout independent again.


## Phase 12 Prediction and Export Engine

The prediction service resolves a baseline or optimized model with the existing evaluation training-provenance and verified-artifact checks. The input contract is generated from fitted raw derivation dependencies, fitted preprocessing rules, the attested training specification, and observed training input types. It excludes answers and group columns. A single record or approved batch is converted to an ordered object-valued frame and passed to the complete fitted pipeline in a spawned worker. Learned state is checked before and after prediction. The worker uses one native thread and shares the existing model execution slot.

A bounded batch preview rejects duplicate or unexpected headers before normalization, records the exact file SHA-256, schema and model identities, validation settings and original rows, and requires explicit approval. CSV columns with ambiguous typed categories require a selected original type for the column. Mixed representations can be submitted in separate compatible batches. Previously unseen categories use the saved encoder behavior. Classification probabilities preserve the exact fitted class order and are unavailable when unsupported or beyond the probability limit. Prediction never executes held-out evaluation or writes an exposure entry.

Private result and export metadata are checksum-bound and published atomically. Request IDs bind to exact input and model identities before execution. Deleted result receipts are retained without input rows. Model removal is blocked while saved predictions, batch previews or exports reference it. Deleting a prediction or export removes its downloadable result and leaves a minimal receipt. Workflow history referencing a removed output becomes stale. The dataset lifecycle removes its private artifacts.

The default configurable limits are 10,000 batch records, 500,000 raw cells, 10 MB uploads, 500,000 probability cells, 20 predictions, 10 previews, 10 exports, 20 MB prediction results, 32 MB model ZIPs, 1,000 retained request identities per result kind and a 45-second worker deadline. See .env.example. A process crash may leave temporary files, while ordinary failures clean staging files. The local single-user security boundary remains in force.

Exports contain the original model Joblib bytes, a verified input schema, training specification, model parameters, feature lineage, checksums, exact training and required runtime dependency versions, and hashes of the compatible PipelineX engine and schema source files. The current checkpoint includes uncommitted work. The source hashes identify the compatible source requirements independently of the last Git commit. An isolated fresh process reloads the ZIP model and compares predictions with the original on a small training-only fixture. The export contains no raw training or held-out dataset files. Learned model state and category vocabularies may still reveal training-derived information. Joblib can execute code on load and must be trusted. Custom transformers require compatible PipelineX source and Python dependencies. Standalone portability and ONNX export are outside this phase.

The version-scoped API uses /predictions/options, /predictions/schema, /predictions/template, /predictions/single, /predictions/batch/preview, /predictions/batch, /predictions/batch/previews, /predictions/{id}/preview, /predictions/{id}/download and prediction history GET/DELETE. Model export uses /exports/options, /exports, /exports/{id} and /exports/{id}/download. The React routes are /workspace/data/:datasetId/versions/:versionId/predictions and /exports. Optional visual builder prediction and export stages accept only scoped artifact references and approval settings. Raw prediction records stay in private prediction storage.


## Phase 13 — Account and experiment persistence

The application remains a single-process modular monolith. PyMongo connects to the dedicated MongoDB 8.2 replica set. A writable primary is required and private requests fail closed when the database is unavailable. Migrations are versioned and idempotent. MongoDB owns identity, ownership, project metadata, and operation receipts. Existing private filesystem artifacts remain authoritative for fitted bytes, data and detailed ML reports. The repository validates owner-qualified project/dataset reads using Pydantic schemas and MongoDB collection validators.

### Collections and indexes

| Collections | Purpose and indexes |
|---|---|
| users | Account identity, unique normalized email, Argon2id password hash |
| sessions | Hashed opaque session identifiers, owner, CSRF hash, TTL expiration and user index |
| rate_limits | Atomic authentication attempt counters and TTL expiration |
| projects, datasets | Owner and project indexes, private resource lifecycle, source checksum |
| operations | Owner/time and dataset/status indexes, durable request reservation and reconciliation evidence |
| experiments, runs | Owner/project/time and dataset indexes, projected authoritative results |
| metrics, artifacts | Owner/dataset and run indexes, measured metrics and server-internal identity/checksum references |
| worksheet_versions, pipelines | Owner/dataset indexes, worksheet lineage and saved workflow revision |
| migrations | Applied schema migration identifiers |

### Authentication flow

Argon2id uses a 19 MiB memory cost, two iterations and one lane. Opaque session tokens are generated from 32 cryptographic random bytes. Mongo stores SHA-256 token and CSRF hashes. Session validity is checked on every private request, with 24-hour absolute and two-hour idle expiry. Login rotates a prior cookie. Logout and password change revoke sessions. The host-scoped HttpOnly cookie uses SameSite=Strict and Secure by default. HTTP is an explicit local development option. React holds the CSRF token in memory and clears workspace preferences when accounts change or expire.

### Ownership and endpoint inventory

Public API paths are `/api/health`, POST `/api/auth/register` and POST `/api/auth/login`. All other `/api/*` routes require a valid session. Every private mutation requires an exact configured Origin and session-bound CSRF token. Parent resource authorization happens before endpoint dispatch. The existing scoped engines continue to validate child identifiers and artifact compatibility. Other-account resources return 404 without disclosing existence.

| Scope | Protected paths and methods |
|---|---|
| Account | GET `/api/auth/me`, `/api/auth/csrf`; POST `/api/auth/logout`, `/api/auth/change-password` |
| Projects | GET/POST `/api/projects`; GET/PATCH/DELETE `/api/projects/{project_id}`; GET `/api/projects/{project_id}/datasets` |
| Experiments | GET `/api/projects/{project_id}/experiments`, `/operations`, `/{experiment_id}`; POST `/compare` |
| Dataset | GET `/api/datasets/limits`; POST `/api/datasets?project_id=...`; GET/DELETE `/api/datasets/{dataset_id}` |
| Profiling and cleaning | All dataset-scoped profile, preview, recommendations, cleaning preview/apply, worksheet versions, history, restore and download routes |
| Exploration | All version-scoped EDA analysis, recommendations, chart retrieval and export routes |
| Preparation and features | All version-scoped preprocessing and feature configuration, saved run and deletion routes |
| AutoML and optimization | All version-scoped comparison, candidate, optimized run and artifact routes |
| Evaluation and explanations | All version-scoped options, confirmations, reports, held-out predictions, SHAP and deletion routes |
| Workflow | All dataset-scoped pipeline definitions, validation, compatible reports, run history and dispatch routes |
| Prediction and export | All version-scoped options, schema, template, batch preview, single/batch, history, result/ZIP download and deletion routes |

All dataset-scoped routes use a single authorization boundary before the existing handlers. Dataset creation additionally verifies the selected project. Dataset/project deletion uses owner-qualified transactions and blocks while related reservations are running.

### Durability and lineage

Reserve before any private dataset mutation in a short transaction keyed by a generated operation identity. Repeated identities are rejected, including after ambiguous outcomes. Heavy computation executes outside the database transaction and uses the original engine execution limits. Publish metadata from actual JSON receipts in a transaction under the existing filesystem lock. Saved model reports retain exact fold scores and training fingerprints, evaluation reports retain ledger identity, and explanation/prediction/export records retain their original report checksums and model provenance. Each projected record includes the original dataset digest, worksheet/version, source artifact identity and timestamp. Comparisons require matching source partition, training fingerprint, CV folds, metric and context. No held-out rows or new prediction inputs are copied into the experiment metadata.

Uploads reserve the owner and expected original SHA-256 before writing the source. A startup reconciliation checks publication integrity, indexes existing receipts, marks ambiguous operations interrupted and resumes reserved deletions. It never calls a fitting or evaluation engine. Legacy imports require explicit local owner and project IDs, validate the original metadata and available model provenance, and preserve bytes on failure. Keep the API stopped during trusted local import. Evaluation exposure ledgers are retained in dataset deletion tombstones. Existing per-engine limits remain, with per-account admission, reservation and retained receipt caps.

### Local deployment boundaries

Run a single Uvicorn process with a dedicated loopback MongoDB replica set and private filesystem. Cross-account API authorization is enforced in this topology. Multi-process coordination, distributed jobs, HTTPS deployment verification, encryption at rest and production operational hardening remain future work.


## Phase 14 — Background jobs and evidence-grounded assistant

The single-process FastAPI runtime owns a bounded MongoDB-backed dispatcher. There is no additional broker. An exclusive OS lock inside the configured private storage root and a MongoDB runtime scope record prevent overlapping API runtimes. A transactional queue claim reserves at most one running, cancellation-pending or publishing job. Existing process-local dataset and shared ML locks continue to protect synchronous requests and background adapters.

### Migration version 3

| Collection | Purpose | Indexes |
|---|---|---|
| jobs | Typed, scoped requests, attempts, source fingerprints, progress, status and artifact receipts | Unique owner/request ID and alias; owner/execution fingerprint/status; queue status/time; owner/project/time; dataset/status |
| runtime | Exclusive dispatcher identity and claim coordination | Unique document ID |
| assistant_conversations | Owner, project, dataset, exact worksheet identity and timestamps | Owner/project/update time |
| assistant_messages | Bounded questions, verified answer evidence and message status | Owner/conversation/time and owner/time |

Job creation atomically reserves an existing operation receipt within the job transaction. Request identities and duplicate active configurations retain durable aliases. Job creation and claims validate owners. Each execution pins its worksheet digest and relevant preparation, model, confirmation or graph references. Existing services perform their own provenance and compatibility validation before publication. Transactions do not span model fitting or external HTTP calls.

The browser retains a session-scoped request identity through job polling and verified result retrieval. An ambiguous communication failure or interrupted fit preserves the receipt for review. A successful result fetch or a definite terminal outcome releases the local identity for a new intentional submission. The retry transaction rejects an equivalent active job and a conflicting active workflow. Result links bind to the exact saved report and worksheet, including prepared feature references and workflow identity.

### Job API

| Route | Methods |
|---|---|
| `/api/jobs` | GET, POST (202 submission) |
| `/api/projects/{project_id}/jobs` | GET, POST (202 submission) |
| `/api/jobs/{job_id}` | GET |
| `/api/jobs/{job_id}/cancel` | POST |
| `/api/jobs/{job_id}/retry` | POST with explicit approval |
| `/api/jobs/{job_id}/result` | GET verified report |

Claimed jobs have an immutable attempt identity. Only the current attempt can publish state. Result receipts are saved before indexing and completion, allowing restart reconciliation against exact saved report checksums. The existing operation projection remains authoritative for experiment history. A job interrupted before a verified receipt is retained as interrupted; recovery cannot infer that another fit is safe. Unresolved metadata publication fails closed. Workflow reports retain exact snapshot identity and permit layout-only changes where selected stage fingerprints match. Approval boundaries remain in the existing pipeline and evaluation services.

Queue limits are 8 waiting or active operations and 2,000 retained jobs per account. One global expensive operation uses the existing shared lock. Running subprocesses can be reaped before cancellation completes. In-process computation cannot be forcibly stopped safely; it may complete and publish its valid result. Workflow and optimization progress uses actual completed stages and checkpointed trials. Other progress is indeterminate. A forced process kill can require checking for orphan compute processes before restarting; multi-host or multi-worker execution remains unsupported.

### Assistant API

| Route | Methods |
|---|---|
| `/api/assistant/status`, `/api/assistant/context` | GET |
| `/api/projects/{project_id}/assistant/conversations` | GET, POST |
| `/api/assistant/conversations/{id}` | GET, DELETE |
| `/api/assistant/conversations/{id}/suggestions` | GET |
| `/api/assistant/conversations/{id}/messages` | POST |

Local evidence collection checks authenticated ownership, pinned worksheet checksum, saved report scope and integrity. Evaluation and SHAP evidence uses saved reports and checks fitted-model provenance. It does not initiate computations, inspect held-out rows, or select models from evaluation scores. Conversations retain 50 conversations per account and 40 messages per conversation, with bounded question count and length. Follow-up topic selection uses previous completed questions. Dataset deletion removes associated jobs and conversation data alongside existing artifacts.

The optional external adapter uses an explicit opt-in per message and fixed Responses API endpoint. It sends only controlled topic identifiers, anonymous evidence aliases and presence-of-number flags, with no user message, dataset label, column label, numerical evidence value or private artifact identifier. The structured result can only order existing aliases and is validated for shape, membership and uniqueness. All displayed factual values come from local evidence, so external free-text claims cannot enter the response. Output uses at most 512 provider tokens with a 20-second network timeout and 20 external requests per account per day. Provider configuration remains server-only. The local assistant is the default and fallback.

## Phase 15 — Milestone 15D measured optimization

Mongo migration 4 adds an owner/date descending index for global job history. Job list retrieval projects only public fields, applies the original limit before resource filtering, and checks active dataset ownership in one batched query. The project-scoped index and all single-runtime/security constraints remain. Descriptive profiling reuses request-local exact string frequencies and uses compact duplicate identities for string/None rows while preserving typed mixed spreadsheet semantics. There is no cross-request dataset cache, fold-sharing or change in training methodology. See [the performance comparison](docs/phase15d-optimization-report.md) for measured results and verification boundaries.

## Phase 15G delivery architecture

The CI configuration uses ephemeral isolated test environments. Candidate delivery builds the existing single-runtime Compose topology, checks startup on an isolated runner and archives SHA-tagged images. Deployment references use immutable digests with separate stage-specific config and credentials. See [deployment architecture](docs/phase15g-deployment-architecture.md).

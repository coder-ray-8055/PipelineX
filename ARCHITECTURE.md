# Architecture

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

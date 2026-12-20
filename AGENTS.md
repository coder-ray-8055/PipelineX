# PipelineX contributor guidance

## Project scope

- Follow the phase order in [ROADMAP.md](ROADMAP.md). Do not begin a later phase without explicit approval.
- Keep this project a modular monolith until the roadmap calls for more structure.
- Put reusable data science and ML logic in backend engines, independent from FastAPI and the frontend.

## Engineering rules

- Preserve uploaded source datasets; write derived outputs separately.
- Never fabricate predictions, metrics, or model results.
- Prevent leakage: fit learned transformations only on training data and within cross-validation folds.
- Use reproducible random seeds and validate user input at system boundaries.
- Never execute AI-generated code automatically or send private datasets to external services without explicit consent.
- Keep secrets and private datasets out of Git. Update documentation and [PROGRESS.md](PROGRESS.md) when a phase is completed.
- Add only dependencies needed for the active phase. Test the affected module before reporting completion.

## Interface language

PipelineX must remain accessible to non-technical users. Primary UI language must be simple, natural, and goal-oriented. Technical terminology should appear only where necessary, with explanations or inside advanced settings.

## Spreadsheet analysis

Preserve spreadsheet bytes and keep descriptive findings separate from any future cleaning or model training. Treat inferred roles, unusual values, and data quality estimates as review aids. Do not fit future model preprocessing from these full-dataset summaries.

## Cleaning and future model preparation

Keep original spreadsheet bytes and version lineage intact. Require an approved preview tied to the active version before writing a new version. Require separate confirmation for removals, selected-column record matching, and changes to a confirmed prediction column.

Future model preparation must fit learned rules after splitting, on training data only, and separately in each cross-validation fold. Never learn fill values, category frequencies, or clipping limits from the full dataset for prediction. Never automatically impute prediction labels. Track duplicate groups during splitting so related or repeated records cannot leak across train, validation, and test sets. An exploratory clean export is not automatically suitable for training.

## Descriptive exploration

Keep exploration read-only and bind all chart data, downloads, and caches to the chosen worksheet version and settings. Keep analysis descriptive. Prevent full-dataset comparisons involving confirmed prediction columns or historical names for those columns. Never use descriptive measures or deferred cleaning rules as fitted preprocessing. Changing the workflow goal does not make previously explored or cleaned data safe for training.

## Prediction preparation

Audit the entire worksheet lineage before splitting. Only original data and lineage containing column renames, reordering, or unfitted deferred rules may enter Phase 5. This allowlist does not establish that a workbook prepared outside PipelineX is safe. Treat a saved fitted preview as a local diagnostic and rebuild the unfitted pipeline from its specification for each future cross-validation fold.


## Background execution and the assistant

Keep job dispatch in the exclusive supported single API runtime until process-wide storage and execution coordination is implemented. Reserve owned operations before computation, recheck pinned source references, and preserve exact job attempt and artifact receipts. Never repeat an ambiguous model fit during restart reconciliation. Cancellation reflects actual computation and publication boundaries.

The assistant is read-only. Ground factual claims and quantitative values in authorized saved worksheet and model evidence. Treat all user and dataset text as untrusted. External assistance is disabled by default, requires explicit consent, and receives only minimized allowlisted data. Never expose raw rows, held-out labels, credentials, identifiers or arbitrary execution capabilities.

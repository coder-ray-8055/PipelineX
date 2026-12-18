# PipelineX

**Intelligent Data Science & Machine Learning Automation Platform**  
*From raw data to intelligent models.*

PipelineX is an open-source platform for transparent, reproducible data science and machine learning workflows. Its local workspace takes you from spreadsheet upload and review through model comparison, held-out evaluation, explanations, predictions on new records, and fitted model exports.

![Development progress: 81.25% complete](https://img.shields.io/badge/development_progress-81.25%25_complete-6366F1)

## Project Development Status

| Milestone | Status |
|---|---|
| **Latest Completed Phase** | **Phase 12 — Export and Prediction Engine** |
| **Completed Phases** | **13/16** (Phase 0 through Phase 12) |
| **Overall Progress** | **81.25%** |
| **Next Phase** | **Phase 13 — Database, authentication, and experiment tracking** |
| **Remaining Phases** | **3** |
| **Last Updated** | December 18, 2026 |
| **Development Status** | Active Development |

Phase numbering starts at zero, so completing Phase 12 brings the completed phase count to 13.

### Development roadmap checklist

- [x] Phase 0 — Project Foundation
- [x] Phase 1 — Modern Website UI
- [x] Phase 2 — Data Intelligence
- [x] Phase 3 — Smart Cleaning
- [x] Phase 4 — AutoEDA
- [x] Phase 5 — Intelligent Preprocessing Engine
- [x] Phase 6 — Feature Engineering Engine
- [x] Phase 7 — AutoML Engine
- [x] Phase 8 — Hyperparameter Optimization
- [x] Phase 9 — Model Evaluation Engine
- [x] Phase 10 — Explainable AI
- [x] Phase 11 — Pipeline Orchestrator and Visual Builder
- [x] Phase 12 — Export and prediction engine
- [ ] Phase 13 — Database, authentication, and experiment tracking
- [ ] Phase 14 — AI assistant and background job processing
- [ ] Phase 15 — Testing, security, optimization, and deployment

### What works today

- **Data workspace** — Upload CSV or XLSX, inspect original records, review cleaning changes, and explore worksheet versions with charts.
- **Model preparation** — Split related records together. Fit preprocessing, feature engineering, feature selection, and optional PCA within training folds.
- **AutoML and optimization** — Compare classification baselines, logistic regression, and random forest classifiers, or regression baselines, ridge regression, and random forest regressors. Use bounded grid or seeded randomized search for supported estimators.
- **Evaluation** — Confirm a fitted model and inspect its original held-out predictions, classification or regression metrics, and development-score gap. Reused holdouts are labeled exploratory.
- **Explainability** — Use global rankings and local signed contributions from Linear SHAP or Tree SHAP on original training records. PCA explanations remain at the component level.
- **Prediction and export** — Select an attested fitted model, enter new records or validate a CSV batch, then download measured predictions or a verified model ZIP. The ZIP includes fitted transformations, a schema, source requirements and dependency versions. Use Joblib only with trusted artifacts in a compatible PipelineX environment.

The React and Vite frontend calls a FastAPI and Pydantic backend. Pandas, NumPy, SciPy, OpenPyXL, Matplotlib, scikit-learn, Joblib, and **SHAP 0.54.1** support the local workflow. The interface uses Tailwind CSS, Motion, and Recharts. The project runs as a modular monolith with private local artifacts. The local workspace has no authentication or per-user isolation. Model comparisons and explanations are resource-bounded, and feature contributions describe model behavior without establishing causation.

**Checkpoint verification** — 150 backend tests and 24 frontend tests passed (**174 total**), along with the production build, Python and npm dependency checks, and Git diff validation. Browser verification covered all four baseline and optimized classification and regression model categories, single predictions, approved CSV batches, model ZIP downloads, and prediction and export stages in the visual builder.

## Local development

### Prerequisites

- Python 3.13.7 was verified for the Phase 10 stack.
- Node.js 20.19+ or 22.12+
- npm and Git

### Configure and run

From the repository root, in PowerShell:

```powershell
Copy-Item .env.example .env
python -m venv backend/.venv
backend/.venv/Scripts/Activate.ps1
python -m pip install -r backend/requirements.txt
python -m uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8000
```

In a second terminal at the repository root:

```powershell
cd frontend
npm ci
npm run dev
```

Open http://127.0.0.1:5173. The development-only route /dev/diagnostics checks the API from the browser.

### Verify

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
```

```powershell
backend/.venv/Scripts/python.exe -m pytest backend/tests
cd frontend
npm test
npm run build
```

## Environment

Copy `.env.example` to `.env`. `BACKEND_CORS_ORIGINS` accepts comma-separated localhost origins only; wildcard and non-local origins are rejected. `VITE_API_BASE_URL` sets the API URL used by the browser. Never commit `.env` or private data.

See [ARCHITECTURE.md](ARCHITECTURE.md), [ROADMAP.md](ROADMAP.md), and [PROGRESS.md](PROGRESS.md) for the planned system and delivery status.


## Routes and frontend structure

| Route | Purpose |
|---|---|
| / | Home with Features and How it works anchors |
| /workspace | Three-step setup and review |
| /workspace/data | Upload, select a worksheet, and inspect findings |
| /docs | Plain-language project guide |
| /about | Project mission and planned controls |
| Unmatched URL | Custom page not found |
| /dev/diagnostics | Development-only API connectivity |

The shared header, footer, and brand live in frontend/src/components. Route views and workspace choice definitions live in frontend/src/pages. API communication lives in frontend/src/services. Shared tokens and layouts live in frontend/src/styles.css.

For static production hosting, configure a fallback to index.html for browser routes. The workspace saves the three setup choices locally and remembers the active dataset identifier for the browser session. Dataset contents stay on the local server.



## Analyze a spreadsheet locally

Start the backend and frontend using the commands above. Open the workspace, make your setup choices, and upload a CSV or XLSX with a header row. Use [the synthetic sales example](examples/sample-sales.csv) to try the flow. Choose a worksheet when the workbook has more than one.

Defaults are 25 MB per file, 100,000 records, 150 columns, 1 million cells, and 100 MB of expanded XLSX content. The first limit reached applies. Configure these values in .env using the variables in .env.example. CSV accepts UTF-8, UTF-8 with BOM, and UTF-16 with a BOM. Files that fail UTF-8 decoding fall back to Windows-1252. Comma, tab, semicolon, and pipe delimiters are detected heuristically.

The overview keeps descriptive analysis beside the original file. Open Technical Details to see parser information, numerical summaries, and score weights. Remove saved dataset deletes the server copy and report. The original file on your computer stays in place.

Use the default loopback address and a single Uvicorn process. This local prototype has no authentication or per-user isolation. See [Architecture](ARCHITECTURE.md) for API routes, methods, and storage behavior.

## Improve your data

From the workspace overview, choose Improve your data. Add a suggested improvement or select a custom one, arrange the steps, preview the plan, and approve it. You can leave any suggestion out. The active version, original worksheet, saved versions, change history, and CSV/XLSX downloads are available at /workspace/data/:datasetId/improve.

The cleanup tools cover missing information, repeated records, text and category formatting, numerical and date conversion, selected unusual values, and column operations. Prediction workflows save learned rules for later rather than fitting them to the spreadsheet. You can still inspect, download, or restore an older version. The original file bytes remain unchanged.

Choose XLSX when you need spreadsheet applications to retain text identifiers such as 0001. CSV includes UTF-8 with a BOM and prefixes formula-like text with an apostrophe. Excel and other CSV readers can infer types when opening CSV directly, so import code columns as text. XLSX writes strings as text cells and replaces characters that cannot be represented in workbook XML.

Version history is limited to 10 saved versions and 200 change events per worksheet by default. This prototype writes locally with one Uvicorn process and keeps the API bound to 127.0.0.1.

## Explore a worksheet

Choose Explore your data from the spreadsheet overview to open the original worksheet. Choose Explore improved data from cleaning results, or choose an individual version from cleaning history. The exploration page also lets you switch versions directly. This never changes which version is active for cleaning.

View what stands out, select a recommended chart, or make a custom one. Open Technical Details for statistical measures, relationship methods, and chart settings. Expand the chart values table for exact displayed values and keyboard access. Download PNG or SVG from the active chart.

Upload examples/sample-sales.csv to follow the workflow. The original file has 12 records, two records with missing values, and revenue values from 100 to 1,500. Confirming a prediction column blocks full-worksheet comparisons involving that column. Choose Prepare for predictions to split the records before fitting transformations.

## Prepare for predictions

From the worksheet overview, choose Prepare for predictions. Use the original sheet, or an eligible saved version from its cleaning history. Choose the answer column, predict a number or a category, and confirm. Select a held-out share and review your input columns. Open an input's settings to override how it is filled, encoded, or scaled. The preview shows the actual split and prepared rows.

Original data mode starts from the uploaded worksheet. Already clean mode and custom mode can use a saved version whose history only renames or reorders columns. Custom mode opens input settings by default. A version with global fills, clipping, removed rows, or other data changes will ask you to use the original instead. This does not establish the safety of work performed before upload.

Preparation creates a private preview and a reusable specification in the dataset's storage directory. The preview does not train or evaluate a prediction model. If you reach the preview limit, remove an older preview from the worksheet version where it was created.

### Review dates, categories, and unusual answers

Raw date and time columns are usually better left out during preparation. A date-like header is flagged in the input list. If a differently named column looks like a date in the training records, the preview asks you to exclude it or explicitly treat it as categories. Use Engineer inputs to add calendar features.

Category formatting is optional. You can trim surrounding spaces or change capitalization. Leave these settings off when the distinctions matter. Wide one-hot encoding requires acknowledgment before fitting. You can also leave the column out or use numbered categories. A training-only warning flags unusually extreme numerical answers for review. It leaves those answers unchanged.

## Engineer inputs

Create a preparation preview, then choose Engineer inputs. Review the training-only suggestions and add a date part, nonnegative log transformation, numerical range, or explicit interaction. Select any input filtering or optional PCA settings, approve the plan, and create the preview. Expand the selection reasons, training and held-out rows, and Technical Details to inspect what changed. Individual inputs are retained unless you choose selection or PCA. Possible answer copies require review before proceeding.

For a quick example, upload examples/sample-sales.csv, set revenue as the numerical answer, and save a preparation preview. In Engineer inputs, add the check_date suggestion and choose day using the year-first format. Try setting minimum variation to 0 to exclude constant prepared inputs. Leave PCA off to keep individual input names, or explicitly choose two components to inspect the training variance summary. A preview must have its exact saved split. If that split is missing, save a new preparation preview.

## Build and compare baseline models

Open a saved preparation or engineered feature preview and choose **Build a model**. Choose a simple reference, linear model, random forest, or a combination, then choose two to five validation folds. Each fold reserves a different part of the training records for a practice check. Related records stay together, and every candidate uses the same folds.

For categories, higher balanced accuracy is better. For numbers, lower average absolute error is better. A candidate must finish every fold to be ranked. If the simple reference leads, the workspace says so. Close or reload the page and reopen the comparison from **Saved comparisons**. Only a successfully refitted and verified pipeline is stored as a usable model. Independent evaluation on the held-out records belongs to Phase 9.

## Optimize a model

Open a saved model comparison and choose **Optimize model**. Choose a linear model or random forest that finished all its validation folds. Grid search tries every selected combination, and randomized search tries a repeatable sample without repeats. The screen shows the estimated number of fits, including the original score check and final refit.

Check the baseline and best trial side by side. An optimized pipeline is saved separately only after a successful refit and reload check. If the search reaches the two-minute deadline, completed trials remain available and no fitted optimized pipeline is published. Open a saved search to review trial scores and settings. Remove its saved searches before removing the source comparison. The held-out records remain reserved for Phase 9.

## Check a final model

Open an eligible saved baseline or optimized result and choose **Evaluate model**. Confirm the fitted model and, for a two-category model, the answer category of interest. PipelineX then uses the model as fitted on the original held-out records. Older models without the original evaluation manifests are still available in their original workflows. Create a fresh preparation and fitted model to evaluate them.

Open **Saved evaluations** to revisit the same report. Evaluating another model or changing the category of interest on overlapping records requires acknowledgement and marks the result exploratory. Deleting a report leaves the holdout use recorded until you delete the dataset. PipelineX can only track evaluations performed here on this stored dataset.

## Understand a fitted model

Choose **Understand this model** from a saved baseline, optimization, or evaluation result. Choose **What the model uses** for a ranking across training records, or **Why this prediction?** for one original training record. For classification, choose the answer category to explain. Logistic regression contributions use log-odds or a decision score. Random forest classifier contributions use probability. A separate predicted probability is shown for individual classification explanations.

The workspace uses the exact original training set for the reference and explained records. It groups encoded features, keeps interactions separate, and explains PCA at the component level. Use the exact contribution tables to inspect the transformed inputs. Explanations describe the fitted model on the selected sample and reference distribution. They do not establish causation.

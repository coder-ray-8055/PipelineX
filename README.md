<div align="center">

<img src="frontend/public/favicon.svg" alt="PipelineX logo" width="72" />

# PipelineX

**From Raw Data to Intelligent Predictions**

*An end-to-end automated machine learning platform.*

[![Implementation: 16 of 16 phases](https://img.shields.io/badge/Implementation-16%2F16%20phases-6366F1?style=flat-square)](PROGRESS.md)
[![Local regression: 236 passing tests](https://img.shields.io/badge/Local%20regression-236%20passed-238636?style=flat-square)](docs/phase15h-final-acceptance.md)
[![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?style=flat-square&logo=python&logoColor=white)](backend/requirements.txt)
[![License: MIT](https://img.shields.io/badge/License-MIT-6366F1?style=flat-square)](LICENSE)
[![Public deployment pending](https://img.shields.io/badge/Public%20deployment-Pending-D97706?style=flat-square)](docs/phase15h-final-acceptance.md)

[Explore features](#key-features) · [View screenshots](#application-showcase) · [Run locally](#installation-and-local-setup) · [Read the architecture](ARCHITECTURE.md)

</div>

![PipelineX landing page with pipeline illustration](docs/assets/screenshots/home.png)

> **Development status: Complete — 16/16 planned implementation phases.** Final scope acceptance includes conditional milestones. PipelineX has been validated locally. Public deployment and production release remain pending.

---

## Contents

- [Project overview and motivation](#project-overview-and-motivation)
- [Key features](#key-features)
- [End-to-end ML workflow](#end-to-end-ml-workflow)
- [Application showcase](#application-showcase)
- [System architecture](#system-architecture)
- [Technology stack](#technology-stack)
- [Machine learning and explainability](#machine-learning-and-explainability)
- [Security, storage and background jobs](#security-storage-and-background-jobs)
- [Dataset evaluation and testing](#dataset-evaluation-and-testing)
- [Performance benchmarks](#performance-benchmarks)
- [Installation and local setup](#installation-and-local-setup)
- [Development roadmap and deployment](#development-roadmap-and-deployment)
- [Developer and license](#developer-and-license)

## Project overview and motivation

PipelineX brings data science and supervised machine learning into a single interactive web workspace. Upload a real spreadsheet, understand its quality, review suggested improvements, explore patterns, prepare features, compare candidate models, evaluate a selected fitted pipeline and make predictions on new records.

A typical data science project requires coordinating separate notebooks, preprocessing scripts, model training, experiment records and inference code. This creates repeated manual work and makes reproducibility, consistent transformations and leakage prevention difficult.

PipelineX makes these steps visible and configurable for both non-technical users and developers. Its goal is an approachable interface backed by real computations, versioned data, auditable model artifacts and explicit approval for consequential operations.

## Key features

| Capability | What you can do |
| --- | --- |
| Data intelligence | Upload CSV/XLSX, choose worksheets, inspect types, missing information, repeated records and quality estimates. |
| Smart cleaning | Review evidence-based suggestions, preview changes, approve operations, restore versions and download improved data. |
| Automated exploration | Explore distributions, categories, relationships, missing information and time-based patterns. Download supported charts. |
| Intelligent preparation | Confirm a prediction target, split related records, configure filling, encoding and scaling, inspect transformed previews. |
| Feature engineering | Extract dates, create numerical interactions, select features and optionally apply PCA. |
| AutoML and optimization | Compare supervised baseline, linear and forest estimators using shared development folds; tune supported models. |
| Model evaluation | Explicitly approve held-out evaluation, inspect actual metrics and saved record-level results. |
| Explainable AI | Explore global and local SHAP contributions from training records. |
| Visual workflow builder | Configure a worksheet-scoped DAG, validate dependencies, reuse compatible artifacts and resume saved runs. |
| Prediction and export | Make individual and batch predictions; download actual results and fitted pipeline packages. |
| Accounts and experiments | Create private projects, reopen saved results and compare compatible experiments. |
| Background activity and assistant | Monitor durable jobs and ask evidence-grounded questions about authorized saved results. |

Three workspace preferences support source data, already-clean data and custom workflows. Eligibility checks still govern which worksheet versions can enter model preparation.

## End-to-end ML workflow

The preparation and training stages require a confirmed task and target. Descriptive cleaning, exploration, feature engineering, tuning, evaluation and explanations are optional at the appropriate points.

```mermaid
flowchart TD
    A["Upload CSV / XLSX"] --> B["Data intelligence"]
    B --> C["Smart cleaning - optional"]
    B --> D["AutoEDA - optional"]
    C --> D
    B --> E["Confirm target and split"]
    C -->|Eligible lineage only| E
    D -.->|Descriptive review| E
    E --> F["Train-only preparation specification"]
    F --> G["Feature engineering - optional"]
    F --> H["AutoML comparison"]
    G --> H
    H --> I["Optimization - optional"]
    H --> J["Verified fitted pipeline"]
    I --> J
    J --> K["Held-out evaluation - explicit approval"]
    J --> L["Training-only SHAP - optional"]
    J --> M["Individual or batch prediction"]
    J --> N["Fitted model export"]
    M --> O["Prediction CSV export"]
```

Evaluation, explanations and predictions have separate artifact contracts. A compatible fitted pipeline can be used for prediction without running a new held-out evaluation.

## Application showcase

Authentic screenshots from the final local production-build browser verification, using synthetic test data.

<table>
  <tr>
    <td width="50%"><strong>Data intelligence</strong><br/><img src="docs/assets/screenshots/data-intelligence.png" alt="Dataset overview and computed quality assessment" /></td>
    <td width="50%"><strong>Model evaluation</strong><br/><img src="docs/assets/screenshots/evaluation.png" alt="Held-out model confirmation and evaluation workspace" /></td>
  </tr>
  <tr>
    <td width="50%"><strong>Prediction workspace</strong><br/><img src="docs/assets/screenshots/prediction.png" alt="Fitted ridge regression prediction form" /></td>
    <td width="50%" align="center"><strong>Responsive homepage</strong><br/><img src="docs/assets/screenshots/home-mobile.png" alt="Mobile PipelineX landing page" width="210" /></td>
  </tr>
</table>

## System architecture

PipelineX uses a modular monolith with one supported API runtime. FastAPI's service layer coordinates independently reusable data science and ML engines, version-scoped workflow execution and the background dispatcher.

```mermaid
flowchart TD
    U["Browser"] --> FE["React / Vite workspace"]
    FE --> API["FastAPI REST API"]
    subgraph Runtime["Single API runtime"]
        API --> S["Authenticated services"]
        S --> W["Pipeline DAG orchestrator"]
        S --> Q["Background dispatcher"]
        W --> Q
        S --> E["Data science and ML engines"]
        Q --> E
        E --> P["Fitted sklearn pipelines"]
        S --> A["Read-only evidence assistant"]
    end
    S <-->|Metadata and transactions| DB[("MongoDB replica set")]
    Q <-->|Job state and receipts| DB
    S <-->|Private files| FS[("Dataset and artifact storage")]
    E <--> FS
    A --> DB
    A --> FS
    A -.->|Optional consented metadata only| X["External evidence organizer"]
```

The native local setup runs Vite and the API separately. The proposed container configuration adds an Nginx HTTPS frontend/reverse proxy, authenticated MongoDB and persistent volumes. Actual container runtime verification remains a release gate.

See [Architecture](ARCHITECTURE.md), [API inventory](docs/phase15a-api-inventory.md) and [Deployment architecture](docs/phase15g-deployment-architecture.md).

## Technology stack

| Layer | Implemented technologies |
| --- | --- |
| Frontend | <img src="https://skillicons.dev/icons?i=react,js,vite,tailwind" alt="React, JavaScript, Vite and Tailwind CSS" /><br/>React Router, Motion, Lucide React, Recharts, React Flow |
| Backend | <img src="https://skillicons.dev/icons?i=py,fastapi" alt="Python and FastAPI" /><br/>Python, FastAPI, Pydantic, Uvicorn |
| Machine learning and data science | <img src="https://skillicons.dev/icons?i=sklearn" alt="scikit-learn" /><br/>scikit-learn, Pandas, NumPy, SciPy, OpenPyXL, Matplotlib, SHAP, Joblib |
| Database and storage | <img src="https://skillicons.dev/icons?i=mongodb" alt="MongoDB" /><br/>PyMongo, private local artifact storage |
| DevOps and development tools | <img src="https://skillicons.dev/icons?i=git,githubactions,docker,nginx,npm" alt="Git, GitHub Actions, Docker, Nginx and npm" /><br/>pytest, Node test runner, Playwright, axe-core, Docker Compose configuration |

Exact dependencies live in [backend/requirements.txt](backend/requirements.txt), [backend/requirements-dev.txt](backend/requirements-dev.txt) and [frontend/package.json](frontend/package.json).

## Machine learning and explainability

### Data analysis and cleaning

Profiling computes descriptive statistics and a quality estimate using completeness (60%) and exact-row uniqueness (40%). Recommendations reflect computed missing values, repeats, unusual values, potential identifiers and formatting problems. Users can approve individual cleaning operations and inspect immutable source and derived worksheet versions.

AutoEDA provides distributions, frequency charts, box plots, scatter plots, Pearson and Spearman relationships, group comparisons and date summaries. Descriptive relationships do not establish causation or predictive usefulness.

### Data preprocessing

| Technique | Supported options |
| --- | --- |
| Splitting | Reproducible train/test split, stratification when feasible, duplicate and group isolation |
| Imputation | Mean, median, most frequent, constant and no fill, subject to type validation |
| Categories | One-hot or ordinal encoding, optional whitespace and case normalization, explicit unseen-category handling |
| Scaling | Standard, min-max, robust or no scaling |
| Pipeline | Rebuildable sklearn Pipeline and ColumnTransformer with fitted preview artifacts stored separately |

### Feature engineering

- Calendar features including year, month, day, weekday, quarter and weekend.
- Log1p, uniform or quantile binning, and user-selected arithmetic interactions with safe division.
- Variance and correlation filtering, F-score, mutual information and ExtraTrees-based selection.
- Optional PCA with component-count or explained-variance controls.
- Feature names, lineage, selection explanations, training-only diagnostics and resource limits.

### Automated model selection

| Task | Simple baseline | Linear model | Ensemble |
| --- | --- | --- | --- |
| Classification | Most-frequent DummyClassifier | Logistic regression | RandomForestClassifier |
| Regression | Median DummyRegressor | Ridge regression | RandomForestRegressor |

Candidates use identical development folds, with stratified or grouped strategies where applicable. Classification ranks by balanced accuracy (higher is better); regression ranks by positive mean absolute error (lower is better). Only candidates completing all folds are ranked. A winning baseline is reported transparently.

### Hyperparameter optimization

Bounded grid and seeded randomized searches tune eligible linear and random forest candidates using the original development folds. A verified optimized fitted pipeline is published separately after successful refit and reload.

### Model evaluation

Classification evaluation includes accuracy, balanced accuracy, precision, recall, F1, confusion matrices and probability-based metrics where supported. Regression includes MAE, MSE, RMSE, R² and median absolute error.

Held-out evaluation requires explicit model confirmation. Overlapping holdout reuse is recorded and subsequent results are marked exploratory.

### Explainable AI using SHAP

SHAP 0.54.1 supports global and local explanations for compatible fitted models.

- Linear SHAP for ridge and logistic regression.
- Tree SHAP for random forests.
- Input-independent explanations for dummy estimators.
- Encoded-feature grouping and component-level explanations for PCA.
- Training-only reference and explained records, with additivity checks.

Contributions describe fitted model behavior on the chosen reference distribution.

### Data leakage prevention

PipelineX audits worksheet lineage, protects confirmed targets, groups related records and persists exact partitions. Learned preprocessing, feature ranking, selection and PCA are rebuilt independently within each development fold. Fitted preview transformers are excluded from model-development input.

Descriptive cleaning may create a useful export while making that version ineligible for training. Full-dataset learned fills and destructive cleaning are blocked by lineage checks for prediction preparation. The source worksheet and training-only rules remain available.

The safeguards cannot establish the safety of data preparation performed outside PipelineX or guarantee detection of every target proxy.

### Prediction and model export

Select a compatible baseline or optimized fitted pipeline, provide a single record or upload a CSV batch and validate the exact fitted input schema. Classification exposes readable labels and supported probabilities. Regression returns numerical predictions.

Downloads include formula-safe prediction CSVs and verified fitted-model ZIPs containing the pipeline, input schema, provenance and dependency metadata. Joblib artifacts must come from trusted sources and be loaded with compatible dependencies.

## Security, storage and background jobs

| Area | Implemented behavior |
| --- | --- |
| Authentication | Argon2id password hashing, opaque HttpOnly sessions, expiry and CSRF protection |
| Authorization | Owned projects, datasets, experiments, jobs and artifact access |
| API protection | Host/origin checks, bounded request sizes, rate and admission controls, redacted errors |
| Database | MongoDB replica-set transactions, migrations, indexes, job reservations and receipts |
| File storage | Private original bytes, worksheet versions, profiles and fitted artifacts, checksum and path validation |
| Background jobs | One expensive ML execution slot, durable job state, cancellation boundaries, safe retries, restart reconciliation |
| Data assistant | Local evidence-based guidance without an API key; optional consented external evidence organization |

Jobs execute inside the supported single runtime. A running fit may reach a safe publication boundary before cancellation. Ambiguous interrupted training is not automatically repeated. The assistant has no execution tools and keeps private records in the authorized local evidence scope.

See [Security audit](docs/phase15c-security-audit.md), [Operations runbook](docs/phase15g-operations-runbook.md) and [Risk register](docs/phase15a-risk-register.md).

## Dataset evaluation and testing

### Real-world dataset verification

The accepted local generalization audit exercised upload, profiling, cleaning review and version operations, exploration, preparation, feature engineering, training, held-out evaluation and prediction on five independently selected datasets.

| Dataset | Task | Records | Train / holdout | Leading model | Held-out result |
| --- | --- | ---: | ---: | --- | --- |
| Iris | Multiclass classification | 150 | 111 / 39 | Logistic regression | 97.44% accuracy · 97.22% balanced accuracy |
| Wine | Multiclass classification | 178 | 133 / 45 | Logistic regression | 100% accuracy · 100% balanced accuracy |
| Breast Cancer Wisconsin | Binary classification | 569 | 426 / 143 | Logistic regression | 98.60% accuracy · 98.50% balanced accuracy |
| Diabetes | Regression | 442 | 331 / 111 | Ridge regression | MAE 41.51 · RMSE 53.32 · R² 0.486 |
| Titanic | Binary classification | 891 | 670 / 221 | Random forest | 81.90% accuracy · 80.44% balanced accuracy |

All five completed the applicable recorded workflow. Titanic includes missing information and mixed, imbalanced, high-cardinality inputs; a separate high-cardinality run also passed.

These are individual historical benchmark results on the recorded splits, with no guarantee of accuracy or compatibility on arbitrary datasets. The audit is distinct from the full automated regression suite. The cleaning version was checked separately, while training used an eligible source version. Downloaded datasets and generated model artifacts remain private.

The accepted synthetic audit covered nine edge-case conditions across its combined fixture and prediction checks: duplicates, constant columns, all-null columns, extreme outliers, missing entries, identifiers, high cardinality, invalid prediction values and unseen categories. An initial synthetic preparation configuration failed validation; the corrected synthetic workflow completed successfully.

### Latest documented regression results

| Verification | Local final acceptance | Hosted Linux regression |
| --- | ---: | ---: |
| Backend (pytest) | 195 passed, 1 skipped | 196 passed |
| Frontend (Node) | 36 passed | 36 passed |
| Browser E2E (Playwright) | 5 passed | 5 passed |
| **Total passing** | **236** | **237** |

The Windows skip was a filesystem symlink test that passed on Linux. Local production build, dependency consistency and static configuration checks passed. Automated browser accessibility scanning reported zero violations in 39 scans, with 13 incomplete findings requiring manual review.

The Python dependency security audit remains failed because of Pillow CVE-2026-137940. The hosted regression and security jobs have distinct outcomes.

Evidence: [Final acceptance audit](docs/phase15h-final-acceptance.md) · [Hosted regression run](https://github.com/coder-ray-8055/PipelineX/actions/runs/52066738180) · [End-to-end testing](docs/phase15b-verification.md).

## Performance benchmarks

Historical local before-and-after measurements from the Phase 15D and 15E optimization work.

| Measurement | Before | After | Observed reduction |
| --- | ---: | ---: | ---: |
| Profile time, 1,000 rows (median) | 0.0605 s | 0.0231 s | 61.9% |
| Profile time, 10,000 rows (median) | 0.4617 s | 0.1399 s | 69.7% |
| Profile time, 100,000 rows (median) | 5.337 s | 1.786 s | 66.5% |
| Profile sampled RSS, 100,000 rows | 319.5 MiB | 267.2 MiB | 16.4% |
| Global job-history median latency | 31.34 ms | 8.52 ms | 72.8% |
| Initial frontend JavaScript | Baseline | Optimized | 16.71% |
| Idle Activity polling requests | Baseline | Optimized | 90% |

The profile results matched exact output hashes. Independent workflow comparisons matched partitions, fold scores, prediction values, evaluation metrics and SHAP contributions. These observations are local measurements; production capacity and concurrent expensive workflows still need verification.

[Backend benchmark report](docs/phase15d-optimization-report.md) · [Frontend optimization](docs/phase15e-verification.md).

## Installation and local setup

### Prerequisites

- Python 3.13 (3.13.7 verified).
- Node.js 20.19+ or 22.12+ and npm (22.18.0 used by CI).
- Git, MongoDB 8.2 and mongosh, with a transaction-capable local replica set.
- PowerShell for the examples below. No global package installation is required.

### 1. Clone the repository

```powershell
git clone https://github.com/coder-ray-8055/PipelineX.git
cd PipelineX
```

### 2. Start a dedicated local MongoDB replica set

Create the Git-ignored database directory and start MongoDB in a separate terminal. Ensure mongod is available on your PATH, or invoke it using your installation's executable.

```powershell
New-Item -ItemType Directory -Force storage/database/phase13
mongod --dbpath storage/database/phase13 --port 27028 --bind_ip 127.0.0.1 --replSet pipelinex13
```

Initialize a new replica set once, in another terminal:

```powershell
mongosh --port 27028 --eval 'rs.initiate({_id:"pipelinex13",members:[{_id:0,host:"127.0.0.1:27028"}]})'
mongosh --port 27028 --eval "db.adminCommand({hello:1}).isWritablePrimary"
```

Wait until the primary query returns true. Existing initialized replicas should skip the initialization command.

### 3. Start the backend

From the repository root:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
python -m venv backend/.venv
backend/.venv/Scripts/Activate.ps1
python -m pip install -r backend/requirements.txt
$env:PIPELINEX_LOCAL_HTTP="1"
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

### 4. Start the frontend

In a new terminal at the repository root:

```powershell
cd frontend
npm ci
npm run dev
```

| Service | Local URL |
| --- | --- |
| PipelineX | http://127.0.0.1:5173 |
| FastAPI health | http://127.0.0.1:8000/api/health |
| Development diagnostics | http://127.0.0.1:5173/dev/diagnostics |

Register an account with a password of at least 12 characters, create a project and upload a CSV or XLSX. The [synthetic sample spreadsheet](examples/sample-sales.csv) is available for a first exploration. Use the same loopback hostname for both services and one Uvicorn worker.

### Environment configuration

Copy [.env.example](.env.example) to a private .env file.

| Variable | Local purpose |
| --- | --- |
| PIPELINEX_ENV | Development or production security profile |
| BACKEND_CORS_ORIGINS | Explicit local browser origins |
| VITE_API_BASE_URL | Browser's API address |
| PIPELINEX_MONGO_URI | Replica-set connection |
| PIPELINEX_DATABASE | Application database |
| PIPELINEX_LOCAL_HTTP | Explicit loopback HTTP development switch |
| DATASET_UPLOAD_BYTES | File size limit (default 25 MB) |
| DATASET_MAX_ROWS / DATASET_MAX_COLUMNS | Shape limits (100,000 rows / 150 columns) |
| ASSISTANT_EXTERNAL_ENABLED | Optional external assistance, disabled by default |

The additional one-million-cell limit applies to uploads. Production needs explicit HTTPS origin and host settings, secure cookies, an authenticated database and private secret files. Never commit credentials or uploaded data.

### Run tests

From the repository root, with the dedicated development replica set available:

```powershell
backend/.venv/Scripts/python.exe -m pytest backend/tests
cd frontend
npm test
npm run build
```

For the isolated real-browser suite, using the installed Chromium Edge browser on Windows:

```powershell
$env:PIPELINEX_E2E_PRODUCTION="1"
$env:PIPELINEX_E2E_VERIFY="1"
npx playwright test
```

Run the browser commands from frontend/ after installing its locked dependencies. See [E2E reproduction guide](docs/phase15b-verification.md) and [CI/CD guide](docs/phase15g-cicd-pipeline.md) for the fixture setup, browser environment, logs and Linux commands.

## Project directory structure

```text
PipelineX/
├── frontend/
│   ├── src/             # Pages, reusable components, hooks and API services
│   ├── public/          # Brand assets
│   ├── tests/           # Node regression tests
│   └── e2e/             # Real browser workflows
├── backend/
│   ├── api/             # REST endpoints
│   ├── core/            # Settings and runtime controls
│   ├── database/        # MongoDB persistence
│   ├── engines/         # Analysis and machine learning
│   ├── pipeline/        # Workflow orchestration
│   ├── schemas/         # Request and response contracts
│   ├── services/        # Application and artifact services
│   ├── workers/         # Bounded computation workers
│   ├── tests/           # Unit and integration tests
│   └── main.py          # FastAPI entry point
├── deploy/              # Container and release operations
├── scripts/             # Verification and benchmark tools
├── docs/                # Architecture evidence and screenshots
├── examples/            # Synthetic example data
├── storage/             # Private runtime data (Git-ignored)
├── .github/workflows/   # CI and release workflows
├── compose.yaml
├── ARCHITECTURE.md
├── DESIGN_SYSTEM.md
├── PROGRESS.md
├── ROADMAP.md
└── README.md
```

## Development roadmap and deployment

| Phases | Delivered scope | Status |
| --- | --- | --- |
| 0–1 | Foundation and website design | Complete |
| 2–4 | Data intelligence, cleaning and AutoEDA | Complete |
| 5–6 | Preprocessing and feature engineering | Complete |
| 7–10 | AutoML, tuning, evaluation and SHAP | Complete |
| 11–12 | Visual orchestration, prediction and export | Complete |
| 13–14 | Database, accounts, experiments, assistant and jobs | Complete |
| 15 | Testing, hardening, optimization and deployment preparation | Conditionally accepted |

**Development Status: Complete — 16/16 Planned Implementation Phases**

**Public Deployment: Pending**

PipelineX operates in the verified local environment. Public cloud deployment is awaiting suitable zero-cost infrastructure, dependency security remediation and deployment-specific verification. The final milestone is conditionally accepted and production release remains blocked.

Remaining gates include Pillow remediation, successful strict security CI, Docker runtime and containerized ML equivalence, image scanning, persistence/recreation, backup restoration and rollback, capacity, cross-browser and manual accessibility verification.

Future scope includes closing these gates, validating durable free-cloud hosting and completing authorized public deployment. The supported runtime remains single-instance.

### Project documentation

| Document | Purpose |
| --- | --- |
| [Architecture](ARCHITECTURE.md) | Design, data contracts and safeguards |
| [Development roadmap](ROADMAP.md) | Planned implementation phases |
| [Progress](PROGRESS.md) | Verified phase milestones |
| [Changelog](CHANGELOG.md) | Project change history |
| [Design system](DESIGN_SYSTEM.md) | Branding and interface conventions |
| [Production configuration](docs/phase15f-production-configuration.md) | Proposed container startup and secrets |
| [CI/CD](docs/phase15g-cicd-pipeline.md) | Regression, security and release automation |
| [Final release-readiness audit](docs/phase15h-final-acceptance.md) | Accepted scope and unresolved release gates |

## Developer and license

<div align="center">

### Rayyan (Ray)

**Creator & Developer of PipelineX**

Interested in Artificial Intelligence, Machine Learning, Data Science and Full-Stack Development.

[![GitHub profile](https://img.shields.io/badge/GitHub-coder--ray--8055-181717?style=flat-square&logo=github&logoColor=white)](https://github.com/coder-ray-8055)

</div>

PipelineX is licensed under the existing [MIT License](LICENSE).

---

<div align="center">

**Designed and Developed by Rayyan | [coder-ray-8055](https://github.com/coder-ray-8055)**

</div>

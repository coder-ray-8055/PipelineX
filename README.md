# PipelineX

**Intelligent Data Science & Machine Learning Automation Platform**  
*From raw data to intelligent models.*

PipelineX is planned as an open-source platform for transparent, reproducible data science and machine learning workflows. The workspace supports local spreadsheet upload, a data overview, and a column explorer.

## Local development

### Prerequisites

- Python 3.11 or newer (Phase 2 was verified with Python 3.13.7)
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

Upload examples/sample-sales.csv to follow the workflow. The original file has 12 records, two records with missing values, and revenue values from 100 to 1,500. Confirming a prediction column blocks full-worksheet comparisons involving that column. Phase 5 will add tools to prepare data for predictions after splitting.

"""Build the Phase 15A route inventory from source and an optional coverage report."""

import argparse
import ast
import json
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
METHODS = {"get", "post", "patch", "delete", "put", "head", "options"}
FAMILIES = {
    "main": ("test_health.py", "Real startup, readiness, proxy and dependency outage"),
    "auth": ("test_auth.py", "HTTPS cookies, rate-limit boundary and forwarded IP abuse"),
    "projects": ("test_lifecycle.py; test_ownership_api.py", "Project mutation/cleanup races and per-route ownership matrix"),
    "datasets": ("test_datasets_api.py; test_data_intelligence.py", "Chunked/slow upload, parser limits and cross-account deletion"),
    "cleaning": ("test_cleaning.py; test_cleaning_api.py", "Destructive approval replay, restore concurrency and export fuzzing"),
    "eda": ("test_eda.py; test_eda_api.py", "Target protection and chart download under live HTTP"),
    "preprocessing": ("test_preprocessing.py; test_preprocessing_api.py; test_preprocessing_refinement.py", "End-to-end split recovery and held-out isolation"),
    "features": ("test_features.py; test_feature_api.py", "Sparse limits, invalid derivations and preserved lineage"),
    "automl": ("test_automl.py; test_automl_api.py", "Concurrent direct/job fitting, body limit and failed refit"),
    "optimization": ("test_optimization.py; test_optimization_api.py", "Real timeout, request limit, child recovery and same-fold replay"),
    "evaluation": ("test_evaluation.py; test_evaluation_api.py", "Confirmation replay, exposure ledger and body limit"),
    "explanations": ("test_explainability.py; test_explainability_api.py", "Training reference proof, timeout and body limit"),
    "pipelines": ("test_pipeline_api.py; test_pipeline_graph.py", "Concurrent revision, resume and stale references over network"),
    "predictions": ("test_prediction.py; test_prediction_api.py", "Both option aliases, download ownership, malformed requests and MIME/size boundaries"),
    "experiments": ("test_experiment_api.py; test_lifecycle.py", "Projection failure, pagination and missing artifact consistency"),
    "jobs": ("test_jobs.py; test_jobs_api.py; test_job_recovery.py", "All project/global route variants, concurrent/malformed requests, real restart"),
    "assistant": ("test_assistant.py; test_assistant_api.py", "Every conversation method, direct prompt injection, rate bounds and provider fallback"),
}


def escape(value):
    return str(value).replace("|", "&#124;").replace("\n", " ")


def routes():
    for path in [ROOT / "backend/main.py", *sorted((ROOT / "backend/api").glob("*.py"))]:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        prefix = ""
        for item in tree.body:
            if isinstance(item, ast.Assign) and isinstance(item.value, ast.Call) and ast.unparse(item.value.func) == "APIRouter":
                prefix = next((ast.literal_eval(k.value) for k in item.value.keywords if k.arg == "prefix"), "")
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for decorator in node.decorator_list:
                if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute):
                    continue
                if decorator.func.attr not in METHODS or ast.unparse(decorator.func.value) not in {"router", "app"}:
                    continue
                endpoint = prefix + ast.literal_eval(decorator.args[0])
                yield path, node, decorator.func.attr.upper(), endpoint


def policy(method, path):
    public = path in {"/api/health", "/api/auth/register", "/api/auth/login"}
    write = method in {"POST", "PATCH", "PUT", "DELETE"}
    auth = "Public" if public else "Session"
    csrf = "Origin + CSRF" if write and not public else "Origin" if write else "—"
    if path.startswith("/api/datasets/") and path != "/api/datasets/limits":
        owner = "Dataset owner; version/artifact scope as applicable" if method != "DELETE" or path != "/api/datasets/{dataset_id}" else "Dataset owner in deletion service"
    elif method == "POST" and path == "/api/datasets":
        owner = "Owned project from query"
    elif path.startswith("/api/projects/{project_id}"):
        owner = "Owned project; nested resource owner/scope"
    elif path.startswith("/api/projects"):
        owner = "Account-scoped create/list"
    elif path.startswith("/api/jobs"):
        owner = "Owned job and dataset; account-scoped list/submit"
    elif path.startswith("/api/assistant/conversations"):
        owner = "Conversation and dataset owner"
    elif path == "/api/assistant/context":
        owner = "Dataset and project owner"
    else:
        owner = "Session account" if not public else "—"
    if method == "POST" and path == "/api/datasets":
        size = "25 MB + 65,536-byte multipart allowance"
    elif method == "POST" and path.endswith("/predictions/batch/preview"):
        size = "10 MB + 65,536-byte multipart allowance"
    elif method in {"POST", "PATCH"}:
        bounded = (path.startswith(("/api/auth/", "/api/assistant/", "/api/jobs", "/api/projects")) or
                   path.startswith("/api/datasets/") and ("/cleaning/" in path or path.endswith("/restore") or "/eda" in path or "/pipelines" in path or
                   path.endswith(("/preprocessing", "/features", "/predictions/single", "/predictions/batch", "/exports"))))
        size = "1,000,000-byte JSON cap" if bounded else "Typed inputs; no common body cap"
    elif method == "DELETE" and path == "/api/projects/{project_id}":
        size = "Typed confirmation; DELETE outside common body cap"
    else:
        size = "Path/query and service limits"
    rate = "None specific (capacity limits may apply)"
    if path in {"/api/auth/register", "/api/auth/login", "/api/auth/change-password"}:
        rate = "Auth buckets 30 source / 8 identity per 15 min"
    elif path.endswith("/messages"):
        rate = "20 account messages/15 min; 20 external calls/day"
    elif "/jobs" in path:
        rate = "No time rate; queue/receipt/retry limits"
    return auth, owner, csrf, size, rate


def inventory(coverage):
    rows = list(routes())
    counts = Counter(path.stem for path, _, _, _ in rows)
    report = ["# Phase 15A API and authorization inventory", "",
              f"Business routes discovered from the source decorators: **{len(rows)}**. The table records each method/path separately.", "",
              "Scope and rate policies record the current implementation. They do not represent successful adversarial verification. Default limits are from the local source configuration. For GET routes, the path/query signature and service-specific limits apply. A session is required for all `/api/` routes except health, registration and login. Origin validation applies to all writes, including registration and login; authenticated writes also require CSRF. CORS preflight is handled by middleware. Dataset writes also reserve operation receipts (except dataset deletion); account/project, dataset, nested artifact, and job/conversation checks are applied by middleware and services.", "",
              "Coverage evidence: `entry hit` means the first executable body line was covered by the baseline. It does not prove authorization, every branch or response status. One-line handler definitions may be covered merely by import, so these are classified as `inline — unknown`. The two prediction/export options aliases share a handler, so entry coverage cannot establish which alias was invoked. The family test evidence below names existing test files; each route still needs a method-level authorization and HTTP contract check in 15B/15C.", "",
              "## Family test evidence and verification gaps", "", "| Family | Routes | Existing tests | Priority verification gap |", "|---|---:|---|---|"]
    for name, count in counts.items():
        tests, gap = FAMILIES[name]
        report.append(f"| {name} | {count} | {tests} | {gap} |")
    report += ["", "Existing cross-family coverage includes `test_ownership_api.py`, `test_lifecycle.py` and `test_jobs_api.py`. All route signatures below reference the Pydantic/schema or path/query constraints in the source; service-specific numerical, worksheet, output, quota and artifact limits remain enforced where applicable.", "",
               "## Route-by-route inventory", "", "| Method | Endpoint | Handler / input signature | Authentication | Ownership | CSRF / origin | Request-size limit | Rate policy | Handler evidence |", "|---|---|---|---|---|---|---|---|---|"]
    covered = {key.replace("\\", "/"): val for key, val in coverage.get("files", {}).items()}
    evidence_counts = Counter()
    for path, node, method, endpoint in rows:
        relative = path.relative_to(ROOT).as_posix()
        entry = next((stmt.lineno for stmt in node.body if not (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str))), node.lineno)
        data = covered.get(relative)
        if node.lineno == entry:
            evidence = "inline — unknown"
        elif not data:
            evidence = "not measured"
        else:
            evidence = "entry hit" if entry in data["executed_lines"] else "entry unhit"
        evidence_counts[evidence] += 1
        signature = f"{relative}:{node.lineno} `{node.name}({ast.unparse(node.args)})`"
        values = (method, f"`{endpoint}`", signature, *policy(method, endpoint), evidence)
        report.append("| " + " | ".join(escape(value) for value in values) + " |")
    report += ["", "Entry evidence totals: " + ", ".join(f"{name}: {count}" for name, count in evidence_counts.items()) + ".", "",
               "## Framework routes and middleware", "", "FastAPI also registers public GET/HEAD `/openapi.json`, `/docs`, `/docs/oauth2-redirect`, and `/redoc` by default. These are outside the `/api/` authentication middleware; TrustedHost still applies. There is no application-specific time rate limit or request body for these read operations. Validate production exposure in 15C. OPTIONS preflight is processed by CORSMiddleware for configured origins, methods and headers. Neither default documentation nor preflight is included in the business count.", "",
               "## Shared limits", "", "Current defaults: uploaded dataset 25 MB, 100,000 rows, 150 columns, 1,000,000 cells, 100 MB expanded workbook; prediction preview 10 MB, 10,000 rows, 500,000 cells; AutoML 10,000 rows/500,000 cells; EDA, cleaning, preparation, feature, evaluation, explanation, workflow and export per-artifact limits are in their respective services and `.env.example`. Account limits include 50 projects, 50 datasets, 500 MB storage admission, 8 active operation receipts, 2,000 retained receipts/jobs and 8 active jobs. Assistant limits include 50 conversations, 40 messages each, and a 2,000-character question. These are capacity limits and not generally request-rate limits.", ""]
    return "\n".join(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("coverage", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(inventory(json.loads(args.coverage.read_text(encoding="utf-8"))), encoding="utf-8")

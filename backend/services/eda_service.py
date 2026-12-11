"""Version-scoped exploration artifacts with atomic, bounded local caching."""
import hashlib
import json
import re

from backend.core.config import limit
from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.eda.analyzer import overview
from backend.engines.eda.chart_exporter import export
from backend.engines.eda.charts import Explorer, chart_id
from backend.schemas.eda import ChartConfig, Settings

from . import version_service as versions
from .preprocessing_service import confirmed_targets
from .dataset_service import LOCK, read_json, write_json

ENGINE = "4.0.0"
CACHE_COUNT = min(100, limit("EDA_CACHE_COUNT", 12))
CACHE_BYTES = limit("EDA_CACHE_ENTRY_BYTES", 2_000_000)
LIMITS = {
    name: min(cap, limit("EDA_MAX_" + name.upper(), default))
    for name, default, cap in [
        ("charts", 12, 30), ("categories", 12, 40), ("groups", 12, 40), ("points", 600, 3000),
        ("heatmap", 8, 20), ("bins", 30, 75), ("periods", 60, 200),
    ]
}


def protected_columns(state, additional=()):
    """Conservatively protect confirmed targets and their renamed historical aliases."""
    protected = {state["target"]} if state["target"] else set()
    protected.update(additional)
    protected.update(item["target"] for item in state["versions"].values() if item["target"])
    protected.update(event["target"] for event in state["history"] if event.get("target"))
    pairs = [pair for item in state["versions"].values()
             for pair in item["comparison"].get("renamed_columns", {}).items()]
    while True:
        aliases = {name for left, right in pairs if left in protected or right in protected for name in (left, right)}
        if aliases <= protected:
            return protected
        protected |= aliases


def context(dataset_id, version_id, sheet):
    scope = versions.scope(dataset_id, sheet)
    folder, info, selected, original, _, state = scope
    if version_id != original and version_id not in state["versions"]:
        raise DatasetError("This dataset version was not found.", 404)
    policy = protected_columns(state, confirmed_targets(scope))
    return scope, folder / "eda", info, selected, policy


def identity(dataset_id, version_id, sheet, protected, settings):
    value = [ENGINE, dataset_id, version_id, sheet, sorted(protected), settings.model_dump(), LIMITS]
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[:32]


def load_existing(dataset_id, version_id, sheet, analysis_id):
    scope, folder, _, selected, policy = context(dataset_id, version_id, sheet)
    if not re.fullmatch(r"[0-9a-f]{32}", analysis_id):
        raise DatasetError("This exploration was not found.", 404)
    path = folder / (analysis_id + ".json")
    analysis = read_json(path, "This exploration expired. Run the analysis again.")
    settings = Settings.model_validate(analysis["settings"])
    if identity(dataset_id, version_id, selected, policy, settings) != analysis_id:
        raise DatasetError("The worksheet or prediction protection changed. Run the analysis again.", 409)
    return scope, path, analysis, policy


def persist(path, analysis):
    encoded = json.dumps(analysis, ensure_ascii=False, allow_nan=False).encode("utf-8")
    if len(encoded) > CACHE_BYTES:
        raise DatasetError("This exploration is too large to save. Use fewer groups or chart values.", 413)
    path.parent.mkdir(exist_ok=True)
    write_json(path, analysis)
    others = sorted((item for item in path.parent.glob("*.json") if item != path),
                    key=lambda item: (item.stat().st_mtime_ns, item.name), reverse=True)
    for item in others[CACHE_COUNT - 1:]:
        item.unlink(missing_ok=True)


def compute(dataset_id, version_id, sheet, settings):
    with LOCK:
        scope, folder, info, selected, policy = context(dataset_id, version_id, sheet)
        aid = identity(dataset_id, version_id, selected, policy, settings)
        path = folder / (aid + ".json")
        if path.is_file():
            return read_json(path, "This exploration expired.")
        frame, profile = versions.payload(dataset_id, scope, version_id, settings.goal)
        explorer = Explorer(frame, profile, policy, settings, LIMITS)
        result = {"id": aid, "engine_version": ENGINE, "dataset_id": dataset_id,
                  "dataset_name": info["filename"], "sheet": selected, "version_id": version_id,
                  "created_at": versions.now(), "settings": settings.model_dump(), "limits": LIMITS,
                  "protected_columns": sorted(policy.intersection(frame.columns)), "rows": len(frame),
                  "columns": len(frame.columns), "column_names": list(frame.columns), "types": profile["type_counts"], "numerical": explorer.numerical,
                  "categorical": explorer.categorical, "identifiers": explorer.identifiers, "dates": explorer.dates,
                  "missing_records": int(frame.isna().any(axis=1).sum()), "issue_count": len(profile["issues"]),
                  "limitations": ["This is descriptive exploration of the selected worksheet version.",
                                  "Saved rules for future model preparation are not used."],
                  **overview(explorer)}
        persist(path, result)
        return result


def get(dataset_id, version_id, sheet, analysis_id):
    with LOCK:
        return load_existing(dataset_id, version_id, sheet, analysis_id)[2]


def add_chart(dataset_id, version_id, sheet, analysis_id, cfg: ChartConfig):
    with LOCK:
        scope, path, analysis, policy = load_existing(dataset_id, version_id, sheet, analysis_id)
        cid = chart_id(cfg)
        for chart in analysis["charts"]:
            if chart["id"] == cid:
                return chart
        settings = Settings.model_validate(analysis["settings"])
        frame, profile = versions.payload(dataset_id, scope, version_id, settings.goal)
        chart = Explorer(frame, profile, policy, settings, LIMITS).build(cfg)
        recommendations = {item["id"] for item in analysis["recommendations"]}
        if len(analysis["charts"]) >= LIMITS["charts"]:
            replace = next((i for i, old in enumerate(analysis["charts"]) if old["id"] not in recommendations), None)
            if replace is None:
                raise DatasetError("This exploration reached its chart limit. Increase the configured limit to add custom charts.", 409)
            analysis["charts"].pop(replace)
        analysis["charts"].append(chart)
        persist(path, analysis)
        return chart


def chart(dataset_id, version_id, sheet, analysis_id, chart_id):
    with LOCK:
        result = get(dataset_id, version_id, sheet, analysis_id)
        if re.fullmatch(r"[0-9a-f]{24}", chart_id):
            for item in result["charts"]:
                if item["id"] == chart_id:
                    return item
        raise DatasetError("This chart is no longer saved. Create the chart again.", 404)


def download(dataset_id, version_id, sheet, analysis_id, chart_id, kind):
    # Matplotlib renders under the same process lock because its configuration is global.
    with LOCK:
        result = export(chart(dataset_id, version_id, sheet, analysis_id, chart_id), kind)
        if len(result) > 5_000_000:
            raise DatasetError("The rendered chart is too large to download.", 413)
        return result

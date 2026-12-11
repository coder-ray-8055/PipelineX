"""Cloneable composite sklearn pipeline and measured feature preview reporting."""
import numpy as np
from scipy import sparse
from sklearn.pipeline import Pipeline

from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.data_intelligence.profiler import scalar
from backend.engines.preprocessing.pipeline import build_pipeline
from backend.schemas.preprocessing import FeatureRule
from .derivation import RawFeatures, definitions
from .selection import FilterFeatures, ReduceFeatures


def build_feature_pipeline(spec):
    """Rebuild entirely unfitted for each future cross-validation training fold."""
    plan = spec["preparation"]
    options = spec["options"]
    columns = spec["columns"]
    operations = options["transformations"]
    excluded = set(options["excluded"])
    rules = [rule for rule in plan["features"] if rule["column"] not in excluded]
    retained = [rule["column"] for rule in rules]
    blocked = {plan["target"], plan["group_column"]}
    items = definitions(columns, operations)
    if any(source not in columns or source in blocked for item in items for source in item["sources"]):
        raise DatasetError("Choose existing input columns. The answer and grouping columns cannot be used to generate inputs.")
    if not rules and not items:
        raise DatasetError("Keep at least one input or add a transformation.")
    for item in items:
        kind = "category" if item["config"]["method"] == "bin" else "numeric"
        for name in item["names"]:
            rules.append(FeatureRule(column=name, kind=kind).model_dump())
    stages = [("derive", RawFeatures(columns, retained, operations, options["allow_risky"], spec.get("protected_columns", ()))),
              ("prepare", build_pipeline(rules, plan["allow_high_cardinality"])),
              ("select", FilterFeatures(options["selection"], plan["task"], plan["seed"]))]
    if options["pca"] is not None:
        stages.append(("reduce", ReduceFeatures(options["pca"])))
    return Pipeline(stages)


def preview_rows(matrix, rows, names):
    window = matrix[:8, :20]
    if sparse.issparse(window):
        window = window.toarray()
    return {"records": [int(i) + 1 for i in rows[:8]], "columns": names[:20],
            "rows": [[scalar(value) for value in row] for row in window]}


def run(spec, train, y, test, before_count):
    pipeline = build_feature_pipeline(spec)
    try:
        a = pipeline.fit_transform(train, y)
        b = pipeline.transform(test)
    except DatasetError:
        raise
    except (ValueError, OverflowError, FloatingPointError, np.linalg.LinAlgError):
        raise DatasetError("These inputs could not be transformed. Review missing values, answer categories and extreme numbers.") from None
    if any(not np.isfinite(matrix.data if sparse.issparse(matrix) else matrix).all() for matrix in (a, b)):
        raise DatasetError("Some transformed values were not finite. Review fills, scale and extreme inputs.")
    raw = pipeline.named_steps["derive"]
    prep = pipeline.named_steps["prepare"].named_steps["prepare"]
    selection = pipeline.named_steps["select"]
    names = prep.get_feature_names_out().tolist()
    source_map = {name: [name] for name in raw.retained}
    operation_map = {}
    for index, item in enumerate(raw.definitions_):
        for name in item["names"]:
            source_map[name] = item["sources"]
            entry = {**item["config"], "training_missing": raw.missing_[name]}
            if index in raw.edges_:
                scale, edges = raw.edges_[index]
                entry["training_bin_edges"] = [float(value * scale) for value in edges]
            operation_map[name] = entry
    lineage = []
    for rule in prep.resolved_:
        column = rule["column"]
        group = prep.transformer_.output_indices_[rule["step"]]
        sources = [spec["source_lineage"][name] for name in source_map[column]]
        lineage.extend({"name": name, "derived_input": column, "original_columns": sources,
                        "method": operation_map.get(column), "preparation": rule}
                       for name in names[group])
    kept = selection.indices_.tolist()
    final_names = [names[index] for index in kept]
    pca_details = None
    if "reduce" in pipeline.named_steps:
        pca = pipeline.named_steps["reduce"].pca_
        ratios = pca.explained_variance_ratio_
        final_names = [f"Component {index + 1}" for index in range(pca.n_components_)]
        sources = sorted({name for index in kept for name in lineage[index]["original_columns"]})
        pca_details = {"components": [{"name": name, "explained_variance": float(pca.explained_variance_[i]),
                                       "share": float(ratios[i]), "cumulative": float(np.cumsum(ratios)[i])}
                                      for i, name in enumerate(final_names)],
                       "input_features": [names[index] for index in kept], "original_columns": sources}
    selected = set(kept)
    output = {"before_count": before_count, "prepared_count": len(names), "selected_count": len(kept),
              "final_count": len(final_names), "lineage": lineage,
              "selection": [{"name": name, "kept": i in selected, "reason": selection.removed_.get(i, "Retained"),
                             "score": selection.scores_.get(i),
                             "method": selection.score_method_ if i in selection.scores_ else None}
                            for i, name in enumerate(names)],
              "correlations": [{"kept": names[item["kept"]], "removed": names[item["removed"]], "value": item["value"]}
                               for item in selection.correlations_],
              "pca": pca_details, "warnings": [*raw.warnings_,
                "Scores describe associations in training. They do not measure performance on new data.",
                "Invalid derived values become missing and use preparation fills learned from training."],
              "train_preview": preview_rows(a, train.index, final_names),
              "test_preview": preview_rows(b, test.index, final_names)}
    if pca_details:
        output["warnings"].append("Components mix selected inputs. They are harder to interpret than individual features.")
    return output, pipeline



"""Verified SHAP explanations for the fitted estimator's prepared inputs."""
from collections import defaultdict

import numpy as np
from scipy.sparse import issparse
import shap
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.linear_model import LogisticRegression, Ridge

from backend.engines.automl import fitted_lineage
from backend.engines.data_intelligence.loader import DatasetError

VERSION = 1
REFERENCE_ROWS = 64
GLOBAL_ROWS = 128
MAX_FEATURES = 512
MAX_CELLS = 100_000
MAX_CLASS_OUTPUT_CELLS = 2_000_000
DISPLAY_LIMIT = 20
RTOL = 1e-6
ATOL = {"probability": 1e-7, "log_odds": 1e-8, "decision_score": 1e-8, "target_units": 1e-7}


def sample(records, limit, seed):
    """Uniform sample without replacement; retain source order."""
    positions = np.random.default_rng(seed).choice(len(records), min(limit,len(records)), replace=False)
    return [records[i] for i in sorted(positions)]


def lineage(pipeline, source, recorded):
    fitted = fitted_lineage(pipeline,source)
    if fitted != recorded or not fitted or len(fitted) > MAX_FEATURES:
        raise DatasetError("The fitted input order no longer matches the saved lineage or exceeds 512 inputs.")
    stages = pipeline.named_steps
    if "reduce" in stages:
        pca = stages["reduce"].pca_
        return [{**item,"kind":"component","group":item["name"],
                 "loadings":pca.components_[i].tolist()} for i,item in enumerate(fitted)]
    raw = stages["derive"]
    derived = {name for definition in raw.definitions_ for name in definition["names"]}
    prep = stages["prepare"].named_steps["prepare"]
    names = prep.get_feature_names_out().tolist()
    columns = {}
    for rule in prep.resolved_:
        indices = prep.transformer_.output_indices_[rule["step"]]
        for name in names[indices]:
            columns[name] = rule
    result = []
    for item in fitted:
        rule = columns[item["name"]]
        column = rule["column"]
        kind = "derived" if column in derived else "encoded" if rule["kind"]=="category" else "original"
        result.append({**item,"kind":kind,"group":column})
    return result


def verified(values, bases, outputs, rows, columns, units):
    values,bases,outputs = map(lambda x:np.asarray(x,dtype=float),(values,bases,outputs))
    if (values.shape!=(rows,columns) or bases.shape!=(rows,) or outputs.shape!=(rows,)
            or not all(np.isfinite(x).all() for x in (values,bases,outputs))):
        raise DatasetError("SHAP returned invalid contributions or output dimensions.")
    with np.errstate(over="ignore",invalid="ignore"):
        reconstructed = bases+values.sum(axis=1)
    if not np.allclose(reconstructed,outputs,atol=ATOL[units],rtol=RTOL):
        raise DatasetError("The explanation did not reconstruct every fitted model output. No explanation was saved.")
    return values,bases,outputs,reconstructed


def contributions(model, reference, rows, selected, classes):
    """Explain one selected output and verify the corresponding model output."""
    dummy = isinstance(model,(DummyClassifier,DummyRegressor))
    if dummy and model.strategy not in {"most_frequent","prior","constant","mean","median","quantile"}:
        raise DatasetError("This randomized reference model has no supported local explanation.")
    probability = None
    if classes:
        if list(model.classes_)!=classes or selected not in classes:
            raise DatasetError("The selected class does not match the fitted class order.")
        index = classes.index(selected)
        probabilities = model.predict_proba(rows)
        if (probabilities.shape!=(rows.shape[0],len(classes)) or not np.isfinite(probabilities).all()
                or (probabilities<0).any() or (probabilities>1).any()
                or not np.allclose(probabilities.sum(axis=1),1,atol=1e-8,rtol=0)):
            raise DatasetError("The selected model returned invalid probabilities.")
        probability = probabilities[:,index]
    if dummy:
        outputs = probability if classes else model.predict(rows)
        base = model.predict_proba(reference[:1])[:,index] if classes else model.predict(reference[:1])
        units = "probability" if classes else "target_units"
        values,bases,outputs,reconstructed = verified(np.empty((rows.shape[0],0)),np.repeat(base,rows.shape[0]),
                                                      outputs,rows.shape[0],0,units)
        return "input_independent",units,probability,values,bases,outputs,reconstructed
    if isinstance(model,(Ridge,LogisticRegression)):
        explanation = shap.LinearExplainer(model,shap.maskers.Independent(reference))(rows)
        values,bases = explanation.values,explanation.base_values
        reference_mean = np.asarray(reference.mean(axis=0)).ravel()
        if isinstance(model,Ridge):
            units, outputs, weights = "target_units",model.predict(rows),model.coef_
        elif len(classes)==2:
            sign = 1 if index==1 else -1
            units, outputs, weights = "log_odds",sign*model.decision_function(rows),sign*model.coef_[0]
            values,bases = sign*values,sign*bases
        else:
            units, outputs, weights = "decision_score",model.decision_function(rows)[:,index],model.coef_[index]
            if values.shape != (*rows.shape,len(classes)) or bases.shape != (rows.shape[0],len(classes)):
                raise DatasetError("SHAP returned an unexpected multiclass linear output shape.")
            values,bases = values[:,:,index],bases[:,index]
        dense_rows = rows.toarray() if issparse(rows) else rows
        if not np.allclose(values,(dense_rows-reference_mean)*weights,atol=ATOL[units],rtol=RTOL):
            raise DatasetError("Linear SHAP disagreed with the independent coefficient calculation.")
        method = "linear_shap"
    elif isinstance(model,(RandomForestRegressor,RandomForestClassifier)):
        dense_reference = reference.toarray() if issparse(reference) else reference
        dense_rows = rows.toarray() if issparse(rows) else rows
        units = "probability" if classes else "target_units"
        explanation = shap.TreeExplainer(model,data=dense_reference,feature_perturbation="interventional",
                                         model_output="probability" if classes else "raw")(dense_rows)
        values,bases = explanation.values,explanation.base_values
        outputs = probability if classes else model.predict(rows)
        if classes:
            if values.shape != (*rows.shape,len(classes)) or bases.shape != (rows.shape[0],len(classes)):
                raise DatasetError("Tree SHAP could not verify the selected class probability for this model.")
            values,bases = values[:,:,index],bases[:,index]
        method = "tree_shap"
    else:
        raise DatasetError("This estimator does not have a supported explanation method.")
    values,bases,outputs,reconstructed = verified(values,bases,outputs,rows.shape[0],rows.shape[1],units)
    return method,units,probability,values,bases,outputs,reconstructed


def aggregate(values, features, local):
    groups = defaultdict(list)
    for index,feature in enumerate(features):
        groups[feature["group"]].append(index)
    rows = []
    for name,indices in groups.items():
        grouped = values[:,indices].sum(axis=1)
        sources = list(dict.fromkeys(col for i in indices for col in features[i]["original_columns"]))
        rows.append({"name":name,"kind":features[indices[0]]["kind"],"original_columns":sources,
                     "value":float(grouped[0] if local else np.abs(grouped).mean())})
    ordered = sorted(rows,key=lambda row:(-abs(row["value"]),row["name"]))
    leading = ordered[:DISPLAY_LIMIT]
    other = sum(row["value"] for row in ordered[DISPLAY_LIMIT:]) if local and len(rows)>DISPLAY_LIMIT else None
    return ordered,leading,other


def explain(pipeline, reference, rows, source, recorded, selected, classes, local):
    prep = pipeline.named_steps["prepare"].named_steps["prepare"]
    width = len(prep.get_feature_names_out())
    if (len(reference)+len(rows))*width>MAX_CELLS:
        raise DatasetError("The intermediate prepared inputs exceed the explanation matrix limit.",413)
    if (len(rows)*len(recorded)*max(1,len(classes))>MAX_CLASS_OUTPUT_CELLS):
        raise DatasetError("The intermediate class outputs exceed the explanation size limit.",413)
    features = lineage(pipeline,source,recorded)
    transform = pipeline[:-1]
    background, prepared = transform.transform(reference),transform.transform(rows)
    if (background.shape!=(len(reference),len(features)) or prepared.shape!=(len(rows),len(features))
            or (len(reference)+len(rows))*len(features)>MAX_CELLS
            or any(not np.isfinite(x.data if issparse(x) else x).all() for x in (background,prepared))):
        raise DatasetError("The prepared explanation matrix is incompatible, non-finite, or exceeds its size limit.")
    model = pipeline.named_steps["model"]
    if not isinstance(model,(DummyClassifier,DummyRegressor)) and model.n_features_in_ != len(features):
        raise DatasetError("The fitted estimator expects a different number of inputs.")
    method,units,probability,values,bases,outputs,reconstructed = contributions(model,background,prepared,selected,classes)
    if method == "input_independent":
        features = []
    groups,leading,other = aggregate(values,features,local)
    exact = [{**item,"value":float(values[0,i] if local else np.abs(values[:,i]).mean())}
             for i,item in enumerate(features)]
    return {"method":method,"units":units,"grouped":groups,"leading":leading,"other":other,"transformed":exact,
            "reference_output":float(bases[0]),"model_output":float(outputs[0]) if local else None,
            "reconstructed":float(reconstructed[0]) if local else None,
            "probability":float(probability[0]) if probability is not None and local else None,
            "max_additivity_error":float(np.max(np.abs(reconstructed-outputs)))}

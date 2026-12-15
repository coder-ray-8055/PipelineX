"""Predict-only evaluation and full-partition metric calculations."""
import numpy as np
from sklearn.metrics import (average_precision_score, confusion_matrix, precision_recall_curve,
                             roc_auc_score, roc_curve)

from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.preprocessing.categories import category_name

MAX_RECORDS = 10_000
MAX_CLASSES = 100
MAX_PROBABILITIES = 500_000
MAX_SCATTER = 1_000
MAX_CURVE = 500


def sample_indices(size, limit):
    return np.linspace(0, size - 1, min(size, limit), dtype=int)


def ratio(numerator, denominator):
    return float(numerator / denominator) if denominator else None


def classification(actual, predicted, classes, positive, probabilities):
    if not 2 <= len(classes) <= MAX_CLASSES or len(classes) != len(set(classes)):
        raise DatasetError("The model's saved answer categories are invalid.")
    if not set(actual) | set(predicted) <= set(classes):
        raise DatasetError("The held-out set or model contains an answer category absent from the fitted model.")
    if len(classes) == 2 and positive not in classes:
        raise DatasetError("Confirm which answer category is the positive class.")
    matrix = confusion_matrix(actual, predicted, labels=classes)
    per_class = []
    for i, label in enumerate(classes):
        tp, support, predicted_count = matrix[i,i], matrix[i].sum(), matrix[:,i].sum()
        per_class.append({"label": label, "name": category_name(label), "support": int(support),
                          "precision": ratio(tp, predicted_count), "recall": ratio(tp, support),
                          "f1": ratio(2 * tp, support + predicted_count)})
    averages = {}
    for metric in ("precision","recall","f1"):
        defined = [row for row in per_class if row[metric] is not None]
        averages["macro_" + metric] = ratio(sum(row[metric] for row in defined), len(defined))
        averages["weighted_" + metric] = ratio(sum(row[metric] * row["support"] for row in defined),
                                                sum(row["support"] for row in defined))
    metrics = {"accuracy": float(np.trace(matrix) / len(actual)),
               "balanced_accuracy": averages["macro_recall"], **averages,
               "log_loss": None, "roc_auc": None, "average_precision": None}
    warnings = []
    complete = all(row["support"] for row in per_class)
    if not complete:
        warnings.append("Some model categories are absent from the held-out records. Balanced accuracy covers observed categories only.")
    if any(row[key] is None for row in per_class for key in ("precision","recall","f1")):
        warnings.append("Undefined class metrics appear as unavailable. Macro and weighted averages exclude undefined values.")
    curves = []
    if probabilities is None:
        warnings.append("Probability diagnostics are unavailable for this model or exceed the probability size limit.")
    else:
        p = np.asarray(probabilities, dtype=float)
        if (p.shape != (len(actual),len(classes)) or not np.isfinite(p).all() or (p < 0).any()
                or (p > 1).any() or not np.allclose(p.sum(axis=1),1,atol=1e-8,rtol=0)):
            raise DatasetError("The fitted model returned invalid probabilities. No evaluation was published.")
        index = {label:i for i,label in enumerate(classes)}
        actual_indices = [index[label] for label in actual]
        metrics["log_loss"] = float(-np.log(np.clip(p[np.arange(len(actual)), actual_indices],
                                                    np.finfo(float).eps,1)).mean())
        for label in ([positive] if len(classes)==2 else classes):
            target = np.asarray(actual) == label
            if not target.any() or target.all():
                warnings.append(f"{category_name(label)} needs both positive and negative examples for probability curves.")
                continue
            values = p[:,index[label]]
            fpr,tpr,_ = roc_curve(target,values)
            precision,recall,_ = precision_recall_curve(target,values)
            axes = {}
            for name,x,y in (("roc",fpr,tpr),("pr",recall,precision)):
                sampled = sample_indices(len(x), MAX_CURVE)
                axes[name] = {"points": [{"x":float(x[i]),"y":float(y[i])} for i in sampled],
                              "sampled": len(sampled) < len(x)}
            curves.append({"label":label,"name":category_name(label), **axes,
                           "roc_auc":float(roc_auc_score(target,values)),
                           "average_precision":float(average_precision_score(target,values))})
        if curves and (complete or len(classes)==2):
            for key in ("roc_auc","average_precision"):
                metrics[key] = float(np.mean([curve[key] for curve in curves]))
    return {"metrics":metrics,"per_class":per_class,"confusion":matrix.tolist(),"curves":curves,
            "coverage_complete":complete,"warnings":warnings}


def histogram(values):
    scale = max(float(np.abs(values).max()),1.0)
    normalized = values / scale
    if normalized.min() == normalized.max():
        return [{"from":float(values.min()),"to":float(values.max()),"count":len(values)}]
    count, edges = np.histogram(normalized,bins=min(24,max(1,int(np.sqrt(len(values))))))
    edges *= scale
    return [{"from":float(edges[i]),"to":float(edges[i+1]),"count":int(n)} for i,n in enumerate(count)]


def regression(actual, predicted):
    actual, predicted = np.asarray(actual,dtype=float), np.asarray(predicted,dtype=float)
    with np.errstate(over="ignore", invalid="ignore"):
        residual = actual - predicted
        absolute = np.abs(residual)
        if not np.isfinite(residual).all():
            raise DatasetError("Some held-out numbers or prediction errors are not finite. No records were removed.")
        scale = float(max(absolute.max(), 1))
        normalized = residual / scale
        rmse = float(np.sqrt(np.mean(normalized**2)) * scale)
        mse = float(np.float64(rmse) ** 2)
        mean = float(normalized.mean() * scale)
        std = float(normalized.std() * scale)
        target_scale = max(float(np.abs(actual).max()), 1)
        centered = actual / target_scale
        spread = np.mean((centered-centered.mean())**2)
        r2 = float(1 - (rmse / target_scale)**2 / spread) if len(actual)>1 and spread and np.ptp(centered)>0 else None
    if not np.isfinite([mse,rmse,mean,std]).all() or (r2 is not None and not np.isfinite(r2)):
        raise DatasetError("Some evaluation statistics exceed the supported numerical range.")
    metrics = {"mae":float((absolute/scale).mean()*scale),"mse":mse,"rmse":rmse,"r2":r2,
               "median_absolute_error":float(np.median(absolute/scale)*scale)}
    sample = sample_indices(len(actual),MAX_SCATTER)
    return {"metrics":metrics,"residual_statistics":{"mean":mean,"stddev":std,"min":float(residual.min()),
              "max":float(residual.max())},"scatter":[{"actual":float(actual[i]),"predicted":float(predicted[i]),
              "residual":float(residual[i])} for i in sample],"scatter_sampled":len(sample)<len(actual),
            "residual_distribution":histogram(residual),"error_distribution":histogram(absolute),
            "warnings":[] if r2 is not None else ["R² is unavailable for a constant answer or fewer than two records."]}


def evaluate(pipeline, frame, actual, task, classes, positive):
    if not 1 <= len(frame) <= MAX_RECORDS:
        raise DatasetError("Evaluation requires between 1 and 10,000 held-out records.",413)
    predicted = np.asarray(pipeline.predict(frame))
    if predicted.shape != (len(frame),):
        raise DatasetError("The saved model did not return one prediction per held-out record.")
    probabilities = None
    if task == "classification":
        if list(pipeline.classes_) != classes:
            raise DatasetError("The fitted class ordering differs from the saved model manifest.",409)
        if hasattr(pipeline,"predict_proba") and len(frame)*len(classes) <= MAX_PROBABILITIES:
            probabilities = pipeline.predict_proba(frame)
        result = classification(actual,predicted,classes,positive,probabilities)
    else:
        result = regression(actual,predicted)
    result["predictions"] = [{"record": int(record)+1, "actual": actual[i].item(), "predicted": predicted[i].item(),
                              **({"probabilities": probabilities[i].tolist()} if probabilities is not None else {})}
                             for i, record in enumerate(frame.index)]
    return result

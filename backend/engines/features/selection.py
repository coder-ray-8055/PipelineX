"""Resource-bounded selection and optional dimensionality reduction."""
from functools import partial
import warnings

import numpy as np
from scipy import sparse
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.decomposition import PCA
from sklearn.ensemble import ExtraTreesClassifier, ExtraTreesRegressor
from sklearn.feature_selection import (SelectKBest, VarianceThreshold, f_classif, f_regression,
                                       mutual_info_classif, mutual_info_regression, SelectFromModel)

from backend.engines.data_intelligence.loader import DatasetError

MAX_DENSE_CELLS = 2_000_000
MAX_CORRELATION_COLUMNS = 256


def dense(matrix):
    if matrix.shape[0] * matrix.shape[1] > MAX_DENSE_CELLS:
        raise DatasetError("This step needs a smaller numeric table. Reduce category flags or the number of inputs first.", 413)
    array = matrix.toarray() if sparse.issparse(matrix) else np.asarray(matrix)
    if not np.isfinite(array).all():
        raise DatasetError("This step needs finite numbers. Choose missing-value fills in preparation before using it.")
    return array


class FilterFeatures(TransformerMixin, BaseEstimator):
    def __init__(self, settings, task, seed):
        self.settings = settings
        self.task = task
        self.seed = seed

    def fit(self, X, y=None):
        cfg = self.settings
        if (cfg["method"] == "none") != (cfg["count"] is None):
            raise DatasetError("Choose a scoring method and feature count together.")
        try:
            finite = np.isfinite(X.data if sparse.issparse(X) else X).all()
        except TypeError:
            finite = False
        if not finite:
            raise DatasetError("Choose missing-value fills so all prepared inputs are finite.")
        keep = np.arange(X.shape[1])
        self.removed_ = {}
        self.correlations_ = []
        self.scores_ = {}
        self.score_method_ = None
        if cfg["variance"] is not None:
            try:
                fitted = VarianceThreshold(threshold=cfg["variance"]).fit(X)
            except ValueError:
                raise DatasetError("The variation threshold would remove every input. Lower it or turn it off.") from None
            chosen = fitted.get_support()
            self.removed_.update({int(i): "Variation at or below the chosen threshold" for i in keep[~chosen]})
            keep = keep[chosen]
        if cfg["correlation"] is not None:
            if len(keep) > MAX_CORRELATION_COLUMNS:
                raise DatasetError("Correlation filtering supports at most 256 prepared inputs. Reduce the initial width.", 413)
            matrix = dense(X[:, keep])
            scaled = matrix / np.maximum(np.max(np.abs(matrix), axis=0), 1e-300)
            with np.errstate(invalid="ignore", divide="ignore"):
                corr = np.atleast_2d(np.corrcoef(scaled, rowvar=False)) if len(keep) > 1 else np.ones((1,1))
            accepted = []
            for j, index in enumerate(keep):
                match = next((i for i in accepted if np.isfinite(corr[i,j]) and abs(corr[i,j]) >= cfg["correlation"]), None)
                if match is None:
                    accepted.append(j)
                else:
                    self.removed_[int(index)] = "Redundant with an earlier input"
                    self.correlations_.append({"kept": int(keep[match]), "removed": int(index), "value": float(corr[match,j])})
            keep = keep[accepted]
        if cfg["method"] != "none":
            if cfg["count"] > len(keep):
                raise DatasetError(f"Only {len(keep)} inputs remain before scoring. Lower the requested count.")
            if y is None or len(y) < 4 or len(set(y)) < 2:
                raise DatasetError("Scoring needs at least four training records and varying answers.")
            classification = self.task == "classification"
            if classification and min(np.unique(y, return_counts=True)[1]) < 2:
                raise DatasetError("Scoring needs at least two training records per answer category.")
            work = dense(X[:, keep])
            if cfg["method"] == "model":
                estimator = ExtraTreesClassifier if classification else ExtraTreesRegressor
                selector = SelectFromModel(estimator(n_estimators=24, max_depth=5, random_state=self.seed, n_jobs=1),
                                           threshold=-np.inf, max_features=cfg["count"]).fit(work, y)
                scores = selector.estimator_.feature_importances_
                self.score_method_ = "extra_trees_importance"
            else:
                score = f_classif if classification else f_regression
                self.score_method_ = "anova_f" if classification else "regression_f"
                if cfg["method"] == "mutual_info":
                    discrete = np.asarray([len(np.unique(col)) <= 2 for col in work.T])
                    score = partial(mutual_info_classif if classification else mutual_info_regression,
                                    discrete_features=discrete, random_state=self.seed, n_neighbors=min(3, len(y)-1))
                    self.score_method_ = "mutual_information"
                with warnings.catch_warnings():
                    warnings.filterwarnings("ignore", message=r"Features .* are constant.")
                    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
                        selector = SelectKBest(score_func=score, k=cfg["count"]).fit(work, y)
                scores = selector.scores_
            support = selector.get_support()
            self.scores_ = {int(i): float(value) if np.isfinite(value) else None for i,value in zip(keep,scores)}
            self.removed_.update({int(i): "Below the chosen score cutoff" for i in keep[~support]})
            keep = keep[support]
        if not len(keep):
            raise DatasetError("This selection removed every input. Loosen the settings.")
        self.indices_ = keep
        return self

    def transform(self, X):
        return X[:, self.indices_]


class ReduceFeatures(TransformerMixin, BaseEstimator):
    def __init__(self, settings):
        self.settings = settings

    def fit(self, X, y=None):
        array = dense(X)
        cfg = self.settings
        if (cfg["components"] is None) == (cfg["variance"] is None):
            raise DatasetError("Choose either a component count or an explained-variation share for PCA.")
        count = cfg["components"]
        if len(array) < 2 or array.shape[1] < 2 or (count is not None and count > min(array.shape)):
            raise DatasetError("PCA needs at least two inputs and training rows, with a compatible component count.")
        if not np.any(array != array[0]):
            raise DatasetError("PCA needs some variation in the selected training inputs.")
        try:
            self.pca_ = PCA(n_components=count if count is not None else cfg["variance"], svd_solver="full").fit(array)
        except (ValueError, np.linalg.LinAlgError):
            raise DatasetError("PCA could not fit these inputs. Try scaling or reducing the number of inputs.") from None
        if not (np.isfinite(self.pca_.explained_variance_ratio_).all() and np.isfinite(self.pca_.explained_variance_).all()):
            raise DatasetError("PCA could not measure finite variation. Use scaling or exclude extreme inputs.")
        return self

    def transform(self, X):
        return self.pca_.transform(dense(X))



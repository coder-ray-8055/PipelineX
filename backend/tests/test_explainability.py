import numpy as np
import pandas as pd
import pytest
from scipy.sparse import csr_matrix
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.linear_model import LogisticRegression, Ridge

from backend.engines import explainability as explain
from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.automl import composite, fitted_lineage
from backend.schemas.feature_engineering import FeatureOptions
from backend.schemas.preprocessing import PreparationPlan


def test_ridge_sparse_and_coefficient_formula():
    x = np.array([[0.,0.],[1.,3.],[3.,2.],[4.,7.]])
    model = Ridge().fit(x,2*x[:,0]+5*x[:,1]+7)
    result = explain.contributions(model,csr_matrix(x[:2]),csr_matrix(x[2:]),None,[])
    method,units,_,values,base,actual,reconstructed = result
    assert (method,units)==("linear_shap","target_units")
    np.testing.assert_allclose(values,(x[2:]-x[:2].mean(axis=0))*model.coef_)
    np.testing.assert_allclose(base,model.predict(x[:2]).mean())
    np.testing.assert_allclose(actual,reconstructed)


def test_binary_orientation_and_multiclass_scores():
    x = np.arange(30.).reshape(15,2)
    binary = LogisticRegression().fit(x,np.arange(15)%2)
    a = explain.contributions(binary,x[:5],x[5:10],0,[0,1])
    b = explain.contributions(binary,x[:5],x[5:10],1,[0,1])
    assert a[1]==b[1]=="log_odds"
    np.testing.assert_allclose(a[3],-b[3])
    np.testing.assert_allclose(a[5],-binary.decision_function(x[5:10]))
    np.testing.assert_allclose(a[2],binary.predict_proba(x[5:10])[:,0])
    multi = LogisticRegression().fit(x,np.arange(15)%3)
    result = explain.contributions(multi,x[:5],x[5:10],1,[0,1,2])
    assert result[1]=="decision_score"
    np.testing.assert_allclose(result[5],multi.decision_function(x[5:10])[:,1])
    np.testing.assert_allclose(result[5],result[6])


@pytest.mark.parametrize("classifier",[False,True])
def test_forest_shap_matches_enumerated_two_feature_coalitions(classifier):
    x = np.array([[0.,0.],[0.,1.],[1.,0.],[1.,1.]])
    model = RandomForestClassifier(n_estimators=3,max_depth=2,bootstrap=False,random_state=2) if classifier else (
        RandomForestRegressor(n_estimators=3,max_depth=2,bootstrap=False,random_state=2))
    model.fit(x,[0,0,0,1] if classifier else [0,1,1,4])
    fn = (lambda data:model.predict_proba(data)[:,1]) if classifier else model.predict
    reference, row = x[:3], x[3:]
    empty = fn(reference).mean()
    only_x = fn(np.column_stack([np.ones(3),reference[:,1]])).mean()
    only_y = fn(np.column_stack([reference[:,0],np.ones(3)])).mean()
    full = fn(row)[0]
    expected = [(only_x-empty+full-only_y)/2,(only_y-empty+full-only_x)/2]
    method,units,_,values,base,actual,reconstructed = explain.contributions(
        model,reference,row,1 if classifier else None,[0,1] if classifier else [])
    assert method=="tree_shap" and units==("probability" if classifier else "target_units")
    assert values[0].tolist()==pytest.approx(expected)
    assert base[0]==pytest.approx(empty)
    assert reconstructed[0]==pytest.approx(actual[0])


def test_grouping_cancels_before_global_absolute_average_and_sums_other():
    feature = lambda name,group:{"name":name,"group":group,"kind":"encoded","original_columns":[group]}
    features = [feature("a","city"),feature("b","city"),*[feature(str(i),str(i)) for i in range(21)]]
    values = np.array([[3.,-3.,*range(1,22)],[-4.,4.,*range(1,22)]])
    global_rows,_,_ = explain.aggregate(values,features,False)
    assert next(row["value"] for row in global_rows if row["name"]=="city")==0
    _,leading,other = explain.aggregate(values[:1],features,True)
    assert len(leading)==20 and sum(row["value"] for row in leading)+other==values[0].sum()


def test_dummy_reference_and_invalid_math():
    x = np.arange(12.).reshape(6,2)
    for model,selected,classes in [(DummyRegressor(),None,[]),(DummyClassifier(strategy="prior"),1,[0,1])]:
        model.fit(x,[0,0,0,0,1,1])
        result = explain.contributions(model,x[:3],x[3:],selected,classes)
        assert result[0]=="input_independent" and result[3].shape==(3,0)
        np.testing.assert_array_equal(result[4],result[5])
    model = DummyClassifier(strategy="stratified").fit(x,[0,0,0,0,1,1])
    with pytest.raises(DatasetError,match="randomized"):
        explain.contributions(model,x[:3],x[3:],1,[0,1])
    with pytest.raises(DatasetError,match="invalid"):
        explain.verified([[np.nan]],[0],[0],1,1,"probability")
    with pytest.raises(DatasetError,match="reconstruct"):
        explain.verified([[1]],[0],[0],1,1,"probability")
    assert explain.sample(list(range(100)),64,42)==explain.sample(list(range(100)),64,42)


@pytest.mark.parametrize("pca",[False,True])
def test_fitted_lineage_for_encoding_interactions_selection_and_components(pca):
    x = np.arange(36.)
    frame = pd.DataFrame({"x":x,"z":np.sin(x),"city":np.where(x%3,"a","b"),"constant":1.})
    y = np.sqrt(x+1) + np.cos(x*2)
    plan = PreparationPlan(task="regression",target="answer",confirmed=True,features=[
        {"column":"x"},{"column":"z"},{"column":"city","kind":"category"},{"column":"constant"}])
    source = {"preparation":plan.model_dump(),"columns":list(frame),"protected_columns":[],
              "source_lineage":{name:name for name in frame}}
    source["engineering"] = {**source,"options":FeatureOptions.model_validate({
        "transformations":[{"method":"multiply","column":"x","other":"z"}],
        "selection":{"variance":0},"pca":{"components":2} if pca else None}).model_dump()}
    model = composite(source,Ridge()).fit(frame,y)
    recorded = fitted_lineage(model,source)
    result = explain.explain(model,frame.iloc[:20],frame.iloc[20:21],source,recorded,None,[],True)
    assert result["reconstructed"]==pytest.approx(model.predict(frame.iloc[20:21])[0])
    assert not any(row["name"]=="constant" for row in result["transformed"])
    if pca:
        assert [row["kind"] for row in result["transformed"]]==["component","component"]
        for row in result["transformed"]:
            assert len(row["loadings"])==len(row["input_features"])
    else:
        interaction = next(row for row in result["grouped"] if row["original_columns"]==["x","z"])
        assert interaction["kind"]=="derived"
        assert sum(row["name"]=="city" for row in result["grouped"])==1
        assert sum(row["kind"]=="encoded" for row in result["transformed"])==2
    with pytest.raises(DatasetError,match="input order"):
        explain.explain(model,frame.iloc[:20],frame.iloc[20:21],source,list(reversed(recorded)),None,[],True)

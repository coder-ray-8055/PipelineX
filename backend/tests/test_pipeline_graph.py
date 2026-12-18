import pytest

from backend.engines.data_intelligence.loader import DatasetError
from backend.pipeline import graph


def definition():
    return {"sheet":None,"version_id":"v","nodes":[
        {"id":"source","stage":"source","config":{}},{"id":"prepare","stage":"prepare","config":{}},
        {"id":"model","stage":"compare","config":{}},{"id":"explore","stage":"explore","config":{}}],
        "edges":[{"source":"source","target":"prepare"},{"source":"prepare","target":"model"},
                 {"source":"source","target":"explore"}]}


def test_order_dependencies_and_layout_only_edits():
    spec = definition()
    _,parents,order,errors,original = graph.inspect(spec)
    assert not errors
    assert order == ["source","explore","prepare","model"]
    assert graph.selected_order(order,parents,["model"])==["source","prepare","model"]
    spec["nodes"][1]["x"] = 75
    assert graph.inspect(spec)[-1]==original
    spec["nodes"][1]["config"]["seed"] = 11
    latest = graph.inspect(spec)[-1]
    assert {key for key in latest if latest[key]!=original[key]}=={"prepare","model"}


def test_cycle_and_incompatible_ports():
    spec = definition()
    spec["edges"].append({"source":"model","target":"prepare"})
    with pytest.raises(DatasetError,match="cycle"):
        graph.inspect(spec)
    spec["edges"].pop()
    spec["edges"][1]["source"] = "explore"
    assert "model" in graph.inspect(spec)[3]

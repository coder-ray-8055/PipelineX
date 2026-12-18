"""Server-owned ports and deterministic workflow ordering."""
from heapq import heapify, heappop, heappush

from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.evaluation_identity import identity

PORTS = {
    "source": ((), ()),
    "profile": (("worksheet",), ()),
    "clean": (("worksheet",), ()),
    "explore": (("worksheet",), ()),
    "prepare": (("worksheet",), ()),
    "engineer": (("prepare",), ()),
    "compare": (("prepare",), ("engineer",)),
    "optimize": (("compare",), ()),
    "model": ((), ("compare", "optimize")),
    "evaluate": (("model",), ()),
    "explain": (("model",), ()),
    "predict": (("model",), ()),
    "export": (("model",), ()),
}


def port(stage):
    return "worksheet" if stage in {"source", "clean"} else stage


def inspect(definition):
    nodes = {item["id"]: item for item in definition["nodes"]}
    if len(nodes) != len(definition["nodes"]) or sum(n["stage"] == "source" for n in nodes.values()) != 1:
        raise DatasetError("Use distinct stage IDs and exactly one worksheet source.")
    parents = {key: [] for key in nodes}
    children = {key: [] for key in nodes}
    for edge in definition["edges"]:
        a, b = edge["source"], edge["target"]
        if a not in nodes or b not in nodes or a in parents[b]:
            raise DatasetError("Connect two existing stages once.")
        parents[b].append(a)
        children[a].append(b)
    degree = {key: len(values) for key, values in parents.items()}
    ready = [key for key, count in degree.items() if count == 0]
    heapify(ready)
    order = []
    while ready:
        key = heappop(ready)
        order.append(key)
        for child in children[key]:
            degree[child] -= 1
            if degree[child] == 0:
                heappush(ready, child)
    if len(order) != len(nodes):
        raise DatasetError("Connections cannot form a cycle.")
    errors = {}
    fingerprints = {}
    for key in order:
        node = nodes[key]
        required, optional = PORTS[node["stage"]]
        kinds = [port(nodes[parent]["stage"]) for parent in parents[key]]
        if (len(kinds) != len(set(kinds)) or not set(required) <= set(kinds)
                or not set(kinds) <= set(required + optional)
                or (node["stage"] == "model" and len(kinds) != 1)):
            errors[key] = "Connect the required compatible inputs once."
        fingerprints[key] = identity({"node": {k:v for k,v in node.items() if k not in {"x","y"}},
            "parents": [fingerprints[parent] for parent in sorted(parents[key])],
            "worksheet": [definition["sheet"],definition["version_id"]]})
    return nodes, parents, order, errors, fingerprints


def selected_order(order, parents, targets):
    if not targets:
        return order
    chosen = set()
    pending = list(targets)
    while pending:
        key = pending.pop()
        if key not in parents:
            raise DatasetError("Select a stage from this workflow.")
        if key not in chosen:
            chosen.add(key)
            pending.extend(parents[key])
    return [key for key in order if key in chosen]

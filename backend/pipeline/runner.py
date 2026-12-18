"""Execution preview, artifact verification and immutable attempt inputs."""
from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.evaluation_identity import identity
from . import graph, registry


def preview(dataset, pipeline, targets):
    definition = pipeline["definition"]
    nodes,parents,order,errors,fingerprints = graph.inspect(definition)
    plan = graph.selected_order(order,parents,targets)
    source = registry.worksheet(dataset,definition["sheet"],definition["version_id"])
    resolved = {}
    rows = []
    for key in plan:
        node = nodes[key]
        try:
            registry.validate(node,definition)
        except DatasetError as error:
            errors.setdefault(key,str(error))
        if node["stage"]=="source":
            resolved[key] = source
        elif node["skip"]:
            if node["stage"]=="clean" and parents[key] and parents[key][0] in resolved:
                resolved[key] = resolved[parents[key][0]]
        elif (node["artifact_id"] or node["stage"]=="model") and all(parent in resolved for parent in parents[key]):
            inputs = {graph.port(nodes[parent]["stage"]):resolved[parent] for parent in parents[key]}
            if key not in errors:
                try:
                    resolved[key],_ = registry.execute(dataset,definition,node,inputs)
                except DatasetError as error:
                    errors[key] = str(error)
        needs_fit = node["stage"] in registry.FITTING and not node["artifact_id"] and not node["skip"]
        action = ("skip" if node["skip"] else "reuse" if node["artifact_id"] or node["stage"] in
                  {"source","profile","model"} else "confirm" if node["stage"]=="evaluate" else "fit" if needs_fit else "run")
        rows.append({"node":key,"stage":node["stage"],"action":action,"error":errors.get(key)})
    snapshot = {"revision":pipeline["revision"],"definition":definition,"order":plan,
                "fingerprints":fingerprints,"source":source,"resolved_artifacts":resolved}
    return {"identity":identity(snapshot),"stages":rows,"snapshot":snapshot}


def input_refs(nodes, parents, states, key):
    inputs = {}
    for parent in parents[key]:
        state = states[parent]
        if state["status"] not in {"completed","skipped"}:
            raise DatasetError("Complete the connected stages before running this stage.",409)
        if state.get("artifact"):
            inputs[graph.port(nodes[parent]["stage"])] = state["artifact"]
    return inputs


def verified_inputs(dataset,snapshot,states,key):
    definition = snapshot["definition"]
    nodes,parents,order,_,_ = graph.inspect(definition)
    ancestors = graph.selected_order(order,parents,[key])[:-1]
    for parent in ancestors:
        state = states[parent]
        if state.get("artifact"):
            registry.verify(dataset,definition,nodes[parent],state["artifact"],input_refs(nodes,parents,states,parent))
    return nodes[key],input_refs(nodes,parents,states,key)


def operation_identity(dataset, snapshot, node, inputs):
    # Exclude editor details and workflow IDs so equivalent requests across tabs deduplicate.
    return identity({"dataset":dataset,"sheet":snapshot["definition"]["sheet"],"stage":node["stage"],
                     "settings":node["config"],"attached":node["artifact_id"],"inputs":inputs})

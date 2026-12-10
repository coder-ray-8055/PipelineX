"""Rank a small set of charts and generate evidence-backed observations."""
from backend.schemas.eda import ChartConfig

from .charts import ASSOCIATION, REQUIREMENTS, chart_id


def candidates(explorer):
    nums = explorer.numerical
    cats = [name for name in explorer.categorical if 2 <= explorer.roles[name]["unique"] <= explorer.limits["categories"]]
    safe = [name for name in nums if name not in explorer.protected
            and explorer.roles[name]["unique"] > 1
            and explorer.roles[name]["non_missing"] >= explorer.settings.min_pairs]
    chosen = []

    def add(kind, columns, reason):
        chosen.append((ChartConfig(kind=kind, columns=columns), reason))

    if explorer.profile["missing_cells"]:
        add("missing", [], "Some records have missing information.")
    if nums:
        add("histogram", nums[:1], "This column contains numbers, so you can see where its values collect.")
        if explorer.roles[nums[0]]["unique"] >= 4 and explorer.roles[nums[0]]["non_missing"] >= 8:
            add("box", nums[:1], "This column has enough values to inspect its middle spread and review unusual values.")
    if cats:
        add("bar", cats[:1], "This column has a manageable number of categories to compare.")
    if len(safe) >= 2 and explorer.limits["heatmap"] >= 2:
        add("heatmap", safe[:explorer.limits["heatmap"]], "These numerical columns have varying values and enough observations to check pairs.")
        add("scatter", safe[:2], "View how two numerical columns vary across the same records.")
    grouping = next(((cat, col) for cat in cats if cat not in explorer.protected for col in safe), None)
    if grouping:
        add("group", list(grouping), "Compare a numerical summary across the worksheet’s categories.")
    date = next((name for name in explorer.dates if explorer.roles[name]["non_missing"] >= 2), None)
    if date:
        if safe and date not in explorer.protected:
            add("time", [date, safe[0]], "Summarize numerical information across calendar periods.")
        else:
            add("time", [date], "Count records across calendar periods.")
    # Keep prediction workflows focused on individual columns and data coverage first.
    if explorer.settings.goal != "understand":
        priority = {"missing": 0, "histogram": 1, "bar": 2, "box": 3, "time": 4, "group": 5, "scatter": 6, "heatmap": 7}
        chosen.sort(key=lambda item: priority[item[0].kind])
    return chosen[:min(7, explorer.limits["charts"])]


def overview(explorer):
    charts, recommendations, insights = [], [], []

    def insight(chart, title, explanation, evidence, limitation, observations=None):
        insights.append({"id": chart["id"] + "-" + str(len(insights)), "title": title,
                         "explanation": explanation, "evidence": evidence, "columns": chart["config"]["columns"],
                         "chart_id": chart["id"], "observations": chart["observations"] if observations is None else observations,
                         "limitation": limitation})

    for cfg, reason in candidates(explorer):
        chart = explorer.build(cfg)
        if not chart["data"] or (cfg.kind == "heatmap" and not any(
                r["x"] != r["y"] and r["value"] is not None for r in chart["data"])):
            continue
        charts.append(chart)
        recommendations.append({"id": chart_id(cfg), "config": cfg.model_dump(), "reason": reason,
                                "required": REQUIREMENTS[cfg.kind], "limitations": chart["limitations"]})
        details = chart["details"]
        if cfg.kind == "missing" and details["affected_records"]:
            most = chart["data"][0]
            insight(chart, "Some information is missing",
                    f"{most['label']} has the highest displayed missing count.",
                    {"Affected records": details["affected_records"], "Missing in this column": most["value"]},
                    "The worksheet does not tell us why entries are missing.")
            insights[-1]["columns"] = [most["label"]]
        elif cfg.kind == "bar" and chart["observations"] >= 3:
            top = chart["data"][0]
            tied = sum(row["value"] == top["value"] for row in chart["data"] if not row["aggregate"]) > 1 or (
                details["least_common_count"] == top["value"] and details["distinct"] > 1)
            insight(chart, "One of the most common values" if tied else "Most common value", f"{top['label']} appears in {top['value']} records.",
                    {"Records": top["value"], "% of filled entries": round(top["percent"], 2)},
                    "Percentages exclude missing entries and describe this worksheet only.")
        elif cfg.kind == "histogram" and chart["observations"] >= 2:
            if details["min"] == details["max"]:
                insight(chart, "Every observed number is the same", "This column has no observed spread.",
                        {"Value": details["min"]}, "Missing entries are excluded.")
            else:
                insight(chart, "Observed range", "These are the smallest and largest values in this version.",
                        {"Smallest": details["min"], "Largest": details["max"], "Middle": details["median"]},
                        "Extreme values can widen this range.")
        elif cfg.kind == "box" and details["unusual"]:
            insight(chart, "Some values are far from the middle", "Review these values with the source spreadsheet.",
                    {"Flagged values": details["unusual"]}, "A flagged value may be correct.")
        elif cfg.kind == "scatter" and details["coefficient"] is not None and abs(details["coefficient"]) >= .8 and details["pairs"] >= 10:
            insight(chart, "A large observed relationship measure", chart["limitations"][-1],
                    {"Relationship measure": round(details["coefficient"], 3), "Complete pairs": details["pairs"]}, ASSOCIATION)

    return {"recommendations": recommendations, "insights": insights[:5], "charts": charts}



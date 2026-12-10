"""Render stored chart data using a noninteractive Matplotlib canvas."""
import io
import re
import warnings

from matplotlib import colormaps, rc_context
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
import numpy as np

from backend.engines.data_intelligence.loader import DatasetError


def clean(value, limit=115):
    return re.sub(r"[\x00-\x1f\x7f-\x9f\ud800-\udfff\ufffe\uffff]", " ", str(value))[:limit]


def export(chart: dict, kind: str) -> bytes:
    data = chart["data"]
    if not data:
        raise DatasetError("There are no chart values to download.")
    plots = chart["config"]["kind"]
    with rc_context({"text.usetex": False, "text.parse_math": False, "svg.fonttype": "none",
                     "axes.unicode_minus": False, "font.family": "DejaVu Sans"}):
        figure = Figure(figsize=(9, 5.2), layout="constrained")
        FigureCanvasAgg(figure)
        axes = figure.subplots()
        color = "#5759b4"
        axes.set_title(clean(chart["title"]), loc="left", wrap=True)
        axes.set_xlabel(clean(chart["x_label"]))
        axes.set_ylabel(clean(chart["y_label"]))
        if plots == "scatter":
            axes.scatter([row["x"] for row in data], [row["y"] for row in data], s=14, alpha=.65, color=color)
        elif plots == "heatmap":
            labels = chart["config"]["columns"]
            cells = {(row["x"], row["y"]): row for row in data}
            vals = [[cells[left, right]["value"] if cells[left, right]["value"] is not None else np.nan
                     for left in labels] for right in labels]
            cmap = colormaps["coolwarm"].copy()
            cmap.set_bad("#dadce3")
            image = axes.imshow(vals, cmap=cmap, vmin=-1, vmax=1)
            figure.colorbar(image, ax=axes)
            axes.set_xticks(range(len(labels)), [clean(x, 26) for x in labels], rotation=30, ha="right")
            axes.set_yticks(range(len(labels)), [clean(x, 26) for x in labels])
            if len(labels) <= 10:
                for i, row in enumerate(vals):
                    for j, value in enumerate(row):
                        axes.text(j, i, "—" if np.isnan(value) else f"{value:.2f}", ha="center", va="center", fontsize=8)
        elif plots == "box":
            row = data[0]
            if any(row[key] is None for key in ("min", "q1", "median", "q3", "max")):
                raise DatasetError("The summary values could not be drawn reliably.")
            axes.bxp([{"label": clean(row["label"]), "whislo": row["min"], "q1": row["q1"],
                       "med": row["median"], "q3": row["q3"], "whishi": row["max"], "fliers": []}])
        else:
            positions = range(len(data))
            labels = [clean(row["label"], 28) for row in data]
            values = [np.nan if row["value"] is None else row["value"] for row in data]
            if not any(np.isfinite(values)):
                raise DatasetError("There are no finite chart values to download.")
            if plots == "time":
                axes.plot(positions, values, marker="o", markersize=3, color=color)
            else:
                axes.bar(positions, values, color=color, width=1 if plots == "histogram" else .75)
            step = max(1, (len(data) + 11) // 12)
            axes.set_xticks(list(positions)[::step], labels[::step], rotation=35, ha="right", fontsize=8)
        if chart["sampled"]:
            axes.text(1, 1.01, f"{len(data)} shown / {chart['observations']} complete pairs",
                      transform=axes.transAxes, ha="right", fontsize=8)
        buffer = io.BytesIO()
        try:
            with warnings.catch_warnings():
                warnings.filterwarnings("ignore", message=r"Glyph .* missing from font")
                figure.savefig(buffer, format=kind, dpi=140)
        except (ValueError, OverflowError, FloatingPointError):
            raise DatasetError("These values are beyond the chart renderer’s numerical range.") from None
    contents = buffer.getvalue()
    if kind == "svg":
        contents = re.sub(rb"<!DOCTYPE svg[^>]*>", b"", contents, count=1, flags=re.S)
    return contents



"""Create a standalone figure from computed Singapore pilot assignments."""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("MPLCONFIGDIR", str(ROOT/".mplconfig"))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np
import pyarrow.parquet as pq
import shapely
from shapely.geometry import shape

p = pq.read_table(ROOT/"data/derived/sgp_assignments.parquet")
r = json.loads((ROOT/"results/singapore_results.json").read_text())
b = r["baseline"]
boundary = shapely.union_all([shape(f["geometry"]) for f in
                            json.loads((ROOT/"data/raw/sgp_boundary.geojson").read_text())["features"]])
x, y, codes = p["longitude"].to_numpy(), p["latitude"].to_numpy(), p["source_value"].to_numpy()
labels = ["Very Low", "Low", "Medium", "High", "Unknown"]
colors = ["#8abfa3", "#e6c979", "#e98d44", "#b92939", "#b6bfca"]
fig = plt.figure(figsize=(12, 6.4), facecolor="white")
gs = fig.add_gridspec(1, 2, width_ratios=[1.9, 1], left=.055, right=.96, top=.77, bottom=.16, wspace=.2)
ax, chart = fig.add_subplot(gs[0]), fig.add_subplot(gs[1])
for code, color in zip([255, 1, 2, 3, 4], [colors[4], *colors[:4]]):
    keep = codes == code
    ax.scatter(x[keep], y[keep], s=.24 if code in [255, 1, 2] else 1.8,
               color=color, linewidths=0, rasterized=True, alpha=.85)
for polygon in shapely.get_parts(boundary):
    xx, yy = polygon.exterior.xy
    ax.plot(xx, yy, color="#445365", linewidth=.45)
ax.set_aspect(1/np.cos(np.deg2rad(1.35)))
ax.set_xlabel("Longitude"); ax.set_ylabel("Latitude")
ax.set_title("One point per mapped building", loc="left", fontsize=11, pad=12)
ax.spines[["top", "right"]].set_visible(False)
counts = [b["class_counts"][label] for label in labels[:4]] + [b["unknown_buildings"]]
bars = chart.barh(labels, counts, color=colors, height=.65)
chart.invert_yaxis()
chart.set_xlim(0, max(counts)*1.3)
for bar, count in zip(bars, counts):
    chart.text(count+2500, bar.get_y()+bar.get_height()/2, f"{count:,}", va="center", fontsize=10)
chart.set_xlabel("Mapped buildings")
chart.set_title("Hazard class at the representative point", loc="left", fontsize=11, pad=12)
chart.ticklabel_format(axis="x", style="plain")
chart.spines[["top", "right", "left"]].set_visible(False)
chart.tick_params(axis="y", length=0)
chart.grid(axis="x", color="#e9edf1", linewidth=.6)
chart.set_axisbelow(True)
fig.text(.055, .93, "Singapore mapped building exposure to landslide hazard", fontsize=19, weight="bold", color="#233248")
fig.text(.055, .875, f"Medium or High: {b['medium_high_buildings']:,}  |  {b['medium_high_percent_classified']:.3f}% of classified buildings", fontsize=13, color="#233248")
fig.text(.055, .825, f"{b['mapped_buildings']:,} mapped buildings  ·  {b['classification_coverage_percent']:.2f}% classified  ·  research pilot", fontsize=11, color="#576678")
fig.text(.055, .075, "Overture 2026-10-21.0 · World Bank / GFDRR / Arup historical hazard baseline · geoBoundaries 2016 land boundary", fontsize=9, color="#576678")
fig.text(.055, .035, "Original source NoData (255) means unknown hazard, not zero risk. Exposure does not establish damage or individual failure probability.", fontsize=9, color="#576678")
fig.savefig(ROOT/"results/singapore_exposure.png", dpi=220)
print(ROOT/"results/singapore_exposure.png")

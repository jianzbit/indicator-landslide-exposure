"""Inspect publisher component values without reconstructing the TH classifications."""
import json

import numpy as np
import pyarrow.parquet as pq
import rasterio
from rasterio.windows import Window

from run_singapore import ROOT, digest, save_json


def read_points(path, longitude, latitude):
    """Read each source's own containing cell; retain numeric values and metadata."""
    with rasterio.open(path) as dataset:
        rows, cols = map(np.asarray, rasterio.transform.rowcol(
            dataset.transform, longitude, latitude))
        assert np.all((rows >= 0) & (rows < dataset.height))
        assert np.all((cols >= 0) & (cols < dataset.width))
        row0, col0 = int(rows.min()), int(cols.min())
        window = Window(col0, row0, int(cols.max()) - col0 + 1,
                        int(rows.max()) - row0 + 1)
        values = dataset.read(1, window=window)[rows - row0, cols - col0]
        metadata = {
            "nodata": dataset.nodata, "dtype": dataset.dtypes[0],
            "crs": str(dataset.crs), "shape": list(dataset.shape),
            "transform": list(dataset.transform),
        }
    return values, metadata


def audit():
    config = json.loads((ROOT / "config/component_audit.json").read_text())
    provenance = {}
    for name, spec in config["files"].items():
        path = ROOT / "data/raw" / name
        actual = digest(path)
        assert actual == spec["sha256"], name
        provenance[name] = {**spec, "bytes": path.stat().st_size}

    assignments = ROOT / "data/derived/sgp_assignments.parquet"
    table = pq.read_table(assignments, columns=[
        "longitude", "latitude", "source_value"])
    longitude = table["longitude"].to_numpy()
    latitude = table["latitude"].to_numpy()
    th_values = table["source_value"].to_numpy()
    baseline, _ = read_points(ROOT / "data/raw/LS_TH_original.tif",
                              longitude, latitude)
    assert np.array_equal(baseline, th_values)
    assert len(th_values) == 232804
    assert np.count_nonzero(th_values == 255) == 32235

    pairs = []
    for archive, cog in config["pairs"]:
        member = config["files"][archive]["member"]
        original_path = f"zip://{ROOT / 'data/raw' / archive}!{member}"
        original, original_metadata = read_points(original_path, longitude, latitude)
        converted, cog_metadata = read_points(ROOT / "data/raw" / cog,
                                             longitude, latitude)
        mismatches = int(np.count_nonzero(original != converted))
        assert mismatches == 0
        groups = []
        for th_class in [1, 2, 3, 4, 255]:
            values = original[th_values == th_class]
            groups.append({
                "th_class": th_class, "point_count": len(values),
                "numeric_zero_count": int(np.count_nonzero(values == 0)),
                "finite_count": int(np.count_nonzero(np.isfinite(values))),
                "minimum": float(values.min()), "maximum": float(values.max()),
            })
        pairs.append({
            "original_archive": archive, "original_member": member, "cog": cog,
            "original_metadata": original_metadata, "cog_metadata": cog_metadata,
            "point_value_mismatches": mismatches, "groups": groups,
        })

    result = {
        "scope": "Singapore frozen building-point frame; no global component audit",
        "assignment_sha256": digest(assignments), "point_count": len(th_values),
        "source_files": provenance, "component_pairs": pairs,
        "interpretation": (
            "All TH-255 points have numeric zero in both original components. "
            "Numeric component zeros also occur in published valid TH classes. "
            "Component zero values and their NoData metadata cannot by themselves "
            "identify the spatial cause of TH-255 or reconstruct TH classes. "
            "No building classification or pilot estimate is changed."
        ),
    }
    save_json(ROOT / "results/component_point_audit.json", result)
    print(json.dumps({"point_count": len(th_values),
                      "original_cog_point_mismatches": [p["point_value_mismatches"]
                                                        for p in pairs],
                      "output": "results/component_point_audit.json"}))


if __name__ == "__main__":
    audit()

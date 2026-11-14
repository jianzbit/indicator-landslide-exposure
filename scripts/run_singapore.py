"""Reproduce the frozen Singapore building-point landslide exposure pilot."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
from pathlib import Path
import time
from uuid import UUID

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from pyproj import Transformer
import rasterio
from rasterio.features import shapes
from rasterio.windows import Window
import shapely
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[1]
LABELS = {1: "Very Low", 2: "Low", 3: "Medium", 4: "High"}


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def save_json(path, obj):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n")


def sample_points(dataset, points, source_nodata=None):
    """Use the original containing pixel; unknown codes stay unknown."""
    n = len(points)
    values = np.full(n, np.nan)
    reasons = np.full(n, "outside_raster", dtype=object)
    rows = np.full(n, -1, dtype=np.int64)
    cols = np.full(n, -1, dtype=np.int64)
    if not n:
        return values, reasons, rows, cols
    xy = shapely.get_coordinates(points)
    x, y = xy[:, 0], xy[:, 1]
    if dataset.crs != rasterio.crs.CRS.from_epsg(4326):
        x, y = Transformer.from_crs(4326, dataset.crs, always_xy=True).transform(x, y)
    rr, cc = rasterio.transform.rowcol(dataset.transform, x, y)
    rr, cc = np.asarray(rr), np.asarray(cc)
    inside = (rr >= 0) & (rr < dataset.height) & (cc >= 0) & (cc < dataset.width)
    rows[inside], cols[inside] = rr[inside], cc[inside]
    if inside.any():
        r0, c0 = int(rr[inside].min()), int(cc[inside].min())
        r1, c1 = int(rr[inside].max()) + 1, int(cc[inside].max()) + 1
        w = Window(c0, r0, c1-c0, r1-r0)
        arr = dataset.read(1, window=w)
        mask = dataset.read_masks(1, window=w) > 0
        selected = arr[rr[inside]-r0, cc[inside]-c0]
        usable = mask[rr[inside]-r0, cc[inside]-c0]
        values[inside] = selected
        reasons[inside] = ["raster_mask" if not good else
                           f"source_nodata_{val:g}" if source_nodata is not None and val == source_nodata else
                           "valid" if val in LABELS else
                           f"unclassified_code_{val:g}" for val, good in zip(selected, usable)]
    return values, reasons, rows, cols


def summarize(values, reasons):
    known = reasons == "valid"
    n, a = len(values), int(known.sum())
    counts = {str(k): int(((values == k) & known).sum()) for k in LABELS}
    e = counts["3"] + counts["4"]
    u = n - a
    return {
        "mapped_buildings": n, "classified_buildings": a,
        "class_counts": {LABELS[k]: counts[str(k)] for k in LABELS},
        "medium_high_buildings": e, "high_buildings": counts["4"],
        "unknown_buildings": u,
        "unknown_reasons": dict(Counter(str(r) for r in reasons[~known])),
        "classification_coverage_percent": 100*a/n if n else None,
        "medium_high_percent_classified": 100*e/a if a else None,
        "high_percent_classified": 100*counts["4"]/a if a else None,
        "mapped_share_lower_percent": 100*e/n if n else None,
        "mapped_share_upper_percent": 100*(e+u)/n if n else None,
    }


def deduplicate(table):
    """Collapse identical rows and retain conflicting identities as exceptions."""
    ids, variants = {}, {}
    invalid_rows = []
    fingerprints, seen_pairs, identical = [], set(), 0
    for i, row in enumerate(table.to_pylist()):
        value = row.get("id")
        try:
            canonical_id = str(UUID(value)) if isinstance(value, str) else None
        except ValueError:
            canonical_id = None
        if canonical_id != value or value is None:
            invalid_rows.append(i)
            continue
        # Geometry and lineage differences must not silently select one variant.
        signature = json.dumps({k: v.hex() if isinstance(v, bytes) else v
                                for k, v in row.items()}, sort_keys=True, separators=(",", ":"))
        fp = hashlib.sha256(signature.encode()).hexdigest()
        identical += int((value, fp) in seen_pairs)
        seen_pairs.add((value, fp))
        fingerprints.append((value, fp))
        if value in ids and variants[value] != fp:
            variants[value] = "conflict"
        elif value not in ids:
            ids[value], variants[value] = i, fp
    conflicts = sorted(k for k, v in variants.items() if v == "conflict")
    retained = [i for key, i in ids.items() if key not in set(conflicts)]
    return table.take(pa.array(retained, type=pa.int64())), {
        "source_bbox_rows": table.num_rows,
        "distinct_valid_ids": len(ids), "invalid_id_rows": len(invalid_rows),
        "conflicting_ids": conflicts,
        "identical_repeated_rows": identical,
        "logical_extract_sha256": hashlib.sha256(json.dumps(sorted(fingerprints)).encode()).hexdigest(),
    }


def footprint_sensitivity(dataset, geometries):
    """Count positive-area overlaps once per threshold, preserving unknowns."""
    if dataset.crs != rasterio.crs.CRS.from_epsg(4326):
        raise ValueError("This bounded footprint implementation requires the frozen WGS84 raster")
    xmin, ymin, xmax, ymax = shapely.total_bounds(geometries)
    # Include one complete cell around the geometry extent.
    raw = rasterio.windows.from_bounds(xmin, ymin, xmax, ymax, dataset.transform)
    c0, r0 = max(0, int(np.floor(raw.col_off))-1), max(0, int(np.floor(raw.row_off))-1)
    c1 = min(dataset.width, int(np.ceil(raw.col_off+raw.width))+1)
    r1 = min(dataset.height, int(np.ceil(raw.row_off+raw.height))+1)
    w = Window(c0, r0, c1-c0, r1-r0)
    a = dataset.read(1, window=w)
    valid = (dataset.read_masks(1, window=w) > 0) & np.isin(a, list(LABELS))
    classes = np.where(valid, a, 0).astype("int16")
    unions = {}
    for geom, code in shapes(classes, transform=dataset.window_transform(w)):
        unions.setdefault(int(code), []).append(shape(geom))
    unions = {code: shapely.union_all(items) for code, items in unions.items()}
    hit = {}
    for code in [0, 1, 2, 3, 4]:
        region = unions.get(code, shapely.GeometryCollection())
        hit[code] = np.zeros(len(geometries), dtype=bool)
        candidate = np.flatnonzero(shapely.intersects(geometries, region))
        # A line or a point touch has zero area and contributes no exposure.
        hit[code][candidate] = shapely.area(shapely.intersection(geometries[candidate], region)) > 0
    outside = ~shapely.covers(shapely.box(*dataset.bounds), geometries)
    unknown_overlap = hit[0] | outside
    answer = {"class_overlap_counts_not_mutually_exclusive": {LABELS[c]: int(hit[c].sum()) for c in LABELS}}
    for label, exposed in [("medium_high", hit[3] | hit[4]), ("high", hit[4])]:
        unknown = ~exposed & unknown_overlap
        e, u, n = int(exposed.sum()), int(unknown.sum()), len(geometries)
        answer[label] = {"known_hits": e, "unknown_without_known_hit": u,
                         "lower_percent_mapped": 100*e/n,
                         "upper_percent_mapped": 100*(e+u)/n}
    answer["any_unknown_overlap"] = int(unknown_overlap.sum())
    return answer, hit


def run(root=ROOT):
    start = time.monotonic()
    raw, output = root/"data/raw", root/"results"
    output.mkdir(exist_ok=True)
    lock = json.loads((root/"config/singapore.json").read_text())
    for name, expected in lock["static_input_sha256"].items():
        if digest(raw/name) != expected:
            raise ValueError(f"Frozen input differs: {name}")
    table = pq.read_table(raw/"sgp_buildings_bbox.parquet")
    table, accounting = deduplicate(table)
    if accounting["logical_extract_sha256"] != lock["expected_logical_extract_sha256"]:
        raise ValueError("Extract records differ from the frozen logical inventory")
    if accounting["invalid_id_rows"] or accounting["conflicting_ids"]:
        raise ValueError("Resolve identity exceptions before declaring a complete Singapore inventory")
    geometries = shapely.from_wkb(table["geometry"].combine_chunks().to_numpy(zero_copy_only=False))
    invalid = ~shapely.is_valid(geometries) | shapely.is_empty(geometries) | ~np.isin(shapely.get_type_id(geometries), [3, 6])
    if invalid.any():
        raise ValueError("Invalid geometries require explicit country and hazard accounting")
    boundary_json = json.loads((raw/"sgp_boundary.geojson").read_text())
    boundary = shapely.union_all([shape(f["geometry"]) for f in boundary_json["features"]])
    if not shapely.is_valid(boundary):
        raise ValueError("Invalid frozen country boundary")
    points = shapely.point_on_surface(geometries)
    inside = shapely.covers(boundary, points)
    frame = table.filter(pa.array(inside))
    selected, points = geometries[inside], points[inside]
    centroids = shapely.centroid(selected)
    with rasterio.open(raw/"LS_TH_COG.tif") as dataset:
        values, reasons, rows, cols = sample_points(dataset, points, lock["source_nodata"])
        baseline = summarize(values, reasons)
        cv, cr, _, _ = sample_points(dataset, centroids, lock["source_nodata"])
        centroid = summarize(cv, cr)
        footprint, hit = footprint_sensitivity(dataset, selected)
        # Separate point sampling code path for every retained record.
        reference = np.asarray([v[0] for v in dataset.sample(shapely.get_coordinates(points))])
        assert np.array_equal(reference, values, equal_nan=True)
        metadata = {"crs": dataset.crs.to_string(), "width": dataset.width,
                    "height": dataset.height, "transform": list(dataset.transform),
                    "nodata": dataset.nodata, "dtype": dataset.dtypes[0],
                    "mask_flags": [str(f) for f in dataset.mask_flag_enums[0]],
                    "bounds": list(dataset.bounds), "class_mapping": LABELS,
                    "original_distribution_nodata": lock["source_nodata"],
                    "nodata_source": "Original publisher ZIP LS_TH.tif; full-grid values match the COG",
                    "unrecognised_values_are_unknown": True}
        all_centroids = shapely.centroid(geometries)
        centroid_inside = shapely.covers(boundary, all_centroids)
        vv, rr, _, _ = sample_points(dataset, all_centroids[centroid_inside], lock["source_nodata"])
        centroid_frame = summarize(vv, rr)
    assert sum(baseline["class_counts"].values()) == baseline["classified_buildings"]
    assert baseline["classified_buildings"] + baseline["unknown_buildings"] == frame.num_rows
    assert frame.num_rows + int((~inside).sum()) == table.num_rows
    sensitivity = {"centroid_same_buildings": centroid,
                   "centroid_class_changed": int(np.sum(values != cv)),
                   "centroid_changes_country_membership": int(np.sum(inside != centroid_inside)),
                   "centroid_country_frame": centroid_frame,
                   "footprint_positive_area_same_buildings": footprint}
    coordinates = shapely.get_coordinates(points)
    assignments = pa.table({"id": frame["id"], "longitude": coordinates[:, 0],
                            "latitude": coordinates[:, 1], "raster_row": rows, "raster_col": cols,
                            "source_value": values, "classification_status": reasons,
                            "centroid_source_value": cv,
                            "footprint_medium_high_hit": hit[3] | hit[4],
                            "footprint_high_hit": hit[4],
                            "footprint_unknown_overlap": hit[0], "sources": frame["sources"]})
    pq.write_table(assignments, root/"data/derived/sgp_assignments.parquet", compression="zstd")
    # Source-derived building records remain local; tracked outputs are aggregates.
    import csv
    with (output/"singapore_class_counts.csv").open("w") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["code", "label", "building_count", "percent_classified", "percent_mapped"])
        for code, label in LABELS.items():
            count = baseline["class_counts"][label]
            writer.writerow([code, label, count, 100*count/baseline["classified_buildings"], 100*count/frame.num_rows])
        writer.writerow([255, "Source NoData hazard unknown", baseline["unknown_buildings"], "", 100*baseline["unknown_buildings"]/frame.num_rows])
    by_cell = Counter(zip(rows.tolist(), cols.tolist(), values.tolist()))
    with (output/"singapore_grid_counts.csv").open("w") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["raster_row", "raster_col", "source_value", "building_count"])
        writer.writerows([r, c, v, n] for (r, c, v), n in sorted(by_cell.items()))
    result = {"indicator_id": lock["indicator_id"], "country": "Singapore",
              "overture_release": lock["overture_release"],
              "study_boundary": lock["study_boundary"],
              "baseline": baseline, "sensitivity": sensitivity,
              "accounting": {**accounting, "outside_boundary_bbox_records": int((~inside).sum()),
                             "invalid_geometries": int(invalid.sum()),
                             "lineage_missing_records": int(sum(not x for x in frame["sources"].to_pylist()))},
              "verification": {"all_point_samples_match_second_code_path": True,
                               "point_sample_comparisons": frame.num_rows,
                               "class_and_inventory_reconciliation": True},
              "computation_complete": True, "mapped_frame_reconciled": True,
              "national_physical_building_census_complete": False,
              "scientific_validation": "not_established", "publication_status": "research_pilot",
              "elapsed_seconds": round(time.monotonic()-start, 3)}
    save_json(output/"singapore_results.json", result)
    save_json(output/"raster_metadata.json", metadata)
    provenance = {"generated_at": datetime.now(timezone.utc).isoformat(),
                  "config": lock, "python_packages": {name: importlib.metadata.version(name) for name in
                   ["numpy", "pyarrow", "rasterio", "shapely", "pyproj", "overturemaps"]},
                  "input_files": {str(p.relative_to(root)): {"sha256": digest(p), "bytes": p.stat().st_size}
                                  for p in raw.iterdir() if p.is_file() and not p.name.endswith((".txt", ".state"))},
                  "implementation_sha256": digest(Path(__file__))}
    save_json(output/"run_provenance.json", provenance)
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    run(parser.parse_args().root)

"""Tests for consequential raster, identity and intersection edge cases."""
import importlib.util
from pathlib import Path
import numpy as np
import pyarrow as pa
import pytest
import rasterio
from rasterio.io import MemoryFile
from rasterio.transform import from_origin
import shapely

spec = importlib.util.spec_from_file_location("pilot", Path(__file__).parents[1]/"scripts/run_singapore.py")
pilot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)


def test_unknown_and_pixel_boundaries():
    with MemoryFile() as memory:
        with memory.open(driver="GTiff", width=2, height=2, count=1, dtype="float32",
                         crs="EPSG:4326", transform=from_origin(0, 2, 1, 1)) as ds:
            ds.write(np.array([[1, 3], [255, 4]], dtype="float32"), 1)
            # Left/top belong to the raster; right/bottom do not.
            points = shapely.points([[0, 2], [1, 2], [.5, .5], [2, 1], [1, 0]])
            values, reasons, _, _ = pilot.sample_points(ds, points)
            assert list(reasons) == ["valid", "valid", "unclassified_code_255", "outside_raster", "outside_raster"]
            result = pilot.summarize(values, reasons)
            assert result["medium_high_buildings"] == 1
            assert result["unknown_buildings"] == 3
            assert result["medium_high_percent_classified"] == 50
            assert result["mapped_share_lower_percent"] == 20
            assert result["mapped_share_upper_percent"] == 80


def test_mask_has_priority_over_valid_looking_value():
    with MemoryFile() as memory:
        with memory.open(driver="GTiff", width=1, height=1, count=1, dtype="float32", nodata=3,
                         crs="EPSG:4326", transform=from_origin(0, 1, 1, 1)) as ds:
            ds.write(np.array([[3]], dtype="float32"), 1)
            values, reasons, _, _ = pilot.sample_points(ds, shapely.points([[.5, .5]]))
            assert reasons[0] == "raster_mask"
            assert pilot.summarize(values, reasons)["medium_high_percent_classified"] is None


def test_positive_area_and_union_deduplication():
    with MemoryFile() as memory:
        with memory.open(driver="GTiff", width=3, height=1, count=1, dtype="float32",
                         crs="EPSG:4326", transform=from_origin(0, 1, 1, 1)) as ds:
            ds.write(np.array([[1, 3, 4]], dtype="float32"), 1)
            geometries = np.array([shapely.box(.1, .1, 1, .9), shapely.box(.9, .1, 2.1, .9)])
            result, hit = pilot.footprint_sensitivity(ds, geometries)
            assert not hit[3][0]  # It only touches the medium-class cell edge.
            assert result["medium_high"]["known_hits"] == 1
            assert result["high"]["known_hits"] == 1


def test_conflicting_ids_are_not_arbitrarily_selected():
    a, b = "00000000-0000-0000-0000-00000000000a", "00000000-0000-0000-0000-00000000000b"
    table = pa.table({"id": [a, a, b, b, None], "geometry": [b"x", b"x", b"x", b"y", b"z"]})
    retained, accounting = pilot.deduplicate(table)
    assert retained["id"].to_pylist() == [a]
    assert accounting["conflicting_ids"] == [b]
    assert accounting["invalid_id_rows"] == 1
    assert accounting["identical_repeated_rows"] == 1


def test_empty_denominator_is_null():
    result = pilot.summarize(np.array([]), np.array([], dtype=object))
    assert result["medium_high_percent_classified"] is None
    assert result["classification_coverage_percent"] is None


def test_publisher_nodata_is_preserved_when_cog_metadata_loses_it():
    with MemoryFile() as memory:
        with memory.open(driver="GTiff", width=1, height=1, count=1, dtype="float32",
                         crs="EPSG:4326", transform=from_origin(0, 1, 1, 1)) as ds:
            ds.write(np.array([[255]], dtype="float32"), 1)
            values, reasons, _, _ = pilot.sample_points(ds, shapely.points([[.5, .5]]), source_nodata=255)
            assert reasons[0] == "source_nodata_255"
            result = pilot.summarize(values, reasons)
            assert result["classified_buildings"] == 0
            assert result["unknown_buildings"] == 1
            assert result["medium_high_percent_classified"] is None

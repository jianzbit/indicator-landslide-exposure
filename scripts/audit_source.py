"""Compare all original and COG cells and preserve the publisher's NoData meaning."""
import json
from collections import Counter

import numpy as np
import rasterio
from rasterio.windows import Window

from run_singapore import ROOT, digest, save_json


def audit():
    raw = ROOT/"data/raw"
    config = json.loads((ROOT/"config/singapore.json").read_text())
    for name in ["LS_TH_COG.tif", "LS_TH_original.tif", "ls_th_original.zip"]:
        assert digest(raw/name) == config["static_input_sha256"][name]
    with rasterio.open(raw/"LS_TH_original.tif") as source, rasterio.open(raw/"LS_TH_COG.tif") as cog:
        assert source.crs == cog.crs and source.shape == cog.shape and source.transform == cog.transform
        assert source.nodata == config["source_nodata"] == 255
        values, mismatches, mask_differences = Counter(), 0, 0
        for row in range(0, source.height, 256):
            window = Window(0, row, source.width, min(256, source.height-row))
            a, b = source.read(1, window=window), cog.read(1, window=window)
            mismatches += int(np.count_nonzero(a != b))
            mask_differences += int(np.count_nonzero(source.read_masks(1, window=window) != cog.read_masks(1, window=window)))
            for value in [1, 2, 3, 4, 255]:
                values[str(value)] += int(np.count_nonzero(a == value))
        assert mismatches == 0
        assert sum(values.values()) == source.width*source.height
        result = {"original_archive_url": config["static_input_urls"]["ls_th_original.zip"],
                  "original_member": "LS_TH.tif", "original_nodata": source.nodata,
                  "cog_nodata": cog.nodata, "same_grid": True,
                  "pixels_compared": source.width*source.height, "pixel_value_mismatches": mismatches,
                  "mask_differences": mask_differences, "original_pixel_counts": dict(values),
                  "meaning": "255 is declared NoData by the original publisher TIFF. NoData means unavailable hazard, not zero risk.",
                  "cause_limit": "The spatial causes of source NoData cannot be determined from the sentinel alone.",
                  "sha256": {name: digest(raw/name) for name in ["LS_TH_original.tif", "LS_TH_COG.tif", "ls_th_original.zip"]}}
    save_json(ROOT/"results/source_encoding_audit.json", result)
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    audit()

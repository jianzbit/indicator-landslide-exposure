"""Check global kernel against the frozen pilot and record boundary sensitivity."""
from collections import Counter
import json

import numpy as np
import pyarrow.parquet as pq
import shapely
from shapely.geometry import shape

from global_kernel import CountryIndex, classify_batch
from run_global import summary
from run_singapore import ROOT, save_json


def check():
    raster = np.load(ROOT / 'data/global_inputs/hazard.npy', mmap_mode='r')
    meta = json.loads((ROOT / 'data/global_inputs/hazard.json').read_text())
    table = pq.ParquetFile(ROOT / 'data/raw/sgp_buildings_bbox.parquet')
    baselines = {}
    for label, path in [('pilot', ROOT / 'data/raw/sgp_boundary.geojson'),
                        ('global_boundary', ROOT / 'data/global_inputs/boundaries/SGP.geojson')]:
        data = json.loads(path.read_bytes())
        boundary = shapely.union_all([shape(f['geometry']) for f in data['features']])
        index = CountryIndex({'SGP': boundary})
        counts, audit, offset = Counter(), Counter(), 0
        for batch in table.iter_batches(batch_size=65536, columns=['id', 'geometry', 'sources']):
            result, checks = classify_batch(batch, index, raster, meta['transform'], 339, offset)
            country, hazard = result['country'].to_numpy(), result['hazard'].to_numpy()
            counts.update(map(int, hazard[country == 0]))
            audit.update(checks)
            offset += len(batch)
        baselines[label] = {'summary': summary(counts), 'audit': dict(audit)}
    old = json.loads((ROOT / 'results/singapore_results.json').read_text())['baseline']
    new = baselines['pilot']['summary']
    for field in ['mapped_buildings', 'classified_buildings', 'medium_high_buildings', 'unknown_buildings']:
        assert new[field] == old[field], field
    assert baselines['pilot']['audit']['invalid_id_rows'] == 0
    assert new['source_nodata_255'] == 32235
    baselines['exact_pilot_count_regression_passed'] = True
    baselines['scope'] = 'Same bbox source records and source raster; boundary effect reported separately'
    save_json(ROOT / 'results/global_kernel_singapore_check.json', baselines)
    print(json.dumps(baselines))


if __name__ == '__main__':
    check()

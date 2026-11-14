"""Freeze the 195 country boundaries and compact global raster for AWS."""
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from pathlib import Path
import time
from urllib.request import urlopen

import numpy as np
import rasterio
import shapely
from shapely.geometry import shape

from run_singapore import ROOT, digest, save_json


def fetch_boundary(item):
    iso, spec = item
    path = ROOT / 'data/global_inputs/boundaries' / (iso + '.geojson')
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or digest(path) != spec['sha256']:
        for attempt in range(3):
            try:
                with urlopen(spec['url'], timeout=120) as response:
                    path.write_bytes(response.read())
                if digest(path) != spec['sha256']:
                    raise ValueError(f'Frozen boundary hash differs: {iso}')
                break
            except Exception:
                if attempt == 2:
                    raise
                time.sleep(attempt + 1)
    data = json.loads(path.read_bytes())
    geometry = shapely.union_all([shape(f['geometry']) for f in data['features']])
    if geometry.is_empty or not geometry.is_valid:
        raise ValueError(f'Invalid country geometry: {iso}')
    return {'iso3': iso, **spec, 'geometry_sha256':
            __import__('hashlib').sha256(shapely.to_wkb(geometry)).hexdigest(),
            'bounds': list(geometry.bounds),
            'source_properties': [f['properties'] for f in data['features']]}


def prepare():
    config = json.loads((ROOT / 'config/global.json').read_text())
    boundaries = json.loads((ROOT / config['boundary_manifest']).read_text())
    roster_path = ROOT / 'config/reference/authoritative_roster.csv'
    assert digest(roster_path) == config['roster_sha256']
    with roster_path.open() as stream:
        roster = sorted(r['iso3'] for r in csv.DictReader(stream)
                        if r['category'] in {'A', 'B'})
    assert len(roster) == 195 and roster == sorted(boundaries['countries'])
    with ThreadPoolExecutor(max_workers=6) as pool:
        receipts = list(pool.map(fetch_boundary, sorted(boundaries['boundaries'].items())))
    raster = ROOT / 'data/raw' / config['hazard_original_file']
    assert digest(raster) == config['hazard_original_sha256']
    with rasterio.open(raster) as dataset:
        assert dataset.nodata == 255 and dataset.dtypes == ('uint8',)
        assert dataset.crs.to_epsg() == 4326
        arr = dataset.read(1)
        assert set(np.unique(arr)).issubset({1, 2, 3, 4, 255})
        np.save(ROOT / 'data/global_inputs/hazard.npy', arr)
        metadata = {'transform': list(dataset.transform), 'shape': list(arr.shape),
                    'source_sha256': digest(raster), 'nodata': dataset.nodata,
                    'npy_sha256': digest(ROOT / 'data/global_inputs/hazard.npy')}
    save_json(ROOT / 'data/global_inputs/hazard.json', metadata)
    save_json(ROOT / 'data/global_inputs/boundaries.json', {'countries': roster,
              'receipts': receipts, 'source_manifest_sha256':
              digest(ROOT / config['boundary_manifest'])})
    print(json.dumps({'boundaries': len(receipts), 'raster_shape': metadata['shape'],
                      'input_directory': 'data/global_inputs'}))


if __name__ == '__main__':
    prepare()

"""Prepare private atlas presentation assets from frozen landslide results."""
import base64
from collections import Counter
import gzip
import json
import shutil
import struct
import uuid

import pyarrow.parquet as pq

from run_singapore import ROOT, digest, save_json


def prepare():
    site = ROOT / 'data/atlas-landslide-site'
    assets = site / 'dist/assets'
    assets.mkdir(parents=True, exist_ok=True)
    navigation = json.loads((ROOT / 'atlas/vendor/navigation.json').read_text())
    config = json.loads((ROOT / 'config/global.json').read_text())
    result = json.loads((ROOT / 'results/global_aws_completion/global_results.json').read_text())
    provenance = json.loads((ROOT / 'results/global_aws_completion/run_provenance.json').read_text())
    assert provenance['configuration'] == config
    assert [(p['url'], p['rows'], p['bytes']) for p in navigation['fragments']] == [
        (p['url'], p['rows'], p['bytes']) for p in config['source_files']]
    metadata = {c['iso3']: c for c in navigation['countries']}
    bounds = {r['iso3']: r['bounds'] for r in provenance['boundary_inputs']['receipts']}
    fields = ['high', 'medium', 'low', 'very_low', 'unknown']

    def display(row):
        return {'total': row['mapped_buildings'], 'assessed': row['classified_buildings'],
                'counts': {k: row[k+'_buildings'] for k in fields},
                'source_nodata_255': row['source_nodata_255'], 'outside_raster': row['outside_raster']}

    countries = [{**metadata[r['iso3']], **display(r), 'bounds': bounds[r['iso3']]}
                 for r in result['countries']]
    grid = provenance['hazard']
    height, width = grid['shape']
    transform = grid['transform']
    packed = bytearray()
    counts = Counter()
    table = pq.read_table(ROOT / 'data/derived/sgp_assignments.parquet',
                          columns=['id', 'longitude', 'latitude', 'raster_row', 'raster_col', 'source_value'])
    for row in table.to_pylist():
        value = int(row['source_value'])
        packed.extend(struct.pack('<16sddiB3x', uuid.UUID(row['id']).bytes,
                                  row['longitude'], row['latitude'],
                                  row['raster_row']*width+row['raster_col'], value))
        counts[value] += 1
    singapore = next(r for r in result['countries'] if r['iso3'] == 'SGP')
    assert len(packed) == singapore['mapped_buildings']*40
    assert counts == {1: singapore['very_low_buildings'], 2: singapore['low_buildings'],
                      3: singapore['medium_buildings'], 4: singapore['high_buildings'],
                      255: singapore['source_nodata_255']}
    data = {k: navigation[k] for k in ['cities', 'world', 'display_id_aliases', 'basemap_style',
                                      'basemap_layer_ids', 'fragments', 'tile_url']}
    data.update({'countries': countries, 'release': config['overture_release'],
                 'data_commit': 'fbda352343a29cbecf905508349d44b0cf175f9a',
                 'runtime_code_commit': provenance['source_code']['commit'],
                 'global_record': {'iso3': 'WORLD', **display(result['global_mapped_inventory'])},
                 'ownership_exceptions': result['unassigned_country_groups'],
                 'grid': {'width': width, 'height': height, 'x': transform[2], 'y': transform[5],
                          'dx': transform[0], 'dy': transform[4]},
                 'hazard_source_sha256': config['hazard_original_sha256'],
                 'hazard_npy_sha256': grid['npy_sha256'],
                 'sgp_count': len(table), 'sgp_payload': base64.b64encode(gzip.compress(packed, mtime=0)).decode(),
                 'classes': fields, 'source_unique_records': config['source_rows']})
    save_json(site / 'atlas-data.json', data)
    shutil.copyfile(ROOT / 'results/global_aws_completion/country_results.csv', assets / 'country_results.csv')
    save_json(ROOT / 'results/atlas/data-audit.json', {
        'status': 'passed', 'data_commit': data['data_commit'], 'countries': len(countries),
        'country_rows_sha256': digest(assets / 'country_results.csv'),
        'global_mapped_buildings': data['source_unique_records'],
        'singapore_points': len(table), 'singapore_source_class_counts': dict(counts),
        'all_fragment_urls_rows_and_bytes_match_frozen_global_manifest': True,
        'navigation_asset_sha256': digest(ROOT / 'atlas/vendor/navigation.json'),
        'reference_heat_commit': navigation['reference_commit'],
        'heat_measurements_or_totals_used': False,
        'source_nodata_255_preserved': True, 'scientific_accuracy_validated': False})
    print(f'Prepared {len(countries)} country rows and {len(table):,} Singapore points')


if __name__ == '__main__':
    prepare()

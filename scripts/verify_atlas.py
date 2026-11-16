"""Verify live local hazard responses against publisher TIFF and pilot output."""
import argparse
from collections import Counter
import io
import json
import math
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import numpy as np
from PIL import Image
import pyarrow.parquet as pq
import rasterio

from run_singapore import ROOT, save_json


def verify(base):
    def get(path):
        return json.loads(urlopen(base+path).read())

    def classify(points):
        request = Request(base+'/api/classify', data=json.dumps({'points': points}).encode(),
                          headers={'Content-Type': 'application/json'})
        return json.loads(urlopen(request).read())['points']

    assert get('/api/health')['hazard_source_nodata'] == 255
    table = pq.read_table(ROOT / 'data/derived/sgp_assignments.parquet',
                          columns=['longitude', 'latitude', 'raster_row', 'raster_col', 'source_value'])
    rows = table.to_pylist()
    mismatch = 0
    for start in range(0, len(rows), 80000):
        batch = rows[start:start+80000]
        answer = classify([[r['longitude'], r['latitude']] for r in batch])
        assert len(answer) == len(batch)
        mismatch += sum(a['source_value'] != int(r['source_value']) or
                        a['cell'] != r['raster_row']*43201+r['raster_col'] for a, r in zip(answer, batch))
    assert mismatch == 0
    rng = np.random.default_rng(71648)
    points = np.column_stack([rng.uniform(-180, 180, 2048), rng.uniform(-85, 85, 2048)]).tolist()
    answers = classify(points)
    sampled_classes = Counter()
    with rasterio.open(ROOT / 'data/raw/LS_TH_original.tif') as raster:
        for point, answer in zip(points, answers):
            row, col = raster.index(*point)
            if 0 <= row < raster.height and 0 <= col < raster.width:
                value = int(next(raster.sample([point]))[0])
                assert answer['source_value'] == value
                assert answer['cell'] == row*raster.width+col
                sampled_classes[value] += 1
            else:
                assert answer['source_value'] is None and answer['cell'] == -1
        tile_pixels = 0
        rank_class = {4: 0, 3: 1, 2: 2, 1: 3, 255: 4}
        colors = [(182, 75, 54), (214, 154, 56), (223, 204, 125), (116, 155, 158), (142, 148, 155)]
        for lon, lat in [(103.82, 1.35), (-84.366, 33.744), (85.32, 27.70), (-78.48, -.18), (139.76, 35.68), (0, -80)]:
            z = 9
            tx = math.floor((lon+180)/360*2**z)
            ty = math.floor((1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*2**z)
            image = Image.open(io.BytesIO(urlopen(base+f'/tiles/hazard/{z}/{tx}/{ty}.png').read()))
            for px, py in [(0, 0), (32, 16), (127, 127), (200, 180), (255, 255)]:
                x = (tx*256+px+.5)/(2**z*256)*360-180
                y = math.degrees(math.atan(math.sinh(math.pi*(1-2*(ty*256+py+.5)/(2**z*256)))))
                row, col = raster.index(x, y)
                rgba = image.getpixel((px, py))
                if not (0 <= row < raster.height and 0 <= col < raster.width):
                    assert rgba[3] == 0
                else:
                    value = int(next(raster.sample([(x, y)]))[0])
                    assert rgba[:3] == colors[rank_class[value]]
                tile_pixels += 1
    cells = get('/api/cells?bbox=103.80,1.30,103.84,1.34')
    assert cells['features'] and not cells['too_large']
    for feature in cells['features']:
        ring = feature['geometry']['coordinates'][0]
        x, y = (ring[0][0]+ring[2][0])/2, (ring[0][1]+ring[2][1])/2
        value = classify([[x, y]])[0]
        assert value['cell'] == feature['properties']['cell']
        assert value['source_value'] == feature['properties']['source_value']
    assert get('/api/cells?bbox=60,0,120,50')['too_large']
    rejected = 0
    for request in [base+'/api/cells?bbox=NaN,0,1,2', Request(base+'/api/classify',
                      data=b'{"points":[[1,2,3,4]]}', headers={'Content-Type':'application/json'})]:
        try:
            urlopen(request)
            raise AssertionError('Malformed request was accepted')
        except HTTPError as error:
            assert error.code == 400
            rejected += 1
    return {'status': 'passed', 'singapore_points_checked': len(rows), 'singapore_mismatches': mismatch,
            'publisher_tiff_global_coordinate_checks': len(points), 'sampled_source_class_counts': dict(sampled_classes),
            'native_tile_pixels_checked': tile_pixels, 'native_cell_features_checked': len(cells['features']),
            'large_cell_window_guard_verified': True, 'malformed_requests_rejected': rejected,
            'scope': 'Local renderer and API parity against original TIFF and retained pilot; not independent hazard accuracy.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', default='http://127.0.0.1:8788')
    result = verify(parser.parse_args().base)
    save_json(ROOT / 'results/atlas/native-service-parity.json', result)
    print(json.dumps(result, indent=2))

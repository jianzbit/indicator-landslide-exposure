"""Serve the private atlas and native hazard windows on loopback only."""
import argparse
from functools import lru_cache
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import math
from pathlib import Path
import re
from urllib.parse import parse_qs, urlsplit

import numpy as np
from PIL import Image

from run_singapore import ROOT, digest

COLORS = np.array([[182, 75, 54], [214, 154, 56], [223, 204, 125], [116, 155, 158], [142, 148, 155]], dtype=np.uint8)
RANK_CLASS = np.full(256, 4, dtype=np.uint8)
RANK_CLASS[[4, 3, 2, 1]] = [0, 1, 2, 3]


class Hazard:
    def __init__(self, directory=ROOT / 'data/global_inputs', verify_hash=True):
        metadata = json.loads((directory / 'hazard.json').read_text())
        self.grid = metadata
        self.array = np.load(directory / 'hazard.npy', mmap_mode='r')
        if verify_hash:
            if digest(directory / 'hazard.npy') != metadata['npy_sha256']:
                raise ValueError('Native hazard asset hash differs from the frozen run')
        self.height, self.width = self.array.shape
        self.dx, _, self.x, _, self.dy, self.y, *_ = metadata['transform']

    def classify(self, points):
        coordinates = np.asarray(points, dtype=np.float64)
        if coordinates.size == 0:
            return []
        if coordinates.ndim != 2 or coordinates.shape[1] != 2:
            raise ValueError('Expected longitude/latitude pairs')
        if not np.isfinite(coordinates).all():
            raise ValueError('Coordinates must be finite')
        cols = np.floor((coordinates[:, 0]-self.x)/self.dx).astype(np.int64)
        rows = np.floor((coordinates[:, 1]-self.y)/self.dy).astype(np.int64)
        valid = (cols >= 0) & (cols < self.width) & (rows >= 0) & (rows < self.height)
        values = np.zeros(len(rows), dtype=np.uint8)
        values[valid] = self.array[rows[valid], cols[valid]]
        return [{'cell': int(r*self.width+c) if ok else -1,
                 'source_value': int(v) if ok else None, 'c': int(RANK_CLASS[v]),
                 'reason': 'outside_raster' if not ok else 'source_nodata_255' if v == 255 else 'classified'}
                for r, c, v, ok in zip(rows, cols, values, valid)]

    def cells(self, bounds):
        w, s, e, n = bounds
        c0 = max(0, math.floor((w-self.x)/self.dx))
        c1 = min(self.width-1, math.floor((e-self.x)/self.dx))
        r0 = max(0, math.floor((n-self.y)/self.dy))
        r1 = min(self.height-1, math.floor((s-self.y)/self.dy))
        if (c1-c0+1)*(r1-r0+1) > 6000:
            return {'type': 'FeatureCollection', 'features': [], 'too_large': True}
        features = []
        for row in range(r0, r1+1):
            for col in range(c0, c1+1):
                v = int(self.array[row, col])
                left, top = self.x+col*self.dx, self.y+row*self.dy
                right, bottom = left+self.dx, top+self.dy
                features.append({'type': 'Feature', 'properties': {
                    'cell': row*self.width+col, 'c': int(RANK_CLASS[v]), 'source_value': v},
                    'geometry': {'type': 'Polygon', 'coordinates': [
                        [[left, bottom], [right, bottom], [right, top], [left, top], [left, bottom]]]}})
        return {'type': 'FeatureCollection', 'features': features, 'too_large': False}

    @lru_cache(maxsize=512)
    def tile(self, z, tx, ty):
        size = 256
        world = 2**z*size
        longitudes = (tx*size+np.arange(size)+.5)/world*360-180
        latitudes = np.degrees(np.arctan(np.sinh(np.pi*(1-2*(ty*size+np.arange(size)+.5)/world))))
        cols = np.floor((longitudes-self.x)/self.dx).astype(np.int64)
        rows = np.floor((latitudes-self.y)/self.dy).astype(np.int64)
        valid = ((rows[:, None] >= 0) & (rows[:, None] < self.height) &
                 (cols[None, :] >= 0) & (cols[None, :] < self.width))
        values = self.array[np.clip(rows, 0, self.height-1)[:, None],
                            np.clip(cols, 0, self.width-1)[None, :]]
        rgba = np.zeros((size, size, 4), dtype=np.uint8)
        rgba[:, :, :3] = COLORS[RANK_CLASS[values]]
        rgba[:, :, 3] = np.where(valid, 110, 0)
        y, x = np.indices((size, size))
        rgba[(values == 255) & valid, 3] = np.where(((x+y) % 8 < 2)[(values == 255) & valid], 85, 18)
        buffer = io.BytesIO()
        Image.fromarray(rgba).save(buffer, format='PNG')
        return buffer.getvalue()


def handler_for(hazard, site):
    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(site), **kwargs)

        def payload(self, value, content_type='application/json', cache=False):
            body = value if isinstance(value, bytes) else json.dumps(value, separators=(',', ':'), allow_nan=False).encode()
            self.send_response(200)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'private, max-age=86400' if cache else 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            url = urlsplit(self.path)
            try:
                tile = re.fullmatch(r'/tiles/hazard/(\d+)/(\d+)/(\d+)\.png', url.path)
                if tile:
                    z, x, y = map(int, tile.groups())
                    if not (0 <= z <= 18 and 0 <= x < 2**z and 0 <= y < 2**z):
                        raise ValueError('Invalid tile')
                    return self.payload(hazard.tile(z, x, y), 'image/png', cache=True)
                if url.path == '/api/cells':
                    bounds = list(map(float, parse_qs(url.query)['bbox'][0].split(',')))
                    if len(bounds) != 4 or not all(math.isfinite(v) for v in bounds):
                        raise ValueError('Expected four finite bounds')
                    if not (-180 <= bounds[0] <= bounds[2] <= 180 and -90 <= bounds[1] <= bounds[3] <= 90):
                        raise ValueError('Invalid geographic bounds')
                    return self.payload(hazard.cells(bounds))
                if url.path == '/api/health':
                    return self.payload({'status': 'ready', 'hazard_source_nodata': 255,
                                         'shape': list(hazard.array.shape), 'compute_service': 'local only'})
                if url.path.startswith('/api/'):
                    return self.send_error(404)
                return super().do_GET()
            except (ValueError, KeyError, IndexError) as error:
                self.send_error(400, str(error))
            except (BrokenPipeError, ConnectionResetError):
                pass

        def do_POST(self):
            if urlsplit(self.path).path != '/api/classify':
                return self.send_error(404)
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 8*1024*1024:
                    raise ValueError('Invalid classification request size')
                points = json.loads(self.rfile.read(size))['points']
                if not isinstance(points, list) or len(points) > 100000:
                    raise ValueError('Use at most 100,000 points per request')
                return self.payload({'points': hazard.classify(points), 'source_nodata': 255})
            except (ValueError, KeyError, TypeError) as error:
                self.send_error(400, str(error))
            except (BrokenPipeError, ConnectionResetError):
                pass

    return Handler


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8788)
    args = parser.parse_args()
    hazard = Hazard()
    server = ThreadingHTTPServer(('127.0.0.1', args.port), handler_for(hazard, ROOT / 'data/atlas-landslide-site/dist'))
    print(f'Landslide atlas: http://127.0.0.1:{args.port}/', flush=True)
    server.serve_forever()

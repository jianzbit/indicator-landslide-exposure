"""Point, identity and coverage rules shared by the global AWS worker and tests."""
import hashlib
import json
from pathlib import Path
from uuid import UUID

import numpy as np
import shapely
from shapely.geometry import shape


class CountryIndex:
    def __init__(self, geometries):
        self.countries = sorted(geometries)
        self.parts, self.owners = [], []
        for owner, iso in enumerate(self.countries):
            geom = geometries[iso]
            if geom.is_empty or not geom.is_valid:
                raise ValueError('Invalid boundary: ' + iso)
            for part in shapely.get_parts(geom):
                self.parts.append(part)
                self.owners.append(owner)
        self.parts = np.asarray(self.parts, dtype=object)
        self.owners = np.asarray(self.owners, dtype=np.int16)
        shapely.prepare(self.parts)
        self.tree = shapely.STRtree(self.parts)

    @classmethod
    def load(cls, root):
        root = Path(root)
        meta = json.loads((root / 'boundaries.json').read_text())
        geometries = {}
        for iso in meta['countries']:
            data = json.loads((root / 'boundaries' / (iso + '.geojson')).read_bytes())
            geometries[iso] = shapely.union_all([shape(f['geometry']) for f in data['features']])
        return cls(geometries)

    def assign(self, points):
        # -1 unmatched, -2 multiple distinct countries, -3 invalid geometry.
        owners = np.full(len(points), -1, dtype=np.int16)
        point_id, polygon_id = self.tree.query(points)
        if len(point_id):
            keep = shapely.covers(self.parts[polygon_id], points[point_id])
            pairs = np.unique(np.column_stack((point_id[keep],
                              self.owners[polygon_id[keep]])), axis=0)
            unique_points, counts = np.unique(pairs[:, 0], return_counts=True)
            owners[pairs[:, 0]] = pairs[:, 1]
            owners[unique_points[counts > 1]] = -2
        return owners


def sample_array(array, transform, points):
    # Source north-up EPSG:4326 grid only. No interpolation of categorical codes.
    a, b, c, d, e, f = transform[:6]
    if b != 0 or d != 0 or a <= 0 or e >= 0:
        raise ValueError('Unsupported source grid')
    xy = shapely.get_coordinates(points)
    rows = np.floor((xy[:, 1] - f) / e).astype(np.int32)
    cols = np.floor((xy[:, 0] - c) / a).astype(np.int32)
    inside = (rows >= 0) & (cols >= 0) & (rows < array.shape[0]) & (cols < array.shape[1])
    values = np.zeros(len(points), dtype=np.uint8)  # 0 explicitly means outside extent.
    values[inside] = array[rows[inside], cols[inside]]
    values[inside & ~np.isin(values, [1, 2, 3, 4, 255])] = 253
    rows[~inside], cols[~inside] = -1, -1
    return values, rows, cols


def identity(value, geometry, sources):
    try:
        parsed = UUID(value) if isinstance(value, str) else None
    except ValueError:
        parsed = None
    if parsed is None or str(parsed) != value:
        return None, None
    lineage = json.dumps(sources, sort_keys=True, separators=(',', ':')).encode()
    geom = geometry if isinstance(geometry, bytes) else b''
    signature = hashlib.sha256(len(geom).to_bytes(8, 'big') + geom + lineage).digest()
    return parsed.bytes, signature


def footprint_hit(geometry, array, transform, max_cells=4096):
    """Bounded positive-area diagnostic; no interpolation or line-touch hits."""
    a, _, c, _, e, f = transform[:6]
    xmin, ymin, xmax, ymax = geometry.bounds
    c0, c1 = int(np.floor((xmin-c)/a)), int(np.floor((xmax-c)/a))
    r0, r1 = int(np.floor((ymax-f)/e)), int(np.floor((ymin-f)/e))
    outside = r0 < 0 or c0 < 0 or r1 >= array.shape[0] or c1 >= array.shape[1]
    r0, c0 = max(0, r0), max(0, c0)
    r1, c1 = min(array.shape[0]-1, r1), min(array.shape[1]-1, c1)
    if r1 < r0 or c1 < c0:
        return False, True, False
    if (r1-r0+1)*(c1-c0+1) > max_cells:
        return False, True, True
    rr, cc = np.meshgrid(np.arange(r0, r1+1), np.arange(c0, c1+1), indexing='ij')
    rr, cc = rr.ravel(), cc.ravel()
    cells = shapely.box(c + cc*a, f + (rr+1)*e, c + (cc+1)*a, f + rr*e)
    overlap = shapely.area(shapely.intersection(cells, geometry)) > 0
    values = array[rr[overlap], cc[overlap]]
    return bool(np.isin(values, [3, 4]).any()), bool(outside or (values == 255).any()), False


def classify_batch(table, countries, raster, transform, source_index, row_offset):
    ids = table['id'].to_pylist()
    wkbs = table['geometry'].to_pylist()
    sources = table['sources'].to_pylist()
    identities = [identity(i, g, s) for i, g, s in zip(ids, wkbs, sources)]
    retained = np.asarray([k for k, (i, _) in enumerate(identities) if i is not None], dtype=np.int64)
    geometries = shapely.from_wkb([wkbs[k] for k in retained], on_invalid='ignore')
    valid = (~shapely.is_missing(geometries) & ~shapely.is_empty(geometries)
             & shapely.is_valid(geometries) & np.isin(shapely.get_type_id(geometries), [3, 6]))
    n = len(retained)
    country = np.full(n, -3, dtype=np.int16)
    centroid_country = country.copy()
    hazard = np.full(n, 254, dtype=np.uint8)
    centroid_hazard = hazard.copy()
    rows, cols = np.full(n, -1, dtype=np.int32), np.full(n, -1, dtype=np.int32)
    longitude, latitude = np.full(n, np.nan), np.full(n, np.nan)
    footprint_sample = np.zeros(n, dtype=bool)
    footprint_medium_high, footprint_unknown = np.zeros(n, dtype=bool), np.zeros(n, dtype=bool)
    footprint_skipped = np.zeros(n, dtype=bool)
    if valid.any():
        points = shapely.point_on_surface(geometries[valid])
        centroids = shapely.centroid(geometries[valid])
        coordinates = shapely.get_coordinates(points)
        finite = np.isfinite(coordinates).all(axis=1)
        if not finite.all():
            raise ValueError('Valid polygon produced nonfinite representative point')
        country[valid] = countries.assign(points)
        centroid_country[valid] = countries.assign(centroids)
        hazard[valid], rows[valid], cols[valid] = sample_array(raster, transform, points)
        centroid_hazard[valid], _, _ = sample_array(raster, transform, centroids)
        longitude[valid], latitude[valid] = coordinates[:, 0], coordinates[:, 1]
        # Deterministic UUID suffix subset, used only for bounded sensitivity.
        for j in np.flatnonzero(valid):
            if identities[retained[j]][0][-2:] == b'\x00\x00':
                footprint_sample[j] = True
                footprint_medium_high[j], footprint_unknown[j], footprint_skipped[j] = footprint_hit(
                    geometries[j], raster, transform)
    import pyarrow as pa
    output = pa.table({
        'id': pa.array([identities[k][0] for k in retained], type=pa.binary(16)),
        'fingerprint': pa.array([identities[k][1] for k in retained], type=pa.binary(32)),
        'bucket': pa.array([int.from_bytes(identities[k][0][:2], 'big') >> 7
                            for k in retained], type=pa.uint16()),
        'country': country, 'hazard': hazard, 'centroid_country': centroid_country,
        'centroid_hazard': centroid_hazard, 'raster_row': rows, 'raster_col': cols,
        'longitude': longitude, 'latitude': latitude,
        'source_file': pa.array(np.full(n, source_index, dtype=np.int16)),
        'source_row': retained + row_offset,
        'footprint_sample': footprint_sample, 'footprint_medium_high': footprint_medium_high,
        'footprint_unknown': footprint_unknown, 'footprint_skipped': footprint_skipped,
    })
    audit = {'input_rows': len(table), 'retained_rows': n,
             'invalid_id_rows': len(table) - n,
             'invalid_geometry_rows': int((~valid).sum()),
             'missing_lineage_rows': sum(not sources[k] for k in retained)}
    return output, audit

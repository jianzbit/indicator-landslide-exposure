"""Global counting invariants beyond the bounded Singapore pilot."""
import sys
from pathlib import Path
from uuid import UUID

import duckdb
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import shapely

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from global_kernel import CountryIndex, classify_batch, footprint_hit, sample_array
from run_global import reduced_bucket, summary


def test_country_ownership_has_no_arbitrary_tie_break():
    index = CountryIndex({'AAA': shapely.box(0, 0, 2, 2), 'BBB': shapely.box(1, 0, 3, 2)})
    points = shapely.points([0.5, 1.5, 2.5, 4, 1], [1, 1, 1, 1, 1])
    assert index.assign(points).tolist() == [0, -2, 1, -1, -2]


def test_global_sampling_keeps_nodata_and_outside_separate():
    grid = np.array([[1, 255], [3, 4]], dtype=np.uint8)
    points = shapely.points([0, 1.5, 0.5, 2, 0.5], [2, 1.5, .5, 1, 0])
    values, rows, cols = sample_array(grid, [1, 0, 0, 0, -1, 2], points)
    assert values.tolist() == [1, 255, 3, 0, 0]
    assert rows.tolist() == [0, 0, 1, -1, -1]


def test_invalid_geometry_stays_in_uuid_inventory_and_lineage_is_fingerprinted():
    ident = str(UUID(int=17))
    table = pa.table({'id': [ident, ident, 'bad-id'],
        'geometry': [shapely.to_wkb(shapely.box(.1, .1, .2, .2)), b'bad-wkb', None],
        'sources': [[{'dataset': 'one'}], [{'dataset': 'two'}], None]})
    index = CountryIndex({'AAA': shapely.box(0, 0, 2, 2)})
    out, audit = classify_batch(table, index, np.array([[3]], dtype=np.uint8),
                                [1, 0, 0, 0, -1, 1], 7, 100)
    assert len(out) == 2 and audit['invalid_id_rows'] == 1
    assert out['hazard'].to_pylist() == [3, 254]
    assert out['source_row'].to_pylist() == [100, 101]
    assert out['fingerprint'][0].as_py() != out['fingerprint'][1].as_py()


def test_identity_bucket_uses_nine_bits_not_only_first_byte():
    from global_kernel import identity
    ident, _ = identity('8fffffff-ffff-4fff-8fff-ffffffffffff', b'x', [])
    assert int.from_bytes(ident[:2], 'big') >> 7 == 287


def test_global_duplicate_and_conflict_reduction(tmp_path):
    common = {'bucket': 0, 'country': 0, 'centroid_country': 0, 'centroid_hazard': 3,
              'raster_row': 1, 'raster_col': 1, 'footprint_sample': False,
              'footprint_medium_high': False, 'footprint_unknown': False, 'footprint_skipped': False}
    rows = [{**common, 'id': b'a'*16, 'fingerprint': b'x'*32, 'hazard': 3},
            {**common, 'id': b'b'*16, 'fingerprint': b'y'*32, 'hazard': 4}]
    first = tmp_path / 'a.parquet'; second = tmp_path / 'b.parquet'
    pq.write_table(pa.Table.from_pylist(rows), first)
    pq.write_table(pa.Table.from_pylist([rows[0], {**rows[1], 'fingerprint': b'z'*32, 'hazard': 1}]), second)
    con = duckdb.connect()
    reduced_bucket(con, [str(first), str(second)], 0)
    actual = con.execute('SELECT occurrences,variants,hazard,country FROM reduced ORDER BY id').fetchall()
    assert actual == [(2, 1, 3, 0), (2, 2, 252, 0)]
    con.close()


def test_footprint_positive_area_and_unavailable_percentages():
    grid = np.array([[1, 3]], dtype=np.uint8)
    transform = [1, 0, 0, 0, -1, 1]
    assert footprint_hit(shapely.box(.2, .2, 1, .8), grid, transform) == (False, False, False)
    assert footprint_hit(shapely.box(.2, .2, 1.1, .8), grid, transform) == (True, False, False)
    assert summary({255: 10})['medium_high_percent_classified'] is None
    assert summary({})['medium_high_percent_mapped'] is None

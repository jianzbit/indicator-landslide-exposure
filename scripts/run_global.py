"""Resumable global AWS overlay with a global UUID identity reduction."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
import importlib.metadata
import json
import multiprocessing
import os
from pathlib import Path
import time
from urllib.request import urlopen

import duckdb
import numpy as np
import pyarrow.parquet as pq

from global_kernel import CountryIndex, classify_batch
from run_singapore import ROOT, digest, save_json

_CTX = None


def utc():
    return datetime.now(timezone.utc).isoformat()


def process_partition(part, work_dir, signature):
    root = Path(work_dir)
    number = part['index']
    output = root / 'partitions' / f'{number:04}.parquet'
    receipt_path = output.with_suffix('.json')
    if output.exists() and receipt_path.exists():
        receipt = json.loads(receipt_path.read_text())
        if receipt['run_signature'] == signature and digest(output) == receipt['output_sha256']:
            return receipt
        raise ValueError('Checkpoint identity mismatch')
    start = time.monotonic()
    import pyarrow as pa
    pa.set_cpu_count(2)
    raw = root / 'scratch' / f'{number:04}.source.parquet'
    temporary = root / 'scratch' / f'{number:04}.unsorted.parquet'
    for attempt in range(3):
        try:
            with urlopen(part['url'], timeout=120) as response, raw.open('wb') as stream:
                while block := response.read(8*1024*1024):
                    stream.write(block)
            if raw.stat().st_size != part['bytes']:
                raise ValueError('Source byte count differs from STAC')
            break
        except Exception:
            if attempt == 2:
                raise
            time.sleep(attempt+1)
    source_hash = digest(raw)
    source = pq.ParquetFile(raw)
    if source.metadata.num_rows != part['rows']:
        raise ValueError('Source row count differs from STAC')
    tally, offset, writer = Counter(), 0, None
    try:
        for batch in source.iter_batches(batch_size=_CTX['batch_size'],
                                        columns=['id', 'geometry', 'sources']):
            result, audit = classify_batch(batch, _CTX['countries'], _CTX['raster'],
                _CTX['transform'], number, offset)
            if writer is None:
                writer = pq.ParquetWriter(temporary, result.schema, compression='zstd')
            writer.write_table(result)
            tally.update(audit)
            offset += len(batch)
    finally:
        if writer is not None:
            writer.close()
    if offset != part['rows']:
        raise ValueError('Incomplete source scan')
    connection = duckdb.connect()
    try:
        connection.execute('SET memory_limit=?', [_CTX['sort_memory']])
        connection.execute('SET threads=1')
        connection.execute('SET temp_directory=?', [str(root / 'scratch' / f'sort-{number:04}')])
        connection.execute("COPY (SELECT * FROM read_parquet(?) ORDER BY bucket,id) TO ? "
                           "(FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 16384)",
                           [str(temporary), str(output)])
    finally:
        connection.close()
    receipt = {'source': part, 'source_sha256': source_hash, 'audit': dict(tally),
               'run_signature': signature, 'output_sha256': digest(output),
               'output_bytes': output.stat().st_size, 'completed_at': utc(),
               'elapsed_seconds': round(time.monotonic()-start, 3)}
    save_json(receipt_path, receipt)
    raw.unlink()
    temporary.unlink()
    return receipt


def reduced_bucket(connection, paths, bucket):
    connection.execute('DROP TABLE IF EXISTS reduced')
    # An identity conflict stays in the global denominator as unavailable hazard.
    # Country ownership is retained only if every occurrence agrees on one owner.
    connection.execute('''CREATE TEMP TABLE reduced AS
        SELECT id, count(*) AS occurrences,
          count(DISTINCT fingerprint) AS variants,
          CASE WHEN min(country)=max(country) THEN min(country) ELSE -2 END AS country,
          CASE WHEN count(DISTINCT fingerprint)>1 THEN 252 ELSE min(hazard) END AS hazard,
          CASE WHEN min(centroid_country)=max(centroid_country) THEN min(centroid_country) ELSE -2 END AS centroid_country,
          CASE WHEN count(DISTINCT fingerprint)>1 THEN 252 ELSE min(centroid_hazard) END AS centroid_hazard,
          min(raster_row) AS raster_row, min(raster_col) AS raster_col,
          bool_or(footprint_sample) AS footprint_sample,
          bool_or(footprint_medium_high) AS footprint_medium_high,
          bool_or(footprint_unknown) AS footprint_unknown,
          bool_or(footprint_skipped) AS footprint_skipped
        FROM read_parquet(?,hive_partitioning=false) WHERE bucket=? GROUP BY id''', [paths, bucket])


def summary(counts):
    n = sum(counts.values())
    valid = sum(counts.get(k, 0) for k in [1, 2, 3, 4])
    exposed = counts.get(3, 0) + counts.get(4, 0)
    unknown = n-valid
    return {'mapped_buildings': n, 'classified_buildings': valid,
            'very_low_buildings': counts.get(1, 0), 'low_buildings': counts.get(2, 0),
            'medium_buildings': counts.get(3, 0), 'high_buildings': counts.get(4, 0),
            'medium_high_buildings': exposed, 'unknown_buildings': unknown,
            'source_nodata_255': counts.get(255, 0), 'outside_raster': counts.get(0, 0),
            'invalid_geometry': counts.get(254, 0), 'unclassified_code': counts.get(253, 0),
            'identity_conflict': counts.get(252, 0),
            'classification_coverage_percent': 100*valid/n if n else None,
            'medium_high_percent_mapped': 100*exposed/n if n else None,
            'medium_high_percent_classified': 100*exposed/valid if valid else None,
            'mapped_share_upper_percent': 100*(exposed+unknown)/n if n else None}


def aggregate(paths, countries, root, signature, expected_rows, invalid_ids, publish,
              bucket_count=512, memory_limit='2GB', threads=1):
    connection = duckdb.connect()
    connection.execute('SET memory_limit=?', [memory_limit])
    connection.execute('SET threads=?', [threads])
    connection.execute('SET temp_directory=?', [str(root / 'scratch' / 'reduction')])
    by_country, centroid_counts = {}, {}
    total = Counter()
    audit = Counter()
    grid_dir = root / 'grid_partial'
    grid_dir.mkdir(exist_ok=True)
    try:
        for bucket in range(bucket_count):
            reduced_bucket(connection, paths, bucket)
            for owner, hazard, count in connection.execute(
                    'SELECT country,hazard,count(*) FROM reduced GROUP BY country,hazard').fetchall():
                by_country.setdefault(owner, Counter())[hazard] += count
                total[hazard] += count
            for owner, hazard, count in connection.execute(
                    'SELECT country,centroid_hazard,count(*) FROM reduced GROUP BY country,centroid_hazard').fetchall():
                centroid_counts.setdefault(owner, Counter())[hazard] += count
            columns = ['unique_ids', 'source_rows', 'conflicting_ids', 'centroid_class_changed',
                       'centroid_country_changed', 'footprint_sampled', 'footprint_known_medium_high',
                       'footprint_unknown', 'footprint_skipped']
            values = connection.execute('''SELECT count(*),coalesce(sum(occurrences),0),
                 count(*) FILTER(WHERE variants>1),
                 count(*) FILTER(WHERE hazard<>centroid_hazard),
                 count(*) FILTER(WHERE country<>centroid_country),
                 count(*) FILTER(WHERE footprint_sample AND variants=1),
                 count(*) FILTER(WHERE footprint_sample AND variants=1 AND footprint_medium_high),
                 count(*) FILTER(WHERE footprint_sample AND variants=1 AND footprint_unknown),
                 count(*) FILTER(WHERE footprint_sample AND variants=1 AND footprint_skipped)
                 FROM reduced''').fetchone()
            audit.update(dict(zip(columns, map(int, values))))
            # A 0.1-degree display grid is separate from the native hazard classification.
            # Store integer native-cell grouping at coarser indices for small map outputs.
            target = grid_dir / f'{bucket:03}.parquet'
            connection.execute('''COPY (SELECT country, CAST(floor(raster_row/12.0) AS INTEGER) AS display_row,
                CAST(floor(raster_col/12.0) AS INTEGER) AS display_col,hazard,count(*) AS buildings
                FROM reduced WHERE raster_row>=0 AND raster_col>=0
                GROUP BY country,display_row,display_col,hazard) TO ? (FORMAT PARQUET, COMPRESSION ZSTD)''', [str(target)])
            publish({'status': 'reducing_global_identities', 'completed_buckets': bucket+1,
                     'total_buckets': bucket_count, 'run_signature': signature, 'updated_at': utc()})
        if audit['source_rows'] + invalid_ids != expected_rows:
            raise ValueError('Global source-row reconciliation failed')
        country_rows = []
        for i, iso in enumerate(countries):
            counts = by_country.get(i, Counter())
            country_rows.append({'iso3': iso, 'status': 'computed' if sum(counts.values()) else 'no_mapped_buildings',
                                 **summary(counts), 'centroid_same_frame': summary(centroid_counts.get(i, Counter()))})
        separate = {str(k): summary(v) for k, v in by_country.items() if k < 0}
        assert sum(r['mapped_buildings'] for r in country_rows) + sum(
            r['mapped_buildings'] for r in separate.values()) == audit['unique_ids']
        audit['invalid_id_rows'] = invalid_ids
        audit['identical_duplicate_rows'] = audit['source_rows'] - audit['unique_ids']
        # Count above includes extra occurrences of conflicts; label accurately.
        audit['duplicate_extra_occurrences'] = audit.pop('identical_duplicate_rows')
        result = {'run_signature': signature, 'status': 'all_source_partitions_and_identities_processed',
                  'global_mapped_inventory': summary(total), 'countries': country_rows,
                  'unassigned_country_groups': separate, 'country_status_codes':
                  {'-1': 'no_roster_country', '-2': 'ambiguous_country', '-3': 'invalid_geometry'},
                  'audit': dict(audit), 'scientific_accuracy_validated': False,
                  'physical_building_census_complete': False, 'completed_at': utc()}
        save_json(root / 'results/global_results.json', result)
        connection.execute('''COPY (SELECT country,display_row,display_col,hazard,sum(buildings) AS buildings
             FROM read_parquet(?) GROUP BY country,display_row,display_col,hazard)
             TO ? (FORMAT PARQUET, COMPRESSION ZSTD)''',
             [str(grid_dir / '*.parquet'), str(root / 'results/global_display_grid.parquet')])
        import csv
        with (root / 'results/country_results.csv').open('w') as stream:
            flat = [{k: v for k, v in r.items() if k != 'centroid_same_frame'} for r in country_rows]
            writer = csv.DictWriter(stream, fieldnames=list(flat[0]), lineterminator='\n')
            writer.writeheader(); writer.writerows(flat)
        return result
    finally:
        connection.close()


def run(root, config_path, max_files=None, local_sources=None, s3_bucket=None, prefix=None):
    global _CTX
    start = time.monotonic()
    root = Path(root)
    for folder in ['scratch', 'partitions', 'results']:
        (root / folder).mkdir(parents=True, exist_ok=True)
    config = json.loads(Path(config_path).read_text())
    environment = {name: importlib.metadata.version(name) for name in
                   ['numpy', 'pyarrow', 'rasterio', 'shapely', 'duckdb', 'boto3']}
    import hashlib
    signature = hashlib.sha256(json.dumps({'config': config, 'kernel': digest(Path(__file__).with_name('global_kernel.py')),
         'runner': digest(Path(__file__)), 'boundary_manifest': digest(ROOT / config['boundary_manifest']),
         'source_code': json.loads((ROOT / 'data/global_inputs/source_code.json').read_text())
             if (ROOT / 'data/global_inputs/source_code.json').exists() else {'mode': 'local-development'},
         'environment': environment}, sort_keys=True).encode()).hexdigest()
    country_index = CountryIndex.load(ROOT / 'data/global_inputs')
    meta = json.loads((ROOT / 'data/global_inputs/hazard.json').read_text())
    array = np.load(ROOT / 'data/global_inputs/hazard.npy', mmap_mode='r')
    assert digest(ROOT / 'data/global_inputs/hazard.npy') == meta['npy_sha256']
    assert meta['source_sha256'] == config['hazard_original_sha256']
    _CTX = {'countries': country_index, 'raster': array, 'transform': meta['transform'],
            'batch_size': config['batch_size'], 'sort_memory': config['sort_memory']}
    s3 = None
    if s3_bucket:
        import boto3
        s3 = boto3.client('s3', region_name=config['aws']['region'])

    def upload(path, key):
        if s3:
            s3.upload_file(str(path), s3_bucket, prefix + '/' + key)

    def publish(state):
        state['environment'] = environment
        state['elapsed_seconds'] = round(time.monotonic()-start, 1)
        save_json(root / 'status.json', state)
        upload(root / 'status.json', 'status.json')
        print(json.dumps(state), flush=True)

    provenance = {'indicator_id': config['indicator_id'], 'method_version': config['method_version'],
        'run_signature': signature, 'configuration': config, 'environment': environment,
        'source_code': json.loads((ROOT / 'data/global_inputs/source_code.json').read_text())
            if (ROOT / 'data/global_inputs/source_code.json').exists() else {'mode': 'local-development'},
        'hazard': meta, 'boundary_inputs': json.loads((ROOT / 'data/global_inputs/boundaries.json').read_text()),
        'kernel_sha256': digest(Path(__file__).with_name('global_kernel.py')),
        'runner_sha256': digest(Path(__file__)), 'prepared_at': utc(),
        'scientific_accuracy_validated': False}
    save_json(root / 'results/run_provenance.json', provenance)
    upload(root / 'results/run_provenance.json', 'results/run_provenance.json')

    # Singapore's source file is the first benchmark, then all remaining files.
    parts = sorted(config['source_files'], key=lambda x: (x['id'] != '00339', x['index']))
    if local_sources:
        mapping = json.loads(Path(local_sources).read_text())
        parts = [{**p, **mapping[str(p['index'])]} for p in parts if str(p['index']) in mapping]
    if max_files:
        parts = parts[:max_files]
    receipts, failures = [], []
    publish({'status': 'processing_source_partitions', 'completed_files': 0,
             'selected_files': len(parts), 'global_files': config['partition_count'],
             'run_signature': signature, 'started_at': utc()})
    try:
        pending = []
        for part in parts:
            output = root / 'partitions' / f"{part['index']:04}.parquet"
            receipt_path = output.with_suffix('.json')
            if s3 and not output.exists():
                try:
                    s3.download_file(s3_bucket, prefix + f"/partitions/{part['index']:04}.json", str(receipt_path))
                    saved = json.loads(receipt_path.read_text())
                    if saved['run_signature'] != signature:
                        raise ValueError('Remote checkpoint uses another run signature')
                    s3.download_file(s3_bucket, prefix + f"/partitions/{part['index']:04}.parquet", str(output))
                except s3.exceptions.ClientError as error:
                    if error.response['Error']['Code'] not in ['404', 'NoSuchKey']:
                        raise
            pending.append(part)
        # Fork before Arrow/DuckDB processing in the parent can create native thread pools.
        first, rest = pending[0], pending[1:]
        with ProcessPoolExecutor(max_workers=config['workers'],
                mp_context=multiprocessing.get_context('fork')) as pool:
            receipt = pool.submit(process_partition, first, root, signature).result()
            receipts.append(receipt)
            upload(root / 'partitions' / f"{first['index']:04}.parquet", f"partitions/{first['index']:04}.parquet")
            upload(root / 'partitions' / f"{first['index']:04}.json", f"partitions/{first['index']:04}.json")
            estimate = receipt['elapsed_seconds'] * sum(p['rows'] for p in rest) / first['rows'] / config['workers']
            cache_estimate = receipt['output_bytes'] * config['source_rows'] / first['rows']
            publish({'status': 'first_partition_benchmarked', 'completed_files': 1,
                     'global_files': config['partition_count'], 'first_partition': receipt,
                     'rough_remaining_scan_seconds': estimate,
                     'rough_total_partition_cache_bytes': cache_estimate,
                     'estimate_excludes_global_reduction': True, 'run_signature': signature})
            if estimate + (time.monotonic()-start) > config['aws']['max_runtime_hours']*3600*0.8:
                raise RuntimeError('Measured scan estimate exceeds bounded allocation; checkpoint retained')
            if cache_estimate > config['aws']['volume_gb'] * 1024**3 * 0.75:
                raise RuntimeError('Estimated partition cache exceeds bounded scratch allocation')
            tasks = {pool.submit(process_partition, p, root, signature): p for p in rest}
            for future in as_completed(tasks):
                part = tasks[future]
                try:
                    receipt = future.result()
                    receipts.append(receipt)
                    upload(root / 'partitions' / f"{part['index']:04}.parquet", f"partitions/{part['index']:04}.parquet")
                    upload(root / 'partitions' / f"{part['index']:04}.json", f"partitions/{part['index']:04}.json")
                except Exception as error:
                    failures.append({'index': part['index'], 'error': f'{type(error).__name__}: {error}'})
                publish({'status': 'processing_source_partitions', 'completed_files': len(receipts),
                         'selected_files': len(parts), 'global_files': config['partition_count'],
                         'failures': failures, 'source_rows_processed': sum(r['audit']['input_rows'] for r in receipts),
                         'run_signature': signature, 'updated_at': utc()})
        if failures:
            raise RuntimeError('Source partitions failed; national results withheld')
        save_json(root / 'results/partition_receipts.json', receipts)
        upload(root / 'results/partition_receipts.json', 'results/partition_receipts.json')
        if len(parts) != config['partition_count'] or local_sources:
            publish({'status': 'limited_partition_test', 'completed_files': len(receipts),
                     'run_signature': signature, 'national_results': None})
            return
        paths = [str(root / 'partitions' / f"{p['index']:04}.parquet") for p in parts]
        result = aggregate(paths, country_index.countries, root, signature, config['source_rows'],
                    sum(r['audit']['invalid_id_rows'] for r in receipts), publish,
                    config['identity_buckets'], config['reduction_memory'], config['reduction_threads'])
        for path in (root / 'results').iterdir():
            upload(path, 'results/' + path.name)
        publish({'status': result['status'], 'run_signature': signature,
                 'mapped_buildings': result['global_mapped_inventory']['mapped_buildings'],
                 'completed_files': len(receipts), 'completed_at': utc()})
    except BaseException as error:
        publish({'status': 'execution_failed', 'run_signature': signature,
                 'error': f'{type(error).__name__}: {error}',
                 'completed_files': len(receipts), 'national_results': None, 'failed_at': utc()})
        raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT / 'data/global_run')
    parser.add_argument('--config', type=Path, default=ROOT / 'config/global.json')
    parser.add_argument('--max-files', type=int)
    parser.add_argument('--local-sources', type=Path)
    parser.add_argument('--s3-bucket')
    parser.add_argument('--prefix')
    args = parser.parse_args()
    run(args.root, args.config, args.max_files, args.local_sources, args.s3_bucket, args.prefix)

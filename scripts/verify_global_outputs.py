"""Reconcile downloaded global aggregates and receipts without rerunning AWS."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import re

import duckdb

from run_singapore import ROOT, digest, save_json


def verify(directory):
    directory = Path(directory)
    config = json.loads((ROOT / 'config/global.json').read_text())
    result = json.loads((directory / 'global_results.json').read_text())
    provenance = json.loads((directory / 'run_provenance.json').read_text())
    receipts = json.loads((directory / 'partition_receipts.json').read_text())
    log_states = [json.loads(line) for line in (directory / 'bootstrap.log').read_text().splitlines()
                  if line.startswith('{"status":')]
    buckets = {s['completed_buckets'] for s in log_states if s['status'] == 'reducing_global_identities'}
    assert buckets == set(range(1, 513))
    assert log_states[-1]['status'] == result['status'] == 'all_source_partitions_and_identities_processed'
    assert provenance['configuration'] == config
    assert result['run_signature'] == provenance['run_signature']
    assert provenance['kernel_sha256'] == digest(ROOT / 'scripts/global_kernel.py')
    assert provenance['runner_sha256'] == digest(ROOT / 'scripts/run_global.py')
    manifest = {p['index']: p for p in config['source_files']}
    assert len(receipts) == len(manifest) == config['partition_count'] == 512
    assert len({r['source']['index'] for r in receipts}) == len(receipts)
    tally = Counter()
    for receipt in receipts:
        assert receipt['source'] == manifest[receipt['source']['index']]
        assert receipt['run_signature'] == result['run_signature']
        for key in ['source_sha256', 'output_sha256']:
            assert re.fullmatch('[0-9a-f]{64}', receipt[key])
        audit = receipt['audit']
        assert audit['input_rows'] == receipt['source']['rows']
        assert audit['retained_rows'] + audit['invalid_id_rows'] == audit['input_rows']
        tally.update(audit)
    assert tally['input_rows'] == config['source_rows'] == result['audit']['source_rows']
    assert tally['retained_rows'] == result['audit']['source_rows']
    assert tally['invalid_id_rows'] == result['audit']['invalid_id_rows'] == 0
    countries = result['countries']
    assert [r['iso3'] for r in countries] == provenance['boundary_inputs']['countries']
    assert len(countries) == 195
    groups = countries + list(result['unassigned_country_groups'].values())
    count_keys = [k for k in result['global_mapped_inventory'] if k.endswith('_buildings')]
    count_keys += ['source_nodata_255', 'outside_raster', 'invalid_geometry',
                   'unclassified_code', 'identity_conflict']
    for key in count_keys:
        assert sum(r[key] for r in groups) == result['global_mapped_inventory'][key], key
    for row in groups + [result['global_mapped_inventory']]:
        assert row['mapped_buildings'] == row['classified_buildings'] + row['unknown_buildings']
        assert row['classified_buildings'] == sum(row[k+'_buildings'] for k in ['very_low', 'low', 'medium', 'high'])
        assert row['medium_high_buildings'] == row['medium_buildings'] + row['high_buildings']
        assert row['unknown_buildings'] == sum(row[k] for k in ['source_nodata_255', 'outside_raster',
                                                             'invalid_geometry', 'unclassified_code', 'identity_conflict'])
    assert result['audit']['unique_ids'] == result['global_mapped_inventory']['mapped_buildings']
    assert result['audit']['unique_ids'] + result['audit']['duplicate_extra_occurrences'] == tally['retained_rows']
    with (directory / 'country_results.csv').open() as stream:
        csv_rows = list(csv.DictReader(stream))
    assert len(csv_rows) == len(countries)
    for csv_row, row in zip(csv_rows, countries):
        assert csv_row == {k: '' if v is None else str(v) for k, v in row.items() if k != 'centroid_same_frame'}
    singapore = next(r for r in countries if r['iso3'] == 'SGP')
    pilot = json.loads((ROOT / 'results/global_kernel_singapore_check.json').read_text())['pilot']['summary']
    assert {k: singapore[k] for k in pilot} == pilot
    # Reconcile every located source class in the independently read display grid.
    # Outside-extent observations need not have valid display coordinates.
    class_fields = {1: 'very_low_buildings', 2: 'low_buildings', 3: 'medium_buildings',
                    4: 'high_buildings', 255: 'source_nodata_255'}
    connection = duckdb.connect()
    try:
        grid = {(owner, hazard): int(n) for owner, hazard, n in connection.execute(
            'SELECT country,hazard,sum(buildings) FROM read_parquet(?) GROUP BY country,hazard',
            [str(directory / 'global_display_grid.parquet')]).fetchall()}
    finally:
        connection.close()
    owners = {i: row for i, row in enumerate(countries)}
    owners.update({int(k): v for k, v in result['unassigned_country_groups'].items()})
    for owner, row in owners.items():
        for hazard, field in class_fields.items():
            assert grid.get((owner, hazard), 0) == row[field], (owner, hazard)
    assert result['audit']['conflicting_ids'] == 0
    return {'verification_passed': True, 'source_files_reconciled': len(receipts),
            'identity_buckets_completed_in_bootstrap_log': len(buckets),
            'source_rows_reconciled': tally['input_rows'], 'countries_reconciled': len(countries),
            'global_class_and_country_totals_reconciled': True,
            'country_csv_matches_json': True, 'singapore_exact_pilot_regression': True,
            'display_grid_located_classes_match_country_totals': True,
            'source_code_and_configuration_match': True,
            'scope': 'Aggregate/receipt verification; no full cache rehash, source rescan, or independent hazard accuracy validation.',
            'files': {p.name: {'sha256': digest(p), 'bytes': p.stat().st_size}
                      for p in sorted(directory.iterdir()) if p.suffix in ['.json', '.csv', '.parquet']}}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, default=ROOT / 'data/aws/retrieved')
    parser.add_argument('--output', type=Path, default=ROOT / 'results/global_aws_completion/verification.json')
    args = parser.parse_args()
    report = verify(args.directory)
    save_json(args.output, report)
    print(json.dumps(report, indent=2))

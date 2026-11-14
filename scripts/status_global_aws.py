"""Read the private AWS run status without changing cloud resources."""
import argparse
import json
from pathlib import Path

import boto3

from run_singapore import ROOT, save_json


def status(console=False):
    path = ROOT / 'data/aws/launch.json'
    if not path.exists():
        path = ROOT / 'results/global_aws_launch.json'
    launch = json.loads(path.read_text())
    ec2 = boto3.client('ec2', region_name=launch['region'])
    s3 = boto3.client('s3', region_name=launch['region'])
    instance = ec2.describe_instances(InstanceIds=[launch['instance_id']])['Reservations'][0]['Instances'][0]
    result = {'instance_id': launch['instance_id'], 'instance_state': instance['State']['Name'],
              'region': launch['region'], 'budget_usd': launch['budget_usd']}
    try:
        value = s3.get_object(Bucket=launch['bucket'], Key=launch['prefix'] + '/status.json')
        result['worker'] = json.loads(value['Body'].read())
    except s3.exceptions.NoSuchKey:
        result['worker'] = {'status': 'bootstrap_or_index_initialization'}
    save_json(ROOT / 'data/aws/current_status.json', result)
    print(json.dumps(result, indent=2))
    if console:
        text = ec2.get_console_output(InstanceId=launch['instance_id'], Latest=True).get('Output', '')
        (ROOT / 'data/aws/console.log').write_text(text)
        print('\n'.join(text.splitlines()[-20:]))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--console', action='store_true')
    status(parser.parse_args().console)

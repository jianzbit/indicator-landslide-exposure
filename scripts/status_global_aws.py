"""Read the private AWS run status without changing cloud resources."""
import argparse
import json
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

from run_singapore import ROOT, save_json


def status(console=False):
    path = ROOT / 'data/aws/launch.json'
    if not path.exists():
        path = ROOT / 'results/global_aws_launch.json'
    launch = json.loads(path.read_text())
    ec2 = boto3.client('ec2', region_name=launch['region'])
    s3 = boto3.client('s3', region_name=launch['region'])
    try:
        reservations = ec2.describe_instances(InstanceIds=[launch['instance_id']])['Reservations']
    except ClientError as error:
        if error.response['Error']['Code'] != 'InvalidInstanceID.NotFound':
            raise
        reservations = []
    instances = [item for reservation in reservations for item in reservation['Instances']]
    # Terminated instances eventually disappear from DescribeInstances. The S3
    # completion receipt remains available independently of that EC2 retention.
    instance_state = instances[0]['State']['Name'] if instances else 'not_listed'
    result = {'instance_id': launch['instance_id'], 'instance_state': instance_state,
              'region': launch['region'], 'budget_usd': launch['budget_usd']}
    try:
        value = s3.get_object(Bucket=launch['bucket'], Key=launch['prefix'] + '/status.json')
        result['worker'] = json.loads(value['Body'].read())
    except s3.exceptions.NoSuchKey:
        result['worker'] = {'status': 'bootstrap_or_index_initialization'}
    save_json(ROOT / 'data/aws/current_status.json', result)
    print(json.dumps(result, indent=2))
    if console and instances:
        text = ec2.get_console_output(InstanceId=launch['instance_id'], Latest=True).get('Output', '')
        (ROOT / 'data/aws/console.log').write_text(text)
        print('\n'.join(text.splitlines()[-20:]))
    elif console:
        value = s3.get_object(Bucket=launch['bucket'], Key=launch['prefix'] + '/bootstrap.log')
        text = value['Body'].read().decode('utf-8', errors='replace')
        (ROOT / 'data/aws/console.log').write_text(text)
        print('\n'.join(text.splitlines()[-20:]))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--console', action='store_true')
    status(parser.parse_args().console)

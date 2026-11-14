"""Create one bounded private EC2/S3 run in the explicitly selected AWS account."""
import argparse
import hashlib
import json
from pathlib import Path
import tarfile
import time
import subprocess

import boto3
from botocore.exceptions import ClientError

from run_singapore import ROOT, digest, save_json


def make_package():
    if subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT, text=True).strip():
        raise ValueError('Commit the exact source tree before packaging the AWS run')
    source_code = {'repository': 'jianzbit/indicator-landslide-exposure',
                   'commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                   'tree': subprocess.check_output(['git', 'rev-parse', 'HEAD^{tree}'], cwd=ROOT, text=True).strip()}
    save_json(ROOT / 'data/global_inputs/source_code.json', source_code)
    target = ROOT / 'data/aws/global_package.tar.gz'
    target.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(target, 'w:gz', compresslevel=2) as archive:
        for folder in ['scripts', 'config', 'data/global_inputs']:
            for path in sorted((ROOT / folder).rglob('*')):
                if path.is_file() and '__pycache__' not in path.parts:
                    archive.add(path, arcname=str(path.relative_to(ROOT)))
        archive.add(ROOT / 'requirements-aws.txt', arcname='requirements-aws.txt')
    return target


def launch():
    config = json.loads((ROOT / 'config/global.json').read_text())
    spec = config['aws']
    if spec['user_budget_usd'] != 10 or spec['max_runtime_hours'] > 36:
        raise ValueError('This deployment is authorized for one allocation within USD10')
    receipts = ROOT / 'data/aws/launch.json'
    if receipts.exists():
        raise RuntimeError('Launch receipt already exists; no automatic replacement instance')
    session = boto3.Session(region_name=spec['region'])
    identity = session.client('sts').get_caller_identity()
    if identity['Account'] != '884776996556':
        raise ValueError('Configured AWS account changed')
    package = make_package()
    package_hash = digest(package)
    s3, iam, ec2 = session.client('s3'), session.client('iam'), session.client('ec2')
    bucket, prefix = spec['bucket'], spec['run_prefix']
    try:
        s3.head_bucket(Bucket=bucket)
    except ClientError as error:
        if error.response['Error']['Code'] not in ['404', 'NoSuchBucket']:
            raise
        s3.create_bucket(Bucket=bucket, CreateBucketConfiguration={'LocationConstraint': spec['region']},
                        ObjectOwnership='BucketOwnerEnforced')
    s3.put_public_access_block(Bucket=bucket, PublicAccessBlockConfiguration={
        'BlockPublicAcls': True, 'IgnorePublicAcls': True,
        'BlockPublicPolicy': True, 'RestrictPublicBuckets': True})
    s3.put_bucket_encryption(Bucket=bucket, ServerSideEncryptionConfiguration={
        'Rules': [{'ApplyServerSideEncryptionByDefault': {'SSEAlgorithm': 'AES256'}}]})
    s3.put_bucket_tagging(Bucket=bucket, Tagging={'TagSet': [
        {'Key': 'Project', 'Value': 'jianzbit-landslide'},
        {'Key': 'Indicator', 'Value': config['indicator_id']}]})
    s3.put_bucket_lifecycle_configuration(Bucket=bucket, LifecycleConfiguration={'Rules': [
        {'ID': 'Expire-regenerable-partition-cache', 'Status': 'Enabled',
         'Filter': {'Prefix': prefix + '/partitions/'}, 'Expiration': {'Days': 7},
         'AbortIncompleteMultipartUpload': {'DaysAfterInitiation': 1}}]})
    package_key = prefix + '/inputs/' + package_hash + '.tar.gz'
    s3.upload_file(str(package), bucket, package_key)
    role_name = 'jianzbit-landslide-global-20261114'
    trust = {'Version': '2012-10-17', 'Statement': [{'Effect': 'Allow',
        'Principal': {'Service': 'ec2.amazonaws.com'}, 'Action': 'sts:AssumeRole'}]}
    try:
        iam.create_role(RoleName=role_name, AssumeRolePolicyDocument=json.dumps(trust),
                        Description='Single private landslide batch worker; bucket-scoped access',
                        Tags=[{'Key': 'Project', 'Value': 'jianzbit-landslide'}])
    except iam.exceptions.EntityAlreadyExistsException:
        tags = iam.list_role_tags(RoleName=role_name)['Tags']
        if {'Key': 'Project', 'Value': 'jianzbit-landslide'} not in tags:
            raise ValueError('Existing IAM role is not owned by this task')
    policy = {'Version': '2012-10-17', 'Statement': [
        {'Effect': 'Allow', 'Action': ['s3:ListBucket', 's3:GetBucketLocation'],
         'Resource': 'arn:aws:s3:::' + bucket},
        {'Effect': 'Allow', 'Action': ['s3:GetObject', 's3:PutObject', 's3:AbortMultipartUpload'],
         'Resource': 'arn:aws:s3:::' + bucket + '/' + prefix + '/*'}]}
    iam.put_role_policy(RoleName=role_name, PolicyName='PrivateRunObjectsOnly', PolicyDocument=json.dumps(policy))
    try:
        iam.create_instance_profile(InstanceProfileName=role_name)
        iam.add_role_to_instance_profile(InstanceProfileName=role_name, RoleName=role_name)
    except iam.exceptions.EntityAlreadyExistsException:
        profile = iam.get_instance_profile(InstanceProfileName=role_name)['InstanceProfile']
        if not profile['Roles']:
            iam.add_role_to_instance_profile(InstanceProfileName=role_name, RoleName=role_name)
        elif [r['RoleName'] for r in profile['Roles']] != [role_name]:
            raise ValueError('Instance profile belongs to another task')
    vpcs = ec2.describe_vpcs(Filters=[{'Name': 'isDefault', 'Values': ['true']}])['Vpcs']
    if len(vpcs) != 1:
        raise ValueError('Expected one default VPC')
    vpc = vpcs[0]['VpcId']
    name = 'jianzbit-landslide-no-ingress'
    existing = ec2.describe_security_groups(Filters=[{'Name': 'group-name', 'Values': [name]},
                                                    {'Name': 'vpc-id', 'Values': [vpc]}])['SecurityGroups']
    if existing:
        group = existing[0]['GroupId']
        if existing[0]['IpPermissions']:
            raise ValueError('Worker security group unexpectedly permits inbound traffic')
    else:
        group = ec2.create_security_group(GroupName=name,
                    Description='Landslide worker: no inbound; HTTP and HTTPS outbound', VpcId=vpc)['GroupId']
        ec2.revoke_security_group_egress(GroupId=group, IpPermissions=[{
            'IpProtocol': '-1', 'IpRanges': [{'CidrIp': '0.0.0.0/0'}]}])
        ec2.authorize_security_group_egress(GroupId=group, IpPermissions=[
            {'IpProtocol': 'tcp', 'FromPort': port, 'ToPort': port,
             'IpRanges': [{'CidrIp': '0.0.0.0/0'}]} for port in [80, 443]])
    subnets = ec2.describe_subnets(Filters=[{'Name': 'vpc-id', 'Values': [vpc]},
                              {'Name': 'default-for-az', 'Values': ['true']}])['Subnets']
    subnet = sorted(subnets, key=lambda x: x['AvailabilityZone'])[0]['SubnetId']
    ami = session.client('ssm').get_parameter(Name=
        '/aws/service/canonical/ubuntu/server/24.04/stable/current/amd64/hvm/ebs-gp3/ami-id')['Parameter']['Value']
    userdata = '''#!/bin/bash
set -euo pipefail
exec > >(tee -a /var/log/landslide-bootstrap.log) 2>&1
systemd-run --unit=landslide-hard-stop --on-active=HARD_HOURS /sbin/shutdown -h now
finish() {
  /opt/landslide-venv/bin/python - <<'PYLOG' || true
import boto3
boto3.client('s3',region_name=REGION).upload_file('/var/log/landslide-bootstrap.log',BUCKET,PREFIX+'/bootstrap.log')
PYLOG
  /sbin/shutdown -h now
}
trap finish EXIT
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq python3-venv python3-pip
python3 -m venv /opt/landslide-venv
/opt/landslide-venv/bin/pip install --only-binary=:all: boto3==1.44.3
mkdir -p /opt/landslide
/opt/landslide-venv/bin/python - <<'PYPACK'
import boto3,hashlib
p='/opt/global_package.tar.gz'
boto3.client('s3',region_name=REGION).download_file(BUCKET,PACKAGE_KEY,p)
assert hashlib.sha256(open(p,'rb').read()).hexdigest()==PACKAGE_HASH
PYPACK
tar -xzf /opt/global_package.tar.gz -C /opt/landslide
/opt/landslide-venv/bin/pip install --only-binary=:all: -r /opt/landslide/requirements-aws.txt
cd /opt/landslide
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MALLOC_ARENA_MAX=2
timeout --signal=TERM WORKER_HOURS /opt/landslide-venv/bin/python -u scripts/run_global.py --root /opt/global-work --s3-bucket BUCKET_ARG --prefix PREFIX_ARG
'''
    import shlex
    substitutions = {'PACKAGE_HASH': repr(package_hash), 'PACKAGE_KEY': repr(package_key),
                     'HARD_HOURS': str(spec['max_runtime_hours']) + 'h',
                     'WORKER_HOURS': str(spec['worker_timeout_hours']) + 'h',
                     'BUCKET_ARG': shlex.quote(bucket), 'PREFIX_ARG': shlex.quote(prefix),
                     'REGION': repr(spec['region']), 'BUCKET': repr(bucket), 'PREFIX': repr(prefix)}
    for key, value in substitutions.items():
        userdata = userdata.replace(key, value)
    # No account credentials enter user data; EC2 receives only the scoped role.
    save_json(ROOT / 'data/aws/proposed_launch.json', {
        'account': identity['Account'], 'region': spec['region'], 'ami': ami,
        'instance_type': spec['instance_type'], 'bucket': bucket, 'prefix': prefix,
        'package_sha256': package_hash, 'package_bytes': package.stat().st_size,
        'budget_usd': 10, 'max_allocation_hours': spec['max_runtime_hours'],
        'max_compute_usd': spec['compute_ceiling_usd'],
        'estimated_temp_ebs_usd': spec['temp_ebs_allowance_usd'],
        'intermediate_storage_allowance_usd': spec['storage_allowance_usd'],
        'request_and_public_ipv4_allowance_usd': spec['requests_ipv4_allowance_usd'],
        'contingency_usd': spec['contingency_usd'],
        'intermediate_retention_days': 7, 'security_group': group,
        'instance_profile': role_name, 'no_inbound_access': True})
    save_json(ROOT / 'data/aws/bootstrap.json', {'userdata': userdata})
    token = hashlib.sha256((bucket + prefix + package_hash).encode()).hexdigest()
    for attempt in range(6):
        try:
            response = ec2.run_instances(ImageId=ami, InstanceType=spec['instance_type'],
                MinCount=1, MaxCount=1, ClientToken=token,
                IamInstanceProfile={'Name': role_name}, UserData=userdata,
                InstanceInitiatedShutdownBehavior='terminate',
                MetadataOptions={'HttpTokens': 'required', 'HttpPutResponseHopLimit': 1},
                NetworkInterfaces=[{'DeviceIndex': 0, 'SubnetId': subnet,
                                    'Groups': [group], 'AssociatePublicIpAddress': True}],
                BlockDeviceMappings=[{'DeviceName': '/dev/sda1', 'Ebs': {
                    'VolumeSize': spec['volume_gb'], 'VolumeType': 'gp3', 'Iops': 3000,
                    'Throughput': 250, 'Encrypted': True, 'DeleteOnTermination': True}}],
                TagSpecifications=[{'ResourceType': kind, 'Tags': [
                    {'Key': 'Name', 'Value': 'jianzbit-landslide-global'},
                    {'Key': 'Project', 'Value': 'jianzbit-landslide'},
                    {'Key': 'BudgetUSD', 'Value': '10'}]} for kind in ['instance', 'volume']])
            break
        except ClientError as error:
            if attempt == 5 or error.response['Error']['Code'] != 'InvalidParameterValue':
                raise
            time.sleep(5)
    instance = response['Instances'][0]
    result = json.loads((ROOT / 'data/aws/proposed_launch.json').read_text())
    result.update(instance_id=instance['InstanceId'], launch_time=instance['LaunchTime'].isoformat(),
                  client_token=token, state=instance['State']['Name'])
    save_json(receipts, result)
    s3.upload_file(str(receipts), bucket, prefix + '/launch.json')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--package-only', action='store_true')
    args = parser.parse_args()
    if args.package_only:
        print(make_package())
    else:
        launch()

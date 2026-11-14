"""Acquire the frozen public inputs without replacing a changed source silently."""
from pathlib import Path
import json
import subprocess
import sys
import shutil
import zipfile
from urllib.request import urlopen

import pyarrow.compute as pc
import pyarrow.dataset as ds
import pyarrow.fs as fs
import pyarrow.parquet as pq

from run_singapore import ROOT, digest


def acquire():
    config = json.loads((ROOT/"config/singapore.json").read_text())
    raw = ROOT/"data/raw"
    raw.mkdir(parents=True, exist_ok=True)
    for name, url in config["static_input_urls"].items():
        target = raw/name
        if not target.exists():
            temp = target.with_suffix(target.suffix+".partial")
            with urlopen(url, timeout=60) as response, temp.open("wb") as stream:
                while chunk := response.read(1024*1024):
                    stream.write(chunk)
            if digest(temp) != config["static_input_sha256"][name]:
                raise ValueError(f"Source bytes changed: {name}; retain partial file and review")
            temp.rename(target)
        if digest(target) != config["static_input_sha256"][name]:
            raise ValueError(f"Frozen local bytes changed: {name}")
    for archive, members in config.get("archive_members", {}).items():
        with zipfile.ZipFile(raw/archive) as source:
            for member, name in members.items():
                target = raw/name
                if not target.exists():
                    with source.open(member) as stream, target.open("wb") as output:
                        shutil.copyfileobj(stream, output)
                if digest(target) != config["static_input_sha256"][name]:
                    raise ValueError(f"Original archive member differs: {name}")
    target = raw/"sgp_buildings_bbox.parquet"
    if not target.exists():
        paths = [url.removeprefix("s3://") for url in config["building_partition_s3_urls"]]
        dataset = ds.dataset(paths, filesystem=fs.S3FileSystem(anonymous=True, region="us-west-2"))
        xmin, ymin, xmax, ymax = config["query_bbox"]
        selected = ((pc.field("bbox", "xmin") < xmax) & (pc.field("bbox", "xmax") > xmin)
                    & (pc.field("bbox", "ymin") < ymax) & (pc.field("bbox", "ymax") > ymin))
        temp = target.with_suffix(".partial.parquet")
        with pq.ParquetWriter(temp, dataset.schema, compression="zstd") as writer:
            for batch in dataset.to_batches(filter=selected):
                writer.write_batch(batch)
        temp.rename(target)
    subprocess.run([sys.executable, str(ROOT/"scripts/audit_source.py")], check=True)
    subprocess.run([sys.executable, str(ROOT/"scripts/run_singapore.py")], check=True)


if __name__ == "__main__":
    acquire()

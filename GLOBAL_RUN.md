# Global AWS run

The global research run was launched on **14 November 2026 at 18:12 Toronto time** (23:12 UTC), using the private implementation at commit `1501261e5f411972cc94981d791028a64b759eda`. Launching computation does not establish completed global results or scientific accuracy.

- AWS Oregon worker: `i-03ea1fe3641110ccd`, `m7i-flex.large`, 2 vCPUs, 8 GiB RAM.
- Input frame: Overture `2026-10-21.0`, 512 source files and 2,533,842,612 source rows. All 195 BIT roster boundaries are hash-pinned.
- User budget: **US$10**. One allocation has a verified US$0.09576/hour compute rate, a 36-hour hard shutdown timer and a 35-hour worker timeout. Successful completion or failure also triggers shutdown and termination. Temporary EBS is deleted on termination. See [the method and cost reservation](METHOD_GLOBAL.md).
- Source NoData 255, outside-raster observations, invalid geometry and identity conflicts remain unavailable hazard. Country ownership exceptions are separate.
- The first complete file provides a scan/cache benchmark. The remaining files are scheduled only if that benchmark fits the resource allocation. All files and the global UUID reduction must reconcile before country estimates are released.
- Private S3 status: `s3://jianzbit-landslide-884776996556-usw2/runs/global-20261114-v1/status.json`.
- Aggregate destination: the same run prefix under `results/`. Regenerable partition checkpoints expire after seven days; code/input package, receipts and aggregates remain private.

The first full source file completed **4,896,092 records in 85.345 seconds**, with no invalid UUIDs, invalid geometries or missing lineage. Its output size projects to approximately **176 GB** of partition cache, within the temporary-disk allocation. A single-file throughput projection suggests roughly **12.25 hours of remaining scanning**, excluding global identity reduction and country aggregation; differing source geometry/lineage complexity can change that estimate. The budget/cache gates passed. An independent readback of the cloud output's Singapore subset exactly reproduced the original class and NoData counts. See [first-partition receipt](results/global_aws_first_partition.json) and [cloud regression](results/global_aws_singapore_check.json). Full global numerical results remain pending.

Read live status with the configured AWS credentials:

```sh
.venv/bin/python scripts/status_global_aws.py
```

Add `--console` to inspect bootstrap diagnostics. These commands only read cloud resources. The launch snapshot is in [global_aws_launch.json](results/global_aws_launch.json); it is not a live completion claim. Code and delivery remain in the user's private `codex/global-aws` branch. No BIT merge has occurred.

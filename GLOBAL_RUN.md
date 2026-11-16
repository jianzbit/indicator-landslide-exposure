# Global AWS run

The global research run **completed on 15 November 2026 at 08:27 Toronto time** (13:27 UTC), after approximately 14 hours 15 minutes from launch. It used the private implementation at commit `1501261e5f411972cc94981d791028a64b759eda`. All 512 source files and all 512 global identity buckets completed. Aggregate and receipt verification passed; independent scientific accuracy remains unvalidated.

The private [Building Landslide Atlas](atlas/README.md) presents these fixed results with country/city navigation, original hazard cells, retained Singapore points and bounded original GeoParquet neighbourhood reads worldwide. Run it locally at `http://127.0.0.1:8788/`; no additional AWS instance is required.

## Completed results

The inventory contains **2,533,842,612** distinct mapped building identities. Of these, **248,714,246** representative points fall in Medium or High landslide hazard classes: **9.8157%** of the mapped inventory, or **9.8831%** of points with an available hazard class. High alone contains **104,458,486** points. Classification coverage is **99.3182%**. The **17,276,663** unavailable observations comprise 17,225,201 publisher NoData=255 cells and 51,462 points outside the raster extent. Missing hazard remains unknown.

Country output covers the 195-country BIT roster. Country-assigned counts plus ownership exceptions reconcile to the global inventory. There are **18,553,143** points without a roster-country owner and **4,820,165** points covered by multiple roster-country boundaries; these groups are reported separately and are not assigned arbitrarily. The Singapore row exactly matches the pilot: 232,804 mapped points, 1,495 Medium/High and 32,235 source NoData points. The global reduction found no duplicate identities, conflicting identities or invalid UUIDs.

Private downloaded aggregates, all source receipts, provenance and verification are in [global_aws_completion](results/global_aws_completion/). The display grid remains in private S3 at `runs/global-20261114-v1/results/global_display_grid.parquet`; a local copy is under ignored `data/aws/retrieved/`. Its SHA-256 is recorded in the verification manifest. Verification reconciled the complete source manifest and row accounting, class/country totals, CSV/JSON agreement, every located display-grid class and the Singapore regression. It did not re-download and rehash the entire 174 GB cache or independently validate hazard accuracy and physical building completeness.

The latest [completion and cost snapshot](results/aws_progress/2026-11-16-completed.json) confirms that EC2 no longer lists the worker and the temporary EBS volume returns `InvalidVolume.NotFound`. The deployment's completion trap initiates shutdown and the instance was configured to terminate and delete its root volume. The exact termination timestamp is no longer available from EC2. Accrued usage is estimated at **US$2.27**, using completion plus five minutes as the shutdown-time proxy and a US$0.20 cumulative request/query allowance. Including the remaining scheduled seven-day cache retention gives approximately **US$3.11**, within the user's US$10 budget. Retained input/aggregate storage continues at a small rate. Cost Explorer still reports estimated near-zero account-wide amounts and the Project cost-allocation tag is inactive, so no final task-attributed invoice is available. No replacement instance was launched.

## Launch and operational record

- AWS Oregon worker: `i-03ea1fe3641110ccd`, `m7i-flex.large`, 2 vCPUs, 8 GiB RAM.
- Input frame: Overture `2026-10-21.0`, 512 source files and 2,533,842,612 source rows. All 195 BIT roster boundaries are hash-pinned.
- User budget: **US$10**. One allocation has a verified US$0.09576/hour compute rate, a 36-hour hard shutdown timer and a 35-hour worker timeout. Successful completion or failure also triggers shutdown and termination. Temporary EBS is deleted on termination. See [the method and cost reservation](METHOD_GLOBAL.md).
- Source NoData 255, outside-raster observations, invalid geometry and identity conflicts remain unavailable hazard. Country ownership exceptions are separate.
- The first complete file provides a scan/cache benchmark. The remaining files are scheduled only if that benchmark fits the resource allocation. All files and the global UUID reduction must reconcile before country estimates are released.
- Private S3 status: `s3://jianzbit-landslide-884776996556-usw2/runs/global-20261114-v1/status.json`.
- Aggregate destination: the same run prefix under `results/`. Regenerable partition checkpoints expire after seven days; code/input package, receipts and aggregates remain private.

The first full source file completed **4,896,092 records in 85.345 seconds**, with no invalid UUIDs, invalid geometries or missing lineage. Its output size projected to approximately **176 GB** of partition cache, within the temporary-disk allocation. The initial single-file estimate was roughly 12.25 hours of remaining scanning, excluding global identity reduction and country aggregation. The budget/cache gates passed. An independent readback of the cloud output's Singapore subset exactly reproduced the original class and NoData counts. See [first-partition receipt](results/global_aws_first_partition.json) and [cloud regression](results/global_aws_singapore_check.json).

Read live status with the configured AWS credentials:

```sh
.venv/bin/python scripts/status_global_aws.py
```

Add `--console` to inspect bootstrap diagnostics. These commands only read cloud resources. The launch snapshot is in [global_aws_launch.json](results/global_aws_launch.json); it is not a live completion claim. Code and delivery remain in the user's private `codex/global-aws` branch. No BIT merge has occurred.

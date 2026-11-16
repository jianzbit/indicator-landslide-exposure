# Building Landslide Atlas

Private local atlas for the completed global landslide overlay, using the visual design of the user's extreme heat atlas (reference commit `5969aa64ebcbfe5a0755c5ce63326a53ae1b9718`). No heat measurements or heat country totals enter this map. Its fixed data commit is `fbda352343a29cbecf905508349d44b0cf175f9a`.

Open **http://127.0.0.1:8788/** while the local service is running, or double-click `Open Landslide Atlas.command` to start/reuse it. The launcher opens the default browser; the service binds only to loopback. It does not launch AWS resources. The extreme heat atlas can continue using port 8787 independently.

The atlas offers country shares/counts, city navigation, native landslide cells, original building-point inspection, same-release footprint previews, point-class filters, layer switches, full-screen/presentation modes, view links, PNG map export, selected-record JSON and the exact country CSV. URL state retains camera, country, exposure class, metric, point filter and layer visibility. No return-period selector is supplied because the source product is a fixed combined landslide classification.

Country totals use all 512 frozen source fragments and the global UUID reduction. Original NoData 255 remains unknown; outside-raster points are separately unavailable. Unknown records stay in the mapped-building denominator. Global totals include ownership exceptions excluded from individual country rows. Calculation ownership uses the frozen 195 geoBoundaries inputs; Natural Earth shapes and locator markers are presentation/navigation only. See the in-map methods and [global run record](../GLOBAL_RUN.md).

The full original rank array is memory-mapped locally, rather than expanded into browser memory. The server verifies its SHA-256 at startup. Native PNG tiles use nearest-neighbour lookup, and close views request original cell outlines. All 232,804 Singapore calculation points are retained locally, including 32,235 NoData points. Other-country neighbourhoods read original release-pinned GeoParquet using bounded HTTP range requests, calculate a representative point on the full unclipped polygon, and classify it against the local original hazard array. Window counts do not recompute country membership or national statistics. Grey footprint tiles are inspection previews and cannot be used as a national denominator. Source errors are reported without silently adopting another release.

## Prepare, build and run

This checkout requires the ignored source inputs already used by the calculation: `data/global_inputs/hazard.npy` / `hazard.json`, `data/derived/sgp_assignments.parquet`, and the tracked global completion results. Native verification additionally uses `data/raw/LS_TH_original.tif`. Recover frozen inputs using the existing acquisition/preparation scripts or the private global-run input package; no credentials are embedded in the atlas.

Use the project Python environment and the exact packages in `package-lock.json`. The existing checkout retains its pinned JavaScript dependencies under ignored `data/atlas-deps/node_modules`; a fresh checkout may install them under `atlas/node_modules` with `npm ci --prefix atlas`. The builder invokes the installed esbuild package's native binary, so Node is not needed to build or serve once the dependencies are present.

```sh
.venv/bin/python scripts/prepare_atlas.py
.venv/bin/python scripts/build_atlas.py
.venv/bin/python scripts/serve_atlas.py --port 8788
```

The launcher uses a background process and writes its log/PID under ignored `data/atlas-landslide-site/`. Stop that process by its recorded PID if needed. Generated HTML, native data and dependencies remain ignored. This is a local service, not a standalone file-only HTML edition or a hosted public Site.

## Verification

```sh
.venv/bin/python scripts/verify_atlas.py
node atlas/verify-engine.mjs
```

The first command compares every retained Singapore point, global sampled coordinates, rendered native-tile pixels and cell outlines against the original TIFF/pilot, and checks bounded/malformed requests. The second checks JSTS representative points and cell ownership against 5,033 frozen GEOS reference/synthetic cases, including invalid and unsupported geometries. Browser QA covers global/country views, remote neighbourhood points, filters, original NoData inspection, view restoration, layers, presentation and export. Receipts are in `results/atlas/`.

This verifies implementation and source-value parity, not independent hazard accuracy, source completeness or physical-building census coverage. Source licence metadata remain unresolved; keep the map private pending review. No BIT merge or public publication is implied. Third-party notices and pinned navigation/fixture assets are retained alongside source.

# BIT method card for building exposure to landslide hazard

Version 0.2 · 14 November 2026 · Singapore research pilot

Forge indicator `p-71648c300c1b3d789a95` was accepted into the research backlog at the user's request. Code and results are staged in the user's private repository for review before BIT integration. Research adoption and computational completion have separate meanings from scientific validation.

| BIT step | Implemented treatment and evidence |
| --- | --- |
| 1 Theoretical framework | Count distinct mapped building records by source-defined landslide hazard class for adaptation screening. Each record has one point on surface. The pinned Singapore 2016 land boundary defines the reporting frame. |
| 2 Data selection | Overture STAC identifies 2026-10-21.0 as latest on acquisition. One indexed source building partition intersects the query bounds. Original World Bank TH-ranks COG, Arup report and boundary are frozen with hashes and locators. |
| 3 Missing data | The original publisher TIFF declares 255 as NoData. The COG omits that declaration and has an all-valid mask; the runner restores the source NoData meaning and excludes 255 from valid classes. All 32,235 unknown assignments remain explicit. Invalid IDs, conflicting variants or invalid geometry stop this bounded runner. None occurred. |
| 4 Multivariate analysis | No multivariate score or fitted model. Retain all four classes and missingness separately. Source-model accuracy remains outside the computational check. |
| 5 Normalization | Counts, conditional percentages among valid assignments, classification coverage and descriptive unknown-class envelopes. Never average or interpolate rank codes. |
| 6 Weighting | One count per distinct mapped GERS building ID. No occupancy, value or floor-area weights. Exclude building parts at acquisition. |
| 7 Aggregation | Sum mutually exclusive point classes. Medium-or-High is the union of classes 3 and 4. Footprint sensitivity counts each building once per threshold; class overlap counts can overlap. |
| 8 Uncertainty and sensitivity | Point on surface: 1,495 Medium-or-High records. Centroid on the same frame: 1,498. Positive-area footprint overlap: 1,593 known hits. Edge-case tests and a second sampling path check computation. |
| 9 Presentation | Present counts, valid and unknown denominators, historical baseline, source support and boundary vintage together. Unknown points appear explicitly in the figure. |
| 10 Links to other indicators | Conceptual complements to 6.1.1 wildfire, 6.1.2 historical flood and 6.1.3 modelled flood. Different hazards and periods remain separate. Shared building inputs cannot establish independent confirmation. No parent composite is proposed. |

## Source interpretation

The Arup report dated 26 June 2020 describes nominal 1 km support. Table 7 on printed page 31 defines frequency classes; appendix D1 maps codes 1 Very Low, 2 Low, 3 Medium and 4 High. The categorical product combines median rainfall-triggered frequency for 1980–2018 with the earthquake component. The actual COG is EPSG:4326, 43,201 by 15,779 pixels, approximately 0.0083333333 degrees per pixel. Exact transform, bounds and masks are in `results/raster_metadata.json`.

The report calls the qualitative product `L_QUAL.tif`; the publisher original ZIP contains `LS_TH.tif`. It explicitly declares `NoData = 255`. Comparing every one of the 681,668,579 cells with `LS_TH_COG.tif` found identical grids and zero pixel-value mismatches. The COG changes the data type from uint8 to float32 and omits the NoData declaration. The original NoData mask therefore supplies the meaning of 255. These cells have no available hazard estimate; they are not zero-risk cells. The sentinel alone does not identify the spatial cause of each gap. See `results/source_encoding_audit.json`.

The [primary World Bank catalogue](https://datacatalog.worldbank.org/search/dataset/0037584/global-landslide-hazard-map) labels the data CC BY-NC 4.0 and [ENERGYDATA](https://energydata.info/dataset/global-landslide-hazard-map) labels it CC BY 4.0. This discrepancy remains unresolved. Original hazard bytes stay local; this private research package contains aggregates and source references. Overture and the chosen boundary carry ODbL conditions and source attribution.

## Calculation and coverage

One source partition yielded 284,995 rows intersecting the query bounds. All IDs were valid UUIDs and distinct, all geometries valid, and all retained records had lineage. Point-on-surface country selection placed 232,804 records inside the fixed boundary and excluded 52,191 bounding-box candidates. These candidates include other geographies.

Sample the original containing pixel after CRS alignment, with left/top raster edges included and right/bottom edges excluded. Preserve values and masks. The primary implementation indexes an original raster window; verification calls `dataset.sample` for every retained point. These assess computation against the same source, not independent hazard accuracy.

For mapped records `N = 232804`, classified records `A = 200569`, Medium-or-High records `E = 1495`, and unknowns `U = 32235`, report `100 E/A = 0.745379%` and coverage `100 A/N = 86.153588%`. The mapped-frame share has descriptive envelope `100 [E/N, (E+U)/N] = [0.642171%, 14.488583%]`. It describes unknown classifications without probability or confidence-interval interpretation.

## Verification scope

The full boundary is pinned to geoBoundaries commit `9469f09`, ID `SGP-ADM0-21272760`, representing 2016. Later reclamation and omitted outlying areas limit present-day nationwide interpretation. Overture publication dates also differ from component observation dates. Physical-stock completeness and global duplicate identities outside the selected partition were not evaluated.

Centroid-based country membership adds one record. On the baseline frame, centroid sampling changes 86 class assignments. Footprint sensitivity uses positive-area overlap with original grid cells and retains unknown overlap. Finer spatial support is not manufactured by resampling.

Predictive cross-validation is inapplicable because no model is fitted. Country ranking sensitivity is inapplicable to a one-country pilot. No justified input-error model supports a Monte Carlo probability interval here. Independent completeness, hazard-reference assessment and temporal transfer remain unresolved.

Reproduction uses `scripts/acquire_inputs.py` and `scripts/run_singapore.py`. Input identities and versions travel with `config/singapore.json`, `requirements.txt` and `results/run_provenance.json`.

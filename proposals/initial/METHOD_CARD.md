# BIT method card for building exposure to landslide hazard

Version 0.1 · 14 November 2026 · Proposed method

This card specifies a descriptive building exposure calculation for the World Bank/Arup landslide baseline. The complete building inventory and hazard raster have not been processed. Numerical results remain unavailable.

## BIT process requirements

The current `indicators/process` card, updated 12 November 2026, defines claim-specific checks and permits inapplicable composite steps to be explained. This calculation samples a supplied model and aggregates counts. It does not fit a new prediction model or construct a weighted composite.

| BIT step | Proposed treatment |
| --- | --- |
| 1 Theoretical framework | Measure mapped building-point exposure for adaptation screening. The observation unit is one distinct mapped building record; countries are reporting units. Use the denominators defined below. |
| 2 Data selection | Pin Overture release, building partition inventory, source lineage, hazard COG and report, and country boundary release. Record object identities, retrieval dates, hashes, native support, delivered grid, CRS and masks. |
| 3 Missing data | Retain separate reasons for missing geometry, invalid geometry, conflicting ID variants, unknown class code, masked cell, raster NoData and out-of-domain point. Keep country assignment exceptions outside country totals until resolved. |
| 4 Multivariate analysis | No multivariate score is proposed. Audit spatial clustering of missing classifications and source coverage where it affects comparisons. Correlation among source-derived trigger layers is not independent validation. |
| 5 Normalization | Use counts and percentages with explicit denominators. Keep the four ordinal hazard classes separate; do not average their numeric codes or min-max normalize them. |
| 6 Weighting | Each distinct mapped building record counts once. No weights for floor area, occupancy, asset value or hazard class are proposed. |
| 7 Aggregation | Sum unique building counts by class and reporting country. Calculate global percentages from pooled counts, without averaging country percentages. Multiple trigger overlaps count each building once in a combined union. |
| 8 Uncertainty and sensitivity | Compare point-on-surface and centroid assignments, positive-area footprint overlap, High-only and Medium-or-High thresholds, classification coverage and alternative reporting aggregation. Report disagreements and their geography. Assess external reference suitability and independence for the precise claim. |
| 9 Presentation | Show class counts, conditional percentages, unknown counts and reasons, coverage and mapped-stock envelopes together. Label historical baseline, building release, mapped population and review status. Unknown observations receive a visible map category. |
| 10 Links to other indicators | Conceptual complements include 6.1.1 wildfire, 6.1.2 historical flood and 6.1.3 modelled flood. Their hazards, supports and time windows differ. Shared building inputs preclude treating their agreement as independent confirmation. No parent composite is proposed. |

## Inputs and unresolved source parameters

| Input | Proposed selection | Required inspection |
| --- | --- | --- |
| Building inventory | Overture `theme=buildings/type=building`; current documented release `2026-10-21.0` | Resolve latest through STAC when acquiring; preserve the chosen release, partition list, source features and provenance. Freeze once for a run. |
| Primary hazard | World Bank/Arup `LS_TH_COG.tif`, the combined TH-ranks product | Verify original bytes, CRS, native and delivered resolution, transform, extent, scale/offset, mask, NoData, unique class values and authoritative label mapping. |
| Trigger diagnostics | Rainfall median, rainfall mean and earthquake layers, if needed | Verify units, baseline and encoding independently. Retain trigger-specific results separately. Adding continuous values requires confirmed compatible definitions and source rules. |
| Reporting countries | Versioned country roster and boundary dataset | Review roster membership, disputed and overlapping geometries, longitude conventions, coastal points and deterministic boundary tie rules. |

Candidate source locators:

- [Primary catalogue and report links](https://datacatalog.worldbank.org/search/dataset/0037584/global-landslide-hazard-map)
- [TH-ranks COG](https://datacatalogfiles.worldbank.org/ddh-published/0037584/DR0045417/LS_TH_COG.tif)
- [Project report](https://datacatalogfiles.worldbank.org/ddh-published/0037584/DR0045411/global-landslide-hazard-map-report.pdf)
- [Official Overture STAC](https://stac.overturemaps.org/catalog.json)
- [Official Overture data layout](https://github.com/OvertureMaps/data/blob/main/README.md)

The original COG and report were not readable through the available web retrieval tool. Numeric classes must not be assumed to be 1–4, and raster zero must not be assigned a meaning without evidence. Current release documentation and the release calendar support the proposed Overture version; direct STAC verification remains pending.

The [primary catalogue](https://datacatalog.worldbank.org/search/dataset/0037584/global-landslide-hazard-map) labels the hazard data CC BY-NC 4.0, while [ENERGYDATA](https://energydata.info/dataset/global-landslide-hazard-map) labels it CC BY 4.0. Retain this discrepancy and clarify applicable terms before redistribution or commercial use. Preserve Overture and upstream attribution and applicable ODbL conditions with derived data.

## Building and raster assignment

Validate geometry before deriving a point. Record any repair and compare its effect; a failed repair produces an unknown classification. A point on surface is the proposed baseline because it remains on the building geometry. Retain the source polygon for the footprint sensitivity. This point is a representation of a mapped building record, not a surveyed building location.

Transform the representative point to the raster CRS and use the containing original pixel. Record pixel-boundary and longitude handling. Preserve the published categorical grid without bilinear interpolation or apparent refinement. A footprint sensitivity requires positive-area overlap; a boundary touch alone is insufficient. A footprint intersecting several hazard classes still contributes once to any combined class threshold.

Deduplicate GERS IDs across every partition before final counting. Identical repeats count once; conflicting variants remain exceptions with lineage. Do not silently select one geometry from a conflict. Missing or unusable IDs require row accounting and block a claim of fully reconciled unique-building coverage. Inventory omissions and conflated building entities remain source limitations after software reconciliation.

## Denominators and proposed output schema

| Field | Meaning |
| --- | --- |
| `mapped_buildings` | Distinct reconciled building IDs assigned to the reporting country, including records with unknown hazard classification |
| `classified_buildings` | Assigned records with a valid source-defined hazard class |
| `very_low_buildings`, `low_buildings`, `medium_buildings`, `high_buildings` | Counts in each authoritative class |
| `medium_high_buildings` | Medium plus High counts |
| `medium_high_percent_classified` | `100 * medium_high_buildings / classified_buildings`; null for a zero denominator |
| `unknown_buildings` | `mapped_buildings - classified_buildings`, disaggregated by reason |
| `classification_coverage_percent` | `100 * classified_buildings / mapped_buildings`; null for a zero denominator |
| `mapped_share_lower_percent`, `mapped_share_upper_percent` | `100 * E/N` and `100 * (E+U)/N`, conditional on complete inventory and ownership accounting |
| `inventory_reconciled`, `country_assignment_complete`, `computation_complete`, `review_status` | Separate accounting, execution and review states |

The four class counts must sum to the classified count; classified plus unknown must equal the mapped count. Country totals plus explicit ownership exceptions must reconcile to the deduplicated global inventory. A country with no valid assignments has null conditional exposure. A country with unresolved inventory or ownership has null mapped-stock envelopes. A low observed count with substantial unknown coverage cannot support a low-exposure conclusion.

## Validation and implementation sequence

1. Review the construct, screening threshold and intended users; retain the full class distribution regardless of headline choice.
2. Inspect the original report and COG metadata, verify class labels and masks, resolve source access and freeze input manifests.
3. Prepare a bounded pilot across a mountain setting, a low-relief setting and a coast or data boundary. Include both hazard classes and missing observations. Measure runtime and memory with actual rows.
4. Check hand-audited point assignments and a separate raster/vector implementation. Exercise pixel boundaries, CRS transformation, duplicate IDs, country ties and NoData accounting. These establish calculation behavior within the tested scope.
5. Compare the declared spatial and threshold sensitivities. Assess a suitable independent inventory for the specific exposure interpretation where available. A purposive pilot cannot establish global accuracy or completeness.
6. Prepare a resumable global runner only after pilot evidence supports resource estimates. Use partition receipts and global ID reconciliation; preserve completed work and exceptions.
7. Review scoped outputs, uncertainty and source permissions before publication. A descriptive release can state model-derived exposure and its limits when appropriate to the intended claim.

Predictive cross-validation is inapplicable to this overlay because it fits no model. External evaluation of the supplied hazard model is a separate task. Monte Carlo uncertainty intervals require justified input distributions and dependencies; the proposed sensitivity scenarios do not supply probabilities.

## GitHub precedent and Forge record

The connected GitHub review inspected the [6.1.3 README](https://github.com/Building-Insights-Together/indicator-6.1.3-modeled-flood/blob/main/README.md), blob SHA `17c926140a2ae9937f6febdb7007ed6614f66be4`. Its point-on-surface sampling, GERS deduplication, explicit coverage and resumable processing offer implementation precedents. Flood depths, return periods and flood-specific masks do not transfer to landslide classes.

Forge candidate ID: `pi-71648c300c1b3d789a954d2b10af9eeb940af6e5058717829b03385570fc5f94`. Status: `needs_review`. The catalogue is available in [Forge Discovery](https://forge.building-insights.org/discovery). This intake has no canonical indicator ID or adopted repository. No number such as 6.1.6 has been reserved.

The server's lexical comparison did not retrieve the inspected 6.1 hazard indicators, so formal relationship edges were left empty. The conceptual links in this card come from direct inspection of their canonical definitions; registry retrieval does not establish exhaustive semantic non-duplication.

An implemented reproduction command and measured computational results remain future deliverables. Every future commit to an adopted Forge-tracked repository must obtain an exact-tree `consult_commit` decision, preserve its acknowledged `Forge-Challenge` trailer and register matching commit provenance.

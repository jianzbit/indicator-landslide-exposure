# Singapore building exposure to landslide hazard

The pilot places **1,495 mapped building representative points in Medium or High landslide hazard cells**, including **541 in High**. They account for **0.745% of valid classifications**. Inputs are Overture 2026-10-21.0, the World Bank/Arup historical TH-ranks baseline and a pinned Singapore land boundary representing 2016.

## Class counts and denominators

| Hazard class | Building points | Percent classified | Percent mapped |
| --- | ---: | ---: | ---: |
| Very Low | 44,651 | 22.262% | 19.180% |
| Low | 154,423 | 76.992% | 66.332% |
| Medium | 954 | 0.476% | 0.410% |
| High | 541 | 0.270% | 0.232% |
| Unknown unclassified code | 32,235 | — | 13.846% |
| Total mapped frame | 232,804 | — | 100.000% |

Valid classes cover 200,569 records, or 86.154% of the mapped frame. Unknown classifications remain missing. Allowing them to fall outside or inside Medium-or-High gives a descriptive mapped-frame envelope of **0.642% to 14.489%**. This has no probability-interval interpretation and does not correct source inventory omissions.

![Singapore exposure map and class counts](singapore_exposure.png)

## Spatial sensitivity

| Assignment method | Medium or High | High only | Qualification |
| --- | ---: | ---: | --- |
| Point on surface | 1,495 | 541 | Baseline, one point per mapped building |
| Centroid on the same building frame | 1,498 | 540 | 86 source-value assignments change |
| Positive-area footprint intersection | 1,593 | 581 | Known hits, each building once per threshold |

Centroid country selection yields 232,805 records, one more than the baseline. Footprint sensitivity has 32,562 records without a known Medium-or-High hit that overlap unknown cells; its envelope is 0.684% to 14.671%. These scenarios quantify tested representation choices.

## Verification and limits

The source query returned 284,995 distinct valid building IDs; country selection excluded 52,191 bounding-box candidates. No invalid geometry, conflicting IDs, repeated IDs or missing lineage occurred. All 232,804 point samples matched a second code path, and class and inventory counts reconciled. Five software tests passed. Reacquiring the frozen building partition through a separate PyArrow extraction path reproduced the logical record digest, all class counts and every sensitivity count.

The approximately 1 km hazard support describes a modelled historical baseline. It cannot resolve individual slope failure or building damage. The selected 2016 boundary, component building vintages, inventory omissions and upstream model uncertainty limit present-day nationwide interpretation. Source code 255 has no declared NoData metadata and stays unknown. The report and current COG are linked through publisher catalogue lineage; exact-byte comparison with the original qualitative distribution remains outstanding.

Code and results remain in the user’s private repository pending review. No pilot contents have been pushed to the provisioned BIT repository.

## Result files

- `singapore_results.json`: counts, denominators, sensitivities and execution state.
- `singapore_class_counts.csv`: mutually exclusive point-class table.
- `singapore_grid_counts.csv`: aggregate counts by original raster cell.
- `raster_metadata.json`: original transform, bounds, classes and masks.
- `run_provenance.json`: input hashes, logical record identity and software versions.
- `validation.json`: computational checks and reproduction outcome.

Source terms, report pages and methods are recorded in the [method card](../METHOD_CARD.md) and [frozen configuration](../config/singapore.json). The World Bank and ENERGYDATA licence labels differ; applicable terms remain a review item before redistribution or commercial use.

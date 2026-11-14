# Proposal for mapped buildings in landslide hazard zones

**Proposed indicator:** Mapped buildings in landslide hazard zones  
**Chinese name:** 滑坡危害区内的已映射建筑数量及占比  
**Status:** Forge candidate awaiting review, version 0.1, 14 November 2026

Count the Overture building representative points assigned to each landslide hazard class. Use the count in Medium and High classes as the proposed screening headline, accompanied by a conditional percentage and coverage. This adds a landslide dimension to the existing BIT adaptation and resilience indicators.

## What is being measured

The quantity is the number of distinct mapped building records in source-defined landslide hazard classes. One point on the surface of each building polygon represents that record. Count GERS building IDs once across the complete input inventory and exclude `building_part` records.

The proposed headline is the Medium-or-High count and its percentage among buildings with a valid hazard class. Report High separately and retain the full Very Low, Low, Medium and High distribution. The choice of headline threshold remains a method decision for review. The result supports screening for further investigation; building damage, loss and building-specific failure probability require additional evidence.

## Why this matters

Adaptation planners and building portfolio teams could use counts to identify the scale of mapped assets requiring further investigation, and coverage-qualified percentages to compare places. These are proposed users and uses; stakeholder demand has not been established. Higher values indicate more mapped exposure under the selected baseline. Inventory completeness and hazard coverage must accompany comparisons.

## Conceptual model

The calculation has four stages:

1. Freeze a versioned mapped building inventory and resolve repeated IDs.
2. Derive one representative point per eligible building record.
3. Sample its source-defined landslide hazard class on the original raster grid.
4. Aggregate class counts, valid classifications and unknown observations by country.

For a country, let `N` be the reconciled mapped building inventory, `A` the number with a valid class, `E` the number in Medium or High, and `U = N - A`. Report `100 × E / A` as the conditional percentage and `100 × A / N` as classification coverage. When inventory and country ownership accounting are complete, the mapped-stock percentage lies in the descriptive missing-class envelope `100 × [E/N, (E+U)/N]`. This envelope describes unknown classifications; it is not a confidence interval. Zero denominators produce null percentages.

## Boundaries

The proposed scope is global with country reporting, covering all building uses in a pinned Overture release. Official release documentation currently identifies **2026-10-21.0**; the acquisition step must check official STAC and freeze the selected release. October buildings were carried forward from September. Source vintages remain distinct from publication dates. [Overture release notes](https://docs.overturemaps.org/blog/2026/10/21/release-notes/)

Use the World Bank/Arup TH-ranks layer as the proposed combined hazard classification. Its metadata describes four classes derived from rainfall and earthquake components. The rainfall component represents 1980–2018; the source domain covers land from 60°S to 72°N. This overlay describes a historical hazard baseline applied to a later building inventory. Native grid support, numeric class codes and NoData meaning need verification from the original report and raster. [World Bank catalogue](https://datacatalog.worldbank.org/search/dataset/0037584/global-landslide-hazard-map) · [TH-ranks resource](https://energydata.info/en/dataset/global-landslide-hazard-map/resource/3a44f26a-8984-4b0d-9b4f-5e5375109028?inner_span=True)

## Stakeholders and accountability

BIT's lead analyst and sponsor review the target quantity and intended use. The data engineer and analyst review source fitness, encoding and licensing. The analyst and reviewer assess sensitivity and interpretation before publication. No individual reviewer or sponsor is assigned by this proposal.

Forge has saved this as a candidate awaiting review. No building exposure count has been calculated. See [the BIT method card](METHOD_CARD.md) for the calculation contract, validation plan, source limitations and implementation sequence.

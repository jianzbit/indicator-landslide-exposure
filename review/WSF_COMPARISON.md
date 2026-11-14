# WSF exposure methods and lessons for the landslide indicator

Reviewed 14 November 2026. This note compares the user-linked WSF Singapore seismic dashboard, its documented public API and primary product descriptions with the private landslide pilot. It changes no indicator calculation.

## Exposure quantity and presentation

The [WSF platform](https://worldsettlementfootprint.com/) overlays hazard classes with settlement data and reports exposed **built-up area**, in square kilometres. [DLR describes WSF Tracker](https://e.geoservice.dlr.de/web/datasets/wsf_tracker) as a 10 m settlement product with half-year updates. It is a different measured population from distinct Overture building records.

The dashboard offers absolute area, relative shares and growth views. Its relative-chart help defines the view as affected fractions out of the total. A useful interpretation of that estimand is `area(settlement at time t intersect hazard class c intersect region) / total settlement area at time t in region`. This describes the intended measure; the backend's pixel alignment and area-weighting implementation were not inspected.

## Singapore data reconciliation

The [documented public API](https://worldsettlementfootprint.com/api-access) provides total land area, total built-up area and class-specific hazard built-up area. The latest Singapore interval is **1 July to 31 December 2025**, with total built-up area **200.3205276 km²** and land area **737.7901875 km²**. The dashboard displays approximately 200.3 km² with the label **2026 Jan**. Display anchors and statistical reference windows therefore need separate fields.

For this interval, seismic level 1 contains essentially all 200.3205276 km². Level 0 is approximately `2.84e-14 km²`, a floating-point-scale residual. All 20 returned Singapore periods reconcile to the total built-up area within numerical precision. The interface's relative chart is consistent with the returned area totals. This case cannot independently distinguish a total-area denominator from a class-sum denominator because those totals coincide.

Exact endpoints:

- [Hazard metadata](https://worldsettlementfootprint.com/api/statistics/hazard_metadata)
- [Singapore totals](https://worldsettlementfootprint.com/api/statistics/adm0?ids=SGP)
- [Singapore seismic statistics](https://worldsettlementfootprint.com/api/statistics/adm0?ids=SGP&category=seismic)

## None and NoData

The public metadata labels seismic code 0 as **None** and code 1 as **Very Low**. The Singapore relative-chart tooltip showed 0.0% and 100.0%, respectively. The metadata also defines flood code 0 by a modelled zero-depth class. These labels belong to their specific hazard schemas.

**The platform's treatment of upstream NoData is not established by this inspection.** The public responses contain no explicit NoData/coverage field. Level 0's small residual is consistent with closing a class distribution to the total, but this does not prove how missing source cells are transformed. Neither a complete-looking chart nor the label None establishes that World Bank landslide value 255 represents zero hazard. Our original TIFF explicitly declares that value as NoData.

## Hazard scenarios and source qualifications

The metadata exposes cyclone, flood, heat, seismic and subsidence. No landslide category was returned. The linked page therefore offers a presentation and data-contract precedent, rather than a substitute landslide validation result.

The platform homepage describes the seismic source as GEM hazard v2023.1 and PGA with a 10% chance of exceedance in 50 years. Its selector labels the parameter as 50 years under return period. These quantities need careful distinction: under a stationary Poisson assumption, 10% exceedance in 50 years corresponds to about **475 years** of return period. The API's seismic source URL points to a GEM risk product, so the exact deployed raster and class thresholds remain to be checked. [GEM product documentation](https://www.globalquakemodel.org/product/global-seismic-hazard-map)

Public client-script requests were denied with HTTP 403. No workaround was attempted. The accessible UI, documented API and publisher pages support the observations above; backend resampling, boundary source/vintage, source masks and missing-value transformations remain unverified.

## Changes worth adopting in our presentation

| WSF practice | Application to the landslide indicator |
| --- | --- |
| Absolute and relative views together | Keep class counts alongside percentages, with the denominator displayed explicitly. |
| Complete class distribution | Show all four landslide classes plus a distinct source-NoData category on a common mapped-building denominator. |
| Scenario and time controls | Keep hazard baseline, threshold and building release visible; record observation windows separately from display dates. |
| Metadata and statistics endpoints | Maintain explicit class mapping, source versions, counts, coverage and status in machine-readable outputs. |
| Built-up area as a separate quantity | Add an area measure only if needed as a separately named metric; retain building count as the user's requested quantity. |

For our existing Singapore frame, the share of mapped records with a **known Medium-or-High assignment** is **0.642%**, source NoData is **13.846%**, and the conditional Medium-or-High share among classified records is **0.745%**. Showing the common-denominator distribution first would make the unknown fraction visible, while the conditional percentage remains a separately labelled diagnostic. These quantities already exist in the output; no missing values need to be imputed and no calculation was changed.

The percentages describe different supports and denominators from WSF built-up area. Differences cannot establish that either source validates the other. Detailed numerical observations and snapshot hashes are in [wsf_observations.json](wsf_observations.json). This comparison stays in the user's private repository pending review.

# What the publisher documents about landslide NoData

Reviewed 14 November 2026. This is a source investigation for the private Singapore pilot. It does not change the indicator, impute missing hazard, or establish the cause of every code-255 cell.

## Documented upstream limitations

The [official World Bank catalogue](https://datacatalog.worldbank.org/search/dataset/0037584/global-landslide-hazard-map) links to Arup's **Final Project Report, 26 June 2020**. The retained PDF SHA-256 is `79ce3c86328cc5c4961324a00f32e72cdc7d66374994fe40b8b1c85e8369ffcd`.

- **Section 5.6, printed pages 55–56 (PDF pages 60–61):** the report acknowledges incomplete global inputs, including missing data, and says some artefacts in the NASA Global Landslide Susceptibility Map and Global Seismic Hazard Assessment Program map carry through into the final landslide maps. This is a general documented mechanism, not a per-cell attribution for Singapore. [Official report](https://datacatalogfiles.worldbank.org/ddh-published/0037584/DR0045411/global-landslide-hazard-map-report.pdf#page=60)
- **Section 2.3.2, printed page 14 (PDF page 19):** Arup used an advance copy of a **revised** NASA susceptibility map supplied by Robert Emberson on **9 October 2019**. The public 2017 map and paper are therefore not a verified identical copy of this exact input.
- **Section 3.2.3, printed page 19 (PDF page 24):** rainfall missingness was addressed with other-year means, nearest adjacent values up to 200 km, and same-latitude means for a few distant Pacific atolls.
- **Section 3.3.3, printed page 26 (PDF page 31):** seismic data were cropped to the NASA susceptibility extent, and missing perimeter/northern/southern values were filled from adjacent areas.

These passages support an inherited-input limitation. They do not say that every missing output cell has the same cause, or that code 255 denotes a low-slope or zero-hazard category. The original `LS_TH.tif` explicitly declares NoData 255, as established by the [original-source audit](../results/source_encoding_audit.json).

## Coastal-mask lead: relevant context, insufficient attribution

Stanley and Kirschbaum's 2017 [NASA-authored paper](https://pubmed.ncbi.nlm.nih.gov/33867675/) discusses restrictive land masking in **an older slope dataset used for comparison** in Figure 1. The newer slope map includes additional coastal pixels. That discussion must not be turned into a claim that the revised 2019 NASA input used by Arup omitted all of Singapore's current grey areas. No exact 2019 input/mask match has been established.

The inspected World Bank catalogue/resource descriptions, report, [ENERGYDATA resource catalogue](https://energydata.info/dataset/global-landslide-hazard-map), and [official ThinkHazard methods](https://gfdrr.github.io/thinkhazardmethods/) did not provide a Singapore-specific explanation or a per-pixel NoData reason mask. ThinkHazard's public methods also discuss older products and are not a substitute for the Arup report's exact method.

## Direct component check

To investigate the final missing cells, both the original ZIP and current COG versions of the rainfall-median and earthquake components were downloaded from the publisher. Source URLs and hashes are pinned in [component_audit.json](../config/component_audit.json). Raw downloads remain ignored locally.

At all **32,235** TH-255 building points, both original component files contain numeric **0**, and both originals declare NoData **0**. However, component zeros also occur at points assigned valid TH classes: rainfall zero occurs at all 44,651 Very Low points and all 154,423 Low points; earthquake zero occurs at all Very Low points and 141,783 Low points. Thus, numeric component zero and its metadata do not uniquely distinguish final missing cells from valid classes. They cannot justify replacing TH-255 with zero or regenerating the published categories.

Original and COG numeric values match at all **232,804** retained points for each component. The rainfall COG loses the original NoData-0 declaration; the earthquake COG retains it. This check covers the frozen Singapore point frame only, not all global component pixels. Full results: [component_point_audit.json](../results/component_point_audit.json). Reproduce after downloading the four pinned inputs into `data/raw/` and producing the baseline assignments:

```sh
.venv/bin/python scripts/audit_component_points.py
```

## Supported conclusion and remaining evidence

**The publisher acknowledges that some input-data gaps/artefacts survive into the output. The precise reason for each Singapore TH-255 cell remains unresolved.** Coastline generalisation, changed land extent and input gaps remain hypotheses for particular locations, not established explanations for all 32,235 points. The data do not establish an intentional judgement of no hazard at those cells.

An exact attribution would require the revised 9 October 2019 NASA input, its masks and Arup's processing rules or a publisher explanation tied to the affected cells. This investigation sends no message to the authors and makes no change to the pilot counts or map.

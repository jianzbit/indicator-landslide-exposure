# Buildings in landslide hazard zones

This private research repository implements Forge indicator **Mapped buildings in landslide hazard zones**, ID `p-71648c300c1b3d789a95`. It counts Overture building representative points in the World Bank/Arup landslide hazard classes and retains unknown classifications.

Development and pilot results are staged in [jianzbit/indicator-landslide-exposure](https://github.com/jianzbit/indicator-landslide-exposure). The user requested private development followed by review before integration into BIT. The provisioned BIT repository remains empty.

## Singapore pilot results

The completed pilot uses Overture **2026-10-21.0**, verified as the latest release in official STAC on 14 November 2026, and a pinned geoBoundaries Singapore land boundary representing **2016**.

| Measure | Result |
| --- | ---: |
| Mapped building points within the selected boundary | 232,804 |
| Buildings with a valid hazard class | 200,569 |
| Medium or High | **1,495** |
| Medium or High as a share of classified buildings | **0.745%** |
| High only | 541 |
| Source NoData, hazard unknown | 32,235 |
| Classification coverage | 86.154% |

**NoData does not mean zero risk.** The original publisher TIFF declares value 255 as NoData; the current COG preserves the pixel values but omits that metadata. These records remain outside the classified denominator. Even Very Low is a hazard class, not a zero-risk guarantee.

These are model-derived exposure counts for the selected mapped inventory. The hazard grid is approximately 1 km and uses a historical baseline. Building omissions, source vintages, boundary changes and missing hazard classifications limit inference about the present-day physical building stock. Exposure does not establish building damage or an individual failure probability.

![Singapore pilot map and counts](results/singapore_exposure.png)

See [the pilot report](results/SINGAPORE_PILOT.md), [machine-readable results](results/singapore_results.json) and [the BIT method card](METHOD_CARD.md).

## Reproduce the calculation

Use Python 3.12 and the frozen dependency versions:

```bash
uv venv --python 3.12
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python scripts/acquire_inputs.py
.venv/bin/python scripts/plot_singapore.py
.venv/bin/python -m pytest -q
```

The acquisition script downloads the pinned original hazard COG, source report, original qualitative ZIP, boundary and STAC index, checks their SHA-256 values and extracts the selected building partition using a bounding-box filter. It compares every original and COG pixel, then runs the complete analysis. Source identities and the logical building-record digest are frozen in [config/singapore.json](config/singapore.json). The runtime never switches to a different Overture release. Public release retention can limit later downloads; retain local `data/` inputs for replay.

With acquired inputs, rerun offline:

```bash
.venv/bin/python scripts/run_singapore.py
```

Raw data and building-level assignments stay under ignored `data/`. The repository contains code, aggregate results and source identities. Original hazard licence metadata conflict remains unresolved; preserve applicable source terms and attribution with later use or distribution.

## Review and integration

The pilot has computational checks and spatial sensitivity results. It has no independent scientific validation of the upstream hazard model or a complete physical building census. Review must address intended use, unknown coverage, boundary vintage and source terms. Integration into BIT requires an explicit later decision and appropriate Forge commit consultation and provenance.

The [original proposal](proposals/initial/CONCEPT_NOTE.md) and intake receipts are historical records. Current results supersede their unexecuted status.

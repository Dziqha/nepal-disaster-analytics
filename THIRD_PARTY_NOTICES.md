# Third-Party Notices

## Nepal Landslide and Flood Historical Data

- Source: https://www.kaggle.com/datasets/anittharu/nepal-landslide-and-flood-historical-data
- Author: Anit Tharu
- File used: `Nepal Landslide and Flood Historical Data.csv`
- SHA-256: `a7d4ac25da906c372f93ce75be57d830bfb2003a7eadfcc4be7d274dd0015b5a`
- License: the Kaggle page metadata lists **CC BY-NC-SA 4.0**, while the dataset description mentions CC BY-SA 4.0. Treat the more restrictive CC BY-NC-SA 4.0 terms as applicable until the license is confirmed.
- Attribution: Anit Tharu, *Nepal Landslide and Flood Historical Data*, Kaggle, accessed 2026-10-27.
- Redistribution: the raw CSV and the generated `data/raw/nepal_disaster.csv` copy are not included in this repository. The dataset must be obtained from its source.

The CSV combines historical disaster records attributed to the BIPAD Portal (Government of Nepal) with meteorological variables attributed to the NASA POWER API. Dataset-level attribution and license terms apply to the CSV and to derived tables/figures where applicable.

## LocalBoundaries of Nepal

- Publisher: Open Knowledge Nepal
- Page: https://localboundries.oknp.org/download/
- District file: https://localboundries.oknp.org/data/district/nepal.geojson
- Province file: https://localboundries.oknp.org/data/province/nepal.geojson
- License: Creative Commons Attribution 4.0 International (CC BY 4.0)
- Attribution: Open Knowledge Nepal, *LocalBoundaries of Nepal*, CC BY 4.0, https://localboundries.oknp.org, accessed 2026-10-27.
- Redistribution: the GeoJSON files are not included in this repository; `scripts/16_download_boundaries.sh` downloads and verifies them. Attribution is included in `data/external/README.md` and in map footers.

## Derived Figures

Figures in `output/figures/` are generated from the dataset above and are included for academic documentation. Their reuse is subject to the dataset license and the CC BY 4.0 attribution for the boundary data. They must not be presented as risk maps or used for commercial purposes without checking the applicable dataset terms.

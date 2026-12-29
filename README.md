# UK company panel

[Search companies](https://nikhilwoodruff.github.io/uk-company-panel/) · [Download v1.0 prerelease](https://github.com/nikhilwoodruff/uk-company-panel/releases/download/v1.0/uk-company-panel-v1.0.zip) · [Run locally](explorer/) · [Method](METHOD.md)

39 measures from UK accounts, including average employees, staff costs, turnover, profit and net assets. The 27 December 2026 snapshot covers 4,319,082 companies, 13,571,676 accounting periods and 127,419,526 figures.

Filter by the [number of years with a specific measure](https://nikhilwoodruff.github.io/uk-company-panel/#min=5&field=turnover). We count each period-end year once. Years can have gaps, and a zero counts.

## Explore locally

- [Next.js and FastAPI](explorer/) support search, company histories, filing sources and CSV downloads.
- For the static site, extract [the release assets](https://github.com/nikhilwoodruff/uk-company-panel/releases/tag/v1.0) `browser-39.zip` into `site/data/` and `measures-39.zip` into `site/years/`. Run `python3 -m http.server --bind 127.0.0.1 --directory site` and open [localhost:8000](http://127.0.0.1:8000).

## Data

- **accounts.parquet** has one row per company number and period end. Money is in pounds. A blank is unknown. Keep leading zeros and letter prefixes.
- **companies.parquet** adds register attributes and coverage. The website separately indexes registered company names where available.
- **figures.parquet** gives the filing archive, document and extraction basis for each value. Join on company number, period end and field.
- **accuracy.csv** and **recall.csv** report sample results for the first 31 fields. **additional.csv** reports coverage for eight more. **manifest.json** gives checksums and annual coverage. Other files document corrections and diagnostic checks.

Coverage varies by year and company size. Most small companies omit turnover. Avoid national totals and check important figures against the filing.

Figures come from [Companies House bulk data](https://www.gov.uk/guidance/companies-house-data-products). Independent research project. No affiliation with Companies House. No additional rights are claimed over underlying filings.

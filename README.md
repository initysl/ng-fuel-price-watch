# Nigeria Petrol Price Watch
 
[![CI](https://github.com/initysl/ng-fuel-price-watch/actions/workflows/ci.yml/badge.svg)](https://github.com/initysl/ng-fuel-price-watch/actions/workflows/ci.yml)
 
A data pipeline that turns the National Bureau of Statistics (NBS) monthly petrol price reports into a clean, versioned, state-by-state price history.
 
> **Status:** PMS and AGO (diesel) are live. DPK (kerosene) now has a workbook extractor and website product selector; its 19 source reports (November 2024–May 2026) are staged locally and passed validation, but have not yet been loaded into PostgreSQL. LPG is planned. See the [project guide](docs/PROJECT_GUIDE.md) for a plain-English walkthrough.
>
 
<!-- Add a dashboard screenshot here when one is ready -->
 
---
 
## The problem
 
Every month the NBS publishes a Premium Motor Spirit (petrol) Price Watch: the average retail price for all 36 states, the FCT, six geopolitical zones and the nation.
 
News coverage usually reports the national average and the three most and least expensive states. The full picture is locked inside separate Excel files, with inconsistent layouts, spellings and file names.
 
This project turns those files into one trustworthy history, so questions like these become a SQL query:
 
- What does petrol cost in each state, and how has that changed?
- Which states are consistently the most or least expensive?
- Are price rises nationwide or regional?
## Who it's for
 
| User | Question |
|---|---|
| Logistics and transport operators | What will fuel cost us per state? |
| Journalists and data desks | What's the story beyond the top three states? |
| State planners | How do we compare with our neighbours and the national average? |
| Researchers and NGOs | How do fuel costs differ by region over time? |
 
## What the data covers
 
- **Source:** NBS [PMS Price Watch](https://microdata.nigerianstat.gov.ng/index.php/catalog/157/related-materials), monthly Excel releases.
- **History:** 19 releases, which with each file's year-ago column gives 31 months, from November 2023 to May 2026.
- **Coverage:** 36 states plus the FCT (37 rows), six zones and the national average.
- **Latest data:** May 2026. NBS has not published a newer release since.
## Architecture
 
```mermaid
flowchart LR
    A[NBS Excel release] --> B[Acquire<br/>hash + register]
    B --> C[Extract<br/>find tables]
    C --> D[Transform<br/>reshape + clean + map]
    D --> E[Validate<br/>errors and warnings]
    E --> F[Load<br/>one transaction]
    F --> G[(Postgres<br/>raw / core / mart)]
    G --> H[Dashboard + CSV]
```
 
Three database layers:
 
| Layer | Contents |
|---|---|
| `raw` | Original workbooks are kept under `landing/raw/`; `ingestion_log` records each file's SHA-256 hash and processing status, and validation findings are retained. |
| `core` | Dimensions (`dim_state`, `dim_product`, `state_alias`) and two fact tables: state prices and aggregate (national and zone) prices. |
| `mart` | SQL views for questions people ask: latest prices, rankings, zone averages and price spread. The dashboard reads these through a read-only database account. |

For a beginner-friendly explanation of how a report moves through these layers, how to run the
pipeline, and what's planned for diesel, kerosene and LPG, read the [project guide](docs/PROJECT_GUIDE.md).
 
## Data model
 
| Table | Grain (one row is…) | Key |
|---|---|---|
| `core.fact_fuel_price_state` | one product, state, month and report version | `(product_code, state_code, price_month, report_vintage)` |
| `core.fact_fuel_price_aggregate` | one product, national or zone average, month and report version | `(product_code, level, area, price_month, report_vintage)` |
| `core.dim_state` | one state or the FCT | `state_code` (e.g. `NG-LA`) |
| `raw.ingestion_log` | one registered file | `file_id` |
 
National and zone averages live in their own table so they can never be summed or averaged together with states by mistake.
 
## How it handles messy real-world data
 
| Problem seen in the NBS files | How the pipeline handles it |
|---|---|
| The table's position moves (header on row 1, 2, 3 or 15) | Extract searches for the header instead of assuming a row |
| File names are wrong (`PMS_JANUARY_2025.xlsx` is really January 2026) | The report month is read from the dates in the header, never the file name |
| State spellings vary (`Abuja`/`FCT`, `Nassarawa`/`Nasarawa`) | Names are normalised, then looked up in a version-controlled alias table. Unknown names stop the run. |
| Cells that should be numbers arrive as text (`"₦1,561.22 "`) | Cleaned explicitly. Anything that still isn't a number raises an error listing every bad cell. |
| A local copy of a file was once edited by accident | Every file is hashed on arrival and re-verified before it is used |
| Reports could be revised later | Each report is stored as a separate version. Nothing is overwritten, and a view picks the newest. |
| Reruns | Loads are idempotent: natural keys with `ON CONFLICT`, plus file hashing |
 
Design principles: keep raw files forever, fail loudly, never overwrite history, and make every row traceable to its source file.
 
## Data quality rules
 
Rules run before anything is loaded. An **ERROR** stops the run. A **WARN** loads the data and records the finding.
 
| Rule | Severity |
|---|---|
| Correct columns, types and no nulls | ERROR |
| Exactly 37 states per month | ERROR |
| Price between ₦300 and ₦5,000 | ERROR |
| Mean of the 37 states equals the published national average (to ₦0.01) | ERROR |
| One zone average disagrees with the mean of its states | WARN |
| Two or more zone averages disagree | ERROR |
| A value differs from an earlier edition of the same month | WARN |
| More than 3 states changed in one month | ERROR |
| A state's month-on-month change exceeds 40% | WARN |
| No new release for more than 45 days | WARN |
 
The national-average check is useful because the published figure is a plain mean of the 37 states in every release checked, so any gap means a parsing error.
 
## Run it locally
 
Requires Docker, Python 3.12 and [uv](https://docs.astral.sh/uv/).
 
```bash
git clone https://github.com/<your-username>/ng-fuel-price-watch.git
cd ng-fuel-price-watch
 
cp .env.example .env              # then set your database credentials
docker compose up -d db           # start Postgres
uv sync                           # install dependencies
uv run python -m pipeline.setup   # create schemas, tables and seed data
```
 
Add a release by downloading it from the NBS catalogue, unzipping it into `landing/raw/pms/<YYYY-MM>/` with the original file names, then:
 
```bash
uv run python -m pipeline.acquire   # register new files
uv run python -m pipeline.extract   # dry run: extract each file and print row counts
```
 
Run the checks:
 
```bash
uv run ruff check . && uv run ruff format --check . && uv run pytest -q
```
 
The database tests need Postgres running.
 
> NBS has no API, so releases are added by hand. An automatic downloader was built and removed because it doubled the code for a job that takes a minute.
 
## Project structure
 
```
pipeline/
  acquire.py       register files, hash them, detect changes
  extract/         read the tables out of each Excel file
  transform.py     reshape, clean, map names, add metadata
  validate.py      data quality rules
  load.py          transactional upserts
sql/               schemas, tables and mart views
seeds/             dim_state.csv, state_alias.csv, dim_product.csv
tests/
docs/              project guide, pipeline approach and design decisions
notebooks/         exploration only
```
 
## Findings
 
Initial observations from the loaded data:
 
- Petrol rose from ₦1,034.76 in January 2026 to ₦1,596.25 in May 2026 (national average), and the cheapest and most expensive states changed along the way.
- The unusually wide spread between states in early 2025.
- Whether Lagos is consistently among the cheapest and some northern states among the most expensive. This will be presented as a hypothesis to test, not a conclusion.
## Limitations
 
- Monthly averages only. They don't show daily pump-price changes.
- Releases arrive about a month after the month they describe, and data stops at May 2026.
- State averages hide differences between cities and rural areas.
- National and zone figures are unweighted means of the state figures.
- The NBS doesn't fully document how it samples prices, so treat the numbers as official estimates.
- The published January 2025 North Central zone figure doesn't match the mean of its states. It is treated as an NBS arithmetic error, and the pipeline records a warning for it.
## Roadmap
 
- [x] PMS pipeline: acquire, extract, transform, validate and load
- [x] PMS history, database marts and read-only website access
- [x] Dashboard with state, zone and price-spread views
- [x] Add AGO (diesel) extraction, transformation, validation and product-aware scheduling
- [x] Add a PMS/AGO selector to the website and product-specific CSV downloads
- [x] Validate and backfill 19 AGO report vintages into PostgreSQL
- [x] Add DPK (kerosene) workbook extraction and product-aware pipeline/website paths
- [ ] Acquire, dry-run and load the 19 DPK reports
- [ ] Add the LPG (cooking gas) pipeline
## Data and attribution
 
Price data comes from the National Bureau of Statistics, Nigeria. This project is not affiliated with or endorsed by the NBS. Check the NBS terms of use before redistributing the data.
 
## Licence
 
MIT
 

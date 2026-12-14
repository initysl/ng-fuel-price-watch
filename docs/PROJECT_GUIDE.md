# How Nigeria Petrol Price Watch works

This guide explains the project in everyday language. It describes what works today and what
still needs to be built.

## The short version

The National Bureau of Statistics (NBS) publishes monthly fuel-price reports as spreadsheets.
This project takes those spreadsheets, checks and cleans their data, stores a traceable history
in PostgreSQL, and shows the results in a website. PMS petrol and AGO diesel are loaded and
available through the website product selector. DPK kerosene has a product-specific extractor and
website path; its downloaded history is staged locally and still needs to be ingested.

```mermaid
flowchart LR
    A[ NBS Excel report ] --> B[ landing/raw/pms ]
    B --> C[ Acquire: fingerprint and register ]
    C --> H[( raw log )]
    C --> D[ Extract: read spreadsheet tables ]
    D --> E[ Transform: clean and organise ]
    E --> F[ Validate: check the numbers ]
    F --> G[ Load: save in one transaction ]
    G --> I[( core )]
    I --> J[( mart views )]
    J --> K[ Next.js website and CSV downloads ]
```

## What raw, core and mart mean

Think of the layers as keeping the original ingredients, preparing them, then serving useful
results.

### Raw: the original record

The original Excel files live under `landing/raw/pms/`, grouped into month folders. The pipeline
does not edit these files. It calculates a SHA-256 fingerprint for each file and records it in
`raw.ingestion_log`, along with the report month, file name and processing status. Before a file is
read again, its fingerprint is checked. If the file has changed, processing stops so that an
accidental edit cannot silently change the data.

The `raw` database schema also stores validation findings. Keeping a record of the source file lets
us trace a displayed price back to the report it came from.

### Core: the clean, organised data

The `core` schema holds the standard version of the data:

- `dim_state` lists Nigeria's 36 states and the FCT, with a code and geopolitical zone for each.
- `state_alias` maps report spellings such as “Abuja” to the correct state code.
- `dim_product` lists fuel products and their measurement units.
- `fact_fuel_price_state` stores prices for one product, state, price month and report edition.
- `fact_fuel_price_aggregate` stores published Nigeria-wide and zone figures separately.

A **fact** is a measured number, such as a state's average petrol price. A **dimension** describes
that number, such as which state or product it belongs to. The fact tables have keys that prevent
the same product, area, month and report edition from being loaded twice. State figures and
published national or zone figures are kept apart so they cannot accidentally be mixed together.

Prices include both a `price_month` (the month the price describes) and a `report_vintage` (the
edition of the NBS report). This preserves old editions if NBS revises a report later.

### Mart: answers prepared for the website

The `mart` schema contains SQL views built on top of the core tables. A view is a saved query: it
does not make another copy of all the prices, but presents them in a convenient shape. The views
answer questions such as “what is the latest price in each state?”, “how do zones compare?” and
“how wide is the price gap?”. The web app reads these views using a read-only database account; it
does not write pipeline data.

The view definitions are in `sql/marts/`. The website is in `web/` and its database queries are in
`web/lib/`.

## How one report moves through the project

1. **Add the source file.** Download the NBS PMS spreadsheet and put it under
   `landing/raw/pms/<YYYY-MM>/`. Keep the original file name. PDFs can be kept nearby for reference,
   but the pipeline currently processes Excel files only.
2. **Acquire it.** `pipeline/acquire.py` fingerprints the spreadsheet, reads its report month from
   the spreadsheet headers, and creates a `raw.ingestion_log` record. The file name is not trusted
   to tell us the month because some NBS file names have been wrong.
3. **Extract it.** `pipeline/extract/excel.py` searches for the table header instead of expecting
   it on one fixed row. It reads the state, national and zone price tables as they appear in Excel.
4. **Transform it.** `pipeline/transform.py` reshapes the table into one row per place and month,
   cleans currency text into numbers, maps state spellings to standard codes, and attaches the
   product, report edition and source-file ID.
5. **Validate it.** `pipeline/validate.py` checks that there are 37 states, prices are plausible,
   the published national figure agrees with the state figures, zone figures make sense, and
   historical values have not unexpectedly changed. An **ERROR** stops the load. A **WARN** is
   saved so it can be reviewed.
6. **Load it.** `pipeline/load.py` writes the state and aggregate rows in a single database
   transaction. Either the whole report is saved or none of it is. Loading the same report again
   is safe: its keys prevent duplicate rows.
7. **Show it.** SQL views in `mart` prepare the data for the Next.js pages and downloadable CSVs.

The main runner, `pipeline/run.py`, processes files already registered as pending: verify,
extract, transform, validate and load. Run `pipeline.acquire` first when adding files. The Prefect
flow in `pipeline/flows/monthly.py` runs acquisition and processing together, checks data freshness
and sends email summaries when configured.

## Where to look in the repository

| Path | What it is for |
|---|---|
| `landing/raw/` | Original source spreadsheets, grouped by product and month |
| `pipeline/acquire.py` | File fingerprints and ingestion records |
| `pipeline/extract/` | Reading tables from Excel reports |
| `pipeline/transform.py` | Cleaning and reshaping extracted values |
| `pipeline/validate.py` | Data quality rules and warnings |
| `pipeline/load.py` | Transactional writes into core tables |
| `pipeline/run.py` | Runs one or more pending files through the pipeline |
| `pipeline/flows/` | Prefect orchestration and notifications |
| `sql/001_*.sql` through `sql/006_*.sql` | Database schemas, tables, log, and read-only web role |
| `sql/marts/` | Queries that build the website-facing views |
| `seeds/` | Reference lists for products, states and state aliases |
| `web/` | Website pages, charts, maps and database reads |
| `tests/` | Automated checks for pipeline and database behaviour |
| `docs/decisions.md` | The reasoning and evidence behind important design choices |

## Set it up and run it

The data pipeline uses Python and PostgreSQL. The website uses Node.js; see `web/package.json` for
its required Node version. Copy the root `.env.example` to `.env` and set the pipeline database
connection and `WEB_READER_PASSWORD`. Run setup to create/update the read-only website database
login. Copy `web/.env.example` to `web/.env.local` and set `DATABASE_URL_READONLY` to connect as
that read-only login, using the same password.

Start the database and prepare its tables and reference data:

```bash
docker compose up -d db
uv sync
uv run python -m pipeline.setup
```

Place a new workbook in `landing/raw/<product>/<YYYY-MM>/`, then register it and inspect the
extraction. PMS remains the default product; pass `--product AGO` for diesel or `--product DPK` for
kerosene:

```bash
uv run python -m pipeline.acquire
uv run python -m pipeline.extract
uv run python -m pipeline.acquire --product AGO
uv run python -m pipeline.extract --product AGO
uv run python -m pipeline.acquire --product DPK
uv run python -m pipeline.extract --product DPK
```

To process pending reports without saving any prices, run a dry run. To save them, run the normal
runner. The monthly Prefect flow combines acquisition and processing:

```bash
uv run python -m pipeline.run --dry-run
uv run python -m pipeline.run
uv run python -m pipeline.run --product AGO --dry-run
uv run python -m pipeline.run --product AGO
uv run python -m pipeline.run --product DPK --dry-run
uv run python -m pipeline.run --product DPK
uv run python -m pipeline.flows.monthly
uv run python -m pipeline.flows.monthly --product AGO
uv run python -m pipeline.flows.monthly --product DPK
```

Start the website from `web/` with `npm ci` followed by `npm run dev`.

## What is supported today

The end-to-end source, processing and website flow is implemented for **PMS petrol** and **AGO
diesel** reports. AGO uses its own spreadsheet layout reader, checks all three state-price months
and the published national and zone figures, and writes under product code `AGO`. The website can
switch products from the header and keeps their queries and CSV downloads separate. Nineteen AGO
reports are loaded: 2,109 state fact rows, 399 aggregate fact rows, and 31 months in the state
mart from November 2023 through May 2026. The April 2026 report triggered a large-change warning
for 30 states; it passed the hard validation rules and was retained with that warning.

DPK (kerosene) now has an extractor for the NBS National Household Kerosene Price Watch. It reads
the three litre columns and ignores the adjacent gallon table. Nineteen workbooks from November
2024 through May 2026 were downloaded and staged under `landing/raw/dpk/`; they each contain all
37 states and six zones, and all pass structural, price, national-mean and zone-mean checks. The
October 2025 release raises a month-on-month warning for 22 states (large increases); it is retained
as a warning for review, as with the existing PMS/AGO policy. DPK is selectable on the website,
but its database history has not been loaded yet. LPG is still unimplemented.

## Roadmap: finish kerosene and add LPG

To finish DPK and add LPG (cooking gas), the project needs to:

- find and document the official NBS source reports, their release frequency, table layouts and
  coverage for each product;
- save original workbooks under product-specific folders such as `landing/raw/ago/`,
  `landing/raw/dpk/` and `landing/raw/lpg/`, and register them with the correct product code;
- build product-aware extraction and transformation, since kerosene and LPG reports may have a
  different layout from petrol;
- confirm each product's unit from its source (the current product seed says diesel is NGN/litre
  and LPG is NGN/kg) and ensure values are never compared across incompatible units;
- define quality checks that fit each product, including valid price ranges and the report's
  geographic coverage;
- load historical data, create product-aware mart views and add tests using representative source
  files;
- update the website so visitors can choose a fuel, see the correct unit and compare only
  compatible prices.

The existing schema is designed to hold multiple products, but each source needs its own verified
ingestion rules. The DPK rules now select litre values only; gallons are excluded because they use
a different unit. LPG will need its own price units and validation limits.

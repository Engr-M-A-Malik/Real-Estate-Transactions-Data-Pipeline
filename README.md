# Real Estate Transactions Data Pipeline

Automated data pipeline that ingests real estate transaction CSV files from AWS S3, transforms the data, and loads it into both **Snowflake** and **Elasticsearch**.

## Architecture

```
CSV File ──▶ S3 Bucket ──▶ Lambda Function ──▶ Snowflake Table (MERGE/upsert)
              (trigger)         │
                                └──────────▶ Elasticsearch Index (bulk upsert)
```

When a `.csv` file is dropped into the configured S3 bucket, an S3 event notification triggers an AWS Lambda function. The Lambda function:

1. Reads the CSV from S3
2. Applies all required data transformations
3. Loads the cleaned data into a Snowflake table via MERGE (upsert on `ID`)
4. Indexes the cleaned data into an Elasticsearch index (using `_id` for idempotency)

No human intervention required. Re-uploading the same file safely upserts existing records.

---

## Project Structure

```
├── lambda_function/
│   ├── lambda_handler.py          # Lambda entry point (S3 trigger)
│   ├── transformer.py             # All data transformations
│   ├── snowflake_loader.py        # Snowflake MERGE (upsert) loader
│   ├── elasticsearch_loader.py    # Elasticsearch bulk indexing
│   ├── config.py                  # Configuration constants & mappings
│   └── utils.py                   # Helpers (name parsing, slugify, phone cleaning)
├── sql/
│   └── create_table.sql           # Snowflake DDL
├── elasticsearch/
│   └── index_mapping.json         # Elasticsearch index mapping
├── tests/
│   └── test_transformer.py        # Unit tests (20 tests)
├── deploy/
│   └── template.yaml              # AWS SAM / CloudFormation template
├── transactions_data.csv          # Sample data (100K rows, 10K valid records)
└── README.md
```

---

## Transformations Applied

| # | Transformation | Description |
|---|---|---|
| 1 | **Column Renaming** | camelCase → snake_case (21 columns renamed per mapping) |
| 2 | **Status Standardization** | `"Active Under Contract"` → `"Pending"`, `"New"` → `"Active"`, `"Closed"` → `"Sold"` |
| 3 | **Name Parsing** | Split `presented_by` into `first_name`, `middle_name`, `last_name`. Handles suffixes (MBA, Jr), hyphens, apostrophes |
| 4 | **Open House Parsing** | Parse JSON → capture **all** open house events as a JSON array stored in `VARIANT` (Snowflake) / `nested` (ES) |
| 5 | **Full Address** | Concatenate `address_line_1, city, state zip_code` into `full_address` |
| 6 | **Email Splitting** | Split `email` into `email_1` and `email_2` using comma delimiter. Only the first two are retained. |
| 7 | **Transaction ID** | Generate slugified `id` from MLS + address components (used as primary key) |
| 8 | **Phone Cleaning** | Strip non-digits, keep last 10 digits (handles country-code prefix) |

### Additional Data Quality Measures

These were identified during data analysis of the provided CSV file and are necessary for a clean load:

| Issue Found | Solution |
|---|---|
| 284 trailing empty/unnamed columns in the CSV | Drop columns starting with `Unnamed` and keep only the 33 expected columns |
| ~90,000 fully empty rows (trailing CSV artifacts) | `dropna(how="all")` after column cleanup |
| `compass_property_id` in scientific notation (`5.36E+16`) | Convert to full integer string (`53600000000000000`) |
| Date fields in mixed formats (`8/13/2025`) | Normalize all to `YYYY-MM-DD` |
| `zip_code` stored as float (`20124.0`) | Convert to 5-digit string with leading zero preservation (`"07102"`) |
| `street_number` containing alphanumeric values (`"hs1"`, `"5-0741-11 & 05-0741-08"`) | Handle with safe string conversion instead of numeric cast |
| Empty strings, `"nan"`, `"None"` literals | Normalize to `NULL` for consistency |
| Whitespace in string columns | Strip leading/trailing whitespace |
| Duplicate rows | Remove full-row duplicates |
| Null audit | Log warnings for key columns with null values |

---

## Idempotency & Re-processing

The pipeline is designed to safely handle re-uploads and duplicate files:

- **Snowflake**: Uses `MERGE INTO` (upsert). Stages data into a temporary table, then merges into the target on the `ID` column. Existing records are updated, new records are inserted.
- **Elasticsearch**: Uses the transaction `id` as the document `_id`, so re-indexing the same record overwrites it rather than creating duplicates.

---

## Infrastructure

| Component | Details |
|---|---|
| **S3 Bucket** | `custom-real-estate-transactions-pipeline` (eu-north-1), triggers Lambda on `.csv` uploads |
| **Lambda** | Python 3.12, 2048 MB memory, 15-min timeout, 2 layers (AWS pandas + custom snowflake/ES) |
| **Snowflake** | `REAL_ESTATE_DB.PUBLIC.TRANSACTIONS`, 39 columns with `VARIANT` for open house events |
| **Elasticsearch** | `real_estate_transactions` index, nested type for open house events, keyword/text for search fields |

### Lambda Layers

1. **AWSSDKPandas-Python312** (AWS-managed): pandas, numpy
2. **snowflake-elasticsearch-layer** (custom): snowflake-connector-python, elasticsearch-py

---

## Environment Variables

All credentials are stored as Lambda environment variables:

| Variable | Description |
|---|---|
| `SNOWFLAKE_ACCOUNT` | Snowflake account identifier (e.g. `LPJHDIZ-WX84578`) |
| `SNOWFLAKE_USER` | Snowflake username |
| `SNOWFLAKE_PASSWORD` | Snowflake password |
| `SNOWFLAKE_DATABASE` | Database name (default: `REAL_ESTATE_DB`) |
| `SNOWFLAKE_SCHEMA` | Schema name (default: `PUBLIC`) |
| `SNOWFLAKE_WAREHOUSE` | Warehouse name (default: `COMPUTE_WH`) |
| `SNOWFLAKE_ROLE` | Role (default: `ACCOUNTADMIN`) |
| `ES_CLOUD_ID` | Elasticsearch Cloud ID |
| `ES_API_KEY` | Elasticsearch API key |
| `ES_INDEX_NAME` | Index name (default: `real_estate_transactions`) |

---

## Running Tests

```bash
pip install pytest pandas numpy
pytest tests/test_transformer.py -v
```

20 tests covering: name parsing (8), slugify (4), phone cleaning (6), full transform integration (1), open house multi-entry parsing (1).

---

## Usage

Upload a CSV file to the S3 bucket:

```bash
aws s3 cp transactions_data.csv s3://custom-real-estate-transactions-pipeline/
```

The Lambda function will automatically detect the file, transform the data, and load it into Snowflake and Elasticsearch. Monitor execution in **AWS CloudWatch Logs**.

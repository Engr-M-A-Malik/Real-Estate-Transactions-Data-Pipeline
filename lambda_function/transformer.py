"""
Core transformation logic for the Real Estate Transactions Data Pipeline.

Applies all required transformations:
  1. Drop extra/unnamed columns
  2. Column renaming
  3. Status standardization
  4. Name parsing (first / middle / last)
  5. Open house JSON parsing
  6. Full address generation
  7. Email splitting
  8. Transaction ID generation (slugify)
  9. Phone number cleaning
 10. Data type casting & quality checks
"""

import json
import logging
from datetime import datetime, timezone

import pandas as pd
import numpy as np

from config import (
    COLUMN_RENAME_MAP,
    EXPECTED_COLUMNS,
    FINAL_COLUMNS,
    STATUS_MAPPING,
)
from utils import clean_phone, parse_name, slugify

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


def _safe_str_convert(x):
    """
    Safely convert a value to a clean string.
    If it's numeric (float), convert to int string (e.g. 9410.0 → "9410").
    If it's already a non-numeric string (e.g. "hs1"), keep as-is.
    Returns None for NaN / empty values.
    """
    if pd.isna(x):
        return None
    s = str(x).strip()
    if not s or s.lower() == "nan":
        return None
    try:
        return str(int(float(s)))
    except (ValueError, OverflowError):
        return s


# ===================================================================
# Public entry point
# ===================================================================

def transform(df: pd.DataFrame) -> pd.DataFrame:
    """
    Run the full transformation pipeline on a raw DataFrame read from CSV.
    Returns a cleaned, transformed DataFrame ready for loading.
    """
    logger.info("Starting transformations on %d rows", len(df))

    df = _drop_extra_columns(df)
    df = _rename_columns(df)
    df = _clean_key_fields(df)       # Clean zip_code, street_number etc. early
    df = _standardize_status(df)
    df = _parse_names(df)
    df = _parse_open_house(df)
    df = _generate_full_address(df)
    df = _split_emails(df)
    df = _generate_transaction_id(df)
    df = _clean_phone_numbers(df)
    df = _cast_data_types(df)
    df = _data_quality_checks(df)
    df = _reorder_columns(df)

    logger.info("Transformations complete. Final shape: %s", df.shape)
    return df


# ===================================================================
# Individual transformation steps
# ===================================================================

def _drop_extra_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    The raw CSV contains hundreds of trailing unnamed/empty columns.
    Keep only the expected 33 columns.
    """
    # Drop columns whose header starts with 'Unnamed' (pandas default for empty headers)
    unnamed_cols = [c for c in df.columns if str(c).startswith("Unnamed")]
    if unnamed_cols:
        logger.info("Dropping %d unnamed/empty columns", len(unnamed_cols))
        df = df.drop(columns=unnamed_cols)

    # Keep only the expected columns (in case there are other extra columns)
    existing_expected = [c for c in EXPECTED_COLUMNS if c in df.columns]
    df = df[existing_expected]

    # Drop rows that are completely empty (artifact of trailing CSV commas)
    initial = len(df)
    df = df.dropna(how="all")
    dropped = initial - len(df)
    if dropped > 0:
        logger.info("Dropped %d fully empty rows", dropped)

    return df


def _rename_columns(df: pd.DataFrame) -> pd.DataFrame:
    """1. Rename columns to snake_case as per COLUMN_RENAME_MAP."""
    df = df.rename(columns=COLUMN_RENAME_MAP)
    logger.info("Columns renamed")
    return df


def _clean_key_fields(df: pd.DataFrame) -> pd.DataFrame:
    """
    Clean key fields early so downstream transformations
    (address generation, ID generation) use clean values.
    """
    # zip_code: remove decimals, preserve leading zeros, 5 digits
    df["zip_code"] = df["zip_code"].apply(
        lambda x: _safe_str_convert(x).zfill(5) if _safe_str_convert(x) else None
    )
    # street_number: handle alphanumeric values like "hs1"
    df["street_number"] = df["street_number"].apply(_safe_str_convert)

    # listing IDs as strings
    for col in ["listing_office_id", "listing_agent_id"]:
        df[col] = df[col].apply(_safe_str_convert)

    # compass_property_id: scientific notation → full integer string
    df["compass_property_id"] = (
        pd.to_numeric(df["compass_property_id"], errors="coerce")
        .apply(lambda x: str(int(x)) if pd.notna(x) else None)
    )

    logger.info("Key fields cleaned early")
    return df


def _standardize_status(df: pd.DataFrame) -> pd.DataFrame:
    """2. Map raw statuses to standardized values."""
    df["status"] = df["status"].replace(STATUS_MAPPING)
    logger.info("Status values standardized")
    return df


def _parse_names(df: pd.DataFrame) -> pd.DataFrame:
    """3. Parse 'presented_by' into first / middle / last name columns."""
    parsed = df["presented_by"].apply(
        lambda x: pd.Series(parse_name(x))
    )
    df["presented_by_first_name"] = parsed["first_name"]
    df["presented_by_middle_name"] = parsed["middle_name"]
    df["presented_by_last_name"] = parsed["last_name"]
    logger.info("Name parsing complete")
    return df


def _parse_open_house(df: pd.DataFrame) -> pd.DataFrame:
    """
    4. Parse the open_house JSON column.
       Extract ALL open house events into a structured JSON array
       with oh_start_time, oh_company, and oh_contact_name per entry.
       Stored as VARIANT in Snowflake, nested type in Elasticsearch.
       Drop the original column.
    """
    parsed_events = []

    for val in df["open_house"]:
        if pd.isna(val) or val == "" or val is None:
            parsed_events.append(None)
            continue

        try:
            data = json.loads(val) if isinstance(val, str) else val
            if isinstance(data, list) and len(data) > 0:
                events = []
                for entry in data:
                    event = {}
                    # Convert epoch millis → ISO datetime string
                    start_millis = entry.get("startTimeMillis")
                    if start_millis:
                        event["oh_start_time"] = datetime.fromtimestamp(
                            start_millis / 1000, tz=timezone.utc
                        ).strftime("%Y-%m-%d %H:%M:%S")
                    else:
                        event["oh_start_time"] = None

                    contact = entry.get("contact", {})
                    event["oh_company"] = contact.get("company")
                    event["oh_contact_name"] = contact.get("contactName")
                    events.append(event)
                parsed_events.append(events)
            else:
                parsed_events.append(None)
        except (json.JSONDecodeError, TypeError) as exc:
            logger.warning("Failed to parse open_house JSON: %s", exc)
            parsed_events.append(None)

    df["open_house_events"] = parsed_events

    # Drop the original open_house column as instructed
    df = df.drop(columns=["open_house"])
    logger.info("Open house parsing complete, all events captured")
    return df


def _generate_full_address(df: pd.DataFrame) -> pd.DataFrame:
    """
    5. Combine address components into a full_address field.
       Format: "address_line_1, address_line_2, city, state zip_code"
       (address_line_2 is omitted if empty)
    """
    def _build_address(row):
        parts = []
        addr1 = str(row.get("address_line_1", "")).strip()
        addr2 = str(row.get("address_line_2", "")).strip()
        city = str(row.get("city", "")).strip()
        state = str(row.get("state", "")).strip()
        zip_code = str(row.get("zip_code", "")).strip()

        if addr1 and addr1.lower() != "nan":
            parts.append(addr1)
        if addr2 and addr2.lower() != "nan":
            parts.append(addr2)
        if city and city.lower() != "nan":
            parts.append(city)

        address = ", ".join(parts)

        # Append "state zip_code" with space (not comma) after state
        state_zip = " ".join(
            s for s in [state, zip_code]
            if s and s.lower() != "nan"
        )
        if state_zip:
            address = f"{address}, {state_zip}" if address else state_zip

        return address if address else None

    df["full_address"] = df.apply(_build_address, axis=1)
    logger.info("Full address generated")
    return df


def _split_emails(df: pd.DataFrame) -> pd.DataFrame:
    """
    6. Split the email column into email_1 and email_2.
       Supports comma, semicolon, pipe, and space delimiters.
    """
    import re as _re

    def _split(val):
        if pd.isna(val) or val == "":
            return None, None
        parts = _re.split(r"[,;|\s]+", str(val).strip())
        parts = [p.strip() for p in parts if p.strip()]
        email_1 = parts[0] if len(parts) >= 1 else None
        email_2 = parts[1] if len(parts) >= 2 else None
        return email_1, email_2

    split_result = df["email"].apply(lambda x: pd.Series(_split(x)))
    df["email_1"] = split_result[0]
    df["email_2"] = split_result[1].where(split_result[1].notna(), None)
    df = df.drop(columns=["email"])
    logger.info("Email column split into email_1 and email_2")
    return df


def _generate_transaction_id(df: pd.DataFrame) -> pd.DataFrame:
    """
    7. Generate a unique 'id' by slugifying the combination of
       mls, address_line_1, address_line_2, city, state, and zip_code.
    """
    def _make_id(row):
        components = [
            str(row.get("mls", "")),
            str(row.get("address_line_1", "")),
            str(row.get("address_line_2", "")),
            str(row.get("city", "")),
            str(row.get("state", "")),
            str(row.get("zip_code", "")),
        ]
        raw = " ".join(c for c in components if c and c.lower() != "nan")
        return slugify(raw)

    df["id"] = df.apply(_make_id, axis=1)
    logger.info("Transaction IDs generated")
    return df


def _clean_phone_numbers(df: pd.DataFrame) -> pd.DataFrame:
    """8. Limit phone numbers to 10 digits."""
    df["presented_by_mobile"] = df["presented_by_mobile"].apply(clean_phone)
    logger.info("Phone numbers cleaned")
    return df


def _cast_data_types(df: pd.DataFrame) -> pd.DataFrame:
    """
    Cast columns to practical data types.
    Numeric columns become Int64 (nullable integer),
    date columns become YYYY-MM-DD strings,
    and coordinates become float.
    """
    # Numeric columns (round before Int64 to handle large prices like 1,774,000)
    for int_col in ["price", "bedrooms", "bathrooms", "square_feet", "year_built"]:
        df[int_col] = pd.to_numeric(df[int_col], errors="coerce")
        df[int_col] = df[int_col].round(0).astype("Int64")
    df["latitude"] = pd.to_numeric(df["latitude"], errors="coerce")
    df["longitude"] = pd.to_numeric(df["longitude"], errors="coerce")

    # Date columns → YYYY-MM-DD format
    for date_col in ["list_date", "pending_date", "scraped_date"]:
        df[date_col] = pd.to_datetime(df[date_col], format="mixed", errors="coerce")
        df[date_col] = df[date_col].dt.strftime("%Y-%m-%d")
        # Convert "NaT" strings back to None
        df[date_col] = df[date_col].replace("NaT", None)

    logger.info("Data types cast")
    return df


def _data_quality_checks(df: pd.DataFrame) -> pd.DataFrame:
    """
    Perform standard data quality checks:
    drops duplicate rows, logs null counts for key columns,
    strips whitespace, and replaces empty strings with None.
    """
    # Remove duplicate rows (exclude unhashable columns like open_house_events)
    initial_count = len(df)
    hashable_cols = [c for c in df.columns if c != "open_house_events"]
    df = df.drop_duplicates(subset=hashable_cols)
    dupes_removed = initial_count - len(df)
    if dupes_removed > 0:
        logger.info("Removed %d duplicate rows", dupes_removed)

    # Strip whitespace from all object (string) columns
    str_cols = df.select_dtypes(include=["object", "string"]).columns
    for col in str_cols:
        df[col] = df[col].apply(
            lambda x: x.strip() if isinstance(x, str) else x
        )

    # Replace empty strings with None
    df = df.replace({"": None, "nan": None, "NaN": None, "None": None})

    # Log null counts for important columns
    key_cols = ["id", "status", "price", "address_line_1", "city", "state", "zip_code", "mls"]
    for col in key_cols:
        null_count = df[col].isna().sum()
        if null_count > 0:
            logger.warning("Column '%s' has %d null values", col, null_count)

    # Ensure no rows have empty transaction ID
    empty_ids = df["id"].isna() | (df["id"] == "")
    if empty_ids.sum() > 0:
        logger.warning(
            "%d rows have empty transaction ID, these may indicate data issues",
            empty_ids.sum(),
        )

    logger.info("Data quality checks passed. Final row count: %d", len(df))
    return df


def _reorder_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Reorder columns to the final expected layout."""
    # Only keep columns that exist (some may have been dropped)
    ordered = [c for c in FINAL_COLUMNS if c in df.columns]
    # Append any remaining columns not in FINAL_COLUMNS (safety net)
    remaining = [c for c in df.columns if c not in ordered]
    df = df[ordered + remaining]
    return df

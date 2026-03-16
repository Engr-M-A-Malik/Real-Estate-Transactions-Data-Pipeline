"""
Snowflake loader that writes transformed DataFrames into the Snowflake table.

Uses snowflake-connector-python with write_pandas to stage data into a
temporary table, then MERGE INTO the target for idempotent upserts on the
ID column.  The table is expected to exist already (see sql/create_table.sql).
"""

import json
import logging

import pandas as pd
import snowflake.connector
from snowflake.connector.pandas_tools import write_pandas

from config import SNOWFLAKE_CONFIG, SNOWFLAKE_TABLE

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

STAGE_TABLE = f"{SNOWFLAKE_TABLE}_STAGE"


def get_connection():
    """Return an authenticated Snowflake connection."""
    conn = snowflake.connector.connect(**SNOWFLAKE_CONFIG)
    logger.info("Connected to Snowflake account: %s", SNOWFLAKE_CONFIG["account"])
    return conn


def _prepare_for_snowflake(df: pd.DataFrame) -> pd.DataFrame:
    """Upper-case columns and serialise VARIANT fields to JSON strings."""
    df_out = df.copy()

    # Convert open_house_events (list of dicts) → JSON string for VARIANT
    if "open_house_events" in df_out.columns:
        df_out["open_house_events"] = df_out["open_house_events"].apply(
            lambda v: json.dumps(v) if isinstance(v, list) else None
        )

    df_out.columns = [c.upper() for c in df_out.columns]
    return df_out


def _build_merge_sql(columns: list[str]) -> str:
    """Build a MERGE INTO … USING … ON ID statement."""
    col_list = ", ".join(columns)
    update_set = ", ".join(
        f"tgt.{c} = src.{c}" for c in columns if c != "ID"
    )
    src_values = ", ".join(f"src.{c}" for c in columns)

    # PARSE_JSON for the VARIANT column so Snowflake stores it natively
    select_cols = []
    for c in columns:
        if c == "OPEN_HOUSE_EVENTS":
            select_cols.append(f"PARSE_JSON({c}) AS {c}")
        else:
            select_cols.append(c)
    select_list = ", ".join(select_cols)

    return f"""
        MERGE INTO {SNOWFLAKE_TABLE} AS tgt
        USING (SELECT {select_list} FROM {STAGE_TABLE}) AS src
            ON tgt.ID = src.ID
        WHEN MATCHED THEN
            UPDATE SET {update_set}
        WHEN NOT MATCHED THEN
            INSERT ({col_list}) VALUES ({src_values});
    """


def load_to_snowflake(df: pd.DataFrame) -> None:
    """
    Load the transformed DataFrame into the Snowflake TRANSACTIONS table
    using an idempotent MERGE (upsert) on the ID column.

    Steps:
      1. Create a temporary staging table (clone schema of target).
      2. Bulk-load into the staging table via write_pandas.
      3. MERGE INTO the target table.
      4. Drop the staging table.
    """
    conn = None
    try:
        conn = get_connection()
        cur = conn.cursor()

        df_upper = _prepare_for_snowflake(df)
        columns = list(df_upper.columns)

        # 1. Create temp staging table
        cur.execute(
            f"CREATE TEMPORARY TABLE IF NOT EXISTS {STAGE_TABLE} LIKE {SNOWFLAKE_TABLE}"
        )
        cur.execute(f"TRUNCATE TABLE {STAGE_TABLE}")

        # 2. Bulk-load into staging table
        success, num_chunks, num_rows, _ = write_pandas(
            conn=conn,
            df=df_upper,
            table_name=STAGE_TABLE,
            database=SNOWFLAKE_CONFIG["database"],
            schema=SNOWFLAKE_CONFIG["schema"],
        )

        if not success:
            raise RuntimeError("write_pandas to staging table returned success=False")

        logger.info("Staged %d rows into %s", num_rows, STAGE_TABLE)

        # 3. MERGE into target
        merge_sql = _build_merge_sql(columns)
        cur.execute(merge_sql)
        logger.info(
            "MERGE complete, rows loaded into %s (upsert on ID)",
            SNOWFLAKE_TABLE,
        )

        # 4. Clean up staging table
        cur.execute(f"DROP TABLE IF EXISTS {STAGE_TABLE}")

    except Exception:
        logger.exception("Error loading data into Snowflake")
        raise
    finally:
        if conn:
            conn.close()

"""
AWS Lambda handler for the S3-triggered data pipeline.

Flow:
  1. S3 ObjectCreated event fires this handler
  2. Read the new CSV from S3
  3. Apply all transformations
  4. Load into Snowflake
  5. Load into Elasticsearch
"""

import io
import logging
import urllib.parse

import boto3
import pandas as pd

from transformer import transform
from snowflake_loader import load_to_snowflake
from elasticsearch_loader import load_to_elasticsearch

# Configure root logger for Lambda / CloudWatch
logger = logging.getLogger()
logger.setLevel(logging.INFO)

s3_client = boto3.client("s3")


def lambda_handler(event, context):
    """
    Lambda entry point triggered by S3 ObjectCreated events.

    Parameters
    ----------
    event : dict
        S3 event payload containing bucket name and object key.
    context : LambdaContext
        AWS Lambda runtime context.

    Returns
    -------
    dict  with statusCode and body.
    """
    try:
        # ----- Extract S3 bucket / key from event -----
        record = event["Records"][0]
        bucket = record["s3"]["bucket"]["name"]
        key = urllib.parse.unquote_plus(record["s3"]["object"]["key"])

        logger.info("Processing file: s3://%s/%s", bucket, key)

        # Only process CSV files
        if not key.lower().endswith(".csv"):
            logger.info("Skipping non-CSV file: %s", key)
            return {"statusCode": 200, "body": f"Skipped non-CSV: {key}"}

        # ----- Read CSV from S3 -----
        response = s3_client.get_object(Bucket=bucket, Key=key)
        csv_content = response["Body"].read().decode("utf-8")
        df = pd.read_csv(io.StringIO(csv_content), low_memory=False)

        logger.info("Read %d rows from CSV", len(df))

        if df.empty:
            logger.warning("CSV file is empty, nothing to process")
            return {"statusCode": 200, "body": "Empty CSV, no data processed"}

        # ----- Transform -----
        df_transformed = transform(df)

        # ----- Load to Snowflake -----
        load_to_snowflake(df_transformed)

        # ----- Load to Elasticsearch -----
        load_to_elasticsearch(df_transformed)

        msg = f"Successfully processed {len(df_transformed)} records from {key}"
        logger.info(msg)
        return {"statusCode": 200, "body": msg}

    except Exception as exc:
        logger.exception("Pipeline failed for event: %s", event)
        raise exc

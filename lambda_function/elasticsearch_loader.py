"""
Elasticsearch loader that indexes transformed records into an Elastic Cloud index.

Uses the official elasticsearch-py client with bulk helpers for efficient indexing.
The index mapping should be created beforehand (see elasticsearch/index_mapping.json).
"""

import logging

import pandas as pd
from elasticsearch import Elasticsearch
from elasticsearch.helpers import bulk

from config import ELASTICSEARCH_CONFIG

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


def get_client() -> Elasticsearch:
    """Return an authenticated Elasticsearch client."""
    es = Elasticsearch(
        cloud_id=ELASTICSEARCH_CONFIG["cloud_id"],
        api_key=ELASTICSEARCH_CONFIG["api_key"],
    )
    if not es.ping():
        raise ConnectionError("Unable to connect to Elasticsearch cluster")
    logger.info("Connected to Elasticsearch cluster")
    return es


def _generate_actions(df: pd.DataFrame, index_name: str):
    """
    Yield bulk-index actions from a DataFrame.
    Uses the 'id' column as the document _id for idempotent upserts.
    """
    for _, row in df.iterrows():
        doc = row.where(pd.notna(row), None).to_dict()
        yield {
            "_index": index_name,
            "_id": doc.get("id"),
            "_source": doc,
        }


def load_to_elasticsearch(df: pd.DataFrame) -> None:
    """
    Bulk-index transformed records into the configured Elasticsearch index.
    Uses the 'id' field as the document _id so re-processing the same file
    is idempotent (upsert behaviour).
    """
    index_name = ELASTICSEARCH_CONFIG["index_name"]

    try:
        es = get_client()

        success_count, errors = bulk(
            es,
            _generate_actions(df, index_name),
            raise_on_error=False,
            stats_only=False,
        )

        if errors:
            logger.error("Elasticsearch bulk indexing had %d errors", len(errors))
            for err in errors[:5]:  # Log first 5 errors for debugging
                logger.error("ES error: %s", err)
            raise RuntimeError(
                f"Elasticsearch bulk indexing failed with {len(errors)} errors"
            )

        logger.info(
            "Successfully indexed %d documents into ES index '%s'",
            success_count,
            index_name,
        )

    except ConnectionError:
        logger.exception("Failed to connect to Elasticsearch")
        raise
    except Exception:
        logger.exception("Error during Elasticsearch indexing")
        raise

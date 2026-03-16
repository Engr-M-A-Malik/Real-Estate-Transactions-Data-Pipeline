"""
Configuration constants for the Real Estate Transactions Data Pipeline.
Contains column mappings, status mappings, and other pipeline settings.
"""

import os

# ---------------------------------------------------------------------------
# AWS / S3
# ---------------------------------------------------------------------------
S3_BUCKET_NAME = os.environ.get("S3_BUCKET_NAME", "real-estate-transactions-pipeline")

# ---------------------------------------------------------------------------
# Snowflake connection (populated from Lambda environment variables)
# ---------------------------------------------------------------------------
SNOWFLAKE_CONFIG = {
    "account": os.environ.get("SNOWFLAKE_ACCOUNT", ""),
    "user": os.environ.get("SNOWFLAKE_USER", ""),
    "password": os.environ.get("SNOWFLAKE_PASSWORD", ""),
    "database": os.environ.get("SNOWFLAKE_DATABASE", "REAL_ESTATE_DB"),
    "schema": os.environ.get("SNOWFLAKE_SCHEMA", "PUBLIC"),
    "warehouse": os.environ.get("SNOWFLAKE_WAREHOUSE", "COMPUTE_WH"),
    "role": os.environ.get("SNOWFLAKE_ROLE", "ACCOUNTADMIN"),
}

# ---------------------------------------------------------------------------
# Elasticsearch connection
# ---------------------------------------------------------------------------
ELASTICSEARCH_CONFIG = {
    "cloud_id": os.environ.get("ES_CLOUD_ID", ""),
    "api_key": os.environ.get("ES_API_KEY", ""),
    "index_name": os.environ.get("ES_INDEX_NAME", "real_estate_transactions"),
}

# ---------------------------------------------------------------------------
# Expected raw CSV columns (in order), used to validate incoming files
# ---------------------------------------------------------------------------
EXPECTED_COLUMNS = [
    "propertyStatus", "price", "numberOfBeds", "numberOfBaths", "sqft",
    "addr1", "addr2", "streetNumber", "streetName", "streetType",
    "preDirection", "unitType", "unitNumber", "city", "state", "zipcode",
    "latitude", "longitude", "compassPropertyId", "propertyType", "yearBuilt",
    "presentedBy", "brokeredBy", "realtorMobile", "sourcePropertyId",
    "list_date", "pending_date", "openHouse", "listing_office_id",
    "listing_agent_id", "email", "pageLink", "scraped_date",
]

# ---------------------------------------------------------------------------
# 1. Column Renaming Map
# ---------------------------------------------------------------------------
COLUMN_RENAME_MAP = {
    "propertyStatus": "status",
    "numberOfBeds": "bedrooms",
    "numberOfBaths": "bathrooms",
    "sqft": "square_feet",
    "addr1": "address_line_1",
    "addr2": "address_line_2",
    "streetNumber": "street_number",
    "streetName": "street_name",
    "streetType": "street_type",
    "preDirection": "pre_direction",
    "unitType": "unit_type",
    "unitNumber": "unit_number",
    "zipcode": "zip_code",
    "propertyType": "property_type",
    "yearBuilt": "year_built",
    "presentedBy": "presented_by",
    "brokeredBy": "brokered_by",
    "realtorMobile": "presented_by_mobile",
    "sourcePropertyId": "mls",
    "openHouse": "open_house",
    "compassPropertyId": "compass_property_id",
    "pageLink": "page_link",
}

# ---------------------------------------------------------------------------
# 2. Status Standardization Map
# ---------------------------------------------------------------------------
STATUS_MAPPING = {
    "Active Under Contract": "Pending",
    "New": "Active",
    "Closed": "Sold",
}

# ---------------------------------------------------------------------------
# Snowflake target table
# ---------------------------------------------------------------------------
SNOWFLAKE_TABLE = "TRANSACTIONS"

# ---------------------------------------------------------------------------
# Final ordered columns for the output dataframe (after all transformations)
# ---------------------------------------------------------------------------
FINAL_COLUMNS = [
    "id",
    "status",
    "price",
    "bedrooms",
    "bathrooms",
    "square_feet",
    "address_line_1",
    "address_line_2",
    "street_number",
    "street_name",
    "street_type",
    "pre_direction",
    "unit_type",
    "unit_number",
    "city",
    "state",
    "zip_code",
    "full_address",
    "latitude",
    "longitude",
    "compass_property_id",
    "property_type",
    "year_built",
    "presented_by",
    "presented_by_first_name",
    "presented_by_middle_name",
    "presented_by_last_name",
    "brokered_by",
    "presented_by_mobile",
    "mls",
    "list_date",
    "pending_date",
    "open_house_events",
    "listing_office_id",
    "listing_agent_id",
    "email_1",
    "email_2",
    "page_link",
    "scraped_date",
]

# Unit tests for transformation logic
import sys
import os
import pytest
import pandas as pd

# Add lambda_function to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lambda_function"))

from utils import parse_name, slugify, clean_phone


# ===================================================================
# Name Parsing Tests
# ===================================================================

class TestParseName:
    def test_simple_two_part_name(self):
        result = parse_name("Anne Erickson")
        assert result == {"first_name": "Anne", "middle_name": None, "last_name": "Erickson"}

    def test_three_part_name(self):
        result = parse_name("Veronica Seva Gonzalez")
        assert result == {"first_name": "Veronica", "middle_name": "Seva", "last_name": "Gonzalez"}

    def test_hyphenated_last_name(self):
        result = parse_name("Veronica Seva-Gonzalez")
        assert result == {"first_name": "Veronica", "middle_name": None, "last_name": "Seva-Gonzalez"}

    def test_name_with_suffix(self):
        result = parse_name("Abdul Azeez, MBA")
        assert result == {"first_name": "Abdul", "middle_name": None, "last_name": "Azeez"}

    def test_apostrophe_name(self):
        result = parse_name("Liz D'Angio")
        assert result == {"first_name": "Liz", "middle_name": None, "last_name": "D'Angio"}

    def test_empty_name(self):
        result = parse_name("")
        assert result == {"first_name": None, "middle_name": None, "last_name": None}

    def test_none_name(self):
        result = parse_name(None)
        assert result == {"first_name": None, "middle_name": None, "last_name": None}

    def test_single_name(self):
        result = parse_name("Madonna")
        assert result == {"first_name": "Madonna", "middle_name": None, "last_name": None}


# ===================================================================
# Slugify Tests
# ===================================================================

class TestSlugify:
    def test_basic_slug(self):
        result = slugify("VAFX2254526 13724 Balmoral Greens Ave  Clifton VA 20124")
        assert result == "vafx2254526-13724-balmoral-greens-ave-clifton-va-20124"

    def test_special_characters(self):
        result = slugify("Hello World! @#$%")
        assert result == "hello-world"

    def test_empty_string(self):
        result = slugify("")
        assert result == ""

    def test_none_input(self):
        result = slugify(None)
        assert result == ""


# ===================================================================
# Phone Cleaning Tests
# ===================================================================

class TestCleanPhone:
    def test_ten_digit(self):
        assert clean_phone("7039668614") == "7039668614"

    def test_with_country_code(self):
        assert clean_phone("17039668614") == "7039668614"

    def test_formatted_phone(self):
        assert clean_phone("(703) 966-8614") == "7039668614"

    def test_none(self):
        assert clean_phone(None) is None

    def test_float_nan(self):
        assert clean_phone(float("nan")) is None

    def test_numeric_input(self):
        assert clean_phone(7039668614) == "7039668614"


# ===================================================================
# Transformer integration tests (import transformer for e2e)
# ===================================================================

class TestTransformer:
    @pytest.fixture
    def sample_df(self):
        """Minimal raw DataFrame mimicking one CSV row."""
        return pd.DataFrame([{
            "propertyStatus": "Active Under Contract",
            "price": 350000,
            "numberOfBeds": 4,
            "numberOfBaths": 1,
            "sqft": 1161,
            "addr1": "9410 Fontana Dr",
            "addr2": "",
            "streetNumber": 9410,
            "streetName": "Fontana",
            "streetType": "Dr",
            "preDirection": "",
            "unitType": "",
            "unitNumber": "",
            "city": "Lanham",
            "state": "MD",
            "zipcode": 20706,
            "latitude": 38.9636317,
            "longitude": -76.8439196,
            "compassPropertyId": "6.37E+16",
            "propertyType": "Single Family",
            "yearBuilt": 1962,
            "presentedBy": "Ryan Hehman",
            "brokeredBy": "Compass",
            "realtorMobile": "4439901230",
            "sourcePropertyId": "MDPG2163346",
            "list_date": "8/13/2025",
            "pending_date": "",
            "openHouse": "",
            "listing_office_id": "",
            "listing_agent_id": "3280838",
            "email": "ryan.hehman@compass.com",
            "pageLink": "https://www.compass.com/listing/test",
            "scraped_date": "8/23/2025",
        }])

    def test_full_transform(self, sample_df):
        from transformer import transform
        result = transform(sample_df)

        assert len(result) == 1
        row = result.iloc[0]

        # Status standardized
        assert row["status"] == "Pending"

        # Name parsed
        assert row["presented_by_first_name"] == "Ryan"
        assert row["presented_by_last_name"] == "Hehman"

        # Phone cleaned
        assert row["presented_by_mobile"] == "4439901230"

        # ID generated
        assert row["id"] is not None and len(row["id"]) > 0

        # Full address
        assert "Lanham" in row["full_address"]
        assert "MD" in row["full_address"]

        # Email split
        assert row["email_1"] == "ryan.hehman@compass.com"
        assert row["email_2"] is None or pd.isna(row["email_2"])

        # Open house events column exists (None for empty data)
        assert "open_house_events" in result.columns
        assert row["open_house_events"] is None

        # Old separate columns are gone
        assert "oh_start_time" not in result.columns
        assert "oh_company" not in result.columns
        assert "oh_contact_name" not in result.columns

        # Original open_house column dropped
        assert "open_house" not in result.columns

    def test_open_house_multiple_entries(self, sample_df):
        """Verify all open house events are captured as a JSON array."""
        import json
        from transformer import transform

        oh_data = json.dumps([
            {
                "startTimeMillis": 1692979200000,
                "contact": {"company": "Compass", "contactName": "Alice Smith"},
            },
            {
                "startTimeMillis": 1693065600000,
                "contact": {"company": "Redfin", "contactName": "Bob Jones"},
            },
        ])
        sample_df.at[0, "openHouse"] = oh_data
        result = transform(sample_df)
        row = result.iloc[0]

        events = row["open_house_events"]
        assert isinstance(events, list)
        assert len(events) == 2
        assert events[0]["oh_company"] == "Compass"
        assert events[0]["oh_contact_name"] == "Alice Smith"
        assert events[1]["oh_company"] == "Redfin"
        assert events[1]["oh_contact_name"] == "Bob Jones"
        # Verify datetime conversion
        assert events[0]["oh_start_time"] is not None
        assert events[1]["oh_start_time"] is not None

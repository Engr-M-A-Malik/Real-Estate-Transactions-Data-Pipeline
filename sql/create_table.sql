-- =============================================================================
-- Snowflake DDL for Real Estate Transactions Data Pipeline
-- Run this ONCE to set up the database, schema, and table.
-- =============================================================================

-- Create database (if not exists)
CREATE DATABASE IF NOT EXISTS REAL_ESTATE_DB;

-- Use the database
USE DATABASE REAL_ESTATE_DB;

-- Use the public schema
USE SCHEMA PUBLIC;

-- Create the transactions table
CREATE TABLE IF NOT EXISTS TRANSACTIONS (
    ID                        VARCHAR(500)   PRIMARY KEY,   -- slugified transaction ID
    STATUS                    VARCHAR(50),                   -- standardized status
    PRICE                     NUMBER(15, 0),                 -- property price
    BEDROOMS                  NUMBER(5, 0),                  -- number of bedrooms
    BATHROOMS                 NUMBER(5, 0),                  -- number of bathrooms
    SQUARE_FEET               NUMBER(10, 0),                 -- square footage
    ADDRESS_LINE_1            VARCHAR(500),                  -- primary address
    ADDRESS_LINE_2            VARCHAR(500),                  -- secondary address (unit, apt)
    STREET_NUMBER             VARCHAR(50),                   -- street number (can be alphanumeric like "5-0741-11 & 05-0741-08")
    STREET_NAME               VARCHAR(200),                  -- street name
    STREET_TYPE               VARCHAR(50),                   -- St, Ave, Dr, etc.
    PRE_DIRECTION             VARCHAR(10),                   -- N, S, E, W
    UNIT_TYPE                 VARCHAR(50),                   -- Unit, Apt, Suite
    UNIT_NUMBER               VARCHAR(50),                   -- unit/apt number
    CITY                      VARCHAR(200),                  -- city
    STATE                     VARCHAR(10),                   -- state abbreviation
    ZIP_CODE                  VARCHAR(10),                   -- zip code (string to preserve leading zeros)
    FULL_ADDRESS              VARCHAR(1000),                 -- concatenated full address
    LATITUDE                  FLOAT,                         -- geographic latitude
    LONGITUDE                 FLOAT,                         -- geographic longitude
    COMPASS_PROPERTY_ID       VARCHAR(50),                   -- compass property identifier
    PROPERTY_TYPE             VARCHAR(100),                  -- Single Family, Condo, etc.
    YEAR_BUILT                NUMBER(4, 0),                  -- year property was built
    PRESENTED_BY              VARCHAR(200),                  -- original agent name
    PRESENTED_BY_FIRST_NAME   VARCHAR(100),                  -- parsed first name
    PRESENTED_BY_MIDDLE_NAME  VARCHAR(100),                  -- parsed middle name
    PRESENTED_BY_LAST_NAME    VARCHAR(100),                  -- parsed last name
    BROKERED_BY               VARCHAR(300),                  -- brokerage firm
    PRESENTED_BY_MOBILE       VARCHAR(10),                   -- cleaned 10-digit phone
    MLS                       VARCHAR(50),                   -- MLS listing ID
    LIST_DATE                 DATE,                          -- date listed
    PENDING_DATE              DATE,                          -- date went pending
    OPEN_HOUSE_EVENTS         VARIANT,                       -- JSON array of open house events [{oh_start_time, oh_company, oh_contact_name}]
    LISTING_OFFICE_ID         VARCHAR(50),                   -- listing office identifier
    LISTING_AGENT_ID          VARCHAR(50),                   -- listing agent identifier
    EMAIL_1                   VARCHAR(300),                  -- primary email
    EMAIL_2                   VARCHAR(300),                  -- secondary email
    PAGE_LINK                 VARCHAR(1000),                 -- listing URL
    SCRAPED_DATE              DATE                           -- date data was scraped
);

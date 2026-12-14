"""Central configuration: env vars, paths and thresholds. Filled in as steps are built."""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LANDING_DIR = PROJECT_ROOT / "landing" / "raw"
SQL_DIR = PROJECT_ROOT / "sql"
SEEDS_DIR = PROJECT_ROOT / "seeds"

DATABASE_URL = os.getenv("DATABASE_URL", "")

# Where new releases are downloaded by hand (D22): the study's "Related materials" page.
NBS_PMS_CATALOGUE_URL = (
    "https://microdata.nigerianstat.gov.ng/index.php/catalog/157/related-materials"
)
NBS_DPK_CATALOGUE_URL = (
    "https://microdata.nigerianstat.gov.ng/index.php/catalog/159/related-materials"
)


EXPECTED_STATES = 37
PRICE_MIN, PRICE_MAX = 300.0, 5000.0
PRICE_TOLERANCE = 0.01
MOM_MAX_CHANGE = 0.40
REVISION_MAX_STATES = 3
ZONE_MISMATCH_ERROR_AT = 2
# Email alerts (Step 10). Leave unset to skip alerts: the pipeline still runs.
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")
ALERT_TO = os.getenv("ALERT_TO")
ALERT_FROM = os.getenv("ALERT_FROM")

# Freshness (Step 10)
RELEASE_LAG_DAYS = 25
FRESHNESS_GRACE_DAYS = 45
WEB_READER_PASSWORD = os.getenv("WEB_READER_PASSWORD")

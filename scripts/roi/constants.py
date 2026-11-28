"""Constants and configuration paths for ROI and Subpoena Tracking Engine."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict

# Default DB & Config Paths
DEFAULT_DB_PATH = os.getenv(
    "ROI_DB_PATH",
    str(Path(__file__).resolve().parent.parent.parent / "data" / "roi_portal.db"),
)
DEFAULT_CONFIG_PATH = os.getenv(
    "ROI_CONFIG_PATH",
    str(Path(__file__).resolve().parent.parent.parent / "config" / "roi_fee_schedules.json"),
)

# Minnesota Statute § 144.292 Statutory Standards
MN_STATUTORY_STANDARD_DAYS = 30  # Standard 30 calendar day cap
MN_STATUTORY_EXPEDITED_DAYS = 15  # Expedited / urgent medical necessity cap

# Minnesota Department of Health (MDH) Maximum Copy Fees under Minn. Stat. § 144.292 Subd. 6
MN_MAX_RETRIEVAL_FEE = 10.00  # Base clerical/retrieval fee for third-party requests
MN_PAGE_FEE_TIER1_MAX = 1.56  # Per-page maximum for pages 1-30
MN_PAGE_FEE_TIER2_MAX = 0.35  # Per-page maximum for pages 31+
HIPAA_ELECTRONIC_FLAT_FEE = 6.50  # Patient direct electronic copy cap

# Workplace Fee Schedule Defaults (State Statutory Maximum vs. Clinic Overrides)
DEFAULT_WORKPLACE_PROFILES: Dict[str, Dict[str, Any]] = {
    "STATUTORY": {
        "name": "Minnesota Statutory Maximum (Minn. Stat. § 144.292)",
        "patient_free": False,
        "patient_electronic_cap": HIPAA_ELECTRONIC_FLAT_FEE,
        "base_retrieval_fee": MN_MAX_RETRIEVAL_FEE,
        "tier1_page_rate": MN_PAGE_FEE_TIER1_MAX,
        "tier2_page_rate": MN_PAGE_FEE_TIER2_MAX,
        "charge_postage": True,
        "no_records_fee": 0.0,
    },
    "ST_JUDE_CLINIC": {
        "name": "St. Jude Neurology Clinic Policy",
        "patient_free": True,               # 100% complimentary patient access ($0.00)
        "third_party_flat_fee": 20.00,       # Commercial 3rd party flat rate ($20.00)
        "certification_fee": 20.00,          # Notarized affidavit / record certification ($20.00)
        "no_records_fee": 10.00,             # Certificate of no records / search fee for 3rd parties ($10.00)
        "charge_postage": False,             # Postage absorbed / electronic delivery ($0.00)
    },
}

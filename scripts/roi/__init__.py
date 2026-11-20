"""Release of Information (ROI) & Subpoena Tracking Engine Package.

Decomposed modular architecture supporting Minnesota Statute § 144.292 response deadlines,
statutory fee calculations, SQLite WAL database management, and audit trails.
"""

from __future__ import annotations

from .constants import (
    DEFAULT_CONFIG_PATH,
    DEFAULT_DB_PATH,
    DEFAULT_WORKPLACE_PROFILES,
    HIPAA_ELECTRONIC_FLAT_FEE,
    MN_MAX_RETRIEVAL_FEE,
    MN_PAGE_FEE_TIER1_MAX,
    MN_PAGE_FEE_TIER2_MAX,
    MN_STATUTORY_EXPEDITED_DAYS,
    MN_STATUTORY_STANDARD_DAYS,
)
from .db import (
    SCHEMA_SQL,
    create_patient,
    create_requestor,
    create_roi_request,
    dispatch_disclosure,
    find_patient_by_mrn,
    get_audit_trail,
    get_db_connection,
    get_patient,
    get_requestor,
    get_roi_request,
    init_db,
    list_roi_requests,
    log_audit_event,
    update_invoice_and_fees,
    update_request_status,
)
from .deadlines import (
    calculate_statutory_deadline,
    days_until_deadline,
    get_urgency_tier,
    is_deadline_overdue,
)
from .fees import (
    calculate_mn_statutory_fees,
    load_workplace_profiles,
    validate_workplace_profiles,
)
from .models import FeeCalculationResult, now_iso, parse_date

__all__ = [
    # Constants
    "DEFAULT_DB_PATH",
    "DEFAULT_CONFIG_PATH",
    "MN_STATUTORY_STANDARD_DAYS",
    "MN_STATUTORY_EXPEDITED_DAYS",
    "MN_MAX_RETRIEVAL_FEE",
    "MN_PAGE_FEE_TIER1_MAX",
    "MN_PAGE_FEE_TIER2_MAX",
    "HIPAA_ELECTRONIC_FLAT_FEE",
    "DEFAULT_WORKPLACE_PROFILES",
    # Models & Helpers
    "FeeCalculationResult",
    "parse_date",
    "now_iso",
    # Deadlines
    "calculate_statutory_deadline",
    "days_until_deadline",
    "is_deadline_overdue",
    "get_urgency_tier",
    # Fees
    "load_workplace_profiles",
    "validate_workplace_profiles",
    "calculate_mn_statutory_fees",
    # DB & Schema
    "SCHEMA_SQL",
    "get_db_connection",
    "init_db",
    "create_patient",
    "get_patient",
    "find_patient_by_mrn",
    "create_requestor",
    "get_requestor",
    "create_roi_request",
    "log_audit_event",
    "update_request_status",
    "update_invoice_and_fees",
    "dispatch_disclosure",
    "get_roi_request",
    "list_roi_requests",
    "get_audit_trail",
]

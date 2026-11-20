"""Release of Information (ROI) & Subpoena Tracking Database Engine.

Backward-compatible facade module re-exporting all public functions, classes,
and constants from the decomposed ``scripts.roi`` package.

Implements a normalized SQLite WAL-mode schema, Minnesota Statute § 144.292
statutory response deadline engine (30 calendar day cap, 15-day expedited),
statutory fee calculator, and HIPAA-compliant disclosure audit trail.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure package importability whether run from project root, scripts directory, or external caller
_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
for _p in (_PROJECT_ROOT, _SCRIPTS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

try:
    from scripts.roi import (
        DEFAULT_CONFIG_PATH,
        DEFAULT_DB_PATH,
        DEFAULT_WORKPLACE_PROFILES,
        HIPAA_ELECTRONIC_FLAT_FEE,
        MN_MAX_RETRIEVAL_FEE,
        MN_PAGE_FEE_TIER1_MAX,
        MN_PAGE_FEE_TIER2_MAX,
        MN_STATUTORY_EXPEDITED_DAYS,
        MN_STATUTORY_STANDARD_DAYS,
        SCHEMA_SQL,
        FeeCalculationResult,
        calculate_mn_statutory_fees,
        calculate_statutory_deadline,
        create_patient,
        create_requestor,
        create_roi_request,
        days_until_deadline,
        dispatch_disclosure,
        find_patient_by_mrn,
        get_audit_trail,
        get_db_connection,
        get_patient,
        get_requestor,
        get_roi_request,
        get_urgency_tier,
        init_db,
        is_deadline_overdue,
        list_roi_requests,
        load_workplace_profiles,
        log_audit_event,
        now_iso,
        parse_date,
        update_invoice_and_fees,
        update_request_status,
        validate_workplace_profiles,
    )
except ImportError:
    from roi import (
        DEFAULT_CONFIG_PATH,
        DEFAULT_DB_PATH,
        DEFAULT_WORKPLACE_PROFILES,
        HIPAA_ELECTRONIC_FLAT_FEE,
        MN_MAX_RETRIEVAL_FEE,
        MN_PAGE_FEE_TIER1_MAX,
        MN_PAGE_FEE_TIER2_MAX,
        MN_STATUTORY_EXPEDITED_DAYS,
        MN_STATUTORY_STANDARD_DAYS,
        SCHEMA_SQL,
        FeeCalculationResult,
        calculate_mn_statutory_fees,
        calculate_statutory_deadline,
        create_patient,
        create_requestor,
        create_roi_request,
        days_until_deadline,
        dispatch_disclosure,
        find_patient_by_mrn,
        get_audit_trail,
        get_db_connection,
        get_patient,
        get_requestor,
        get_roi_request,
        get_urgency_tier,
        init_db,
        is_deadline_overdue,
        list_roi_requests,
        load_workplace_profiles,
        log_audit_event,
        now_iso,
        parse_date,
        update_invoice_and_fees,
        update_request_status,
        validate_workplace_profiles,
    )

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

if __name__ == "__main__":
    import sqlite3
    # Smoke test when executed directly
    conn = init_db(":memory:")
    print("ROI Database initialized successfully in :memory: mode.")
    conn.close()

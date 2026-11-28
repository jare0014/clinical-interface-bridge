"""HIM Release of Information (ROI) & Subpoena Portal Service.

Connects the unified :8086 St. Jude Clinical Portal to the SQLite WAL ROI engine
(scripts/roi/) for Minnesota Statute § 144.292 deadlines, Subd. 6 & St. Jude Clinic
fee schedules, pipeline status transitions, and HIPAA disclosure audit logging.
"""

from __future__ import annotations

import os
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.clinical_seed_data import SEED_PATIENTS
from scripts.roi import (
    calculate_mn_statutory_fees,
    create_patient,
    create_requestor,
    create_roi_request,
    days_until_deadline,
    dispatch_disclosure,
    find_patient_by_mrn,
    get_db_connection,
    get_urgency_tier,
    init_db,
    list_roi_requests,
    update_invoice_and_fees,
    update_request_status,
    validate_workplace_profiles,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ROI_PORTAL_DB = str(PROJECT_ROOT / "data" / "roi_portal.db")

PIPELINE_ORDER = ["Received", "Auth Verified", "Pulled", "Invoiced", "Dispatched", "Closed"]


class ROIPortalService:
    """Thread-safe SQLite WAL facade backing the /roi portal routes."""

    def __init__(self, db_path: Optional[str] = None) -> None:
        self.db_path = db_path or os.getenv("ROI_PORTAL_DB_PATH", DEFAULT_ROI_PORTAL_DB)
        self.ensure_initialized()

    def _connect(self):
        return get_db_connection(self.db_path)

    def ensure_initialized(self) -> None:
        """Initialize schema and seed baseline multi-patient ROI requests idempotently."""
        conn = init_db(self.db_path)
        try:
            existing_count = conn.execute("SELECT COUNT(*) FROM roi_requests").fetchone()[0]
            if existing_count == 0:
                self._seed_baseline(conn)
        finally:
            conn.close()

    def reset(self) -> None:
        """Clear and reseed ROI tables (primarily for isolated test runs)."""
        conn = init_db(self.db_path)
        try:
            with conn:
                conn.execute("DELETE FROM disclosures_audit_log")
                conn.execute("DELETE FROM roi_requests")
                conn.execute("DELETE FROM requestors")
                conn.execute("DELETE FROM patients")
            self._seed_baseline(conn)
        finally:
            conn.close()

    def _ensure_patient(self, conn, mrn: str) -> str:
        existing = find_patient_by_mrn(conn, mrn)
        if existing:
            return existing["patient_id"]
        prof = SEED_PATIENTS.get(mrn)
        if not prof:
            first_prof = next(iter(SEED_PATIENTS.values()))
            prof = first_prof
        return create_patient(
            conn,
            mrn=prof["mrn"],
            first_name=prof["given"],
            last_name=prof["family"],
            dob=prof["dob"],
            phone=prof.get("phone"),
        )

    def _seed_baseline(self, conn) -> None:
        today = date.today()

        # Sync all 6 seeded neurology patients
        pat_ids: Dict[str, str] = {}
        for mrn in SEED_PATIENTS:
            pat_ids[mrn] = self._ensure_patient(conn, mrn)

        req_attorney = create_requestor(
            conn,
            name="Robins Kaplan LLP (Subpoena Unit)",
            requestor_type="attorney",
            contact_name="Sarah Miller, Esq.",
            email="records@lawfirm.example.com",
            phone="612-555-0199",
        )
        req_patient = create_requestor(
            conn,
            name="Eleanor Sterling (Patient Portal)",
            requestor_type="patient",
            contact_name="Eleanor Sterling",
        )
        req_ssa = create_requestor(
            conn,
            name="Social Security Disability Determination Services",
            requestor_type="government",
            contact_name="DDS Case Review Unit",
        )
        req_provider = create_requestor(
            conn,
            name="Mayo Clinic Dept. of Neurology",
            requestor_type="continuing_care",
            contact_name="Dr. Hannah Patel, MD",
        )

        # 1. Expedited Attorney Subpoena (CRITICAL / near deadline, ST_JUDE_CLINIC certified $40 flat fee)
        r1 = create_roi_request(
            conn,
            patient_id=pat_ids["MRN105955"],
            requestor_id=req_attorney,
            received_date=today - timedelta(days=13),
            is_expedited=True,
            purpose_of_disclosure="Litigation Subpoena — Epilepsy Video EEG & Consult Notes",
            records_scope="EMU Video-EEG & Neurology Progress Notes (2025-2026)",
            delivery_method="Mail / Paper",
            authorization_status="Subpoena",
            actor="him_intake_lead",
            request_id="ROI-2026-1001",
        )
        update_request_status(conn, r1, "Auth Verified", actor="him_intake_lead", notes="Subpoena duces tecum verified")
        update_request_status(conn, r1, "Pulled", actor="him_clerk_2", notes="Pulled 64 pages from chart")
        update_invoice_and_fees(
            conn,
            request_id=r1,
            page_count=64,
            delivery_method="Mail / Paper",
            is_certified=True,
            workplace_profile="ST_JUDE_CLINIC",
            actor="roi_billing_engine",
        )
        update_request_status(conn, r1, "Invoiced", actor="roi_billing_engine", notes="ST_JUDE_CLINIC flat + certification fee")

        # 2. Social Security Disability Appeal (Mandatory $0.00 MN Stat § 144.292 Subd. 6(c) waiver)
        r2 = create_roi_request(
            conn,
            patient_id=pat_ids["MRN589210"],
            requestor_id=req_ssa,
            received_date=today - timedelta(days=24),
            is_expedited=False,
            purpose_of_disclosure="Social Security Disability Appeal (Public Assistance)",
            records_scope="NMOSD Diagnostic MRI, AQP4-IgG Labs & Office Visits",
            delivery_method="Electronic / Portal",
            authorization_status="Valid",
            actor="him_intake_lead",
            request_id="ROI-2026-1002",
        )
        update_request_status(conn, r2, "Auth Verified", actor="him_intake_lead")
        update_invoice_and_fees(
            conn,
            request_id=r2,
            page_count=112,
            delivery_method="Electronic / Portal",
            is_public_assistance_appeal=True,
            workplace_profile="STATUTORY",
            actor="roi_billing_engine",
        )

        # 3. Continuing Care Coordination (Mandatory $0.00 waiver, already Dispatched)
        r3 = create_roi_request(
            conn,
            patient_id=pat_ids["MRN412088"],
            requestor_id=req_provider,
            received_date=today - timedelta(days=5),
            is_expedited=False,
            purpose_of_disclosure="Continuity of Care — Tertiary Headache Center Referral",
            records_scope="Medication Trial History (Aimovig / Triptans) & Brain MRA",
            delivery_method="Electronic / Portal",
            authorization_status="Valid",
            actor="him_intake_lead",
            request_id="ROI-2026-1003",
        )
        update_invoice_and_fees(
            conn,
            request_id=r3,
            page_count=38,
            delivery_method="Electronic / Portal",
            workplace_profile="STATUTORY",
            actor="roi_billing_engine",
        )
        dispatch_disclosure(
            conn,
            request_id=r3,
            actor="him_specialist_1",
            tracking_number="CARE-EVERYWHERE-XDS-8821",
            notes="Transmitted via direct HIE physician exchange",
        )

        # 4. Patient Direct Electronic Access (STATUTORY $6.50 HIPAA cap vs ST_JUDE_CLINIC $0.00)
        r4 = create_roi_request(
            conn,
            patient_id=pat_ids["MRN298678"],
            requestor_id=req_patient,
            received_date=today - timedelta(days=2),
            is_expedited=False,
            purpose_of_disclosure="Patient Personal Access Request (45 CFR § 164.524)",
            records_scope="MS Infusion Logs & CSF Oligoclonal Band Results",
            delivery_method="Electronic / Portal",
            authorization_status="Valid",
            actor="patient_portal",
            request_id="ROI-2026-1004",
        )
        update_invoice_and_fees(
            conn,
            request_id=r4,
            page_count=45,
            delivery_method="Electronic / Portal",
            workplace_profile="STATUTORY",
            actor="roi_billing_engine",
        )

    def create_and_price_request(
        self,
        patient_mrn: str,
        requestor_name: str,
        requestor_type: str,
        purpose_of_disclosure: str,
        records_scope: str,
        delivery_method: str,
        page_count: int,
        workplace_profile: str = "STATUTORY",
        is_expedited: bool = False,
        is_public_assistance_appeal: bool = False,
        is_certified: bool = False,
        no_records_found: bool = False,
        clamp_to_statutory_ceiling: bool = False,
    ) -> Dict[str, Any]:
        """Create patient/requestor if needed, log ROI request, and compute statutory/clinic fees."""
        conn = self._connect()
        try:
            patient_id = self._ensure_patient(conn, patient_mrn)
            clean_type = requestor_type.strip().lower()
            req_id_entity = create_requestor(
                conn,
                name=requestor_name.strip() or "External Requestor",
                requestor_type=clean_type,
            )
            auth_status = "Subpoena" if clean_type == "subpoena" else "Valid"
            roi_req_id = create_roi_request(
                conn,
                patient_id=patient_id,
                requestor_id=req_id_entity,
                received_date=date.today(),
                is_expedited=is_expedited,
                purpose_of_disclosure=purpose_of_disclosure,
                records_scope=records_scope,
                delivery_method=delivery_method,
                authorization_status=auth_status,
                actor="him_portal_operator",
            )
            fee_res = update_invoice_and_fees(
                conn,
                request_id=roi_req_id,
                page_count=max(0, page_count),
                delivery_method=delivery_method,
                is_public_assistance_appeal=is_public_assistance_appeal,
                is_certified=is_certified,
                no_records_found=no_records_found,
                workplace_profile=workplace_profile,
                clamp_to_statutory_ceiling=clamp_to_statutory_ceiling,
                actor="roi_billing_engine",
            )
            return {
                "request_id": roi_req_id,
                "fee_result": fee_res,
            }
        finally:
            conn.close()

    def advance_status(self, request_id: str) -> str:
        """Advance an ROI request to the next pipeline step and record audit/dispatch."""
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT status FROM roi_requests WHERE request_id = ?",
                (request_id,),
            ).fetchone()
            if not row:
                raise KeyError(f"ROI request '{request_id}' not found")
            current = row["status"]
            if current in ("Dispatched", "Closed", "Cancelled"):
                return current
            idx = PIPELINE_ORDER.index(current) if current in PIPELINE_ORDER else 0
            next_status = PIPELINE_ORDER[min(idx + 1, len(PIPELINE_ORDER) - 1)]
            if next_status == "Dispatched":
                dispatch_disclosure(
                    conn,
                    request_id=request_id,
                    actor="him_portal_operator",
                    tracking_number=f"ROI-TX-{request_id[-4:]}",
                    notes="Dispatched via St. Jude HIM Portal",
                )
            else:
                update_request_status(
                    conn,
                    request_id=request_id,
                    new_status=next_status,
                    actor="him_portal_operator",
                    notes=f"Advanced pipeline stage to {next_status}",
                )
            return next_status
        finally:
            conn.close()

    def get_dashboard_data(self, status_filter: str = "ALL") -> Dict[str, Any]:
        """Return enriched ROI requests, audit trail rows, and workplace linter warnings."""
        conn = self._connect()
        try:
            filter_val = None if status_filter in ("", "ALL") else status_filter
            raw_rows = list_roi_requests(conn, status=filter_val)
            all_rows = list_roi_requests(conn, status=None)
            requests_enriched: List[Dict[str, Any]] = []
            for row in raw_rows:
                item = dict(row)
                deadline_str = item["statutory_deadline"]
                remaining = days_until_deadline(deadline_str)
                urgency = (
                    "COMPLETED"
                    if item["status"] in ("Dispatched", "Closed", "Cancelled")
                    else get_urgency_tier(deadline_str)
                )
                item["days_remaining"] = remaining
                item["urgency_tier"] = urgency
                requests_enriched.append(item)

            audit_rows = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT a.*, r.patient_id, p.mrn
                    FROM disclosures_audit_log a
                    JOIN roi_requests r ON a.request_id = r.request_id
                    JOIN patients p ON r.patient_id = p.patient_id
                    ORDER BY a.timestamp DESC
                    LIMIT 50
                    """
                ).fetchall()
            ]
            profile_warnings = validate_workplace_profiles()
            urgent_count = sum(
                1
                for r in all_rows
                if r["status"] not in ("Dispatched", "Closed", "Cancelled")
                and get_urgency_tier(r["statutory_deadline"]) in ("OVERDUE", "CRITICAL")
            )
            waived_count = sum(1 for r in all_rows if r["fee_waived"])
            return {
                "requests": requests_enriched,
                "total_count": len(all_rows),
                "urgent_count": urgent_count,
                "waived_count": waived_count,
                "audit_rows": audit_rows,
                "profile_warnings": profile_warnings,
            }
        finally:
            conn.close()


roi_service = ROIPortalService()

"""Unit tests for ROI SQLite database schema, Minnesota Statute § 144.292 statutory deadline engine, and audit logging."""

import os
import sqlite3
import tempfile
import unittest
from datetime import date, timedelta

from scripts.roi_db import (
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
    update_invoice_and_fees,
    update_request_status,
    validate_workplace_profiles,
)


class TestROIDatabaseEngine(unittest.TestCase):
    """Test SQLite schema initialization, WAL mode, foreign keys, and indexes."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_roi.db")
        self.conn = init_db(self.db_path)

    def tearDown(self):
        self.conn.close()
        self.temp_dir.cleanup()

    def test_schema_initialization_and_wal_mode(self):
        """Verify all tables, indexes, and WAL journal mode exist."""
        # Check WAL mode
        cur = self.conn.execute("PRAGMA journal_mode;")
        mode = cur.fetchone()[0]
        self.assertEqual(mode.lower(), "wal")

        # Check foreign keys enabled
        cur = self.conn.execute("PRAGMA foreign_keys;")
        fk = cur.fetchone()[0]
        self.assertEqual(fk, 1)

        # Check tables exist
        cur = self.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;"
        )
        tables = {row[0] for row in cur.fetchall()}
        self.assertIn("patients", tables)
        self.assertIn("requestors", tables)
        self.assertIn("roi_requests", tables)
        self.assertIn("disclosures_audit_log", tables)

        # Check indexes exist
        cur = self.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='index' AND name LIKE 'idx_%';"
        )
        indexes = {row[0] for row in cur.fetchall()}
        self.assertIn("idx_patients_mrn", indexes)
        self.assertIn("idx_requestors_type", indexes)
        self.assertIn("idx_roi_requests_patient", indexes)
        self.assertIn("idx_roi_requests_requestor", indexes)
        self.assertIn("idx_roi_requests_status", indexes)
        self.assertIn("idx_roi_requests_deadline", indexes)
        self.assertIn("idx_audit_log_request", indexes)

    def test_foreign_key_enforcement(self):
        """Enforcing foreign key integrity should reject orphaned roi_requests."""
        with self.assertRaises(sqlite3.IntegrityError):
            create_roi_request(
                self.conn,
                patient_id="non_existent_patient",
                requestor_id="non_existent_requestor",
                received_date=date(2026, 10, 1),
            )


class TestMinnesotaStatutoryEngine(unittest.TestCase):
    """Test statutory deadline calculation, countdown, and fee engine under Minn. Stat. § 144.292."""

    def test_standard_30_day_deadline(self):
        received = date(2026, 10, 1)
        deadline = calculate_statutory_deadline(received, is_expedited=False)
        self.assertEqual(deadline, date(2026, 10, 31))  # 30 calendar days
        self.assertEqual((deadline - received).days, 30)

    def test_expedited_15_day_deadline(self):
        received = date(2026, 10, 1)
        deadline = calculate_statutory_deadline(received, is_expedited=True)
        self.assertEqual(deadline, date(2026, 10, 16))  # 15 calendar days
        self.assertEqual((deadline - received).days, 15)

    def test_custom_deadline_days_override(self):
        received = date(2026, 10, 1)
        deadline = calculate_statutory_deadline(received, custom_days=10)
        self.assertEqual(deadline, date(2026, 10, 11))

    def test_days_remaining_and_overdue_logic(self):
        deadline = date(2026, 10, 20)
        self.assertEqual(days_until_deadline(deadline, as_of=date(2026, 10, 15)), 5)
        self.assertFalse(is_deadline_overdue(deadline, as_of=date(2026, 10, 15)))

        # Due today
        self.assertEqual(days_until_deadline(deadline, as_of=date(2026, 10, 20)), 0)
        self.assertFalse(is_deadline_overdue(deadline, as_of=date(2026, 10, 20)))

        # Overdue
        self.assertEqual(days_until_deadline(deadline, as_of=date(2026, 10, 22)), -2)
        self.assertTrue(is_deadline_overdue(deadline, as_of=date(2026, 10, 22)))

    def test_urgency_tier_categorization(self):
        deadline = date(2026, 10, 20)
        self.assertEqual(get_urgency_tier(deadline, as_of=date(2026, 10, 10)), "NORMAL")
        self.assertEqual(get_urgency_tier(deadline, as_of=date(2026, 10, 15)), "WARNING")  # 5 days
        self.assertEqual(get_urgency_tier(deadline, as_of=date(2026, 10, 18)), "CRITICAL")  # 2 days
        self.assertEqual(get_urgency_tier(deadline, as_of=date(2026, 10, 21)), "OVERDUE")  # -1 day

    def test_statutory_fee_waiver_public_assistance_appeal(self):
        """Minn. Stat. § 144.292 Subd. 6(c) prohibits charging copy fees for public assistance appeals."""
        result = calculate_mn_statutory_fees(
            page_count=120,
            requestor_type="patient",
            is_public_assistance_appeal=True,
        )
        self.assertTrue(result.is_waived)
        self.assertEqual(result.total_fee, 0.0)
        self.assertIn("Public Assistance", result.waiver_reason)

    def test_statutory_fee_waiver_continuing_care(self):
        """Direct provider-to-provider disclosures for continuing care must be waived."""
        result = calculate_mn_statutory_fees(
            page_count=85,
            requestor_type="continuing_care",
        )
        self.assertTrue(result.is_waived)
        self.assertEqual(result.total_fee, 0.0)

    def test_statutory_fee_patient_electronic_cap(self):
        """Patient requests for electronic/portal records have a flat rate ($6.50) and zero retrieval fee."""
        result = calculate_mn_statutory_fees(
            page_count=250,
            requestor_type="patient",
            delivery_method="Electronic / Portal",
        )
        self.assertFalse(result.is_waived)
        self.assertEqual(result.retrieval_fee, 0.0)
        self.assertEqual(result.total_fee, 6.50)

    def test_statutory_fee_attorney_third_party_paper(self):
        """Third-party / attorney paper requests apply retrieval + tiered per-page + postage fees.

        Example calculation for 40 pages:
        - Retrieval fee: $10.00
        - Pages 1-30: 30 * $1.56 = $46.80
        - Pages 31-40: 10 * $0.35 = $3.50
        - Total page fee: $50.30
        - Postage: $5.00
        - Total: $65.30
        """
        result = calculate_mn_statutory_fees(
            page_count=40,
            requestor_type="attorney",
            delivery_method="Mail / Paper",
            postage_cost=5.00,
        )
        self.assertFalse(result.is_waived)
        self.assertEqual(result.retrieval_fee, 10.00)
        self.assertEqual(result.per_page_fee, 50.30)
        self.assertEqual(result.postage_fee, 5.00)
        self.assertEqual(result.total_fee, 65.30)

    def test_st_jude_clinic_policy_patient_complimentary(self):
        """St. Jude clinic policy provides 100% complimentary record access for patients ($0.00)."""
        result = calculate_mn_statutory_fees(
            page_count=150,
            requestor_type="patient",
            delivery_method="Mail / Paper",
            postage_cost=12.50,
            workplace_profile="ST_JUDE_CLINIC",
        )
        self.assertTrue(result.is_waived)
        self.assertEqual(result.total_fee, 0.0)
        self.assertEqual(result.postage_fee, 0.0)
        self.assertIn("St. Jude Neurology Clinic Policy", result.waiver_reason)
        self.assertEqual(result.itemized_breakdown["rate_type"], "PATIENT_COMPLIMENTARY_ACCESS")

    def test_st_jude_clinic_policy_third_party_flat_fee(self):
        """St. Jude clinic policy charges third parties (attorneys/insurers) a flat $20.00 with zero postage."""
        result = calculate_mn_statutory_fees(
            page_count=75,
            requestor_type="insurance",
            delivery_method="Mail / Paper",
            postage_cost=8.50,
            workplace_profile="ST_JUDE_CLINIC",
        )
        self.assertFalse(result.is_waived)
        self.assertEqual(result.retrieval_fee, 20.00)
        self.assertEqual(result.per_page_fee, 0.0)
        self.assertEqual(result.postage_fee, 0.0)  # Postage waived / not billed
        self.assertEqual(result.total_fee, 20.00)
        self.assertEqual(result.itemized_breakdown["rate_type"], "THIRD_PARTY_FLAT_FEE")

    def test_st_jude_clinic_policy_third_party_certified_records(self):
        """St. Jude clinic policy charges a $20 base fee plus $20 certification fee when certified records are requested."""
        result = calculate_mn_statutory_fees(
            page_count=50,
            requestor_type="attorney",
            is_certified=True,
            workplace_profile="ST_JUDE_CLINIC",
        )
        self.assertFalse(result.is_waived)
        self.assertEqual(result.retrieval_fee, 20.00)  # Base flat fee
        self.assertEqual(result.per_page_fee, 20.00)   # Certification fee add-on
        self.assertEqual(result.total_fee, 40.00)      # Total $40.00
        self.assertTrue(result.itemized_breakdown["is_certified"])
        self.assertEqual(result.itemized_breakdown["certification_fee"], 20.00)

    def test_st_jude_clinic_policy_third_party_no_records_found(self):
        """St. Jude clinic policy charges third parties a flat $10.00 search fee when no records are found."""
        result = calculate_mn_statutory_fees(
            page_count=0,
            requestor_type="attorney",
            no_records_found=True,
            workplace_profile="ST_JUDE_CLINIC",
        )
        self.assertFalse(result.is_waived)
        self.assertEqual(result.retrieval_fee, 10.00)
        self.assertEqual(result.total_fee, 10.00)
        self.assertEqual(result.itemized_breakdown["rate_type"], "THIRD_PARTY_NO_RECORDS_SEARCH_FEE")
        self.assertTrue(result.itemized_breakdown["no_records_found"])

    def test_statutory_ceiling_guard_warns_when_flat_fee_exceeds_ceiling_on_small_request(self):
        """Guard attaches compliance warning when a flat fee ($20.00) exceeds state ceiling ($11.56) on 1-page request."""
        result = calculate_mn_statutory_fees(
            page_count=1,
            requestor_type="attorney",
            delivery_method="Electronic / Portal",
            workplace_profile="ST_JUDE_CLINIC",
            clamp_to_statutory_ceiling=False,
        )
        # Configured fee is $20.00, but statutory ceiling for 1 page is $10.00 retrieval + $1.56 page fee = $11.56
        self.assertEqual(result.total_fee, 20.00)
        self.assertEqual(result.statutory_ceiling, 11.56)
        self.assertIsNotNone(result.statutory_warning)
        self.assertIn("exceeds Minnesota Statute § 144.292 maximum allowable ceiling ($11.56)", result.statutory_warning)

    def test_statutory_ceiling_guard_clamps_fee_when_requested(self):
        """Guard clamps total fee from configured $20.00 down to statutory maximum $11.56 when clamp is active."""
        result = calculate_mn_statutory_fees(
            page_count=1,
            requestor_type="attorney",
            delivery_method="Electronic / Portal",
            workplace_profile="ST_JUDE_CLINIC",
            clamp_to_statutory_ceiling=True,
        )
        self.assertEqual(result.total_fee, 11.56)
        self.assertEqual(result.statutory_ceiling, 11.56)
        self.assertTrue(result.itemized_breakdown["clamped_to_statutory_ceiling"])
        self.assertEqual(result.itemized_breakdown["original_configured_fee"], 20.00)

    def test_validate_workplace_profiles_linter(self):
        """Profile linter flags configs with rates above statutory maximums (e.g. excessive search fees or patient fees)."""
        rogue_profiles = {
            "ROGUE_CLINIC": {
                "name": "Rogue Clinic",
                "patient_free": False,
                "patient_fee": 15.00,        # Exceeds HIPAA $6.50
                "no_records_fee": 35.00,     # Exceeds $10.00 base retrieval cap
                "third_party_flat_fee": 50.00,
            }
        }
        warnings = validate_workplace_profiles(rogue_profiles)
        self.assertIn("ROGUE_CLINIC", warnings)
        issues = warnings["ROGUE_CLINIC"]
        self.assertTrue(any("HIPAA Privacy Rule $6.50 safe harbor cap" in w for w in issues))
        self.assertTrue(any("exceeds statutory retrieval maximum ($10.00" in w for w in issues))


class TestROIWorkflowAndAuditLog(unittest.TestCase):
    """Test end-to-end ROI lifecycle, status transitions, fee invoice generation, and audit logging."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_workflow.db")
        self.conn = init_db(self.db_path)

        # Create test patient and requestor
        self.patient_id = create_patient(
            self.conn,
            mrn="MN-EHR-99812",
            first_name="Jane",
            last_name="Doe",
            dob="1984-05-12",
        )
        self.requestor_id = create_requestor(
            self.conn,
            name="Robins Kaplan LLP",
            requestor_type="attorney",
            contact_name="Sarah Miller, Esq.",
            email="smiller@lawfirm.example.com",
            phone="612-555-0199",
        )

    def tearDown(self):
        self.conn.close()
        self.temp_dir.cleanup()

    def test_patient_and_requestor_creation(self):
        pat = get_patient(self.conn, self.patient_id)
        self.assertIsNotNone(pat)
        self.assertEqual(pat["first_name"], "Jane")
        self.assertEqual(pat["last_name"], "Doe")

        by_mrn = find_patient_by_mrn(self.conn, "MN-EHR-99812")
        self.assertIsNotNone(by_mrn)
        self.assertEqual(by_mrn["patient_id"], self.patient_id)

        req = get_requestor(self.conn, self.requestor_id)
        self.assertIsNotNone(req)
        self.assertEqual(req["requestor_type"], "attorney")

    def test_full_roi_lifecycle_and_audit_trail(self):
        received_date = date(2026, 10, 1)

        # Step 1: Create ROI Request
        req_id = create_roi_request(
            self.conn,
            patient_id=self.patient_id,
            requestor_id=self.requestor_id,
            received_date=received_date,
            is_expedited=False,
            purpose_of_disclosure="Subpoena duces tecum re: personal injury litigation",
            records_scope="All clinical progress notes and operative reports from 2024-2026",
            delivery_method="Electronic / Portal",
            actor="him_specialist_1",
        )

        request = get_roi_request(self.conn, req_id)
        self.assertIsNotNone(request)
        self.assertEqual(request["status"], "Received")
        self.assertEqual(request["statutory_deadline"], "2026-10-31")
        self.assertEqual(request["patient_first_name"], "Jane")
        self.assertEqual(request["requestor_name"], "Robins Kaplan LLP")

        # Step 2: Transition through Kanban pipeline: Auth Verified -> Pulled
        update_request_status(
            self.conn,
            request_id=req_id,
            new_status="Auth Verified",
            actor="him_specialist_1",
            notes="Formal HIPAA authorization signed by patient verified",
        )
        update_request_status(
            self.conn,
            request_id=req_id,
            new_status="Pulled",
            actor="him_clerk_2",
            notes="Retrieved 50 pages of electronic chart records from AthenaOne",
        )

        # Step 3: Calculate Statutory Fees and Invoice
        fee_result = update_invoice_and_fees(
            self.conn,
            request_id=req_id,
            page_count=50,
            delivery_method="Electronic / Portal",
            actor="billing_agent",
        )
        # Expected fee for attorney electronic (50 pages):
        # Retrieval: $10.00, Pages: (30 * 1.56) + (20 * 0.35) = 46.80 + 7.00 = 53.80. Total = $63.80
        self.assertEqual(fee_result.total_fee, 63.80)

        # Step 4: Advance to Invoiced -> Dispatched
        update_request_status(self.conn, req_id, "Invoiced", actor="billing_agent")
        dispatch_disclosure(
            self.conn,
            request_id=req_id,
            actor="him_specialist_1",
            tracking_number="PORTAL-SECURE-DOWNLOAD-9841",
            notes="Records packaged and uploaded to secure legal portal",
        )

        final_req = get_roi_request(self.conn, req_id)
        self.assertEqual(final_req["status"], "Dispatched")
        self.assertEqual(final_req["fee_total"], 63.80)

        # Step 5: Verify Audit Log has all actions recorded in order
        audit_trail = get_audit_trail(self.conn, req_id)
        actions = [log["action"] for log in audit_trail]
        self.assertIn("REQUEST_CREATED", actions)
        self.assertIn("STATUS_CHANGE", actions)
        self.assertIn("FEE_CALCULATED", actions)
        self.assertIn("DISCLOSURE_DISPATCHED", actions)
        self.assertGreaterEqual(len(audit_trail), 5)

        # Verify details of audit log entries contain relevant audit information
        create_event = [log for log in audit_trail if log["action"] == "REQUEST_CREATED"][0]
        self.assertEqual(create_event["actor"], "him_specialist_1")
        self.assertIn("2026-10-31", create_event["details"])

        fee_event = [log for log in audit_trail if log["action"] == "FEE_CALCULATED"][0]
        self.assertIn("63.80", fee_event["details"])

    def test_overdue_filtering(self):
        """Test overdue filtering for dashboard alert views."""
        # Request A: Received Sept 1, deadline Oct 1 -> overdue as of Oct 15
        req_a = create_roi_request(
            self.conn,
            patient_id=self.patient_id,
            requestor_id=self.requestor_id,
            received_date=date(2026, 9, 1),
            is_expedited=False,
        )
        # Request B: Received Oct 10, deadline Nov 9 -> active as of Oct 15
        req_b = create_roi_request(
            self.conn,
            patient_id=self.patient_id,
            requestor_id=self.requestor_id,
            received_date=date(2026, 10, 10),
            is_expedited=False,
        )

        overdue_list = list_roi_requests(self.conn, overdue_only=True, as_of=date(2026, 10, 15))
        overdue_ids = [r["request_id"] for r in overdue_list]
        self.assertIn(req_a, overdue_ids)
        self.assertNotIn(req_b, overdue_ids)


if __name__ == "__main__":
    unittest.main()

"""Unit tests for AthenaPractice Clinical Portal & Mock HIE Suite."""

import json
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient
from app.portal import app
from app.clinical_seed_data import SEED_PATIENTS, get_patient_ccda_catalog, reset_reconciliation_state
from app.fhir_client import FHIRClient
from app.hie_simulator import HIESimulator
from app.templates import render_patient_banner


class TestAthenaPracticePortal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_health_endpoint(self):
        resp = self.client.get("/api/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data.get("status"), "healthy")
        self.assertIn("fhir", data)

    def test_chart_summary_page(self):
        resp = self.client.get("/chart")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("St. Jude EHR", resp.text)
        self.assertNotIn("AthenaPractice", resp.text)
        self.assertIn("Chart Summary", resp.text)
        self.assertIn("MRN", resp.text)

    def test_flowsheet_page(self):
        resp = self.client.get("/chart/flowsheet")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Clinical Laboratory Flowsheet", resp.text)
        self.assertIn("LOINC", resp.text)

    def test_hie_audit_page(self):
        resp = self.client.get("/hie/audit")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Health Information Exchange (HIE) Wire", resp.text)
        self.assertIn("Wire Inspector", resp.text)

    def test_engineering_console_page(self):
        resp = self.client.get("/engineering")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Engineering Console", resp.text)
        self.assertIn("HAPI FHIR R4", resp.text)
        self.assertIn("Mirth Connect", resp.text)

    def test_fhir_client_normalization(self):
        client = FHIRClient(base_url="http://localhost:8082/fhir")
        # Test age calculation helper
        self.assertTrue(client._calculate_age("1984-06-15").endswith("y"))

        # Test observation parsing structure
        mock_raw = {
            "resourceType": "Observation",
            "id": "mock-1",
            "status": "final",
            "code": {
                "coding": [{"code": "2823-3", "display": "Potassium"}],
                "text": "Potassium"
            },
            "valueQuantity": {"value": 6.9, "unit": "mmol/L"},
            "interpretation": [{"coding": [{"code": "HU", "display": "Significantly high"}]}],
            "referenceRange": [{"text": "3.5-5.1"}]
        }
        parsed = client._parse_observation(mock_raw)
        self.assertEqual(parsed["loinc"], "2823-3")
        self.assertEqual(parsed["value"], "6.9")
        self.assertEqual(parsed["units"], "mmol/L")
        self.assertTrue(parsed["isCritical"])
        self.assertEqual(parsed["refRange"], "3.5-5.1")

    def test_fhir_client_get_sends_no_cache_header(self):
        client = FHIRClient(base_url="http://127.0.0.1:8082/fhir")
        captured_requests = []

        mock_resp = MagicMock()
        mock_resp.read.return_value = json.dumps({"resourceType": "Bundle", "total": 0, "entry": []}).encode("utf-8")
        mock_resp.__enter__.return_value = mock_resp
        mock_resp.__exit__.return_value = False

        def fake_urlopen(req, timeout=2.0):
            captured_requests.append(req)
            return mock_resp

        with patch("app.fhir_client.socket.create_connection"), patch(
            "app.fhir_client.urllib.request.urlopen", side_effect=fake_urlopen
        ):
            bundle = client._get("Observation", {"_sort": "-_lastUpdated"})

        self.assertEqual(bundle.get("resourceType"), "Bundle")
        self.assertEqual(len(captured_requests), 1)
        self.assertEqual(captured_requests[0].get_header("Cache-control"), "no-cache")

    def test_transmit_lab_empty_patient_guard(self):
        with patch("app.portal.simulator.transmit_lab_result") as mock_tx:
            resp = self.client.post(
                "/api/hie/lab",
                data={"patient_id": "", "mrn": "", "test_type": "potassium_critical"},
                follow_redirects=False,
            )
        self.assertEqual(resp.status_code, 303)
        self.assertEqual(resp.headers.get("location"), "/chart")
        mock_tx.assert_not_called()

    def test_referrals_page_preserves_authorized_phi_and_on_prem_rag(self):
        resp = self.client.get("/chart/referrals?patient_id=1000&provider_npi=1234567890&doc_source=combined")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Dr. Marcus Welch, MD", resp.text)
        self.assertIn("Oligoclonal Bands in CSF", resp.text)
        self.assertIn("ZERO CLOUD EGRESS", resp.text)
        self.assertNotIn("[REDACTED-NAME]", resp.text)

        resp_lin = self.client.get("/chart/referrals?patient_id=1000&provider_npi=9876543210&doc_source=brain_mri")
        self.assertEqual(resp_lin.status_code, 200)
        self.assertIn("Dr. Sarah Lin, MD", resp_lin.text)

    def test_per_patient_ccda_packages_and_consult_vs_mri_separation(self):
        mock_patients = [
            {
                "id": "1000",
                "mrn": "MRN298678",
                "name": "Sterling, Eleanor",
                "given": "Eleanor",
                "family": "Sterling",
                "dob": "1984-06-15",
                "age": "42y",
                "gender": "Female",
                "phone": "555-019-8822",
                "address": "1042 Medical Parkway, Springfield, IL 62704",
                "lastUpdated": "",
                "rawJson": "{}",
            },
            {
                "id": "1002",
                "mrn": "MRN105955",
                "name": "Vance, Arthur",
                "given": "Arthur",
                "family": "Vance",
                "dob": "1986-08-22",
                "age": "40y",
                "gender": "Male",
                "phone": "555-014-3310",
                "address": "880 Oakridge Ave, Springfield, IL 62704",
                "lastUpdated": "",
                "rawJson": "{}",
            },
        ]

        with patch("app.portal.fhir_client.get_patients", return_value=mock_patients), patch(
            "app.portal.fhir_client.get_observations", return_value=[]
        ):
            sterling_consult = self.client.get("/chart/referrals?patient_id=1000&doc_source=neuro_consult")
            self.assertEqual(sterling_consult.status_code, 200)
            consult_main = sterling_consult.text.split('<div id="modal-transmit-lab"')[0]
            self.assertIn("Oligoclonal Bands in CSF", consult_main)
            self.assertIn("Ocrevus", consult_main)
            self.assertNotIn("3D Time-of-Flight MRA", consult_main)

            sterling_mri = self.client.get("/chart/referrals?patient_id=1000&doc_source=brain_mri")
            self.assertEqual(sterling_mri.status_code, 200)
            mri_main = sterling_mri.text.split('<div id="modal-transmit-lab"')[0]
            self.assertIn("Dawson", mri_main)
            self.assertIn("3D Time-of-Flight MRA", mri_main)
            self.assertNotIn("Oligoclonal Bands in CSF", mri_main)

            vance_combined = self.client.get("/chart/referrals?patient_id=1002&doc_source=combined")
            self.assertEqual(vance_combined.status_code, 200)
            self.assertIn("Dr. David Evans, MD", vance_combined.text)
            self.assertIn("Levetiracetam (Keppra) Level", vance_combined.text)
            self.assertIn("46.8", vance_combined.text)
            self.assertIn("Long-Term Video EEG Monitoring (LTM)", vance_combined.text)
            self.assertIn("mesial temporal sclerosis", vance_combined.text)
            self.assertNotIn("Oligoclonal Bands in CSF", vance_combined.text)

            vance_consult = self.client.get("/chart/referrals?patient_id=1002&doc_source=neuro_consult")
            self.assertEqual(vance_consult.status_code, 200)
            self.assertIn("Levetiracetam (Keppra) Level", vance_consult.text)
            self.assertNotIn("mesial temporal sclerosis", vance_consult.text)

            vance_mri = self.client.get("/chart/referrals?patient_id=1002&doc_source=brain_mri")
            self.assertEqual(vance_mri.status_code, 200)
            self.assertIn("mesial temporal sclerosis", vance_mri.text)
            self.assertNotIn("Levetiracetam (Keppra) Level", vance_mri.text)

    def test_pending_lab_order_delay_manual_pull_and_linked_observations_banner(self):
        sim = HIESimulator()
        sent_frames = []

        def fake_send_mllp(port, payload):
            sent_frames.append((port, payload))
            return True, "MSH|^~\\&|MIRTH|CORE|LIS|HOSP|20261119||ACK|C1|P|2.5.1\rMSA|AA|C1|Accepted\r"

        with patch.object(sim, "_send_mllp", side_effect=fake_send_mllp):
            manual_order = sim.create_pending_lab_order(
                patient_id="1000",
                mrn="MRN298678",
                first_name="Eleanor",
                last_name="Sterling",
                test_type="neuro_asm_panel",
                delay_seconds=0,
            )
            self.assertEqual(len(sent_frames), 0)
            self.assertEqual(len(sim.get_pending_orders(patient_id="1000")), 1)

            # Due order auto-fulfillment test
            due_order = sim.create_pending_lab_order(
                patient_id="1002",
                mrn="MRN105955",
                first_name="Arthur",
                last_name="Vance",
                test_type="bmp_routine",
                delay_seconds=8,
            )
            due_order["auto_fulfill_at"] = 0.0
            fulfilled = sim.check_and_fulfill_due_orders(patient_id="1002")
            self.assertEqual(len(fulfilled), 1)
            self.assertEqual(len(sent_frames), 8)
            self.assertEqual(len(sim.get_pending_orders(patient_id="1002")), 0)

            # Manual LIS pull test
            tx = sim.fulfill_pending_order(manual_order["order_id"])
            self.assertIsNotNone(tx)
            self.assertTrue(tx["success"])
            self.assertEqual(len(sent_frames), 13)
            self.assertEqual(len(sim.get_pending_orders(patient_id="1000")), 0)

        banner = render_patient_banner(
            {"id": "1000", "name": "Sterling, Eleanor", "mrn": "MRN298678", "rawJson": '{"resourceType": "Patient", "id": "1000"}'},
            observations=[{"id": "obs-1", "loinc": "2823-3", "testName": "Potassium", "value": "6.9", "units": "mmol/L", "rawJson": '{"resourceType": "Observation", "id": "obs-1", "subject": {"reference": "Patient/1000"}}'}],
        )
        self.assertIn("Raw FHIR Resource (2)", banner)
        self.assertIn("1 linked", banner)
        self.assertIn("&quot;reference&quot;: &quot;Patient/1000&quot;", banner)

    def test_cpoe_multi_analyte_panel_and_raw_hl7_workbench(self):
        sim = HIESimulator()
        sent_frames = []

        def fake_send_mllp(port, payload):
            sent_frames.append((port, payload))
            return True, "MSH|^~\\&|MIRTH|CORE|LIS|HOSP|20261119||ACK|C1|P|2.5.1\rMSA|AA|C1|Accepted\r"

        with patch.object(sim, "_send_mllp", side_effect=fake_send_mllp):
            tx = sim.transmit_lab_result(
                mrn="MRN777888",
                first_name="Arthur",
                last_name="Vance",
                test_type="bmp_renal_hyperkalemia",
                custom_analytes={"2823-3": "7.1"},
            )
            self.assertEqual(len(sent_frames), 7)
            raw_tx = sim.transmit_raw_hl7(
                port=6662,
                raw_er7="MSH|^~\\&|LIS|LAB|MIRTH|CORE|20261119||ORU^R01|CTL99|P|2.5.1\nPID|1||MRN777888\nOBX|1|NM|2823-3^K^LN|1|4.2|mmol/L|3.5-5.1|N",
            )

        self.assertTrue(tx["success"])
        self.assertEqual(len(sent_frames), 8)
        self.assertIn("OBX|7|", tx["rawEr7"])
        self.assertIn("7.1|mmol/L|3.5-5.1|HH|", tx["rawEr7"])
        self.assertTrue(raw_tx["success"])
        self.assertIn("CTL99", raw_tx["id"])

    def test_audit_page_renders_lis_raw_workbench(self):
        resp = self.client.get("/hie/audit")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("External HIE / Reference Lab (LIS) Raw MLLP Workbench", resp.text)
        self.assertIn('action="/api/hie/raw"', resp.text)

    def test_clinic_encounters_page_and_multi_patient_ccda_catalog(self):
        mock_patients = [
            {
                "id": p["id"],
                "mrn": p["mrn"],
                "name": f"{p['family']}, {p['given']}",
                "given": p["given"],
                "family": p["family"],
                "dob": p["dob"],
                "age": "40y",
                "gender": p["gender"],
                "phone": p["phone"],
                "address": p["address_line"],
                "lastUpdated": "",
                "rawJson": "{}",
            }
            for p in SEED_PATIENTS.values()
        ]

        with patch("app.portal.fhir_client.get_patients", return_value=mock_patients), patch(
            "app.portal.fhir_client.get_observations", return_value=[]
        ):
            # 1. Direct Clinic Encounters: Eleanor Sterling default view & specific procedure note
            enc_sterling = self.client.get("/chart/encounters?patient_id=1000")
            self.assertEqual(enc_sterling.status_code, 200)
            self.assertIn("Direct Clinic EMR Encounters", enc_sterling.text)
            self.assertIn("ENC-2026-1018", enc_sterling.text)
            self.assertIn("116/72", enc_sterling.text)
            self.assertIn("DocumentReference", enc_sterling.text)

            # 2. Category filter & specific encounter_id for Arthur Vance
            enc_vance = self.client.get("/chart/encounters?patient_id=1002&category=neurodiagnostics&encounter_id=ENC-2026-1015")
            self.assertEqual(enc_vance.status_code, 200)
            self.assertIn("72-Hour Inpatient EMU Video-EEG Final Interpretation", enc_vance.text)
            self.assertIn("CPT 95720", enc_vance.text)
            self.assertNotIn("<code>ENC-2026-1104</code>", enc_vance.text)

            # 3. Newly seeded patients' C-CDA Referral catalogs & specialized external encounters
            cases = [
                ("pt-1003", "combined", ["Dr. Sarah Lin, MD", "PREEMPT", "4 External Documents", "Autonomic"]),
                ("pt-1003", "autonomic_tilt", ["70-degree head-up tilt", "POTS"]),
                ("pt-1004", "combined", ["Dr. Marcus Welch, MD", "Aquaporin-4", "Ocrevus", "C4", "T2"]),
                ("pt-1005", "combined", ["Dr. David Evans, MD", "Juvenile Myoclonic Epilepsy", "Lamictal", "24.2"]),
                ("pt-1006", "combined", ["Dr. Sarah Lin, MD", "Carbamazepine", "Trigeminal"]),
                ("pt-1006", "neurosurgery_mvd", ["microvascular decompression", "3T FIESTA MRI"]),
                ("1000", "ophtho_consult", ["Illinois Eye &amp; Ear Infirmary", "138 ms"]),
                ("1002", "emu_discharge", ["University Hospital Phase-1 EMU", "46.8"]),
            ]
            for pid, src, needles in cases:
                resp = self.client.get(f"/chart/referrals?patient_id={pid}&doc_source={src}")
                self.assertEqual(resp.status_code, 200)
                for needle in needles:
                    self.assertIn(needle, resp.text, f"Missing {needle!r} for patient={pid}, doc_source={src}")

            # 4. External HIE C-CDA store must never attribute records to St. Jude or internal clinic doctors
            samples_dir = Path(__file__).resolve().parent / "samples"
            for prof in SEED_PATIENTS.values():
                cat = get_patient_ccda_catalog(prof, samples_dir)
                for doc in cat["documents"]:
                    self.assertNotIn("st. jude", doc["facility"].lower())
                    for internal_doc in ("Marcus Welch", "David Evans", "Sarah Lin"):
                        self.assertNotIn(internal_doc, doc["author"])

    def test_hie_exchange_mpi_query_ccda_reconcile_and_side_by_side_encounter_storage(self):
        reset_reconciliation_state()
        mock_sterling = {
            "id": "1000",
            "mrn": "MRN298678",
            "name": "Sterling, Eleanor",
            "given": "Eleanor",
            "family": "Sterling",
            "dob": "1984-06-15",
            "age": "42y",
            "gender": "Female",
            "phone": "555-019-8822",
            "address": "1042 Medical Parkway",
            "lastUpdated": "",
            "rawJson": "{}",
        }
        try:
            with patch("app.portal.fhir_client.get_patients", return_value=[mock_sterling]), patch(
                "app.portal.fhir_client.get_observations", return_value=[]
            ):
                # 1. Verify PIX/PDQ MPI cross-walk and external MRNs on Referrals page
                ref_page = self.client.get("/chart/referrals?patient_id=1000&doc_source=combined")
                self.assertEqual(ref_page.status_code, 200)
                self.assertIn("EMPI-9001000", ref_page.text)
                self.assertIn("Ext MRN:", ref_page.text)
                self.assertIn("2.16.840.1.113883.3.441.", ref_page.text)

                # 2. Trigger explicit HIE XDS.b Registry Query
                q_resp = self.client.post(
                    "/api/hie/xds/query",
                    data={"patient_id": "1000", "mrn": "MRN298678", "provider_npi": "1234567890", "doc_source": "combined"},
                    follow_redirects=True,
                )
                self.assertEqual(q_resp.status_code, 200)
                self.assertIn("Queried Regional HIE Registry", q_resp.text)

                # 3. Accept & Reconcile Oligoclonal Bands lab and Ocrevus medication into local chart
                rec_lab = self.client.post(
                    "/api/hie/ccda/reconcile",
                    data={
                        "patient_id": "1000",
                        "mrn": "MRN298678",
                        "provider_npi": "1234567890",
                        "doc_source": "neuro_consult",
                        "reconcile_type": "lab",
                        "code": "18282-4",
                        "name": "Oligoclonal Bands in CSF",
                        "value": "Positive (5 bands)",
                        "unit": "bands",
                        "date": "20260814",
                        "source_doc_id": "DOC-NEURO-20261001-ES1",
                        "source_facility": "Regional MS & Neuro-Immunology Center",
                        "external_mrn": "RMSC-8695",
                    },
                    follow_redirects=True,
                )
                self.assertEqual(rec_lab.status_code, 200)
                self.assertIn("Reconciled in Flowsheet", rec_lab.text)

                rec_med = self.client.post(
                    "/api/hie/ccda/reconcile",
                    data={
                        "patient_id": "1000",
                        "mrn": "MRN298678",
                        "provider_npi": "1234567890",
                        "doc_source": "neuro_consult",
                        "reconcile_type": "med",
                        "name": "Ocrevus (ocrelizumab) 300 mg/10 mL IV",
                        "value": "active",
                        "matched_class": "DMT",
                    },
                    follow_redirects=True,
                )
                self.assertEqual(rec_med.status_code, 200)
                self.assertIn("Reconciled in Chart", rec_med.text)

                flow_resp = self.client.get("/chart/flowsheet?patient_id=1000")
                self.assertEqual(flow_resp.status_code, 200)
                self.assertIn("Oligoclonal Bands in CSF", flow_resp.text)
                self.assertIn("HIE C-CDA RECONCILED", flow_resp.text)

                chart_resp = self.client.get("/chart?patient_id=1000")
                self.assertEqual(chart_resp.status_code, 200)
                self.assertIn("Reconciled from HIE C-CDA", chart_resp.text)

                # 4. Store C-CDA section copy into Clinic Encounters and open Side-by-Side view
                sbs_resp = self.client.post(
                    "/api/hie/ccda/store-section",
                    data={
                        "patient_id": "1000",
                        "mrn": "MRN298678",
                        "provider_npi": "1234567890",
                        "doc_source": "brain_mri",
                        "doc_key": "brain_mri",
                        "section_title": "Radiology Report: MRI Brain w/wo Contrast",
                        "section_type": "radiology_imaging_reports",
                        "section_text": "Multiple Dawson fingers and callososeptal T2/FLAIR hyperintensities.",
                        "open_side_by_side": "1",
                    },
                    follow_redirects=True,
                )
                self.assertEqual(sbs_resp.status_code, 200)
                self.assertIn("OUTSIDE HIE", sbs_resp.text)
                self.assertIn("St. Jude Neurology Clinic", sbs_resp.text)
                self.assertIn("OUTSIDE HIE RECORD VIEWER", sbs_resp.text)
                self.assertIn("Radiology Report: MRI Brain w/wo Contrast", sbs_resp.text)
                self.assertIn("Multiple Dawson fingers", sbs_resp.text)
        finally:
            reset_reconciliation_state()

    def test_scheduling_grid_and_two_day_qie_previsit_sweeper(self):
        """Verifies 2-business-day scheduling grid, follow-up/cancel exclusion, and idempotent QIE pre-visit drafts."""
        from app.scheduling_workflow import scheduling_service, two_business_days_after

        scheduling_service.reset()
        try:
            target_date = two_business_days_after(scheduling_service.today).isoformat()
            self.assertEqual(target_date, "2026-11-24")

            sched_resp = self.client.get("/scheduling")
            self.assertEqual(sched_resp.status_code, 200)
            self.assertIn("2-Business-Day QIE / C-CDA Pre-Visit Sweeper", sched_resp.text)
            self.assertIn("NEW CONSULT (QIE Eligible)", sched_resp.text)
            self.assertIn("FOLLOW-UP (Excluded)", sched_resp.text)
            self.assertIn("CANCELLED", sched_resp.text)
            self.assertIn("Run 2-Business-Day QIE Pre-Visit Sweeper (6 Eligible)", sched_resp.text)

            # First sweep creates 6 idempotent drafts across all 3 neurology providers
            sweep1 = self.client.post(
                "/api/scheduling/run-previsit-prep",
                data={"target_date": target_date, "selected_date": target_date, "provider_npi": "ALL"},
                follow_redirects=True,
            )
            self.assertEqual(sweep1.status_code, 200)
            self.assertIn("6 eligible new consult(s)", sweep1.text)
            self.assertIn("6 new &#x27;Outside records - pre-visit&#x27; draft(s) staged", sweep1.text)
            self.assertIn("medical-records-review", sweep1.text)
            self.assertEqual(len(scheduling_service.list_drafts()), 6)

            # Second sweep is strictly idempotent (0 new drafts created, 6 skipped)
            sweep2 = self.client.post(
                "/api/scheduling/run-previsit-prep",
                data={"target_date": target_date, "selected_date": target_date, "provider_npi": "ALL"},
                follow_redirects=True,
            )
            self.assertEqual(sweep2.status_code, 200)
            self.assertIn("0 new &#x27;Outside records - pre-visit&#x27; draft(s) staged, 6 existing skipped", sweep2.text)
            self.assertEqual(len(scheduling_service.list_drafts()), 6)

            audit_resp = self.client.get("/hie/audit")
            self.assertEqual(audit_resp.status_code, 200)
            self.assertIn("QIE_PREVISIT_SWEEP", audit_resp.text)
        finally:
            scheduling_service.reset()

    def test_roi_portal_workflow_deadlines_fees_and_audit_log(self):
        """Verifies /roi dashboard, MN Stat 144.292 fee creation, waiver enforcement, and pipeline dispatch."""
        import os
        import tempfile
        from app.roi_service import ROIPortalService

        with tempfile.TemporaryDirectory() as tmp_dir:
            temp_roi = ROIPortalService(db_path=os.path.join(tmp_dir, "test_portal_roi.db"))
            with patch("app.portal.roi_service", temp_roi):
                roi_get = self.client.get("/roi")
                self.assertEqual(roi_get.status_code, 200)
                self.assertIn("ROI-2026-1001", roi_get.text)
                self.assertIn("$0.00 (Waived)", roi_get.text)
                self.assertIn("Statutory Ceiling Profile Linter Advisory", roi_get.text)

                # Create a new 40-page statutory attorney request ($10 + 30*$1.56 + 10*$0.35 = $60.30 electronic)
                create_resp = self.client.post(
                    "/api/roi/requests",
                    data={
                        "patient_mrn": "MRN734901",
                        "requestor_name": "Twin Cities Counsel LLP",
                        "requestor_type": "attorney",
                        "purpose_of_disclosure": "Trigeminal Neuralgia MRA Records",
                        "delivery_method": "Electronic / Portal",
                        "page_count": "40",
                        "workplace_profile": "STATUTORY",
                        "is_expedited": "1",
                    },
                    follow_redirects=True,
                )
                self.assertEqual(create_resp.status_code, 200)
                self.assertIn("Calculated fee $60.30", create_resp.text)
                self.assertIn("Twin Cities Counsel LLP", create_resp.text)

                # Create a ST_JUDE_CLINIC flat-fee request clamped or warned, plus public assistance $0.00 waiver
                waiver_resp = self.client.post(
                    "/api/roi/requests",
                    data={
                        "patient_mrn": "MRN673419",
                        "requestor_name": "MN DHS Disability Review",
                        "requestor_type": "government",
                        "purpose_of_disclosure": "SSI Disability Appeal",
                        "delivery_method": "Electronic / Portal",
                        "page_count": "95",
                        "workplace_profile": "ST_JUDE_CLINIC",
                        "is_public_assistance_appeal": "1",
                    },
                    follow_redirects=True,
                )
                self.assertEqual(waiver_resp.status_code, 200)
                self.assertIn("Calculated fee $0.00 (Waived)", waiver_resp.text)

                # Advance ROI-2026-1001 from Invoiced -> Dispatched
                adv_resp = self.client.post(
                    "/api/roi/requests/ROI-2026-1001/advance",
                    data={"status_filter": "ALL"},
                    follow_redirects=True,
                )
                self.assertEqual(adv_resp.status_code, 200)
                self.assertIn("Request ROI-2026-1001 transitioned to &#x27;Dispatched&#x27;", adv_resp.text)
                self.assertIn("DISCLOSURE_DISPATCHED", adv_resp.text)

    def test_sidebar_hierarchy_and_navigation_cleanup(self):
        """Verifies Chart Summary sub-links, Orders & Pending Results, Schedule/QIE 2-tab bar, and removed legacy links."""
        chart_resp = self.client.get("/chart?patient_id=1000")
        self.assertEqual(chart_resp.status_code, 200)
        html_text = chart_resp.text
        self.assertIn('class="sub-link" href="/chart?patient_id=1000#section-registration"', html_text)
        self.assertIn('class="sub-link" href="/chart?patient_id=1000#section-alerts"', html_text)
        self.assertIn('class="sub-link" href="/chart?patient_id=1000#section-problems"', html_text)
        self.assertIn('class="sub-link" href="/chart?patient_id=1000#section-meds">Medications</a>', html_text)
        self.assertIn('class="sub-link" href="/chart?patient_id=1000#section-meds">Allergies</a>', html_text)
        self.assertIn('href="/chart/orders?patient_id=1000">Orders &amp; Pending Results</a>', html_text)
        self.assertIn('class="sub-link " href="/chart/referrals?patient_id=1000">QIE C-CDA Referral Intake</a>', html_text)
        self.assertNotIn("Histories &amp; Consults", html_text)

        sched_resp = self.client.get("/scheduling")
        self.assertEqual(sched_resp.status_code, 200)
        self.assertIn("Clinic Schedule Grid &amp; 2-Business-Day QIE Sweeper", sched_resp.text)
        self.assertIn("Patient QIE / C-CDA Referral Inspector &amp; Reconciler", sched_resp.text)

        ref_resp = self.client.get("/chart/referrals?patient_id=1000")
        self.assertEqual(ref_resp.status_code, 200)
        self.assertIn("Clinic Schedule Grid &amp; 2-Business-Day QIE Sweeper", ref_resp.text)
        self.assertIn("Patient QIE / C-CDA Referral Inspector &amp; Reconciler", ref_resp.text)

    def test_baseline_lab_source_document_and_flowsheet_link(self):
        """Verifies baseline Reference Lab PDF document exists and Flowsheet links to Source Lab Doc."""
        from app.clinical_seed_data import get_patient_clinic_encounters

        encs = get_patient_clinic_encounters({"id": "1000", "mrn": "MRN298678", "name": "Eleanor Sterling", "gender": "Female"})
        self.assertTrue(len(encs) >= 2)
        self.assertEqual(encs[0]["encounter_id"], "ENC-2026-1018")
        self.assertEqual(encs[-1]["encounter_id"], "ENC-LAB-BASE-1000")

        fs_resp = self.client.get("/chart/flowsheet?patient_id=1000")
        self.assertEqual(fs_resp.status_code, 200)
        self.assertIn("Source Lab Doc", fs_resp.text)
        self.assertIn("ENC-LAB-BASE-1000", fs_resp.text)

    def test_orders_workflow_place_check_qie_attach_document_and_flowsheet(self):
        """Verifies Patient -> Order -> Check QIE -> Attached Result + Source Document + Flowsheet."""
        from app.clinical_seed_data import STORED_CCDA_ENCOUNTERS
        from app.hie_simulator import simulator

        STORED_CCDA_ENCOUNTERS.clear()
        simulator.pending_orders.clear()
        simulator.completed_orders.clear()

        with patch.object(simulator, "_send_mllp", return_value=(True, "MSH|^~\\&|M|H|L|R|2026||ACK|1|P|2.5.1\rMSA|AA|1|OK\r")):
            place_resp = self.client.post(
                "/api/hie/lab",
                data={
                    "patient_id": "1000",
                    "mrn": "MRN298678",
                    "test_type": "neuro_asm_panel",
                    "fulfillment_mode": "manual_only",
                },
                follow_redirects=False,
            )
            self.assertEqual(place_resp.status_code, 303)
            self.assertIn("/chart/orders?patient_id=1000", place_resp.headers["location"])

            orders_page = self.client.get("/chart/orders?patient_id=1000")
            self.assertEqual(orders_page.status_code, 200)
            self.assertIn("Pending Outside Result", orders_page.text)
            self.assertIn("Check QIE for Order Result", orders_page.text)

            pending = simulator.get_pending_orders(patient_id="1000")
            self.assertEqual(len(pending), 1)
            order_id = pending[0]["order_id"]

            fulfill_resp = self.client.post(
                f"/api/hie/orders/{order_id}/fulfill",
                data={"patient_id": "1000"},
                follow_redirects=True,
            )
            self.assertEqual(fulfill_resp.status_code, 200)
            self.assertIn(order_id, fulfill_resp.text)
            self.assertIn("Source Lab/Doc Report", fulfill_resp.text)
            self.assertIn("View in Flowsheet", fulfill_resp.text)

            enc_resp = self.client.get(f"/chart/encounters?patient_id=1000&doc_id=DOC-{order_id}")
            self.assertEqual(enc_resp.status_code, 200)
            self.assertIn(f"DOC-{order_id}", enc_resp.text)
            self.assertIn(f"Order #{order_id}", enc_resp.text)

            # Verify non-lab neurology orders (DaTscan + Neurosurgery Consult) can also be placed & fulfilled
            for non_lab_type in ("datscan_spect_order", "neurosurgery_consult_order"):
                nl_place = self.client.post(
                    "/api/hie/lab",
                    data={
                        "patient_id": "1000",
                        "mrn": "MRN298678",
                        "test_type": non_lab_type,
                        "fulfillment_mode": "manual_only",
                    },
                    follow_redirects=False,
                )
                self.assertEqual(nl_place.status_code, 303)
                nl_pending = simulator.get_pending_orders(patient_id="1000")
                nl_oid = nl_pending[0]["order_id"]
                nl_fulfill = self.client.post(
                    f"/api/hie/orders/{nl_oid}/fulfill",
                    data={"patient_id": "1000"},
                    follow_redirects=True,
                )
                self.assertEqual(nl_fulfill.status_code, 200)
                self.assertIn(nl_oid, nl_fulfill.text)
                self.assertIn("Source Lab/Doc Report", nl_fulfill.text)

    def test_inbound_raw_hl7_oru_fulfills_matching_pending_order(self):
        """Verifies Path B: inbound HL7 ORU^R01 on Port 6662 matches ORC-2/OBR-2 order ID and files DOC-<order_id>."""
        from app.clinical_seed_data import STORED_CCDA_ENCOUNTERS, get_patient_clinic_encounters
        from app.hie_simulator import simulator

        STORED_CCDA_ENCOUNTERS.clear()
        simulator.pending_orders.clear()
        simulator.completed_orders.clear()

        order = simulator.create_pending_lab_order(
            patient_id="1000",
            mrn="MRN298678",
            first_name="Eleanor",
            last_name="Sterling",
            test_type="bmp_routine",
            delay_seconds=0,
        )
        oid = order["order_id"]
        raw_oru = (
            f"MSH|^~\\&|EXT_LAB|QUEST|MIRTH|CLINIC|20261122120000||ORU^R01^ORU_R01|CTL99|P|2.5.1\r"
            f"PID|1||MRN298678^^^HOSPITAL_EMR^MR||Sterling^Eleanor^^^\r"
            f"ORC|RE|{oid}|{oid}||CM\r"
            f"OBR|1|{oid}|{oid}|24321-2^BMP^LN\r"
            f"OBX|1|NM|2823-3^Potassium^LN|1|4.4|mmol/L|3.5-5.1|N|||F\r"
        )
        with patch.object(simulator, "_send_mllp", return_value=(True, "MSH|^~\\&|M|H|L|R|2026||ACK|CTL99|P|2.5.1\rMSA|AA|CTL99|OK\r")):
            raw_resp = self.client.post(
                "/api/hie/raw",
                data={"mllp_port": "6662", "raw_er7": raw_oru},
                follow_redirects=False,
            )
            self.assertEqual(raw_resp.status_code, 303)

        self.assertEqual(len(simulator.get_pending_orders(patient_id="1000")), 0)
        completed = simulator.get_completed_orders(patient_id="1000")
        self.assertEqual(len(completed), 1)
        self.assertEqual(completed[0]["order_id"], oid)
        self.assertIn("Inbound HL7 ORU^R01", completed[0]["fulfillment_route"])

        encs = get_patient_clinic_encounters({"id": "1000", "mrn": "MRN298678", "name": "Eleanor Sterling", "gender": "Female"})
        self.assertTrue(any(e["encounter_id"] == f"DOC-{oid}" for e in encs))


if __name__ == "__main__":
    unittest.main()

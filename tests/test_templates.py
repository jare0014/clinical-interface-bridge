"""Unit tests for modular AthenaPractice templates and backward-compatible facade."""

import unittest
from fastapi.responses import HTMLResponse

# 1. Test backward-compatible facade imports
from app.templates import (
    CSS,
    render_shell,
    render_patient_banner,
    render_chart_summary_page,
    render_flowsheet_page,
    render_scheduling_page,
    render_roi_page,
    render_audit_page,
    render_engineering_page,
)

# 2. Test direct submodule imports
from app.templates.styles import CSS as DIRECT_CSS
from app.templates.layout import (
    render_shell as direct_render_shell,
    render_patient_banner as direct_render_patient_banner,
)
from app.templates.flowsheet import (
    render_chart_summary_page as direct_render_chart_summary_page,
    render_flowsheet_page as direct_render_flowsheet_page,
)
from app.templates.scheduling import render_scheduling_page as direct_render_scheduling_page
from app.templates.roi import render_roi_page as direct_render_roi_page
from app.templates.audit import (
    render_audit_page as direct_render_audit_page,
    render_engineering_page as direct_render_engineering_page,
)


class TestModularTemplates(unittest.TestCase):
    """Verifies modular templates and backward-compatible facade integrity."""

    def test_facade_and_submodule_identity(self):
        """Verifies that facade re-exports the exact objects from submodules."""
        self.assertIs(CSS, DIRECT_CSS)
        self.assertIs(render_shell, direct_render_shell)
        self.assertIs(render_patient_banner, direct_render_patient_banner)
        self.assertIs(render_chart_summary_page, direct_render_chart_summary_page)
        self.assertIs(render_flowsheet_page, direct_render_flowsheet_page)
        self.assertIs(render_scheduling_page, direct_render_scheduling_page)
        self.assertIs(render_roi_page, direct_render_roi_page)
        self.assertIs(render_audit_page, direct_render_audit_page)
        self.assertIs(render_engineering_page, direct_render_engineering_page)

    def test_styles_content(self):
        """Verifies CSS tokens exist."""
        self.assertIn("--athena-blue:", CSS)
        self.assertIn("--color-critical:", CSS)
        self.assertIn(".patient-banner", CSS)
        self.assertIn(".command-ribbon", CSS)

    def test_render_shell(self):
        """Verifies render_shell returns valid HTMLResponse."""
        resp = render_shell(
            title="Test Shell",
            body_content="<div>Test Content</div>",
            active_nav="chart",
            patients=[{"id": "p1", "name": "Doe, John", "mrn": "MRN001"}],
            current_patient={"id": "p1", "name": "Doe, John", "mrn": "MRN001"},
            docs_for_edit_count=3,
        )
        self.assertIsInstance(resp, HTMLResponse)
        html = resp.body.decode("utf-8")
        self.assertIn("Test Shell · Clinical Integration Bridge", html)
        self.assertIn("Test Content", html)
        self.assertIn("Clinical Orders (CPOE)", html)
        self.assertIn("+ Create Order", html)
        self.assertIn("Doe, John (MRN: MRN001)", html)

    def test_render_patient_banner(self):
        """Verifies patient banner formatting."""
        patient = {
            "id": "101",
            "name": "Smith, Jane",
            "mrn": "MRN12345",
            "dob": "1990-01-01",
            "age": "36y",
            "gender": "Female",
            "phone": "555-123-4567",
            "address": "123 Main St",
            "lastUpdated": "2026-11-16T00:00:00Z",
            "rawJson": '{"resourceType": "Patient"}',
        }
        banner = render_patient_banner(patient, active_subtab="summary")
        self.assertIn("Smith, Jane", banner)
        self.assertIn("MRN: MRN12345", banner)
        self.assertIn("1990-01-01 (36y)", banner)
        self.assertIn("ACT-MRN12345", banner)

    def test_render_flowsheet_page_with_and_without_observations(self):
        """Verifies flowsheet rendering for both empty and populated states."""
        patient = {"id": "p1", "name": "Test", "mrn": "123"}

        # Empty observations
        html_empty = render_flowsheet_page(patient, [])
        self.assertIn("No lab observations recorded for this patient", html_empty)

        # Populated observations with critical panic flag
        observations = [
            {
                "testName": "Potassium, Serum",
                "loinc": "2823-3",
                "value": "6.8",
                "units": "mmol/L",
                "refRange": "3.5 - 5.0 mmol/L",
                "isCritical": True,
                "flagCode": "HH",
                "effective": "2026-11-16T00:00:00Z",
                "status": "final",
                "rawJson": '{"resourceType": "Observation"}',
            }
        ]
        html_populated = render_flowsheet_page(patient, observations)
        self.assertIn("Potassium, Serum", html_populated)
        self.assertIn("6.8", html_populated)
        self.assertIn("HH CRITICAL", html_populated)

    def test_render_audit_and_engineering_pages(self):
        """Verifies audit trail and engineering console output."""
        audit_trail = [
            {
                "id": "tx-1",
                "timestamp": "2026-11-16 02:00:00",
                "eventType": "ORU^R01",
                "patientName": "Smith, Jane",
                "mrn": "MRN12345",
                "mllpPort": 6662,
                "latencyMs": 12,
                "success": True,
                "sourceSystem": "MockLabEngine",
                "rawEr7": "MSH|^~\\&|...",
                "rawAck": "MSH|^~\\&|...MSA|AA|...",
                "security": "MUTUAL_TLS",
                "storageTarget": "HAPI_FHIR",
            }
        ]
        audit_html = render_audit_page(audit_trail)
        self.assertIn("MockLabEngine", audit_html)
        self.assertIn("AA ACCEPT", audit_html)

        eng_html = render_engineering_page({"online": True}, patient_count=5, observation_count=12)
        self.assertIn("Engineering Console", eng_html)
        self.assertIn("ONLINE (200 OK)", eng_html)
        self.assertIn("Total Patients:</strong> 5", eng_html)
        self.assertIn("Total Observations:</strong> 12", eng_html)

    def test_empty_patient_transmit_lab_modal_guard_and_transport_label(self):
        """Verifies empty-patient modal guard and sanitized transport/CLI labels."""
        resp = render_shell(
            title="Empty Chart",
            body_content="<div>No patients</div>",
            active_nav="chart",
            patients=[],
            current_patient=None,
        )
        html = resp.body.decode("utf-8")
        self.assertIn("No active patient selected.", html)
        self.assertIn("+ Admit Patient First", html)
        self.assertNotIn('action="/api/hie/lab"', html)

        empty_flowsheet = render_flowsheet_page({"id": "", "mrn": "UNASSIGNED"}, [])
        self.assertIn("disabled", empty_flowsheet)

        summary_html = render_chart_summary_page(
            patient={"id": "p1", "name": "Test", "mrn": "123"},
            observations=[],
            recent_audit=[],
        )
        self.assertNotIn("MUTUAL_TLS VERIFIED", summary_html)
        self.assertIn("PLAIN TCP MLLP (LOCAL DEV)", summary_html)

        eng_html = render_engineering_page({"online": True}, patient_count=0, observation_count=0)
        self.assertIn("uv run python tests/test_mllp_client.py", eng_html)
        self.assertIn("admin", eng_html)

    def test_dynamic_hyperkalemia_and_navigation_anchors(self):
        """Verifies Hyperkalemia only renders on elevated potassium and chart anchors/tabs are wired."""
        patient = {"id": "p1", "name": "Vance, Arthur", "mrn": "MRN105955"}

        normal_obs = [
            {
                "testName": "Potassium [Moles/volume] in Serum or Plasma",
                "loinc": "2823-3",
                "value": "4.2",
                "units": "mmol/L",
                "refRange": "3.5-5.1",
                "isCritical": False,
                "flagCode": "N",
                "flagDisplay": "Normal",
                "effective": "2026-11-19T12:00:00Z",
                "status": "Final",
            }
        ]
        normal_summary = render_chart_summary_page(patient, normal_obs, [])
        self.assertNotIn("Hyperkalemia (E87.5)", normal_summary)
        self.assertIn("No Active Critical Alerts", normal_summary)
        self.assertIn('id="section-alerts"', normal_summary)
        self.assertIn('id="section-problems"', normal_summary)
        self.assertIn('id="section-meds"', normal_summary)
        self.assertIn('id="section-registration"', normal_summary)

        critical_obs = [
            {
                **normal_obs[0],
                "value": "6.9",
                "isCritical": True,
                "flagCode": "HH",
                "flagDisplay": "Significantly high",
            }
        ]
        critical_summary = render_chart_summary_page(patient, critical_obs, [])
        self.assertIn("Hyperkalemia (E87.5)", critical_summary)
        self.assertIn("CRITICAL LAB ALERT", critical_summary)

        shell_html = render_shell(
            title="Chart",
            body_content=normal_summary,
            active_nav="chart",
            patients=[patient],
            current_patient=patient,
        ).body.decode("utf-8")
        self.assertIn('href="/chart/flowsheet?patient_id=p1">Orders &amp; Labs</a>', shell_html)
        self.assertIn('href="/hie/audit">HIE Exchange</a>', shell_html)
        self.assertIn('href="/engineering">System Admin</a>', shell_html)
        self.assertIn('href="/scheduling">Scheduling &amp; QIE</a>', shell_html)
        self.assertIn('href="/roi">HIM ROI</a>', shell_html)
        self.assertIn('href="/chart?patient_id=p1#section-alerts"', shell_html)

    def test_render_scheduling_and_roi_pages(self):
        """Verifies scheduling QIE sweeper and HIM ROI page templates render cleanly."""
        sched_html = render_scheduling_page(
            appointments=[],
            drafts=[],
            selected_date="2026-11-24",
            selected_provider_npi="ALL",
            target_sweep_date="2026-11-24",
        )
        self.assertIn("2-Business-Day QIE / C-CDA Pre-Visit Sweeper", sched_html)
        self.assertIn("Outside records - pre-visit", sched_html)

        roi_html = render_roi_page(
            requests_rows=[],
            audit_rows=[],
            patients=[{"mrn": "MRN298678", "given": "Eleanor", "family": "Sterling"}],
            total_count=0,
            urgent_count=0,
            waived_count=0,
        )
        self.assertIn("HIM Release of Information (ROI)", roi_html)
        self.assertIn("disclosures_audit_log", roi_html)


if __name__ == "__main__":
    unittest.main()

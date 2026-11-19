"""Unit tests for AthenaPractice Clinical Portal & Mock HIE Suite."""

import json
import unittest
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient
from app.portal import app
from app.fhir_client import FHIRClient
from app.hie_simulator import HIESimulator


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
        self.assertIn("AthenaPractice", resp.text)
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
        self.assertIn("NextGen Mirth Connect", resp.text)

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


if __name__ == "__main__":
    unittest.main()

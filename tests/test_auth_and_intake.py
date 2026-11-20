import unittest
from unittest.mock import patch, MagicMock
from scripts.athena_ops.auth import AthenaAuthManager
from scripts.athena_ops.intake import AthenaIntakeAuditor
from scripts.athena_ops.documents import AthenaDocumentTracker

class TestAthenaOpsAutomator(unittest.TestCase):

    @patch("requests.post")
    def test_auth_token_refresh(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "access_token": "mock_sandbox_token_12345",
            "expires_in": 3600
        }
        mock_post.return_value = mock_resp

        auth = AthenaAuthManager(client_id="test_id", client_secret="test_secret")
        token = auth.get_token()
        self.assertEqual(token, "mock_sandbox_token_12345")

        headers = auth.get_auth_headers()
        self.assertIn("Authorization", headers)
        self.assertEqual(headers["Authorization"], "Bearer mock_sandbox_token_12345")

    @patch("requests.get")
    def test_intake_schedule_audit(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "appointments": [
                {
                    "appointmentid": "1001",
                    "patientid": "2001",
                    "date": "09/15/2026",
                    "starttime": "09:00",
                    "appointmenttype": "NEW PATIENT CONSULT",
                    "appointmentstatus": "Booked",
                    "providerid": "55"
                },
                {
                    "appointmentid": "1002",
                    "patientid": "2002",
                    "date": "09/15/2026",
                    "starttime": "09:30",
                    "appointmenttype": "FOLLOW UP",
                    "appointmentstatus": "Booked",
                    "providerid": "55"
                }
            ]
        }
        mock_get.return_value = mock_resp

        mock_auth = MagicMock()
        mock_auth.get_auth_headers.return_value = {"Authorization": "Bearer mock"}

        auditor = AthenaIntakeAuditor(auth_manager=mock_auth)
        appts = auditor.get_booked_appointments("09/15/2026", "09/15/2026")
        self.assertEqual(len(appts), 2)

        checklist = auditor.audit_schedule_readiness(appts)
        self.assertEqual(len(checklist), 2)
        self.assertTrue(checklist[0]["is_new_patient"])
        self.assertTrue(checklist[0]["needs_auth"])
        self.assertFalse(checklist[1]["is_new_patient"])

    def test_extract_booked_referrals(self):
        sample_appts = [
            {
                "appointmentid": "1001",
                "patientid": "PT-98234",
                "patientname": "Eleanor Vance",
                "date": "10/02/2026",
                "starttime": "09:00",
                "appointmenttype": "NEW CONSULT",
                "appointmentreason": "Optic neuritis and paresthesias",
                "referrals": [{"referralreason": "Suspected MS relapse with prior CSF oligoclonal bands"}],
                "providerid": "55"
            },
            {
                "appointmentid": "1002",
                "patientid": "PT-44102",
                "patientname": "Jonathan Meyers",
                "date": "10/02/2026",
                "starttime": "10:30",
                "appointmenttype": "NEW CONSULT",
                "appointmentreason": "Thunderclap headache, rule out aneurysm",
                "providerid": "56"
            }
        ]
        mock_auth = MagicMock()
        auditor = AthenaIntakeAuditor(auth_manager=mock_auth)
        referrals = auditor.extract_booked_referrals(appointments=sample_appts)

        self.assertEqual(len(referrals), 2)
        ref1 = referrals[0]
        self.assertEqual(ref1.patient_name, "Eleanor Vance")
        self.assertEqual(ref1.provider_npi, "1234567890")
        self.assertEqual(ref1.provider_name, "Dr. Marcus Welch, MD")
        self.assertIn("oligoclonal bands", ref1.referral_reason)

        ref2 = referrals[1]
        self.assertEqual(ref2.patient_name, "Jonathan Meyers")
        self.assertEqual(ref2.provider_npi, "9876543210")
        self.assertEqual(ref2.provider_name, "Dr. Sarah Lin, MD")
        self.assertIn("aneurysm", ref2.referral_reason)

if __name__ == "__main__":
    unittest.main()

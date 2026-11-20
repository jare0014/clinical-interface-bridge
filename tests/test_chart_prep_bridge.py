"""
Unit tests for ChartPrepBridge in clinical-interface-bridge.
"""

import unittest
from unittest.mock import MagicMock
from scripts.athena_ops.intake import AthenaIntakeAuditor, PatientReferralDTO
from scripts.athena_ops.chart_prep_bridge import ChartPrepBridge


class TestChartPrepBridge(unittest.TestCase):

    def setUp(self):
        self.mock_auditor = MagicMock(spec=AthenaIntakeAuditor)
        self.bridge = ChartPrepBridge(intake_auditor=self.mock_auditor)

    def test_stage_previsit_briefs_formatting(self):
        referrals = [
            PatientReferralDTO(
                appointment_id="1001",
                patient_id="PT-98234",
                patient_name="Eleanor Vance",
                appointment_date="10/02/2026",
                appointment_time="09:00",
                appointment_type="NEW CONSULT",
                appointment_reason="Optic neuritis and paresthesias",
                referral_reason="Suspected MS relapse with prior CSF oligoclonal bands",
                provider_id="55",
                provider_npi="1234567890",
                provider_name="Dr. Marcus Welch, MD"
            )
        ]

        briefs = self.bridge.stage_previsit_briefs_for_referrals(referrals)
        self.assertEqual(len(briefs), 1)
        brief = briefs[0]
        self.assertEqual(brief.patient_name, "Eleanor Vance")
        self.assertEqual(brief.provider_npi, "1234567890")
        self.assertEqual(brief.provider_name, "Dr. Marcus Welch, MD")

        # Verify markdown output contains header, prompt directive, and discrete labs
        md = brief.to_markdown()
        self.assertIn("# Pre-Visit Specialist Intake Brief", md)
        self.assertIn("Eleanor Vance", md)
        self.assertIn("Dr. Marcus Welch", md)
        self.assertIn("18282-4", md)  # Oligoclonal Bands LOINC

    def test_format_all_briefs_markdown(self):
        referrals = [
            PatientReferralDTO(
                appointment_id="1002",
                patient_id="PT-44102",
                patient_name="Jonathan Meyers",
                appointment_date="10/02/2026",
                appointment_time="10:30",
                appointment_type="NEW CONSULT",
                appointment_reason="Refractory migraine",
                referral_reason="Rule out aneurysm",
                provider_id="56",
                provider_npi="9876543210",
                provider_name="Dr. Sarah Lin, MD"
            )
        ]
        briefs = self.bridge.stage_previsit_briefs_for_referrals(referrals)
        all_md = self.bridge.format_all_briefs_markdown(briefs)
        self.assertIn("Jonathan Meyers", all_md)
        self.assertIn("Dr. Sarah Lin", all_md)


if __name__ == "__main__":
    unittest.main()

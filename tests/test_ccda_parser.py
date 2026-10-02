"""
Unit tests for CCDAParser in clinical-interface-bridge.
"""

import os
import unittest
import xml.etree.ElementTree as ET
from scripts.ccda_parser import CCDAParser, CCDADocument, CCDASection, CCDAEntry

SAMPLES_DIR = os.path.join(os.path.dirname(__file__), "samples")


class TestCCDAParser(unittest.TestCase):

    def setUp(self):
        self.parser = CCDAParser()
        self.neuro_sample_path = os.path.join(SAMPLES_DIR, "sample_neuro_consult.xml")
        self.mri_sample_path = os.path.join(SAMPLES_DIR, "sample_brain_mri.xml")

    def test_parse_neuro_consult_header(self):
        doc = self.parser.parse_file(self.neuro_sample_path)
        self.assertIsInstance(doc, CCDADocument)
        self.assertEqual(doc.patient_name, "Eleanor Vance")
        self.assertEqual(doc.patient_id, "PT-98234")
        self.assertEqual(doc.patient_gender, "Female")
        self.assertEqual(doc.patient_dob, "19880412")
        self.assertEqual(doc.author_name, "Marcus Welch")
        self.assertIn("Neurological Consultation", doc.title)

    def test_parse_neuro_consult_sections(self):
        doc = self.parser.parse_file(self.neuro_sample_path)
        section_types = [s.section_type for s in doc.sections]

        self.assertIn("consultation_notes", section_types)
        self.assertIn("problem_list", section_types)
        self.assertIn("medications", section_types)
        self.assertIn("results", section_types)
        self.assertIn("radiology_imaging_reports", section_types)

        # Verify text content cleanliness
        consult_sec = doc.get_sections_by_type("consultation_notes")[0]
        self.assertIn("subacute paresthesias and optic neuritis", consult_sec.text_content)
        self.assertNotIn("<paragraph>", consult_sec.text_content)

    def test_parse_discrete_entries_and_loincs(self):
        doc = self.parser.parse_file(self.neuro_sample_path)
        discrete_obs = doc.get_discrete_observations()
        codes = [o.code for o in discrete_obs]

        # Verify CSF LOINC discrete extraction
        self.assertIn("18282-4", codes)  # Oligoclonal Bands
        self.assertIn("18283-2", codes)  # IgG Index
        self.assertIn("24360-0", codes)  # Myelin Basic Protein
        self.assertIn("2841-5", codes)   # Total Protein
        self.assertIn("26477-0", codes)  # CSF WBC

        # Verify medication discrete extraction
        med_entries = [e for e in discrete_obs if e.entry_type == "medication"]
        med_names = [m.display_name for m in med_entries]
        self.assertTrue(any("Ocrevus" in name for name in med_names))
        self.assertTrue(any("Topiramate" in name for name in med_names))

    def test_parse_brain_mri_document(self):
        doc = self.parser.parse_file(self.mri_sample_path)
        self.assertEqual(doc.patient_name, "Jonathan Meyers")
        self.assertEqual(doc.patient_id, "PT-44102")
        self.assertEqual(doc.patient_gender, "Male")

        # Radiology section narrative
        results_sec = [s for s in doc.sections if "radiology" in s.section_type or "results" in s.section_type]
        self.assertTrue(len(results_sec) > 0)
        mra_text = results_sec[0].text_content
        self.assertIn("3D Time-of-Flight MRA", mra_text)
        self.assertIn("No evidence of aneurysm", mra_text)

    def test_parse_empty_and_fallback(self):
        minimal_xml = """<ClinicalDocument xmlns="urn:hl7-org:v3">
            <title>Minimal Document</title>
            <component><structuredBody><component><section>
                <title>Medications</title>
                <text>Aspirin 81mg daily</text>
            </section></component></structuredBody></component>
        </ClinicalDocument>"""
        doc = self.parser.parse_string(minimal_xml)
        self.assertEqual(doc.title, "Minimal Document")
        self.assertEqual(len(doc.sections), 1)
        self.assertEqual(doc.sections[0].section_type, "medications")
        self.assertEqual(doc.sections[0].text_content, "Aspirin 81mg daily")

    def test_malformed_xml_raises(self):
        with self.assertRaises(ET.ParseError):
            self.parser.parse_string("<ClinicalDocument><unclosed></ClinicalDocument>")


if __name__ == "__main__":
    unittest.main()

"""
Unit tests for LocalVectorIndexer and ProviderFilterEngine in clinical-interface-bridge.
"""

import os
import unittest
from scripts.ccda_parser import CCDAParser
from scripts.local_vector_indexer import LocalVectorIndexer, SemanticChunk
from scripts.provider_filter import ProviderFilterEngine, PreVisitStagingBundle

SAMPLES_DIR = os.path.join(os.path.dirname(__file__), "samples")


class TestVectorIndexerAndProviderFilter(unittest.TestCase):

    def setUp(self):
        self.parser = CCDAParser()
        self.neuro_doc = self.parser.parse_file(os.path.join(SAMPLES_DIR, "sample_neuro_consult.xml"))
        self.mri_doc = self.parser.parse_file(os.path.join(SAMPLES_DIR, "sample_brain_mri.xml"))
        self.indexer = LocalVectorIndexer(db_path=":memory:")
        self.filter_engine = ProviderFilterEngine()

    def test_security_firewall_rejection(self):
        # Guarantee zero cloud egress by testing rejection of non-localhost endpoints
        with self.assertRaises(ValueError):
            LocalVectorIndexer(ollama_url="https://api.openai.com/v1")

        with self.assertRaises(ValueError):
            LocalVectorIndexer(ollama_url="http://external-cloud-server.org")

        # Regression test for CIB-EGRESS-20261004: substring spoofing must be rejected
        with self.assertRaises(ValueError):
            LocalVectorIndexer(ollama_url="http://localhost.example.invalid:11434")

        with self.assertRaises(ValueError):
            LocalVectorIndexer(ollama_url="http://127.0.0.1.attacker.invalid:11434")

        with self.assertRaises(ValueError):
            LocalVectorIndexer(ollama_url="ftp://localhost:11434")

        # Valid loopback hosts must succeed
        idx_v4 = LocalVectorIndexer(ollama_url="http://127.0.0.1:11434")
        self.assertEqual(idx_v4.ollama_url, "http://127.0.0.1:11434")
        idx_v6 = LocalVectorIndexer(ollama_url="http://[::1]:11434")
        self.assertEqual(idx_v6.ollama_url, "http://[::1]:11434")

    def test_chunking_and_metadata_preservation(self):
        chunks = self.indexer.chunk_document(self.neuro_doc)
        self.assertTrue(len(chunks) >= 3)
        for c in chunks:
            self.assertEqual(c.metadata["patient_id"], "PT-98234")
            self.assertTrue(c.metadata["section_type"])
            self.assertTrue(len(c.text) > 0)

    def test_indexing_and_referral_search(self):
        count1 = self.indexer.index_document(self.neuro_doc)
        count2 = self.indexer.index_document(self.mri_doc)
        self.assertTrue(count1 > 0)
        self.assertTrue(count2 > 0)

        # Query: "refractory migraine, rule out aneurysm"
        query = "refractory migraine, rule out aneurysm"
        results = self.indexer.search_referral(query, top_k=3)

        self.assertEqual(len(results), 3)
        top_result = results[0]
        # Should match either radiology report or consult note mentioning migraine / aneurysm
        top_text = top_result["text"].lower()
        self.assertTrue("aneurysm" in top_text or "migraine" in top_text)
        self.assertTrue(top_result["score"] > 0.0)

    def test_provider_filter_marcus_welch_ms(self):
        # Dr. Marcus Welch: NPI "1234567890" (Multiple Sclerosis)
        self.indexer.index_document(self.neuro_doc)
        bundle = self.filter_engine.stage_previsit_brief(
            provider_npi="1234567890",
            referral_reason="paresthesias and suspected MS relapse",
            document=self.neuro_doc,
            indexer=self.indexer,
            top_k=2
        )

        self.assertEqual(bundle.provider_name, "Dr. Marcus Welch, MD")
        self.assertEqual(bundle.provider_subspecialty, "Multiple Sclerosis & Neuro-Immunology")
        self.assertIn("lumbar puncture / CSF findings", bundle.prompt_directive)

        # Check deterministic lab extraction
        loincs = [l["code"] for l in bundle.deterministic_labs]
        self.assertIn("18282-4", loincs)  # Oligoclonal Bands
        self.assertIn("18283-2", loincs)  # IgG Index
        self.assertIn("26477-0", loincs)  # WBC in CSF

        # Check imaging modality extraction
        imaging_names = [i["modality"] for i in bundle.deterministic_imaging]
        self.assertTrue(any("MRI Brain" in m for m in imaging_names))

        # Check markdown rendering
        md = bundle.to_markdown()
        self.assertIn("# Pre-Visit Specialist Intake Brief", md)
        self.assertIn("Oligoclonal Bands in CSF", md)
        self.assertIn("Eleanor Vance", md)

    def test_provider_filter_sarah_lin_headache(self):
        # Dr. Sarah Lin: NPI "9876543210" (Headache & Facial Pain)
        bundle = self.filter_engine.stage_previsit_brief(
            provider_npi="9876543210",
            referral_reason="chronic intractable migraine without aura",
            document=self.mri_doc,
            indexer=None
        )

        self.assertEqual(bundle.provider_name, "Dr. Sarah Lin, MD")
        self.assertEqual(bundle.provider_subspecialty, "Headache Medicine & Facial Pain")

        # Check preventative medication extraction (Aimovig)
        med_classes = [m["matched_class"] for m in bundle.deterministic_meds]
        self.assertIn("CGRP", med_classes)

        md = bundle.to_markdown()
        self.assertIn("Aimovig", md)
        self.assertIn("Dr. Sarah Lin", md)

    def test_provider_filter_david_evans_epilepsy(self):
        # Dr. David Evans: NPI "1122334455" (Comprehensive Epilepsy)
        from scripts.ccda_parser import CCDADocument, CCDASection, CCDAEntry
        epilepsy_doc = CCDADocument(
            patient_name="Michael Scott",
            patient_id="PT-55443",
            patient_dob="19750315",
            patient_gender="Male",
            title="Neurology Progress Note",
            sections=[
                CCDASection(
                    section_type="results",
                    title="Diagnostic Laboratory Results",
                    entries=[
                        CCDAEntry(
                            code="14830-4",
                            display_name="Levetiracetam (Keppra) Level",
                            value="28.5",
                            unit="ug/mL",
                            effective_time="20260915"
                        ),
                        CCDAEntry(
                            code="3742-4",
                            display_name="Lamotrigine (Lamictal) Level",
                            value="6.2",
                            unit="ug/mL",
                            effective_time="20260915"
                        )
                    ]
                ),
                CCDASection(
                    section_type="procedures",
                    title="Diagnostic Neurophysiology",
                    text_content="Patient underwent Routine EEG on 2026-09-10 showing left temporal sharp waves."
                ),
                CCDASection(
                    section_type="medications",
                    title="Active Medications",
                    entries=[
                        CCDAEntry(
                            entry_type="medication",
                            display_name="Keppra 1000mg BID",
                            status="Active"
                        )
                    ]
                )
            ]
        )

        bundle = self.filter_engine.stage_previsit_brief(
            provider_npi="1122334455",
            referral_reason="intractable focal seizures with impaired awareness",
            document=epilepsy_doc,
            indexer=None
        )

        self.assertEqual(bundle.provider_name, "Dr. David Evans, MD")
        self.assertEqual(bundle.provider_subspecialty, "Comprehensive Epilepsy")
        self.assertIn("EEG diagnostic conclusions", bundle.prompt_directive)

        # Check deterministic lab extraction (Keppra & Lamictal LOINCs)
        loincs = [l["code"] for l in bundle.deterministic_labs]
        self.assertIn("14830-4", loincs)
        self.assertIn("3742-4", loincs)

        # Check diagnostic procedure extraction (Routine EEG)
        modalities = [p["modality"] for p in bundle.deterministic_imaging]
        self.assertIn("Routine EEG", modalities)

        # Check markdown generation
        md = bundle.to_markdown()
        self.assertIn("Dr. David Evans", md)
        self.assertIn("Routine EEG", md)
        self.assertIn("Levetiracetam (Keppra) Level", md)


if __name__ == "__main__":
    unittest.main()

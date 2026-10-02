"""
Clinical Interface Bridge: Provider Preference Matrix & Deterministic Filter
Enforces provider-specific mandatory discrete signal extraction (CSF LOINCs for MS,
preventative medication classes for headache, EEG/ASM levels for epilepsy)
and synthesizes them with top semantic RAG chunks into a structured pre-visit staging bundle.
"""

import os
import yaml
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from scripts.ccda_parser import CCDADocument, CCDAEntry
from scripts.local_vector_indexer import LocalVectorIndexer


@dataclass
class PreVisitStagingBundle:
    patient_name: str
    patient_id: str
    patient_dob: str
    patient_gender: str
    provider_name: str
    provider_npi: str
    provider_subspecialty: str
    referral_reason: str
    prompt_directive: str
    deterministic_labs: List[Dict[str, Any]] = field(default_factory=list)
    deterministic_meds: List[Dict[str, Any]] = field(default_factory=list)
    deterministic_imaging: List[Dict[str, Any]] = field(default_factory=list)
    semantic_chunks: List[Dict[str, Any]] = field(default_factory=list)

    def to_markdown(self) -> str:
        lines = [
            f"# Pre-Visit Specialist Intake Brief",
            f"**Patient:** {self.patient_name} (MRN: {self.patient_id}) | **DOB:** {self.patient_dob} | **Sex:** {self.patient_gender}",
            f"**Attending Provider:** {self.provider_name} (NPI: {self.provider_npi})",
            f"**Subspecialty:** {self.provider_subspecialty}",
            f"**Referral Reason / Chief Complaint:** {self.referral_reason}",
            "",
            "## 🎯 Clinical Directive",
            f"> {self.prompt_directive.strip()}",
            "",
            "## 🔬 Mandatory Discrete Findings (Deterministic Pulls)"
        ]

        if self.deterministic_labs:
            lines.append("### Required Laboratory Results (LOINC-Matched)")
            lines.append("| LOINC | Test Name | Value | Unit | Date |")
            lines.append("| :--- | :--- | :--- | :--- | :--- |")
            for lab in self.deterministic_labs:
                lines.append(f"| {lab.get('code', '-')} | {lab.get('name', '-')} | {lab.get('value', '-')} | {lab.get('unit', '-')} | {lab.get('date', '-')} |")
            lines.append("")

        if self.deterministic_meds:
            lines.append("### Targeted Medication Classes & Trials")
            for med in self.deterministic_meds:
                lines.append(f"- **{med.get('name', 'Medication')}**: {med.get('status', 'Active')} (Matched class: {med.get('matched_class', '-')})")
            lines.append("")

        if self.deterministic_imaging:
            lines.append("### Targeted Imaging & Diagnostic Procedures")
            for img in self.deterministic_imaging:
                lines.append(f"- **{img.get('modality', 'Study')}**: {img.get('summary', 'Report on file')}")
            lines.append("")

        lines.append("## 📄 Semantic Clinical History (Local Vector Retrieval)")
        if self.semantic_chunks:
            for idx, c in enumerate(self.semantic_chunks, start=1):
                sec = c.get("section_title") or c.get("section_type", "Section")
                score = c.get("score", 0.0)
                text = c.get("text", "").strip()
                lines.append(f"### Chunk {idx}: {sec} (Match Score: {score})")
                lines.append(f"```text\n{text}\n```")
        else:
            lines.append("_No additional semantic narrative chunks matched retrieval threshold._")

        return "\n".join(lines)


class ProviderFilterEngine:
    """
    Evaluates provider-specific preferences and performs deterministic extraction
    against parsed C-CDA records.
    """

    def __init__(self, config_path: Optional[str] = None):
        if not config_path:
            config_path = os.path.join(
                os.path.dirname(__file__), "..", "config", "provider_preferences.yaml"
            )
        self.config_path = config_path
        self.config = self._load_config()

    def _load_config(self) -> Dict[str, Any]:
        if not os.path.exists(self.config_path):
            raise FileNotFoundError(f"Provider preferences configuration not found at {self.config_path}")
        with open(self.config_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}

    def get_provider_profile(self, npi: str) -> Dict[str, Any]:
        providers = self.config.get("providers", {})
        if npi in providers:
            return providers[npi]
        # Return default profile fallback
        default_prof = self.config.get("default_profile", {})
        return {
            "name": f"Provider NPI {npi}",
            "subspecialty": "General Neurology",
            "deterministic_pulls": {},
            "prompt_directive": "Summarize active medical problems, current medications, and recent diagnostics.",
            "default": True
        }

    def stage_previsit_brief(
        self,
        provider_npi: str,
        referral_reason: str,
        document: CCDADocument,
        indexer: Optional[LocalVectorIndexer] = None,
        top_k: int = 3
    ) -> PreVisitStagingBundle:
        """
        Combines deterministic rule extraction with semantic vector retrieval.
        """
        profile = self.get_provider_profile(provider_npi)
        determ_pulls = profile.get("deterministic_pulls", {})

        # 1. Deterministic Lab LOINC Extraction
        extracted_labs = []
        mandatory_loincs = determ_pulls.get("mandatory_lab_loincs", [])
        target_loinc_codes = {l["code"]: l["name"] for l in mandatory_loincs if "code" in l}

        for entry in document.get_discrete_observations():
            if entry.code in target_loinc_codes:
                extracted_labs.append({
                    "code": entry.code,
                    "name": target_loinc_codes[entry.code],
                    "value": entry.value or entry.display_name,
                    "unit": entry.unit,
                    "date": entry.effective_time
                })

        # 2. Deterministic Medication Extraction
        extracted_meds = []
        mandatory_med_classes = determ_pulls.get("mandatory_medication_classes", [])

        # Keywords for medication classes
        med_keywords = {
            "CGRP": ["aimovig", "emgality", "ajovy", "nurtec", "qulipta", "vyepti"],
            "Triptan": ["sumatriptan", "rizatriptan", "zolmitriptan", "eletriptan"],
            "Botox": ["botox", "onabotulinumtoxina"],
            "Anticonvulsant": ["topiramate", "valproic", "depakote", "keppra", "levetiracetam", "lamotrigine", "carbamazepine"],
            "Beta-blocker": ["propranolol", "timolol", "metoprolol"],
            "Tricyclic": ["amitriptyline", "nortriptyline"],
            "DMT": ["ocrevus", "ocrelizumab", "tysabri", "kesimpta", "tecfidera", "copaxone"]
        }

        # Check discrete meds or narrative meds
        for entry in [e for e in document.get_discrete_observations() if e.entry_type == "medication"]:
            name_lower = (entry.display_name or "").lower()
            for cls_name, kw_list in med_keywords.items():
                if any(kw in name_lower for kw in kw_list):
                    if mandatory_med_classes and not any(cls_name.lower() in mc.lower() for mc in mandatory_med_classes):
                        continue
                    extracted_meds.append({
                        "name": entry.display_name,
                        "status": entry.status or "Active",
                        "matched_class": cls_name
                    })
                    break

        # If discrete meds empty, check narrative medications section
        if not extracted_meds:
            for sec in document.get_sections_by_type("medications"):
                sec_lower = sec.text_content.lower()
                for cls_name, kw_list in med_keywords.items():
                    if mandatory_med_classes and not any(cls_name.lower() in mc.lower() for mc in mandatory_med_classes):
                        continue
                    for kw in kw_list:
                        if kw in sec_lower:
                            extracted_meds.append({
                                "name": kw.capitalize(),
                                "status": "Narrative Mention",
                                "matched_class": cls_name
                            })
                            break

        # 3. Deterministic Imaging Modalities & Diagnostic Procedures Extraction
        extracted_imaging = []
        mandatory_modalities = determ_pulls.get("mandatory_radiology_modalities", [])
        for sec in document.sections:
            if "radiology" in sec.section_type or "result" in sec.section_type:
                for mod in mandatory_modalities:
                    # check if modality keywords appear in title or text
                    mod_words = [w.lower() for w in mod.split() if len(w) > 2]
                    matches = sum(1 for w in mod_words if w in sec.text_content.lower() or w in sec.title.lower())
                    if matches >= 2:
                        extracted_imaging.append({
                            "modality": mod,
                            "summary": sec.title or "Imaging Study Narrative",
                            "section_type": sec.section_type
                        })
                        break

        # Check mandatory diagnostic procedures (e.g. Routine EEG, LTM)
        mandatory_procedures = determ_pulls.get("mandatory_diagnostic_procedures", [])
        for sec in document.sections:
            if any(k in sec.section_type for k in ["procedure", "diagnostic", "functional", "result", "consultation"]):
                for proc in mandatory_procedures:
                    proc_words = [w.lower() for w in proc.split() if len(w) > 2]
                    matches = sum(1 for w in proc_words if w in sec.text_content.lower() or w in sec.title.lower())
                    if matches >= min(2, len(proc_words)):
                        if not any(i["modality"] == proc for i in extracted_imaging):
                            extracted_imaging.append({
                                "modality": proc,
                                "summary": sec.title or "Diagnostic Procedure Narrative",
                                "section_type": sec.section_type
                            })
                        break

        # 4. Semantic Search Chunks (Local Vector Indexer)
        semantic_chunks = []
        if indexer:
            semantic_chunks = indexer.search_referral(referral_reason, top_k=top_k)

        bundle = PreVisitStagingBundle(
            patient_name=document.patient_name,
            patient_id=document.patient_id,
            patient_dob=document.patient_dob,
            patient_gender=document.patient_gender,
            provider_name=profile.get("name", "Attending"),
            provider_npi=provider_npi,
            provider_subspecialty=profile.get("subspecialty", "Neurology"),
            referral_reason=referral_reason,
            prompt_directive=profile.get("prompt_directive", ""),
            deterministic_labs=extracted_labs,
            deterministic_meds=extracted_meds,
            deterministic_imaging=extracted_imaging,
            semantic_chunks=semantic_chunks
        )

        return bundle

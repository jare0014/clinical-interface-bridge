"""
Clinical Interface Bridge: C-CDA XML Section Parser
Parses HL7 Clinical Document Architecture (C-CDA R2.1 / CCD) XML documents.
Extracts structured metadata, narrative sections, and discrete clinical entries
(labs, meds, problems, allergies, radiology reports) for local zero-PHI RAG indexing.
"""

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional

# Standard HL7 CDA namespaces
NAMESPACES = {
    "cda": "urn:hl7-org:v3",
    "sdtc": "urn:hl7-org:sdtc",
    "xsi": "http://www.w3.org/2001/XMLSchema-instance"
}

# Standard C-CDA Template OIDs (HL7 Implementation Guide for CDA R2)
KNOWN_TEMPLATE_OIDS = {
    "2.16.840.1.113883.10.20.22.2.6.1": "consultation_notes",
    "2.16.840.1.113883.10.20.22.2.6": "consultation_notes",
    "2.16.840.1.113883.10.20.22.2.1.1": "medications",
    "2.16.840.1.113883.10.20.22.2.1": "medications",
    "2.16.840.1.113883.10.20.22.2.5.1": "problem_list",
    "2.16.840.1.113883.10.20.22.2.5": "problem_list",
    "2.16.840.1.113883.10.20.22.2.10": "allergies",
    "2.16.840.1.113883.10.20.22.2.3.1": "results",
    "2.16.840.1.113883.10.20.22.2.3": "results",
    "2.16.840.1.113883.10.20.22.2.7.1": "procedures",
    "2.16.840.1.113883.10.20.22.2.17": "social_history",
    "2.16.840.1.113883.10.20.22.2.14": "functional_status",
    "2.16.840.1.113883.10.20.22.2.18": "vital_signs",
    "2.16.840.1.113883.10.20.22.2.10.1": "radiology_imaging_reports",
    "2.16.840.1.113883.10.20.22.2.22": "operative_note"
}


@dataclass
class CCDAEntry:
    code: str = ""
    code_system: str = ""
    display_name: str = ""
    value: str = ""
    unit: str = ""
    status: str = ""
    effective_time: str = ""
    entry_type: str = ""
    raw_attributes: Dict[str, str] = field(default_factory=dict)


@dataclass
class CCDASection:
    template_ids: List[str] = field(default_factory=list)
    section_type: str = "general"
    title: str = ""
    code: str = ""
    code_system: str = ""
    text_content: str = ""
    entries: List[CCDAEntry] = field(default_factory=list)


@dataclass
class CCDADocument:
    document_id: str = ""
    title: str = ""
    effective_time: str = ""
    patient_id: str = ""
    patient_name: str = ""
    patient_dob: str = ""
    patient_gender: str = ""
    author_name: str = ""
    sections: List[CCDASection] = field(default_factory=list)

    def get_sections_by_type(self, section_type: str) -> List[CCDASection]:
        return [s for s in self.sections if s.section_type.lower() == section_type.lower()]

    def get_discrete_observations(self) -> List[CCDAEntry]:
        observations = []
        for s in self.sections:
            observations.extend(s.entries)
        return observations


class CCDAParser:
    """
    Parses HL7 C-CDA XML documents into structured CCDADocument models.
    """

    def parse_file(self, file_path: str) -> CCDADocument:
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()
        return self.parse_string(content)

    def parse_string(self, xml_text: str) -> CCDADocument:
        # Strip potential XML declarations or byte order marks
        cleaned_xml = xml_text.strip()
        root = ET.fromstring(cleaned_xml)

        doc = CCDADocument()
        self._extract_header(root, doc)
        self._extract_sections(root, doc)
        return doc

    def _strip_ns(self, tag: str) -> str:
        if "}" in tag:
            return tag.split("}", 1)[1]
        return tag

    def _extract_header(self, root: ET.Element, doc: CCDADocument) -> None:
        # Title
        title_elem = self._find(root, ".//cda:title")
        if title_elem is not None and title_elem.text:
            doc.title = title_elem.text.strip()

        # Document ID
        id_elem = self._find(root, "./cda:id")
        if id_elem is not None:
            doc.document_id = id_elem.get("extension", id_elem.get("root", ""))

        # Effective Time
        time_elem = self._find(root, "./cda:effectiveTime")
        if time_elem is not None:
            doc.effective_time = time_elem.get("value", "")

        # Patient Info
        patient_role = self._find(root, ".//cda:recordTarget/cda:patientRole")
        if patient_role is not None:
            pid_elem = self._find(patient_role, "./cda:id")
            if pid_elem is not None:
                doc.patient_id = pid_elem.get("extension", pid_elem.get("root", ""))

            patient = self._find(patient_role, "./cda:patient")
            if patient is not None:
                # Name
                name_elem = self._find(patient, "./cda:name")
                if name_elem is not None:
                    given = " ".join([e.text.strip() for e in self._findall(name_elem, "./cda:given") if e.text])
                    family = " ".join([e.text.strip() for e in self._findall(name_elem, "./cda:family") if e.text])
                    doc.patient_name = f"{given} {family}".strip()
                    if not doc.patient_name and name_elem.text:
                        doc.patient_name = name_elem.text.strip()

                # Gender
                gender_elem = self._find(patient, "./cda:administrativeGenderCode")
                if gender_elem is not None:
                    doc.patient_gender = gender_elem.get("displayName", gender_elem.get("code", ""))

                # DOB
                birth_elem = self._find(patient, "./cda:birthTime")
                if birth_elem is not None:
                    doc.patient_dob = birth_elem.get("value", "")

        # Author Info
        author_elem = self._find(root, ".//cda:author/cda:assignedAuthor")
        if author_elem is not None:
            person = self._find(author_elem, ".//cda:assignedPerson/cda:name")
            if person is not None:
                given = " ".join([e.text.strip() for e in self._findall(person, "./cda:given") if e.text])
                family = " ".join([e.text.strip() for e in self._findall(person, "./cda:family") if e.text])
                doc.author_name = f"{given} {family}".strip()

    def _extract_sections(self, root: ET.Element, doc: CCDADocument) -> None:
        sections = self._findall(root, ".//cda:component/cda:structuredBody/cda:component/cda:section")
        if not sections:
            # Fallback for CDA without namespace or partial body
            sections = self._findall_tag(root, "section")

        for sec_node in sections:
            section = CCDASection()

            # Templates
            for t_elem in self._findall_tag(sec_node, "templateId"):
                root_oid = t_elem.get("root")
                if root_oid:
                    section.template_ids.append(root_oid)
                    if root_oid in KNOWN_TEMPLATE_OIDS and section.section_type == "general":
                        section.section_type = KNOWN_TEMPLATE_OIDS[root_oid]

            # Title
            t_node = self._find_tag(sec_node, "title")
            if t_node is not None and t_node.text:
                section.title = t_node.text.strip()

            # Infer section type from title if still general
            if section.section_type == "general" and section.title:
                t_lower = section.title.lower()
                if "medication" in t_lower:
                    section.section_type = "medications"
                elif "problem" in t_lower or "diagnosis" in t_lower or "diagnoses" in t_lower:
                    section.section_type = "problem_list"
                elif "allerg" in t_lower:
                    section.section_type = "allergies"
                elif "result" in t_lower or "lab" in t_lower:
                    section.section_type = "results"
                elif "radiology" in t_lower or "imaging" in t_lower or "mri" in t_lower or "ct " in t_lower:
                    section.section_type = "radiology_imaging_reports"
                elif "consult" in t_lower or "encounter" in t_lower or "progress note" in t_lower:
                    section.section_type = "consultation_notes"

            # Code
            c_node = self._find_tag(sec_node, "code")
            if c_node is not None:
                section.code = c_node.get("code", "")
                section.code_system = c_node.get("codeSystemName", c_node.get("codeSystem", ""))

            # Narrative Text
            text_node = self._find_tag(sec_node, "text")
            if text_node is not None:
                section.text_content = self._extract_clean_text(text_node)

            # Discrete Entries
            self._extract_entries(sec_node, section)

            doc.sections.append(section)

    def _extract_entries(self, sec_node: ET.Element, section: CCDASection) -> None:
        # Find entries, acts, observations, substanceAdministrations, organizers
        entries = self._findall_tag(sec_node, "entry")
        for entry_node in entries:
            # Check observations
            for obs in self._findall_tag(entry_node, "observation"):
                entry = self._parse_observation(obs)
                if entry:
                    section.entries.append(entry)

            # Check substanceAdministrations (Medications)
            for sub_admin in self._findall_tag(entry_node, "substanceAdministration"):
                entry = self._parse_medication(sub_admin)
                if entry:
                    section.entries.append(entry)

            # Check supply / procedure / organizer
            for organizer in self._findall_tag(entry_node, "organizer"):
                for obs in self._findall_tag(organizer, "observation"):
                    entry = self._parse_observation(obs)
                    if entry:
                        section.entries.append(entry)

    def _parse_observation(self, obs_node: ET.Element) -> Optional[CCDAEntry]:
        entry = CCDAEntry(entry_type="observation")
        code_elem = self._find_tag(obs_node, "code")
        if code_elem is not None:
            entry.code = code_elem.get("code", "")
            entry.code_system = code_elem.get("codeSystemName", code_elem.get("codeSystem", ""))
            entry.display_name = code_elem.get("displayName", "")

        val_elem = self._find_tag(obs_node, "value")
        if val_elem is not None:
            entry.value = val_elem.get("value", val_elem.text or "").strip()
            entry.unit = val_elem.get("unit", "")
            if not entry.display_name and val_elem.get("displayName"):
                entry.display_name = val_elem.get("displayName")

        status_elem = self._find_tag(obs_node, "statusCode")
        if status_elem is not None:
            entry.status = status_elem.get("code", "")

        time_elem = self._find_tag(obs_node, "effectiveTime")
        if time_elem is not None:
            entry.effective_time = time_elem.get("value", "")

        if entry.code or entry.value or entry.display_name:
            return entry
        return None

    def _parse_medication(self, med_node: ET.Element) -> Optional[CCDAEntry]:
        entry = CCDAEntry(entry_type="medication")
        status_elem = self._find_tag(med_node, "statusCode")
        if status_elem is not None:
            entry.status = status_elem.get("code", "")

        time_elem = self._find_tag(med_node, "effectiveTime")
        if time_elem is not None:
            entry.effective_time = time_elem.get("value", "")

        # Look inside consumable / manufacturedProduct / manufacturedMaterial / code
        code_elem = self._find_tag(med_node, "code")
        cons = self._find_tag(med_node, "consumable")
        if cons is not None:
            prod = self._find_tag(cons, "manufacturedProduct")
            if prod is not None:
                mat = self._find_tag(prod, "manufacturedMaterial")
                if mat is not None:
                    c = self._find_tag(mat, "code")
                    if c is not None:
                        code_elem = c

        if code_elem is not None:
            entry.code = code_elem.get("code", "")
            entry.code_system = code_elem.get("codeSystemName", code_elem.get("codeSystem", ""))
            entry.display_name = code_elem.get("displayName", "")
            if not entry.display_name:
                orig_text = self._find_tag(code_elem, "originalText")
                if orig_text is not None and orig_text.text:
                    entry.display_name = orig_text.text.strip()

        if entry.code or entry.display_name:
            return entry
        return None

    def _extract_clean_text(self, element: ET.Element) -> str:
        """
        Recursively extract text from HTML-like CDA narrative block.
        Preserves paragraph and table spacing cleanly.
        """
        lines = []

        def recurse(node: ET.Element):
            tag = self._strip_ns(node.tag).lower()
            if node.text and node.text.strip():
                lines.append(node.text.strip())

            for child in node:
                recurse(child)
                if child.tail and child.tail.strip():
                    lines.append(child.tail.strip())

            if tag in ["p", "paragraph", "tr", "br", "list", "item"]:
                lines.append("\n")
            elif tag in ["td", "th"]:
                lines.append(" | ")

        recurse(element)
        full_text = "".join(lines)
        # Normalize excessive newlines and spaces
        full_text = re.sub(r"[ \t]+", " ", full_text)
        full_text = re.sub(r"\n\s*\n+", "\n\n", full_text)
        return full_text.strip()

    def _find(self, parent: ET.Element, path: str) -> Optional[ET.Element]:
        return parent.find(path, NAMESPACES)

    def _findall(self, parent: ET.Element, path: str) -> List[ET.Element]:
        return parent.findall(path, NAMESPACES)

    def _find_tag(self, parent: ET.Element, target_tag: str) -> Optional[ET.Element]:
        for child in parent.iter():
            if self._strip_ns(child.tag).lower() == target_tag.lower():
                return child
        return None

    def _findall_tag(self, parent: ET.Element, target_tag: str) -> List[ET.Element]:
        results = []
        for child in parent.iter():
            if self._strip_ns(child.tag).lower() == target_tag.lower():
                results.append(child)
        return results

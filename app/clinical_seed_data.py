"""Seeded Multi-Patient Neurology Catalog, EMR-Native Encounters & C-CDA R2.1 Fixtures.

Provides 6 longitudinal neurology patients across Multiple Sclerosis / NMOSD,
Comprehensive Epilepsy, and Headache / Facial Pain workflows, including:
- 26 native clinic encounters (Office Visits, Procedures/Infusions, Neurodiagnostics, Triage)
- 26 external CareEverywhere C-CDA R2.1 documents across multiple partner facilities
- Idempotent HAPI FHIR R4 seeding for baseline Patient and Observation resources
"""

import json
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional
from xml.sax.saxutils import escape as xml_escape


def _obs(
    loinc: str,
    display: str,
    value: str,
    unit: str = "",
    effective_time: str = "20261101",
) -> Dict[str, str]:
    return {
        "loinc": loinc,
        "display": display,
        "value": value,
        "unit": unit,
        "date": effective_time,
    }


def _med(rxnorm: str, name: str, status: str = "active", rationale: str = "") -> Dict[str, str]:
    return {
        "rxnorm": rxnorm,
        "name": name,
        "status": status,
        "rationale": rationale,
    }


def _build_ccda_xml(
    doc_id: str,
    title: str,
    effective_time: str,
    mrn: str,
    given: str,
    family: str,
    gender_code: str,
    gender_display: str,
    birth_time: str,
    author_npi: str,
    author_given: str,
    author_family: str,
    doc_loinc: str,
    doc_display: str,
    consult_title: Optional[str] = None,
    consult_paragraphs: Optional[List[str]] = None,
    problems: Optional[List[Dict[str, str]]] = None,
    procedures_title: Optional[str] = None,
    procedures_paragraphs: Optional[List[str]] = None,
    medications: Optional[List[Dict[str, str]]] = None,
    labs: Optional[List[Dict[str, str]]] = None,
    radiology_sections: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Builds a valid HL7 C-CDA R2.1 XML document with optional narrative & discrete entries."""
    parts: List[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<ClinicalDocument xmlns="urn:hl7-org:v3" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">',
        '  <realmCode code="US"/>',
        '  <typeId root="2.16.840.1.113883.1.3" extension="POCD_HD000040"/>',
        '  <templateId root="2.16.840.1.113883.10.20.22.1.1"/>',
        f'  <id root="2.16.840.1.113883.19.5" extension="{xml_escape(doc_id)}"/>',
        f'  <code code="{xml_escape(doc_loinc)}" codeSystem="2.16.840.1.113883.6.1" codeSystemName="LOINC" displayName="{xml_escape(doc_display)}"/>',
        f"  <title>{xml_escape(title)}</title>",
        f'  <effectiveTime value="{xml_escape(effective_time)}"/>',
        '  <confidentialityCode code="N" codeSystem="2.16.840.1.113883.5.25"/>',
        "  <recordTarget>",
        "    <patientRole>",
        f'      <id root="2.16.840.1.113883.19.5" extension="{xml_escape(mrn)}"/>',
        "      <patient>",
        "        <name>",
        f"          <given>{xml_escape(given)}</given>",
        f"          <family>{xml_escape(family)}</family>",
        "        </name>",
        f'        <administrativeGenderCode code="{xml_escape(gender_code)}" displayName="{xml_escape(gender_display)}"/>',
        f'        <birthTime value="{xml_escape(birth_time)}"/>',
        "      </patient>",
        "    </patientRole>",
        "  </recordTarget>",
        "  <author>",
        "    <assignedAuthor>",
        f'      <id root="2.16.840.1.113883.4.6" extension="{xml_escape(author_npi)}"/>',
        "      <assignedPerson>",
        "        <name>",
        f"          <given>{xml_escape(author_given)}</given>",
        f"          <family>{xml_escape(author_family)}</family>",
        "        </name>",
        "      </assignedPerson>",
        "    </assignedAuthor>",
        "  </author>",
        "  <component>",
        "    <structuredBody>",
    ]

    if consult_paragraphs:
        parts.extend([
            "      <component>",
            "        <section>",
            '          <templateId root="2.16.840.1.113883.10.20.22.2.6.1"/>',
            '          <code code="11488-4" codeSystem="2.16.840.1.113883.6.1" displayName="Consultation Note"/>',
            f"          <title>{xml_escape(consult_title or 'Consultation Note')}</title>",
            "          <text>",
        ])
        for p in consult_paragraphs:
            parts.append(f"            <paragraph>{xml_escape(p)}</paragraph>")
        parts.extend(["          </text>", "        </section>", "      </component>"])

    if problems:
        parts.extend([
            "      <component>",
            "        <section>",
            '          <templateId root="2.16.840.1.113883.10.20.22.2.5.1"/>',
            '          <code code="11450-4" codeSystem="2.16.840.1.113883.6.1" displayName="Problem List"/>',
            "          <title>Active Problem List</title>",
            "          <text>",
            "            <list>",
        ])
        for prob in problems:
            parts.append(f"              <item>{xml_escape(prob['code'])} - {xml_escape(prob['name'])}</item>")
        parts.append("            </list>")
        parts.append("          </text>")
        for prob in problems:
            parts.extend([
                "          <entry>",
                '            <observation classCode="OBS" moodCode="EVN">',
                f'              <code code="{xml_escape(prob["code"])}" codeSystem="2.16.840.1.113883.6.90" displayName="{xml_escape(prob["name"])}"/>',
                '              <statusCode code="completed"/>',
                "            </observation>",
                "          </entry>",
            ])
        parts.extend(["        </section>", "      </component>"])

    if procedures_paragraphs:
        parts.extend([
            "      <component>",
            "        <section>",
            '          <templateId root="2.16.840.1.113883.10.20.22.2.7.1"/>',
            '          <code code="47519-4" codeSystem="2.16.840.1.113883.6.1" displayName="History of Procedures"/>',
            f"          <title>{xml_escape(procedures_title or 'Diagnostic Procedures')}</title>",
            "          <text>",
        ])
        for p in procedures_paragraphs:
            parts.append(f"            <paragraph>{xml_escape(p)}</paragraph>")
        parts.extend(["          </text>", "        </section>", "      </component>"])

    if medications:
        parts.extend([
            "      <component>",
            "        <section>",
            '          <templateId root="2.16.840.1.113883.10.20.22.2.1.1"/>',
            '          <code code="10160-0" codeSystem="2.16.840.1.113883.6.1" displayName="History of Medication Use"/>',
            "          <title>Medications</title>",
            "          <text>",
            "            <table>",
            "              <tr><th>Medication</th><th>Status</th><th>Rationale / Notes</th></tr>",
        ])
        for med in medications:
            status_disp = "Active" if med["status"] == "active" else "Discontinued"
            parts.append(
                f"              <tr><td>{xml_escape(med['name'])}</td><td>{status_disp}</td><td>{xml_escape(med['rationale'])}</td></tr>"
            )
        parts.extend(["            </table>", "          </text>"])
        for med in medications:
            parts.extend([
                "          <entry>",
                '            <substanceAdministration classCode="SBADM" moodCode="EVN">',
                f'              <statusCode code="{xml_escape(med["status"])}"/>',
                "              <consumable>",
                "                <manufacturedProduct>",
                "                  <manufacturedMaterial>",
                f'                    <code code="{xml_escape(med["rxnorm"])}" codeSystem="2.16.840.1.113883.6.88" displayName="{xml_escape(med["name"])}"/>',
                "                  </manufacturedMaterial>",
                "                </manufacturedProduct>",
                "              </consumable>",
                "            </substanceAdministration>",
                "          </entry>",
            ])
        parts.extend(["        </section>", "      </component>"])

    if labs:
        parts.extend([
            "      <component>",
            "        <section>",
            '          <templateId root="2.16.840.1.113883.10.20.22.2.3.1"/>',
            '          <code code="30954-2" codeSystem="2.16.840.1.113883.6.1" displayName="Relevant Diagnostic Tests and Laboratory Results"/>',
            "          <title>Laboratory Results</title>",
            "          <text>",
            "            <table>",
            "              <tr><th>Test</th><th>LOINC</th><th>Value</th><th>Date</th></tr>",
        ])
        for lab in labs:
            parts.append(
                f"              <tr><td>{xml_escape(lab['display'])}</td><td>{xml_escape(lab['loinc'])}</td><td>{xml_escape(lab['value'])} {xml_escape(lab['unit'])}</td><td>{xml_escape(lab['date'])}</td></tr>"
            )
        parts.extend(["            </table>", "          </text>"])
        for lab in labs:
            parts.extend([
                "          <entry>",
                '            <observation classCode="OBS" moodCode="EVN">',
                f'              <code code="{xml_escape(lab["loinc"])}" codeSystem="2.16.840.1.113883.6.1" codeSystemName="LOINC" displayName="{xml_escape(lab["display"])}"/>',
                '              <statusCode code="completed"/>',
                f'              <effectiveTime value="{xml_escape(lab["date"])}"/>',
                f'              <value value="{xml_escape(lab["value"])}" unit="{xml_escape(lab["unit"])}"/>',
                "            </observation>",
                "          </entry>",
            ])
        parts.extend(["        </section>", "      </component>"])

    for rad in radiology_sections or []:
        parts.extend([
            "      <component>",
            "        <section>",
            '          <templateId root="2.16.840.1.113883.10.20.22.2.10.1"/>',
            '          <code code="18748-4" codeSystem="2.16.840.1.113883.6.1" displayName="Diagnostic Imaging Report"/>',
            f"          <title>{xml_escape(rad['title'])}</title>",
            "          <text>",
        ])
        for p in rad.get("paragraphs", []):
            parts.append(f"            <paragraph>{xml_escape(p)}</paragraph>")
        parts.extend(["          </text>", "        </section>", "      </component>"])

    parts.extend(["    </structuredBody>", "  </component>", "</ClinicalDocument>"])
    return "\n".join(parts)


SEED_PATIENTS: Dict[str, Dict[str, Any]] = {
    "MRN298678": {
        "id": "1000",
        "mrn": "MRN298678",
        "given": "Eleanor",
        "family": "Sterling",
        "gender": "Female",
        "dob": "1984-06-15",
        "phone": "555-019-8822",
        "address_line": "1042 Medical Parkway",
        "city": "Springfield",
        "state": "IL",
        "postalCode": "62704",
        "default_provider_npi": "1234567890",
        "responsible_provider": "Dr. Marcus Welch, MD",
        "facility": "St. Jude Neurology Clinic",
        "problems": [
            {"code": "G35", "name": "Multiple sclerosis, relapsing-remitting (EDSS 2.0)", "status": "Active · Ocrevus Cycle 1"},
            {"code": "H46.9", "name": "Right retrobulbar optic neuritis (post-steroid recovery)", "status": "Active"},
            {"code": "G43.909", "name": "Migraine without aura, intractable", "status": "Active · Aimovig 140mg"},
        ],
        "medications": [
            "Ocrevus (ocrelizumab) 300 mg/10 mL IV · Every 6 months (Cycle 1 Day 15 completed)",
            "Aimovig 140 mg/mL Subcutaneous Auto-Injector · Monthly",
            "Topiramate 50 mg Oral Tablet · Twice Daily",
            "Propranolol 40 mg Oral Tablet · Twice Daily",
            "Sumatriptan 100 mg Oral Tablet · PRN acute headache",
        ],
        "allergies": "Tecfidera (dimethyl fumarate) — severe GI flushing & grade 2 lymphopenia; JCV Index 1.84 (precludes Tysabri)",
        "baseline_observations": [],
        "clinic_encounters": [
            {
                "encounter_id": "ENC-2026-1018",
                "date": "2026-10-18 09:30",
                "category": "office_visit",
                "encounter_type": "Office Visit (CPT 99215)",
                "title": "MS Subspecialty Follow-Up & Post-Ocrevus Cycle 1 Evaluation",
                "provider": "Dr. Marcus Welch, MD",
                "department": "Neuro-Immunology Clinic · Suite 4B",
                "status": "Signed & Locked",
                "chief_complaint": "6-week follow-up after first split-dose Ocrevus infusion; sensory recovery check.",
                "vitals": {"BP": "116/72", "HR": "68 bpm", "Temp": "98.2 F", "SpO2": "99%", "Weight": "64.2 kg", "Pain": "2/10"},
                "hpi": "Patient Eleanor Sterling reports marked reduction in Lhermitte neck flexion paresthesias and stable corrected visual acuity (20/25 OD) following IV methylprednisolone and Ocrevus Cycle 1 induction. Infrequent breakthrough headaches responsive to sumatriptan.",
                "exam_or_findings": "CN II–XII intact except mild right RAPD trace and temporal pallor OD; strength 5/5 throughout; vibration mildly reduced at great toes bilaterally; tandem gait steady (EDSS 2.0).",
                "assessment": "Relapsing-remitting MS (G35) clinically quiescent on anti-CD20 B-cell depletion; post-optic neuritis recovery; chronic migraine stable.",
                "plan": "Continue Ocrevus 600 mg full maintenance infusion in 6 months; recheck CD19 count, IgG, and renal/hepatic BMP prior to Cycle 2; repeat MRI Brain/C-Spine in 6 months.",
            },
            {
                "encounter_id": "ENC-2026-0904",
                "date": "2026-09-04 08:15",
                "category": "procedure",
                "encounter_type": "Infusion Procedure (CPT 96413)",
                "title": "Outpatient Biologic Infusion Record — Ocrevus (Ocrelizumab) 300 mg IV",
                "provider": "Elena Rostova, MSN, APRN",
                "department": "St. Jude Outpatient Infusion Suite",
                "status": "Cosigned (Dr. Welch)",
                "chief_complaint": "Scheduled Cycle 1 Dose 1 ocrelizumab induction for RRMS.",
                "vitals": {"BP": "118/74", "HR": "72 bpm", "Temp": "98.4 F", "SpO2": "99%", "Weight": "64.5 kg", "Pain": "0/10"},
                "hpi": "Pre-infusion labs verified negative HBsAg/HBcAb, quiescent QuantiFERON, and baseline CBC/CMP. Premedicated with IV methylprednisolone 100 mg, diphenhydramine 50 mg IV, and acetaminophen 650 mg PO 30 minutes prior.",
                "exam_or_findings": "Left antecubital 20G peripheral IV patent. Ocrelizumab 300 mg in 250 mL NS infused via escalating titration protocol over 2.5 hours. Vital signs q15m stable; no pruritus, bronchospasm, or infusion reaction.",
                "assessment": "Tolerated Cycle 1 Dose 1 IV anti-CD20 induction without adverse infusion event.",
                "plan": "Observed 60 minutes post-infusion; discharged home in stable condition. Return in 14 days for Cycle 1 Dose 2 (300 mg IV).",
            },
            {
                "encounter_id": "ENC-2026-0814",
                "date": "2026-08-14 11:00",
                "category": "procedure",
                "encounter_type": "Diagnostic Procedure (CPT 62270)",
                "title": "Fluoroscopy-Guided Lumbar Puncture & CSF Opening Pressure Note",
                "provider": "Dr. Marcus Welch, MD",
                "department": "Neurology Procedure Room 2",
                "status": "Signed & Locked",
                "chief_complaint": "Diagnostic CSF analysis for dissemination in time criteria and neuro-inflammatory profiling.",
                "vitals": {"BP": "122/76", "HR": "74 bpm", "Temp": "98.1 F", "SpO2": "99%", "Weight": "64.4 kg", "Pain": "1/10"},
                "hpi": "Written informed consent obtained. Coagulation panel and platelet count verified normal. Placed in left lateral decubitus position.",
                "exam_or_findings": "Atraumatic 22G Sprotte needle entry at L3–L4 interspace under local 1% lidocaine anesthesia. Opening pressure 15 cm H2O. Collected 14 mL crystal-clear CSF across Tubes 1–4 paired with simultaneous serum sample. Final result: 5 CSF-unique oligoclonal bands (18282-4), IgG index 0.88 (18283-2), MBP 4.2 ng/mL (24360-0), total protein 58 mg/dL, WBC 12/uL.",
                "assessment": "Intrathecal IgG synthesis and CSF-specific oligoclonal bands confirming MS neuro-inflammatory signature.",
                "plan": "Supine flat rest 60 minutes; oral hydration; review LP results with patient and submit Ocrevus prior authorization.",
            },
            {
                "encounter_id": "ENC-2026-0729",
                "date": "2026-07-29 14:00",
                "category": "office_visit",
                "encounter_type": "New Consult (CPT 99205)",
                "title": "Initial Neuro-Immunology Consultation — Optic Neuritis & Demyelination",
                "provider": "Dr. Marcus Welch, MD",
                "department": "Neuro-Immunology Clinic · Suite 4B",
                "status": "Signed & Locked",
                "chief_complaint": "Referral for subacute right painful eye movement and lower-extremity vibratory numbness.",
                "vitals": {"BP": "120/78", "HR": "76 bpm", "Temp": "98.3 F", "SpO2": "99%", "Weight": "64.4 kg", "Pain": "3/10"},
                "hpi": "Review of CareEverywhere Mercy ED records and outside neurology notes confirms progressive visual desaturation OD plus electrical tingling down spine on neck flexion.",
                "exam_or_findings": "VA 20/60 OD (red desaturation 50%), 20/20 OS; right afferent pupillary defect; mild hyperreflexia bilateral patellae.",
                "assessment": "Clinically active demyelinating syndrome highly suspicious for RRMS following Tecfidera intolerance.",
                "plan": "Order MRI Brain + C-Spine w/wo contrast, Stratify JCV antibody ELISA, schedule LP, and reconcile external C-CDA ophthalmology VEP.",
            },
            {
                "encounter_id": "ENC-2026-1110",
                "date": "2026-11-10 15:40",
                "category": "triage",
                "encounter_type": "Triage Encounter (CPT 99441)",
                "title": "Nurse Triage Note — JCV Antibody Index (1.84) & CD19 B-Cell Depletion Review",
                "provider": "Morgan Vance, BSN, RN",
                "department": "Neurology Clinical Triage Desk",
                "status": "Signed & Locked",
                "chief_complaint": "Inbound patient portal message regarding pre-Ocrevus vaccination window.",
                "vitals": {"BP": "116/72", "HR": "68 bpm", "Temp": "98.2 F", "SpO2": "99%", "Weight": "64.2 kg", "Pain": "0/10"},
                "hpi": "Patient called requesting guidance on seasonal influenza/RSV timing while on anti-CD20 therapy. Also reviewed archival JCV index 1.84 documented in chart.",
                "exam_or_findings": "Televisit triage assessment negative for fever, dysuria, respiratory infection, or new focal neurologic deficit.",
                "assessment": "Routine immunization timing guidance under B-cell depleting DMT.",
                "plan": "Instructed to administer inactivated seasonal vaccine 4 weeks prior to next March Ocrevus cycle per neuro-immunology protocol; Dr. Welch notified.",
            },
        ],
    },
    "MRN105955": {
        "id": "1002",
        "mrn": "MRN105955",
        "given": "Arthur",
        "family": "Vance",
        "gender": "Male",
        "dob": "1986-08-22",
        "phone": "555-014-3310",
        "address_line": "880 Oakridge Ave",
        "city": "Springfield",
        "state": "IL",
        "postalCode": "62704",
        "default_provider_npi": "1122334455",
        "responsible_provider": "Dr. David Evans, MD",
        "facility": "St. Jude Neurology Clinic",
        "problems": [
            {"code": "G40.219", "name": "Localization-related symptomatic focal epilepsy with left MTS", "status": "Active · Intractable"},
            {"code": "N18.32", "name": "Chronic kidney disease, stage 3b (eGFR 41 mL/min, renal ASM dosing)", "status": "Active · Nephrology Co-Managed"},
            {"code": "I10", "name": "Essential hypertension (ACEi held during hyperkalemia check)", "status": "Active"},
        ],
        "medications": [
            "Keppra (levetiracetam) 750 mg Oral Tablet · Twice Daily (renally adjusted from 1500 mg BID)",
            "Lamictal (lamotrigine) 150 mg Oral Tablet · Twice Daily (primary hepatic-cleared ASM)",
            "Atorvastatin 20 mg Oral Tablet · Bedtime",
            "Lisinopril 10 mg Oral Tablet · Temporarily held pending repeat BMP potassium",
        ],
        "allergies": "Carbamazepine (Tegretol) — morbilliform drug rash & hyponatremia; IV Gadolinium — contraindicated per CKD Stage 3b",
        "baseline_observations": [],
        "clinic_encounters": [
            {
                "encounter_id": "ENC-2026-1104",
                "date": "2026-11-04 10:00",
                "category": "office_visit",
                "encounter_type": "Office Visit (CPT 99215)",
                "title": "Comprehensive Epilepsy Follow-Up — Supratherapeutic Keppra Renal Dose Adjustment",
                "provider": "Dr. David Evans, MD",
                "department": "Comprehensive Epilepsy Clinic · Suite 3A",
                "status": "Signed & Locked",
                "chief_complaint": "Post-EMU discharge follow-up for seizure diary review and daytime somnolence.",
                "vitals": {"BP": "134/84", "HR": "70 bpm", "Temp": "98.0 F", "SpO2": "99%", "Weight": "82.1 kg", "Pain": "0/10"},
                "hpi": "Patient Arthur Vance had last focal impaired-awareness seizure on 2026-10-28 (epigastric aura + oral automatisms, 90s). Trough levetiracetam returned supratherapeutic at 46.8 ug/mL alongside CKD Stage 3b eGFR decline (41 mL/min).",
                "exam_or_findings": "Alert, mild psychomotor slowing, speech fluent, no asterixis or nystagmus; cranial nerves and motor exam symmetric.",
                "assessment": "Left mesial temporal lobe epilepsy with impaired renal levetiracetam clearance; non-contrast 3T HARNESS MRI confirms left hippocampal sclerosis.",
                "plan": "Reduce Keppra from 1500 mg to 750 mg PO BID; maintain Lamictal 150 mg PO BID (level 8.4 ug/mL); recheck BMP & Keppra trough in 7 days; refer to epilepsy surgery conference for left laser interstitial thermal therapy (LITT) candidacy.",
            },
            {
                "encounter_id": "ENC-2026-1015",
                "date": "2026-10-15 16:30",
                "category": "neurodiagnostics",
                "encounter_type": "Video-EEG LTM (CPT 95720)",
                "title": "72-Hour Inpatient EMU Video-EEG Final Interpretation (Left F7/T3 Ictal Onset)",
                "provider": "Dr. David Evans, MD",
                "department": "St. Jude Epilepsy Monitoring Unit",
                "status": "Signed & Locked",
                "chief_complaint": "Phase-1 presurgical scalp video-EEG localization of focal impaired-awareness events.",
                "vitals": {"BP": "128/80", "HR": "66 bpm", "Temp": "98.2 F", "SpO2": "99%", "Weight": "82.0 kg", "Pain": "0/10"},
                "hpi": "10-20 international electrode array plus bilateral subtemporal (T1/T2) electrodes recorded over 72 continuous hours under partial ASM taper.",
                "exam_or_findings": "Interictal: Frequent phase-reversing sharp-and-slow wave discharges at F7/T3 (35/hr during N2 sleep) with intermittent left temporal polymorphic delta slowing. Ictal: Captured 3 habitual complex partial seizures marked by epigastric aura button-press followed by 5-Hz rhythmic left anterior-mesial temporal theta evolution spreading to left frontocentral leads.",
                "assessment": "Concordant electroclinical localization to the left mesial temporal lobe.",
                "plan": "Reload IV/PO Keppra + Lamictal prior to discharge; correlate with 3T Epilepsy-Protocol MRI.",
            },
            {
                "encounter_id": "ENC-2026-0918",
                "date": "2026-09-18 13:15",
                "category": "office_visit",
                "encounter_type": "Office Visit (CPT 99214)",
                "title": "Breakthrough Complex Partial Seizure Review & Lamotrigine Cross-Titration",
                "provider": "Dr. David Evans, MD",
                "department": "Comprehensive Epilepsy Clinic · Suite 3A",
                "status": "Signed & Locked",
                "chief_complaint": "Two staring spells reported at home in early September.",
                "vitals": {"BP": "136/86", "HR": "74 bpm", "Temp": "98.4 F", "SpO2": "98%", "Weight": "81.9 kg", "Pain": "0/10"},
                "hpi": "Wife witnessed 60-second behavioral arrest and right lip smacking without secondary generalization. Discussed carbamazepine rash allergy history and nephrologist's advice to avoid renally cleared escalation.",
                "exam_or_findings": "Intact orientation, mild word-finding hesitancy, normal gait.",
                "assessment": "Suboptimally controlled focal epilepsy; avoid sodium-channel hypersensitivity trigger (carbamazepine).",
                "plan": "Advance lamotrigine toward 150 mg PO BID target; order non-contrast 3T HARNESS Brain MRI and schedule EMU admission.",
            },
            {
                "encounter_id": "ENC-2026-0818",
                "date": "2026-08-18 09:00",
                "category": "neurodiagnostics",
                "encounter_type": "Routine EEG (CPT 95819)",
                "title": "Outpatient Awake/Drowsy Digital EEG Report — Left Anterior Temporal Sharp Waves",
                "provider": "Dr. David Evans, MD",
                "department": "Clinical Neurophysiology Lab",
                "status": "Signed & Locked",
                "chief_complaint": "Diagnostic outpatient EEG following August Memorial ED seizure presentation.",
                "vitals": {"BP": "132/82", "HR": "72 bpm", "Temp": "98.1 F", "SpO2": "99%", "Weight": "82.3 kg", "Pain": "0/10"},
                "hpi": "35-minute 21-channel digital scalp recording with hyperventilation and photic stimulation.",
                "exam_or_findings": "Symmetric 9.5 Hz posterior dominant rhythm reactive to eye opening. During drowsiness, frequent independent left anterior temporal sharp waves maximal at F7–T3 with focal delta slowing. Photic stimulation unremarkable.",
                "assessment": "Abnormal awake/drowsy EEG demonstrating left anterior temporal epileptogenic focus.",
                "plan": "Proceed to inpatient 72-hour Video-EEG Monitoring for ictal capture.",
            },
            {
                "encounter_id": "ENC-2026-1115",
                "date": "2026-11-15 11:20",
                "category": "triage",
                "encounter_type": "Triage Encounter (CPT 99442)",
                "title": "Chemistry Alert Triage — Serum Potassium 5.6 mmol/L & Creatinine 1.92 mg/dL Action Note",
                "provider": "Triage RN / Dr. David Evans, MD",
                "department": "Neurology Critical Result Queue",
                "status": "Addended",
                "chief_complaint": "Automated MLLP ORU^R01 chemistry flowsheet flag (Potassium 5.6 H, Cr 1.92 H).",
                "vitals": {"BP": "130/80", "HR": "69 bpm", "Temp": "98.0 F", "SpO2": "99%", "Weight": "82.1 kg", "Pain": "0/10"},
                "hpi": "Phone outreach to patient immediately after chemistry panel synced to HAPI FHIR. Denies chest pain, palpitations, muscle weakness, NSAID use, or oliguria.",
                "exam_or_findings": "Verbalized full comprehension of low-potassium diet and medication hold.",
                "assessment": "Asymptomatic mild hyperkalemia in Stage 3b CKD likely exacerbated by lisinopril.",
                "plan": "Hold lisinopril; coordinate repeat BMP + ECG within 24h via Prairie Renal Nephrology.",
            },
        ],
    },
    "MRN412088": {
        "id": "pt-1003",
        "mrn": "MRN412088",
        "given": "Maya",
        "family": "Lin-Chen",
        "gender": "Female",
        "dob": "1992-11-03",
        "phone": "555-018-4421",
        "address_line": "315 Capitol Way",
        "city": "Springfield",
        "state": "IL",
        "postalCode": "62701",
        "default_provider_npi": "9876543210",
        "responsible_provider": "Dr. Sarah Lin, MD",
        "facility": "St. Jude Neurology Clinic",
        "problems": [
            {"code": "G43.719", "name": "Chronic migraine without aura, intractable, with status migrainosus history", "status": "Active · PREEMPT + CGRP"},
            {"code": "G43.109", "name": "Migraine with visual scintillating scotoma aura", "status": "Active"},
            {"code": "G90.A", "name": "Postural orthostatic tachycardia syndrome (POTS)", "status": "Active"},
        ],
        "medications": [
            "Botox (onabotulinumtoxinA) 155 Units · PREEMPT 31-site injection protocol q12 weeks",
            "Aimovig (erenumab) 140 mg/mL Subcutaneous Auto-Injector · Monthly",
            "Sumatriptan 100 mg Oral Tablet · PRN severe headache rescue (max 9 doses/mo)",
            "Topiramate 50 mg Oral Tablet · Prior trial (stopped at 100mg/day due to cognitive paresthesia)",
            "Propranolol 40 mg Oral Tablet · Discontinued (exacerbated orthostatic hypotension)",
        ],
        "allergies": "Propranolol — orthostatic syncope during POTS flare; NSAIDs — gastritis",
        "baseline_observations": [
            {"loinc": "2951-2", "name": "Sodium [Moles/volume] in Serum or Plasma", "val": 139.0, "unit": "mmol/L", "ref": "135-145", "flag": "N"},
            {"loinc": "2823-3", "name": "Potassium [Moles/volume] in Serum or Plasma", "val": 4.1, "unit": "mmol/L", "ref": "3.5-5.1", "flag": "N"},
            {"loinc": "2160-0", "name": "Creatinine [Mass/volume] in Serum or Plasma", "val": 0.78, "unit": "mg/dL", "ref": "0.6-1.2", "flag": "N"},
            {"loinc": "2345-7", "name": "Glucose [Mass/volume] in Serum or Plasma", "val": 88.0, "unit": "mg/dL", "ref": "70-99", "flag": "N"},
            {"loinc": "718-7", "name": "Hemoglobin [Mass/volume] in Blood", "val": 13.4, "unit": "g/dL", "ref": "12.0-16.0", "flag": "N"},
        ],
        "clinic_encounters": [
            {
                "encounter_id": "ENC-2026-1025",
                "date": "2026-10-25 13:30",
                "category": "procedure",
                "encounter_type": "Chemodenervation (CPT 64615)",
                "title": "PREEMPT OnabotulinumtoxinA (Botox) 155-Unit Chronic Migraine Injection Note",
                "provider": "Dr. Sarah Lin, MD",
                "department": "Headache Procedure Suite 1C",
                "status": "Signed & Locked",
                "chief_complaint": "Quarterly Cycle 4 Botox chemodenervation for chronic intractable migraine (reduced from 24 to 7 headache days/month).",
                "vitals": {"BP": "106/68", "HR": "88 bpm", "Temp": "98.2 F", "SpO2": "99%", "Weight": "56.0 kg", "Pain": "3/10"},
                "hpi": "Reviewed dual CGRP (Aimovig 140mg) + PREEMPT Botox benefit. Zero neck weakness or ptosis from July session.",
                "exam_or_findings": "Injected 155 Units preservative-free onabotulinumtoxinA across 31 standardized procerus, corrugator, frontalis, temporalis, occipitalis, cervical paraspinal, and trapezius sites (5 Units/0.1 mL per site) via 30G needle.",
                "assessment": "Chronic migraine (G43.719) showing >70% monthly migraine-day reduction on dual prophylaxis.",
                "plan": "Avoid vigorous neck massage x24h; schedule Cycle 5 in 12 weeks; maintain sumatriptan log.",
            },
            {
                "encounter_id": "ENC-2026-0912",
                "date": "2026-09-12 10:15",
                "category": "office_visit",
                "encounter_type": "Office Visit (CPT 99215)",
                "title": "Headache Subspecialty Follow-Up & Preventative Medication Trial Reconciliation",
                "provider": "Dr. Sarah Lin, MD",
                "department": "Headache & Facial Pain Clinic",
                "status": "Signed & Locked",
                "chief_complaint": "Post-ED follow-up for August status migrainosus and autonomic POTS review.",
                "vitals": {"BP": "104/66", "HR": "92 bpm", "Temp": "98.1 F", "SpO2": "99%", "Weight": "56.2 kg", "Pain": "2/10"},
                "hpi": "Detailed chronology verified: failed topiramate 100mg (paresthesia/word-finding), propranolol 80mg (POTS presyncope), amitriptyline 50mg (dry mouth/tachycardia). Normal MRI/MRA/MRV ruled out pseudotumor or CVT.",
                "exam_or_findings": "Sharp optic disc margins bilaterally without papilledema; full visual fields.",
                "assessment": "Chronic refractory migraine with concurrent neurocardiogenic POTS requiring non-hypotensive prophylaxis.",
                "plan": "Continue Aimovig 140mg monthly + Botox 155U q12wk; 3L fluid + salt supplementation for POTS.",
            },
            {
                "encounter_id": "ENC-2026-0820",
                "date": "2026-08-20 14:00",
                "category": "procedure",
                "encounter_type": "Bridge Infusion (CPT 96365)",
                "title": "Outpatient IV Magnesium Sulfate, Metoclopramide & Valproate Migraine Bridge Infusion",
                "provider": "Dr. Sarah Lin, MD",
                "department": "St. Jude Outpatient Infusion Suite",
                "status": "Signed & Locked",
                "chief_complaint": "Day 4 refractory throbbing hemicranial headache unresponsive to oral sumatriptan.",
                "vitals": {"BP": "108/70", "HR": "84 bpm", "Temp": "98.0 F", "SpO2": "99%", "Weight": "55.9 kg", "Pain": "8/10 -> 1/10"},
                "hpi": "Baseline QTc 418 ms normal prior to metoclopramide + magnesium + sodium valproate infusion.",
                "exam_or_findings": "Headache severity dropped from 8/10 photophobic pounding to 1/10 within 90 minutes without extrapyramidal akathisia.",
                "assessment": "Resolved acute status migrainosus.",
                "plan": "Hydration precautions; resume outpatient Aimovig schedule.",
            },
            {
                "encounter_id": "ENC-2026-0615",
                "date": "2026-06-15 11:00",
                "category": "office_visit",
                "encounter_type": "New Consult (CPT 99205)",
                "title": "Initial Tertiary Headache & Facial Pain Consultation",
                "provider": "Dr. Sarah Lin, MD",
                "department": "Headache & Facial Pain Clinic",
                "status": "Signed & Locked",
                "chief_complaint": "24 headache days/month with bilateral papilledema rule-out request.",
                "vitals": {"BP": "102/66", "HR": "96 bpm (118 standing)", "Temp": "98.3 F", "SpO2": "99%", "Weight": "56.1 kg", "Pain": "6/10"},
                "hpi": "20-minute zig-zag visual fortification spectra preceding unilateral throbbing headache since age 19.",
                "exam_or_findings": "Orthostatic heart rate jump +32 bpm within 3 minutes standing without systolic drop; fundi crisp.",
                "assessment": "Chronic migraine + suspected POTS.",
                "plan": "Order MRI Brain + MRA Head/Neck + MRV Head and Heartland Autonomic Tilt Table Testing.",
            },
        ],
    },
    "MRN589210": {
        "id": "pt-1004",
        "mrn": "MRN589210",
        "given": "Marcus",
        "family": "Thorne",
        "gender": "Male",
        "dob": "1968-02-19",
        "phone": "555-012-7764",
        "address_line": "1420 Walnut Ridge",
        "city": "Springfield",
        "state": "IL",
        "postalCode": "62704",
        "default_provider_npi": "1234567890",
        "responsible_provider": "Dr. Marcus Welch, MD",
        "facility": "St. Jude Neurology Clinic",
        "problems": [
            {"code": "G36.0", "name": "Neuromyelitis optica spectrum disorder (NMOSD, AQP4-IgG+ 1:1000)", "status": "Active · Post-PLEX"},
            {"code": "G37.3", "name": "Longitudinally extensive transverse myelitis (C4–T2)", "status": "Recovering"},
            {"code": "N31.9", "name": "Neurogenic bladder detrusor overactivity secondary to myelitis", "status": "Active"},
        ],
        "medications": [
            "Ocrevus (ocrelizumab) 300 mg/10 mL IV · Induction maintenance B-cell depletion",
            "Baclofen 20 mg Oral Tablet · Three Times Daily (lower extremity spasticity)",
            "Pregabalin 150 mg Oral Capsule · Twice Daily (thoracic neuropathic banding)",
            "Mirabegron 50 mg Extended Release Tablet · Daily (neurogenic bladder)",
        ],
        "allergies": "Interferon beta-1a (Avonex) — historical disease exacerbation in AQP4-IgG+ NMOSD",
        "baseline_observations": [
            {"loinc": "2951-2", "name": "Sodium [Moles/volume] in Serum or Plasma", "val": 141.0, "unit": "mmol/L", "ref": "135-145", "flag": "N"},
            {"loinc": "2823-3", "name": "Potassium [Moles/volume] in Serum or Plasma", "val": 4.4, "unit": "mmol/L", "ref": "3.5-5.1", "flag": "N"},
            {"loinc": "2160-0", "name": "Creatinine [Mass/volume] in Serum or Plasma", "val": 1.05, "unit": "mg/dL", "ref": "0.6-1.2", "flag": "N"},
            {"loinc": "2345-7", "name": "Glucose [Mass/volume] in Serum or Plasma", "val": 106.0, "unit": "mg/dL", "ref": "70-99", "flag": "H"},
            {"loinc": "718-7", "name": "Hemoglobin [Mass/volume] in Blood", "val": 14.2, "unit": "g/dL", "ref": "13.5-17.5", "flag": "N"},
        ],
        "clinic_encounters": [
            {
                "encounter_id": "ENC-2026-1030",
                "date": "2026-10-30 09:00",
                "category": "office_visit",
                "encounter_type": "Office Visit (CPT 99215)",
                "title": "Neuro-Immunology Post-PLEX Follow-Up — NMOSD AQP4-IgG+ Recovery",
                "provider": "Dr. Marcus Welch, MD",
                "department": "Neuro-Immunology Clinic · Suite 4B",
                "status": "Signed & Locked",
                "chief_complaint": "Post-hospitalization follow-up after C4–T2 transverse myelitis and 5 PLEX sessions.",
                "vitals": {"BP": "126/78", "HR": "74 bpm", "Temp": "98.3 F", "SpO2": "98%", "Weight": "86.5 kg", "Pain": "4/10"},
                "hpi": "Strength in lower extremities improved from 2/5 at nadir to 4+/5 with rolling walker after IV steroids + plasmapheresis. Tolerating baclofen/pregabalin well.",
                "exam_or_findings": "Spastic paraparesis improving (4+/5 hip flexors/ankle dorsiflexors), T4 pinprick sensory level faded to T8 dysesthesia, clonus 2 beats bilateral ankles.",
                "assessment": "AQP4-IgG+ NMOSD (G36.0) recovering cleanly after PLEX rescue; zero new brain/cord activity.",
                "plan": "Continue Ocrevus B-cell depletion maintenance + PT gait training; monitor bladder residuals with Urology.",
            },
            {
                "encounter_id": "ENC-2026-0928",
                "date": "2026-09-28 08:30",
                "category": "procedure",
                "encounter_type": "Infusion Procedure (CPT 96413)",
                "title": "Anti-CD20 Maintenance Infusion Note — Ocrevus 300 mg IV",
                "provider": "Elena Rostova, MSN, APRN",
                "department": "St. Jude Outpatient Infusion Suite",
                "status": "Cosigned (Dr. Welch)",
                "chief_complaint": "Scheduled anti-CD20 infusion post-PLEX washout.",
                "vitals": {"BP": "124/76", "HR": "72 bpm", "Temp": "98.1 F", "SpO2": "99%", "Weight": "86.8 kg", "Pain": "2/10"},
                "hpi": "Verified post-PLEX coagulation recovery and quiescent infection markers.",
                "exam_or_findings": "Uncomplicated 2.5h infusion via peripheral IV.",
                "assessment": "Tolerated well without rigors or hypotension.",
                "plan": "Schedule next CD19/CD20 panel in 12 weeks.",
            },
            {
                "encounter_id": "ENC-2026-0902",
                "date": "2026-09-02 14:30",
                "category": "neurodiagnostics",
                "encounter_type": "Evoked Potentials (CPT 95930)",
                "title": "Pattern-Reversal Visual Evoked Potential (VEP) & Tibial SSEP Study",
                "provider": "Dr. Marcus Welch, MD",
                "department": "Clinical Neurophysiology Lab",
                "status": "Signed & Locked",
                "chief_complaint": "Baseline optic pathway and dorsal column conduction quantification.",
                "vitals": {"BP": "128/80", "HR": "76 bpm", "Temp": "98.2 F", "SpO2": "98%", "Weight": "87.0 kg", "Pain": "3/10"},
                "hpi": "Full-field checkerboard pattern VEP and posterior tibial SSEPs performed.",
                "exam_or_findings": "VEP P100 latency OS delayed at 129 ms (prior subclinical optic neuritis); tibial SSEPs demonstrate prolonged central conduction time (N22–P37 interpeak 26.4 ms) consistent with cervical/thoracic cord lesion.",
                "assessment": "Electrophysiologic dorsal column + prior left optic pathway involvement supporting NMOSD spectrum.",
                "plan": "Correlate with C/T-spine MRI and continue neuro-rehab.",
            },
            {
                "encounter_id": "ENC-2026-0820",
                "date": "2026-08-20 11:15",
                "category": "office_visit",
                "encounter_type": "Hospital Follow-Up (CPT 99215)",
                "title": "Acute LETM Hospital Discharge Transition Visit",
                "provider": "Dr. Marcus Welch, MD",
                "department": "Neuro-Immunology Clinic · Suite 4B",
                "status": "Signed & Locked",
                "chief_complaint": "Immediate 48-hour transitional care visit post-University PLEX discharge.",
                "vitals": {"BP": "130/82", "HR": "78 bpm", "Temp": "98.4 F", "SpO2": "98%", "Weight": "87.2 kg", "Pain": "5/10"},
                "hpi": "Reviewed outside hospital C-CDA discharge summary and CSF absence of oligoclonal bands paired with serum AQP4-IgG+ 1:1000.",
                "exam_or_findings": "Requires two-person assist for transfers; urinary catheter successfully converted to intermittent self-catheterization.",
                "assessment": "AQP4-IgG+ NMOSD LETM C4–T2.",
                "plan": "Initiate high-intensity neurorehabilitation and anti-CD20 steroid taper bridge.",
            },
        ],
    },
    "MRN673419": {
        "id": "pt-1005",
        "mrn": "MRN673419",
        "given": "Sophia",
        "family": "Alvarez",
        "gender": "Female",
        "dob": "2001-07-29",
        "phone": "555-016-9045",
        "address_line": "519 University Blvd Apt 3B",
        "city": "Springfield",
        "state": "IL",
        "postalCode": "62703",
        "default_provider_npi": "1122334455",
        "responsible_provider": "Dr. David Evans, MD",
        "facility": "St. Jude Neurology Clinic",
        "problems": [
            {"code": "G40.B09", "name": "Juvenile myoclonic epilepsy (Janz syndrome), not intractable", "status": "Active · Well Controlled"},
            {"code": "G40.409", "name": "Generalized tonic-clonic seizures (morning sleep-deprivation trigger)", "status": "Active"},
            {"code": "Z31.69", "name": "Pre-conception ASM teratogenicity counseling & valproate washout", "status": "Active"},
        ],
        "medications": [
            "Lamictal (lamotrigine) 200 mg Oral Tablet · Twice Daily",
            "Keppra (levetiracetam) 1000 mg Oral Tablet · Twice Daily",
            "Valproic Acid 250 mg Oral Capsule · Discontinued (replaced prior to planned conception)",
            "Folic Acid 4 mg Oral Tablet · Daily",
        ],
        "allergies": "Phenytoin (Dilantin) — paradoxical worsening of morning myoclonic jerks",
        "baseline_observations": [
            {"loinc": "2951-2", "name": "Sodium [Moles/volume] in Serum or Plasma", "val": 138.0, "unit": "mmol/L", "ref": "135-145", "flag": "N"},
            {"loinc": "2823-3", "name": "Potassium [Moles/volume] in Serum or Plasma", "val": 4.0, "unit": "mmol/L", "ref": "3.5-5.1", "flag": "N"},
            {"loinc": "2160-0", "name": "Creatinine [Mass/volume] in Serum or Plasma", "val": 0.69, "unit": "mg/dL", "ref": "0.6-1.2", "flag": "N"},
            {"loinc": "2345-7", "name": "Glucose [Mass/volume] in Serum or Plasma", "val": 85.0, "unit": "mg/dL", "ref": "70-99", "flag": "N"},
            {"loinc": "718-7", "name": "Hemoglobin [Mass/volume] in Blood", "val": 12.8, "unit": "g/dL", "ref": "12.0-16.0", "flag": "N"},
        ],
        "clinic_encounters": [
            {
                "encounter_id": "ENC-2026-1022",
                "date": "2026-10-22 14:45",
                "category": "office_visit",
                "encounter_type": "Office Visit (CPT 99215)",
                "title": "Epilepsy & Women's Neurology Cross-Taper Follow-Up (JME)",
                "provider": "Dr. David Evans, MD",
                "department": "Comprehensive Epilepsy Clinic · Suite 3A",
                "status": "Signed & Locked",
                "chief_complaint": "Zero morning myoclonic jerks 12 weeks after completing Valproate -> Lamictal + Keppra transition.",
                "vitals": {"BP": "110/68", "HR": "70 bpm", "Temp": "98.3 F", "SpO2": "99%", "Weight": "61.4 kg", "Pain": "0/10"},
                "hpi": "Patient Sophia Alvarez reports complete freedom from morning coffee-cup myoclonus and zero GTC seizures since reaching Lamictal 200 mg BID + Keppra 1000 mg BID. Confirmed 4 mg folic acid adherence.",
                "exam_or_findings": "Neurological exam intact; zero myoclonus on outstretched pronator drift testing.",
                "assessment": "Juvenile Myoclonic Epilepsy stably transitioned off valproate to teratogen-safe dual therapy.",
                "plan": "Maintain Lamictal + Keppra; check monthly baseline lamotrigine level (9.8 ug/mL target) in anticipation of pregnancy clearance monitoring.",
            },
            {
                "encounter_id": "ENC-2026-0914",
                "date": "2026-09-14 09:00",
                "category": "neurodiagnostics",
                "encounter_type": "Ambulatory EEG (CPT 95718)",
                "title": "24-Hour Ambulatory EEG Interpretation — 4–6 Hz Generalized Polyspike-and-Wave",
                "provider": "Dr. David Evans, MD",
                "department": "Clinical Neurophysiology Lab",
                "status": "Signed & Locked",
                "chief_complaint": "Post-valproate taper surveillance EEG for subclinical generalized discharges.",
                "vitals": {"BP": "112/70", "HR": "68 bpm", "Temp": "98.1 F", "SpO2": "99%", "Weight": "61.5 kg", "Pain": "0/10"},
                "hpi": "Home 24-hour ambulatory digital EEG including natural overnight sleep and morning awakening.",
                "exam_or_findings": "Brief 1-second fragments of asymptomatic 4.5 Hz generalized polyspike-and-wave bursts solely on morning awakening; marked >85% suppression vs 2025 baseline; zero clinical myoclonus or absences.",
                "assessment": "Electrophysiologic therapeutic response to Keppra + Lamictal combination.",
                "plan": "No dose increase required; reinforce strict 8-hour sleep hygiene and zero binge alcohol.",
            },
            {
                "encounter_id": "ENC-2026-0710",
                "date": "2026-07-10 10:30",
                "category": "office_visit",
                "encounter_type": "Office Visit (CPT 99214)",
                "title": "Pre-Conception Teratogenicity Counseling & Valproate Cross-Taper Initiation",
                "provider": "Dr. David Evans, MD",
                "department": "Women's Neurology Clinic",
                "status": "Signed & Locked",
                "chief_complaint": "Shared decision-making with Maternal-Fetal Medicine C-CDA to eliminate valproate exposure.",
                "vitals": {"BP": "108/66", "HR": "72 bpm", "Temp": "98.2 F", "SpO2": "99%", "Weight": "62.0 kg", "Pain": "0/10"},
                "hpi": "Counseled extensively on neural tube defects and cognitive teratogenicity risk of valproate vs low pregnancy malformation risk of lamotrigine/levetiracetam.",
                "exam_or_findings": "Non-focal exam.",
                "assessment": "Pre-conception ASM optimization.",
                "plan": "Start Keppra 1000 mg BID, cross-titrate Lamictal slowly per rash precaution schedule, taper valproate over 8 weeks.",
            },
            {
                "encounter_id": "ENC-2026-0518",
                "date": "2026-05-18 15:00",
                "category": "office_visit",
                "encounter_type": "Post-ED Visit (CPT 99214)",
                "title": "Post-ED Generalized Tonic-Clonic Seizure Follow-Up (Sleep Deprivation Trigger)",
                "provider": "Dr. David Evans, MD",
                "department": "Comprehensive Epilepsy Clinic · Suite 3A",
                "status": "Signed & Locked",
                "chief_complaint": "2-minute GTC seizure following graduate finals all-nighter and missed evening dose.",
                "vitals": {"BP": "114/72", "HR": "76 bpm", "Temp": "98.4 F", "SpO2": "99%", "Weight": "62.1 kg", "Pain": "1/10"},
                "hpi": "Mercy ED C-CDA reviewed: normal CT head and electrolytes; mild post-ictal CK 420 U/L.",
                "exam_or_findings": "Small healed lateral tongue bite left edge; otherwise intact.",
                "assessment": "Provoked JME breakthrough GTC from sleep deprivation.",
                "plan": "6-month state driving counseling documented; schedule 3T non-lesional baseline confirmation MRI.",
            },
        ],
    },
    "MRN734901": {
        "id": "pt-1006",
        "mrn": "MRN734901",
        "given": "Robert",
        "family": "Kowalski",
        "gender": "Male",
        "dob": "1954-09-11",
        "phone": "555-013-6209",
        "address_line": "904 Maple Grove Rd",
        "city": "Springfield",
        "state": "IL",
        "postalCode": "62702",
        "default_provider_npi": "9876543210",
        "responsible_provider": "Dr. Sarah Lin, MD",
        "facility": "St. Jude Neurology Clinic",
        "problems": [
            {"code": "G50.0", "name": "Classical right V2/V3 trigeminal neuralgia (lancinating electric shocks)", "status": "Active · MVD Evaluated"},
            {"code": "Q28.3", "name": "Right superior cerebellar artery (SCA) compression of CN V root entry zone", "status": "Active · 3T FIESTA MRI"},
            {"code": "E87.1", "name": "Carbamazepine-associated mild chronic hyponatremia (Na 128 mmol/L)", "status": "Active"},
        ],
        "medications": [
            "Carbamazepine (Tegretol-XR) 400 mg Extended Release Tablet · Twice Daily",
            "Baclofen 10 mg Oral Tablet · Three Times Daily (synergistic trigeminal sodium modulation)",
            "Gabapentin 600 mg Oral Capsule · Three Times Daily",
            "Topiramate 25 mg Oral Tablet · Adjunctive preventative",
            "Sumatriptan 50 mg Oral Tablet · Trialed PRN prior to TN diagnosis (ineffective)",
        ],
        "allergies": "Oxcarbazepine (Trileptal) — severe SIADH hyponatremia (Na 122 mmol/L with confusion)",
        "baseline_observations": [
            {"loinc": "2951-2", "name": "Sodium [Moles/volume] in Serum or Plasma", "val": 128.0, "unit": "mmol/L", "ref": "135-145", "flag": "L"},
            {"loinc": "2823-3", "name": "Potassium [Moles/volume] in Serum or Plasma", "val": 4.3, "unit": "mmol/L", "ref": "3.5-5.1", "flag": "N"},
            {"loinc": "2160-0", "name": "Creatinine [Mass/volume] in Serum or Plasma", "val": 0.98, "unit": "mg/dL", "ref": "0.6-1.2", "flag": "N"},
            {"loinc": "2345-7", "name": "Glucose [Mass/volume] in Serum or Plasma", "val": 102.0, "unit": "mg/dL", "ref": "70-99", "flag": "H"},
            {"loinc": "3432-2", "name": "Carbamazepine [Mass/volume] in Serum or Plasma", "val": 11.4, "unit": "ug/mL", "ref": "4.0-12.0", "flag": "N"},
        ],
        "clinic_encounters": [
            {
                "encounter_id": "ENC-2026-1028",
                "date": "2026-10-28 11:15",
                "category": "office_visit",
                "encounter_type": "Office Visit (CPT 99215)",
                "title": "Cranial Neuralgia Follow-Up & Retrosigmoid MVD Surgical Coordination",
                "provider": "Dr. Sarah Lin, MD",
                "department": "Headache & Facial Pain Clinic",
                "status": "Signed & Locked",
                "chief_complaint": "Breakthrough right maxillary-mandibular electric-shock paroxysms triggered by toothbrushing and cool wind.",
                "vitals": {"BP": "128/78", "HR": "68 bpm", "Temp": "98.0 F", "SpO2": "98%", "Weight": "79.4 kg", "Pain": "7/10 intermittent"},
                "hpi": "Patient Robert Kowalski achieved partial analgesia after diagnostic infraorbital nerve block; carbamazepine level therapeutic at 11.4 ug/mL but capped by mild SIADH hyponatremia (Na 128 mmol/L).",
                "exam_or_findings": "Light touch over right V2 nasolabial fold triggers 5-second paroxysmal wince; corneal reflex intact; masseter strength 5/5 symmetric.",
                "assessment": "Refractory classical right trigeminal neuralgia due to right SCA loop compression on 3T FIESTA MRI.",
                "plan": "Cleared for right retrosigmoid microvascular decompression (MVD) with Skull Base Neurosurgery; institute 1.5L fluid restriction for Na 128 and bridge with baclofen/gabapentin.",
            },
            {
                "encounter_id": "ENC-2026-1002",
                "date": "2026-10-02 15:00",
                "category": "procedure",
                "encounter_type": "Nerve Block (CPT 64400)",
                "title": "Right Infraorbital (V2) & Mental (V3) Trigeminal Diagnostic Nerve Block Note",
                "provider": "Dr. Sarah Lin, MD",
                "department": "Headache Procedure Suite 1C",
                "status": "Signed & Locked",
                "chief_complaint": "Urgent pain bridge for severe V2/V3 lancinating shocks interfering with eating.",
                "vitals": {"BP": "134/82", "HR": "74 bpm", "Temp": "98.1 F", "SpO2": "99%", "Weight": "79.8 kg", "Pain": "9/10 -> 1/10"},
                "hpi": "Verbalized inability to chew soft food for 48 hours without shock-like facial paroxysms.",
                "exam_or_findings": "Intraoral submucosal injection at right infraorbital foramen and mental foramen using 1.5 mL 0.5% bupivacaine + 2 mg dexamethasone after negative aspiration. Immediate V2/V3 hypoesthesia and trigger-zone abolition.",
                "assessment": "Successful peripheral trigeminal branch bridge block.",
                "plan": "Maintain oral hydration/nutrition while scheduling neurosurgery MVD consult.",
            },
            {
                "encounter_id": "ENC-2026-0910",
                "date": "2026-09-10 16:00",
                "category": "triage",
                "encounter_type": "Triage Encounter (CPT 99442)",
                "title": "Electrolyte Alert Triage — Serum Sodium 128 mmol/L Review",
                "provider": "Triage RN / Dr. Sarah Lin, MD",
                "department": "Neurology Critical Result Queue",
                "status": "Signed & Locked",
                "chief_complaint": "Lab monitoring for carbamazepine-induced SIADH.",
                "vitals": {"BP": "126/76", "HR": "66 bpm", "Temp": "98.1 F", "SpO2": "98%", "Weight": "79.5 kg", "Pain": "3/10"},
                "hpi": "Called patient upon receipt of Na 128 mmol/L (down from 134). Patient alert, oriented, denies dizziness or nausea.",
                "exam_or_findings": "Euvolemic clinically by telephone screening.",
                "assessment": "Mild stable carbamazepine SIADH; cap carbamazepine at 400 mg BID.",
                "plan": "Start 1.5 L/day free-water restriction + salt tabs PRN; repeat BMP next week.",
            },
            {
                "encounter_id": "ENC-2026-0722",
                "date": "2026-07-22 10:00",
                "category": "office_visit",
                "encounter_type": "New Consult (CPT 99205)",
                "title": "Initial Cranial Neuralgia Consultation (Post-Dental Extraction Exclusion)",
                "provider": "Dr. Sarah Lin, MD",
                "department": "Headache & Facial Pain Clinic",
                "status": "Signed & Locked",
                "chief_complaint": "6 months of lightning-bolt right cheek/jaw shocks initially misattributed to molars #3–#5.",
                "vitals": {"BP": "130/80", "HR": "70 bpm", "Temp": "98.2 F", "SpO2": "99%", "Weight": "80.0 kg", "Pain": "8/10"},
                "hpi": "Oral surgery C-CDA verified negative odontogenic abscess on CBCT; sumatriptan and prior topiramate ineffective.",
                "exam_or_findings": "Stereotyped 3-second electric V2/V3 paroxysms with refractory period.",
                "assessment": "Classical Trigeminal Neuralgia (G50.0); rule out cerebellopontine angle tumor/MS plaque vs SCA vascular loop.",
                "plan": "Order 3T MRI Brain w/ FIESTA/CISS skull-base protocol + MRA Head/Neck and start Carbamazepine XR.",
            },
        ],
    },
}


def get_patient_clinical_profile(patient: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Resolves a patient dict to its clinical seed profile by MRN, ID, or name."""
    if not patient:
        return None
    mrn = str(patient.get("mrn") or "").strip().upper()
    if mrn in SEED_PATIENTS:
        return SEED_PATIENTS[mrn]
    pid = str(patient.get("id") or "").strip()
    for prof in SEED_PATIENTS.values():
        if pid and prof["id"] == pid:
            return prof
    family = str(patient.get("family") or "").strip().lower()
    given = str(patient.get("given") or "").strip().lower()
    for prof in SEED_PATIENTS.values():
        if family and prof["family"].lower() == family and (not given or prof["given"].lower() == given):
            return prof
    return None


def _build_encounter_fhir_bundle(patient: Dict[str, Any], enc: Dict[str, Any]) -> str:
    """Generates a native FHIR R4 Encounter + DocumentReference Collection Bundle JSON for UI inspection."""
    pid = str(patient.get("id") or "unknown")
    enc_id = enc["encounter_id"]
    iso_date = enc["date"].replace(" ", "T") + ":00Z"
    narrative_summary = (
        f"CC: {enc['chief_complaint']} | HPI: {enc['hpi']} | Exam/Procedure: {enc['exam_or_findings']} "
        f"| Assessment: {enc['assessment']} | Plan: {enc['plan']}"
    )
    bundle = {
        "resourceType": "Bundle",
        "type": "collection",
        "entry": [
            {
                "resource": {
                    "resourceType": "Encounter",
                    "id": enc_id,
                    "status": "finished",
                    "class": {
                        "system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
                        "code": "AMB",
                        "display": "ambulatory",
                    },
                    "type": [{"text": enc["encounter_type"]}],
                    "subject": {"reference": f"Patient/{pid}", "display": patient.get("name", "")},
                    "participant": [{"individual": {"display": enc["provider"]}}],
                    "period": {"start": iso_date, "end": iso_date},
                    "serviceProvider": {"display": enc["department"]},
                    "reasonCode": [{"text": enc["chief_complaint"]}],
                }
            },
            {
                "resource": {
                    "resourceType": "DocumentReference",
                    "id": f"DOCREF-{enc_id}",
                    "status": "current",
                    "docStatus": "final" if "Signed" in enc["status"] or "Cosigned" in enc["status"] else "amended",
                    "type": {
                        "coding": [
                            {"system": "http://loinc.org", "code": "11488-4", "display": enc["encounter_type"]}
                        ],
                        "text": enc["title"],
                    },
                    "subject": {"reference": f"Patient/{pid}"},
                    "date": iso_date,
                    "author": [{"display": enc["provider"]}],
                    "description": narrative_summary,
                    "context": {"encounter": [{"reference": f"Encounter/{enc_id}"}]},
                }
            },
        ],
    }
    return json.dumps(bundle, indent=2)


EXTERNAL_FACILITY_DIRECTORY: Dict[str, Dict[str, str]] = {
    "Regional MS & Neuro-Immunology Center": {"prefix": "RMSC", "oid": "2.16.840.1.113883.3.441.101"},
    "Midwest Advanced Neuro-Imaging": {"prefix": "MANI", "oid": "2.16.840.1.113883.3.441.102"},
    "Illinois Eye & Ear Infirmary": {"prefix": "IEEI", "oid": "2.16.840.1.113883.3.441.103"},
    "Mercy General Hospital ED": {"prefix": "MGH", "oid": "2.16.840.1.113883.3.441.104"},
    "Springfield Internal Medicine Associates": {"prefix": "SIMA", "oid": "2.16.840.1.113883.3.441.105"},
    "Comprehensive Epilepsy Transfer Clinic": {"prefix": "CETC", "oid": "2.16.840.1.113883.3.441.106"},
    "Midwest 3T Neuro-Radiology": {"prefix": "M3TR", "oid": "2.16.840.1.113883.3.441.107"},
    "University Hospital Phase-1 Epilepsy Monitoring Unit": {"prefix": "UHE", "oid": "2.16.840.1.113883.3.441.108"},
    "Prairie Renal & Hypertension Specialists": {"prefix": "PRHS", "oid": "2.16.840.1.113883.3.441.109"},
    "Memorial Medical Center Emergency Department": {"prefix": "MMCE", "oid": "2.16.840.1.113883.3.441.110"},
    "Midwest Headache & Autonomic Institute": {"prefix": "MHAI", "oid": "2.16.840.1.113883.3.441.111"},
    "Heartland Diagnostic Imaging": {"prefix": "HDI", "oid": "2.16.840.1.113883.3.441.112"},
    "Heartland Autonomic Testing Center": {"prefix": "HATC", "oid": "2.16.840.1.113883.3.441.113"},
    "University Medical Center Neuro-Immunology": {"prefix": "UMCN", "oid": "2.16.840.1.113883.3.441.114"},
    "University Hospital Neuroradiology": {"prefix": "UHNR", "oid": "2.16.840.1.113883.3.441.115"},
    "University Medical Center Inpatient Neurology": {"prefix": "UMCI", "oid": "2.16.840.1.113883.3.441.116"},
    "Midwest Urology & Pelvic Health": {"prefix": "MUPH", "oid": "2.16.840.1.113883.3.441.117"},
    "Prairie State Women's Neurology Clinic": {"prefix": "PSWN", "oid": "2.16.840.1.113883.3.441.118"},
    "Springfield Women's & MFM Pavilion": {"prefix": "SWMF", "oid": "2.16.840.1.113883.3.441.119"},
    "Capitol City Facial Pain & Spine Clinic": {"prefix": "CCFP", "oid": "2.16.840.1.113883.3.441.120"},
    "Midwest Cranial Neurosurgery Associates": {"prefix": "MCNA", "oid": "2.16.840.1.113883.3.441.121"},
    "Springfield Oral & Maxillofacial Associates": {"prefix": "SOMA", "oid": "2.16.840.1.113883.3.441.122"},
}

RECONCILED_CHART_ITEMS: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
STORED_CCDA_ENCOUNTERS: Dict[str, List[Dict[str, Any]]] = {}


def reset_reconciliation_state() -> None:
    """Clears in-memory C-CDA reconciliation and stored encounter copies (useful for tests)."""
    RECONCILED_CHART_ITEMS.clear()
    STORED_CCDA_ENCOUNTERS.clear()


def _patient_store_key(patient: Optional[Dict[str, Any]]) -> str:
    if not patient:
        return "UNKNOWN"
    mrn = str(patient.get("mrn") or "").strip().upper()
    if mrn and mrn != "UNASSIGNED":
        return mrn
    return str(patient.get("id") or "UNKNOWN").strip()


def reconcile_ccda_item_to_chart(
    patient: Dict[str, Any],
    item_type: str,
    item_data: Dict[str, Any],
) -> Dict[str, Any]:
    """Accepts and reconciles a discrete C-CDA lab, medication, or problem into the local chart."""
    key = _patient_store_key(patient)
    bucket = RECONCILED_CHART_ITEMS.setdefault(key, {"labs": [], "medications": [], "problems": []})
    record = dict(item_data)

    if item_type == "lab":
        code = str(record.get("code", "")).strip()
        date = str(record.get("date", "")).strip()
        existing = next(
            (x for x in bucket["labs"] if str(x.get("code", "")) == code and str(x.get("date", "")) == date),
            None,
        )
        if existing:
            return existing
        bucket["labs"].append(record)
        return record

    if item_type == "medication":
        name_norm = str(record.get("name", "")).strip().lower()
        existing = next((x for x in bucket["medications"] if str(x.get("name", "")).strip().lower() == name_norm), None)
        if existing:
            return existing
        bucket["medications"].append(record)
        return record

    # problem
    code = str(record.get("code", "")).strip()
    existing = next((x for x in bucket["problems"] if str(x.get("code", "")) == code), None)
    if existing:
        return existing
    bucket["problems"].append(record)
    return record


def get_reconciled_chart_items(patient: Optional[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """Returns accepted/reconciled external C-CDA labs, medications, and problems for the patient."""
    key = _patient_store_key(patient)
    bucket = RECONCILED_CHART_ITEMS.get(key)
    if not bucket:
        return {"labs": [], "medications": [], "problems": []}
    return {
        "labs": list(bucket["labs"]),
        "medications": list(bucket["medications"]),
        "problems": list(bucket["problems"]),
    }


def store_ccda_section_as_encounter(
    patient: Dict[str, Any],
    doc_meta: Dict[str, Any],
    section_title: str,
    section_type: str,
    section_text: str,
    provider_directive: str = "",
) -> Dict[str, Any]:
    """Stores a copy of an external C-CDA section in Clinic Encounters for side-by-side navigation."""
    key = _patient_store_key(patient)
    stored_list = STORED_CCDA_ENCOUNTERS.setdefault(key, [])

    doc_id = str(doc_meta.get("doc_id") or "EXT-CCDA")
    clean_title = section_title.strip() or section_type or "External C-CDA Section"
    existing = next(
        (e for e in stored_list if e.get("source_doc_id") == doc_id and e.get("section_title") == clean_title),
        None,
    )
    if existing:
        return existing

    suffix = doc_id[-3:] if len(doc_id) >= 3 else doc_id
    enc_id = f"HIE-{suffix}-{len(stored_list) + 1}"
    ext_mrn = str(doc_meta.get("external_mrn") or "EXT-UNKNOWN")
    fac_oid = str(doc_meta.get("facility_oid") or "2.16.840.1.113883.3.441")
    facility = str(doc_meta.get("facility") or "External HIE Partner")
    author = str(doc_meta.get("author") or "External Attending")
    dos = str(doc_meta.get("date") or "2026-11-01")
    sec_lower = section_type.lower()
    doc_format = "PDF / C-CDA" if ("radiology" in sec_lower or "imaging" in sec_lower or "procedure" in sec_lower) else "TXT / C-CDA"
    entry = {
        "encounter_id": enc_id,
        "date": f"{dos} (HIE Ingest)",
        "date_of_service": dos,
        "category": "external_ccda",
        "doc_format": doc_format,
        "is_external_ccda": True,
        "external_mrn": ext_mrn,
        "facility_oid": fac_oid,
        "source_doc_id": doc_id,
        "section_title": clean_title,
        "encounter_type": f"HIE C-CDA Section ({section_type})",
        "title": f"{clean_title} ({doc_meta.get('title', 'External C-CDA')})",
        "facility": facility,
        "provider": author,
        "department": f"Ext MRN: {ext_mrn} · OID {fac_oid}",
        "status": "Outside HIE Record",
        "chief_complaint": f"Imported from External C-CDA {doc_id} ({facility}, OID {fac_oid})",
        "vitals": {
            "Origin": "Outside HIE",
            "Ext MRN": ext_mrn,
            "Doc ID": doc_id,
            "Format": doc_format,
        },
        "hpi": section_text,
        "exam_or_findings": f"Extracted C-CDA R2.1 Section: {clean_title} ({section_type}). Full authorized narrative preserved without redaction.",
        "assessment": f"External HIE Record cross-walked via Enterprise MPI to local MRN {patient.get('mrn', '')}.",
        "plan": provider_directive or "Filed in Document & Encounter List for clinical review.",
    }
    stored_list.insert(0, entry)
    return entry


def store_order_result_as_encounter(
    patient: Dict[str, Any],
    order: Dict[str, Any],
) -> Dict[str, Any]:
    """Creates a formal Source Lab / Diagnostic Document in Clinic Encounters linked to an order."""
    key = _patient_store_key(patient)
    stored_list = STORED_CCDA_ENCOUNTERS.setdefault(key, [])

    order_id = str(order.get("order_id") or "ORD-UNKNOWN")
    doc_id = str(order.get("attached_doc_id") or f"DOC-{order_id}")
    existing = next(
        (e for e in stored_list if e.get("encounter_id") == doc_id or e.get("order_id") == order_id),
        None,
    )
    if existing:
        return existing

    order_kind = str(order.get("order_kind") or "lab")
    test_name = str(order.get("test_name") or order.get("test_type") or "Outside Order Result")
    facility = str(order.get("performing_facility") or "External Reference Partner")
    author = str(order.get("performing_provider") or order.get("ordering_provider") or "External Attending")
    dos = str(order.get("fulfilled_at") or order.get("created_at") or "2026-11-22")[:10]
    route = str(order.get("fulfillment_route") or "QIE Query")
    results = order.get("attached_results") or []

    results_lines: List[str] = []
    for r in results:
        label = r.get("label") or r.get("name") or r.get("code") or "Result"
        val = r.get("value", "")
        unit = r.get("unit", "")
        flag = r.get("flag") or "N"
        ref = r.get("reference_range") or ""
        unit_str = f" {unit}" if unit else ""
        ref_str = f", Ref {ref}" if ref else ""
        results_lines.append(f"- {label}: {val}{unit_str} [{flag}{ref_str}]")

    doc_format = "PDF / HL7" if order_kind == "lab" else "PDF / HIE"
    category = "lab_report" if order_kind == "lab" else "external_ccda"
    report_body = str(order.get("attached_report") or f"Result report for {test_name} (Order #{order_id}).")

    entry = {
        "encounter_id": doc_id,
        "order_id": order_id,
        "source_doc_id": doc_id,
        "date": f"{dos} (Order {order_id})",
        "date_of_service": dos,
        "category": category,
        "doc_format": doc_format,
        "is_external_ccda": True,
        "external_mrn": str(order.get("mrn") or patient.get("mrn") or ""),
        "facility_oid": "2.16.840.1.113883.3.441.900",
        "encounter_type": "Outside Lab Report" if order_kind == "lab" else f"Outside {order_kind.title()} Report",
        "title": f"{test_name} — Order #{order_id} Result",
        "facility": facility,
        "provider": author,
        "department": f"Order #{order_id} · {route}",
        "status": "Attached to Order",
        "chief_complaint": f"Result attached to Order #{order_id} ({test_name}) via {route}.",
        "vitals": {
            "Origin": "Outside HIE",
            "Order ID": order_id,
            "Route": route,
            "Format": doc_format,
        },
        "hpi": report_body,
        "exam_or_findings": "\n".join(results_lines) if results_lines else report_body,
        "assessment": f"Attached to Order #{order_id} on Patient/{patient.get('id', '')} (MRN {patient.get('mrn', '')}).",
        "plan": (
            "Discrete lab values synced to Flowsheet / Labs."
            if order_kind == "lab"
            else "Outside diagnostic/consult report filed for clinician review."
        ),
    }
    stored_list.insert(0, entry)
    return entry


def get_baseline_lab_source_encounter(patient: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Returns the baseline Reference Lab Chemistry & Therapeutic Drug Report (PDF) for a patient."""
    if not patient or not (patient.get("id") or "").strip():
        return None
    prof = get_patient_clinical_profile(patient)
    if not prof:
        gender = str(patient.get("gender") or "").strip().lower()
        prof = SEED_PATIENTS["MRN105955"] if gender.startswith("m") else SEED_PATIENTS["MRN298678"]

    pid = str(patient.get("id") or "pt").strip()
    enc_id = f"ENC-LAB-BASE-{pid}"
    mrn = str(patient.get("mrn") or prof.get("mrn") or "")
    attending = prof.get("attending") or "Dr. Marcus Welch, MD"

    return {
        "encounter_id": enc_id,
        "source_doc_id": enc_id,
        "date": "2026-10-18",
        "date_of_service": "2026-10-18",
        "category": "lab_report",
        "doc_format": "PDF",
        "is_external_ccda": True,
        "external_mrn": f"QST-{mrn}",
        "facility_oid": "2.16.840.1.113883.3.441.800",
        "encounter_type": "Reference Lab Chemistry & Therapeutic Drug Report",
        "title": "Reference Lab Chemistry & Therapeutic Drug Report (Baseline)",
        "facility": "Midwest Regional Reference Lab",
        "provider": f"{attending} (Ordering)",
        "department": "Reference Chemistry & TDM",
        "status": "Final Lab Report",
        "chief_complaint": "Source PDF report backing baseline Flowsheet / Labs observations.",
        "vitals": {
            "Origin": "Reference Lab",
            "Doc ID": enc_id,
            "Format": "PDF",
        },
        "hpi": (
            f"Baseline Reference Lab Chemistry, Hematology, and Therapeutic Drug Monitoring report "
            f"for {patient.get('name', 'Patient')} (MRN {mrn})."
        ),
        "exam_or_findings": "All baseline discrete chemistry, renal, and antiepileptic drug levels verified and synced to Flowsheet / Labs.",
        "assessment": f"Source document ({enc_id}) linked to baseline Flowsheet / Labs entries.",
        "plan": "Reference baseline for longitudinal neurology and metabolic trending.",
    }


def get_patient_clinic_encounters(
    patient: Optional[Dict[str, Any]],
    category: str = "all",
) -> List[Dict[str, Any]]:
    """Returns native direct clinic EMR encounters and stored C-CDA section copies for the patient."""
    if not patient or not (patient.get("id") or "").strip():
        return []
    prof = get_patient_clinical_profile(patient)
    if not prof:
        gender = str(patient.get("gender") or "").strip().lower()
        prof = SEED_PATIENTS["MRN105955"] if gender.startswith("m") else SEED_PATIENTS["MRN298678"]

    key = _patient_store_key(patient)
    combined_raw = list(STORED_CCDA_ENCOUNTERS.get(key, [])) + list(prof.get("clinic_encounters", []))
    baseline_lab_doc = get_baseline_lab_source_encounter(patient)
    if baseline_lab_doc:
        combined_raw.append(baseline_lab_doc)

    items: List[Dict[str, Any]] = []
    for raw_enc in combined_raw:
        if category != "all" and raw_enc.get("category") != category:
            continue
        copy_enc = dict(raw_enc)
        if not copy_enc.get("is_external_ccda"):
            copy_enc.setdefault("facility", prof.get("facility", "St. Jude Neurology Clinic"))
            copy_enc.setdefault("date_of_service", str(copy_enc.get("date", ""))[:10])
            copy_enc.setdefault(
                "doc_format",
                "PDF" if copy_enc.get("category") in ("procedure", "neurodiagnostics") else "TXT",
            )
        copy_enc["fhirBundleJson"] = _build_encounter_fhir_bundle(patient, raw_enc)
        items.append(copy_enc)
    return items


def _extra_ccda_docs_for_profile(prof: Dict[str, Any], mrn: str, given: str, family: str) -> List[Dict[str, str]]:
    """Builds patient-specific external HIE C-CDA R2.1 documents (ophthalmology, EMU, ED, nephrology, MFM, MVD)."""
    g_code = "M" if prof["gender"].lower().startswith("m") else "F"
    g_disp = prof["gender"]
    dob = prof["dob"].replace("-", "")
    p_name = f"{given} {family}"

    if prof["mrn"] == "MRN298678":
        return [
            {
                "key": "ophtho_consult",
                "doc_id": "DOC-OPH-20260805-ES3",
                "date": "2026-08-05",
                "title": "Neuro-Ophthalmology Consult & OCT / Pattern-Reversal VEP",
                "facility": "Illinois Eye & Ear Infirmary",
                "author": "Dr. Claire Vance-Sato, MD",
                "loinc_type": "Ophthalmology Consult",
                "label": "External Consult · Illinois Eye & Ear Neuro-Ophthalmology + VEP (DOC-OPH-20260805-ES3)",
                "xml": _build_ccda_xml(
                    "DOC-OPH-20260805-ES3", "Neuro-Ophthalmology Consult: Retrobulbar Optic Neuritis & VEP", "20260805110000",
                    mrn, given, family, g_code, g_disp, dob, "1456789012", "Claire", "Vance-Sato", "11488-4", "Consultation Note",
                    consult_title="Neuro-Ophthalmology & Visual Electrophysiology Note",
                    consult_paragraphs=[
                        f"Patient {p_name} evaluated for right painful eye movement and 20/60 visual acuity OD with severe red-green desaturation.",
                        "Optical coherence tomography (OCT) confirms sectoral temporal retinal nerve fiber layer thinning OD (74 um vs 98 um OS). Pattern-reversal VEP shows prolonged P100 latency at 138 ms OD consistent with demyelinating right retrobulbar optic neuritis.",
                    ],
                    problems=[{"code": "H46.9", "name": "Right retrobulbar optic neuritis"}, {"code": "G35", "name": "Suspected relapsing-remitting MS"}],
                    procedures_title="Visual Evoked Potential (VEP) & OCT Procedures",
                    procedures_paragraphs=["Pattern-Reversal VEP (CPT 95930): P100 latency right eye 138 ms (abnormal, normal < 114 ms); left eye 106 ms (normal)."],
                ),
            },
            {
                "key": "ed_transfer",
                "doc_id": "DOC-ED-20260728-ES4",
                "date": "2026-07-28",
                "title": "Mercy General ED Acute Sensory Flare & IV Solu-Medrol Summary",
                "facility": "Mercy General Hospital ED",
                "author": "Dr. Robert Carter, MD",
                "loinc_type": "ED Encounter Summary",
                "label": "External ED · Mercy General Acute Steroid Loading Summary (DOC-ED-20260728-ES4)",
                "xml": _build_ccda_xml(
                    "DOC-ED-20260728-ES4", "Emergency Department Demyelinating Relapse Transfer Summary", "20260728194500",
                    mrn, given, family, g_code, g_disp, dob, "1987654321", "Robert", "Carter", "34111-5", "Emergency Department Note",
                    consult_title="Emergency Department Clinical Course",
                    consult_paragraphs=[
                        f"Patient {p_name} presented to Mercy General ED with acute right monocular blurring and shock-like cervical Lhermitte paresthesias. Non-contrast CT head ruled out hemorrhage.",
                        "Initiated high-dose IV methylprednisolone (Solu-Medrol 1000 mg IV x 3 days) in consultation with on-call neurology with gradual visual stabilization prior to outpatient neuro-immunology referral.",
                    ],
                    medications=[_med("6902", "Methylprednisolone Sodium Succinate 1000 MG IV Pulse", "completed", "3-day acute optic neuritis pulse")],
                ),
            },
            {
                "key": "pcp_referral",
                "doc_id": "DOC-PCP-20260612-ES5",
                "date": "2026-06-12",
                "title": "Primary Care Longitudinal Migraine & Parethesia Referral CCD",
                "facility": "Springfield Internal Medicine Associates",
                "author": "Dr. Hannah Abbott, MD",
                "loinc_type": "Continuity of Care Document",
                "label": "External PCP · Springfield Internal Medicine Preventative History CCD (DOC-PCP-20260612-ES5)",
                "xml": _build_ccda_xml(
                    "DOC-PCP-20260612-ES5", "Primary Care Neurology Referral CCD", "20260612090000",
                    mrn, given, family, g_code, g_disp, dob, "1357924680", "Hannah", "Abbott", "34133-9", "Summarization of Episode Note",
                    consult_title="Primary Care Referral Rationale",
                    consult_paragraphs=[
                        f"Referring Patient {p_name} for new-onset tingling in feet accompanied by chronic intractable migraine requiring Aimovig, Topiramate, and Sumatriptan.",
                    ],
                    medications=[
                        _med("2044819", "Aimovig 140 MG/ML Subcutaneous Pen Injector", "active", "Migraine prophylaxis"),
                        _med("202446", "Topiramate 50 MG Oral Tablet", "active", "Headache prevention"),
                        _med("313142", "Sumatriptan 100 MG Oral Tablet", "active", "Acute migraine rescue"),
                    ],
                ),
            },
        ]

    if prof["mrn"] == "MRN105955":
        return [
            {
                "key": "emu_discharge",
                "doc_id": "DOC-EMU-20261015-AV3",
                "date": "2026-10-15",
                "title": "University Hospital Phase-1 EMU 72-Hr Video-EEG Discharge Summary",
                "facility": "University Hospital Phase-1 Epilepsy Monitoring Unit",
                "author": "Dr. Victor Menon, MD",
                "loinc_type": "Inpatient EMU Summary",
                "label": "External EMU · 72-Hr Long-Term Video EEG (LTM) Discharge Summary (DOC-EMU-20261015-AV3)",
                "xml": _build_ccda_xml(
                    "DOC-EMU-20261015-AV3", "Inpatient Epilepsy Monitoring Unit Discharge Summary", "20261015160000",
                    mrn, given, family, g_code, g_disp, dob, "1567890123", "Victor", "Menon", "18842-5", "Discharge Summary",
                    consult_title="Phase-1 Video-EEG Telemetry Conclusion",
                    consult_paragraphs=[
                        f"Patient {p_name} completed 72-hour Long-Term Video EEG Monitoring (LTM) in the University EMU. Captured 3 stereotypical focal impaired-awareness seizures localized to left anterior-mesial temporal electrodes F7/T3.",
                    ],
                    procedures_title="EMU Video-EEG Monitoring",
                    procedures_paragraphs=["Long-Term Video EEG Monitoring (LTM): Left mesial temporal ictal onset with post-ictal dysphasia."],
                    labs=[
                        _obs("14830-4", "Levetiracetam (Keppra) Level", "46.8 (Supratherapeutic - pre-renal adjustment)", "ug/mL", "20261015"),
                        _obs("3742-4", "Lamotrigine (Lamictal) Level", "8.4 (Therapeutic)", "ug/mL", "20261015"),
                    ],
                ),
            },
            {
                "key": "nephrology_consult",
                "doc_id": "DOC-NEPH-20260922-AV4",
                "date": "2026-09-22",
                "title": "Prairie Renal Specialists — CKD Stage 3b & Renal ASM Dosing Consult",
                "facility": "Prairie Renal & Hypertension Specialists",
                "author": "Dr. Priya Patel, MD",
                "loinc_type": "Nephrology Consult",
                "label": "External Nephrology · CKD Stage 3b & Hyperkalemia Dosing Consult (DOC-NEPH-20260922-AV4)",
                "xml": _build_ccda_xml(
                    "DOC-NEPH-20260922-AV4", "Nephrology Consult: CKD Stage 3b Renal Pharmacology", "20260922140000",
                    mrn, given, family, g_code, g_disp, dob, "1678901234", "Priya", "Patel", "11488-4", "Consultation Note",
                    consult_title="Nephrology Co-Management Guidance",
                    consult_paragraphs=[
                        f"Patient {p_name} has Stage 3b CKD (Creatinine 1.92 mg/dL, eGFR 41 mL/min) and intermittent hyperkalemia (K+ 5.6 mmol/L).",
                        "Because levetiracetam is 66% renally excreted unchanged, recommend capping Keppra at 750 mg BID and leaning on hepatically cleared lamotrigine. Withhold IV gadolinium contrast for upcoming 3T HARNESS Epilepsy MRI.",
                    ],
                    problems=[{"code": "N18.32", "name": "Chronic kidney disease, stage 3b"}, {"code": "E87.5", "name": "Hyperkalemia"}],
                ),
            },
            {
                "key": "ed_postictal",
                "doc_id": "DOC-ED-20260814-AV5",
                "date": "2026-08-14",
                "title": "Memorial ED Breakthrough Focal Seizure & Post-Ictal Aphasia",
                "facility": "Memorial Medical Center Emergency Department",
                "author": "Dr. James Holloway, MD",
                "loinc_type": "ED Encounter Summary",
                "label": "External ED · Memorial Medical Center Post-Ictal Seizure Note (DOC-ED-20260814-AV5)",
                "xml": _build_ccda_xml(
                    "DOC-ED-20260814-AV5", "ED Breakthrough Complex Partial Seizure Summary", "20260814210000",
                    mrn, given, family, g_code, g_disp, dob, "1789012345", "James", "Holloway", "34111-5", "Emergency Department Note",
                    consult_title="Emergency Department Seizure Evaluation",
                    consult_paragraphs=[
                        f"Patient {p_name} arrived via EMS following witnessed right oral-alimentary automatisms, unresponsiveness, and 15 minutes of post-ictal expressive aphasia. Administered IV lorazepam 2 mg and non-contrast head CT (unremarkable for acute bleed).",
                    ],
                ),
            },
        ]

    if prof["mrn"] == "MRN412088":
        return [
            {
                "key": "neuro_consult",
                "doc_id": "DOC-NEURO-20260908-ML1",
                "date": "2026-09-08",
                "title": "Regional Headache Clinic Preventative Trial & CGRP Intake Note",
                "facility": "Midwest Headache & Autonomic Institute",
                "author": "Dr. Arthur Pendelton, MD",
                "loinc_type": "Headache Consult",
                "label": "External Consult · Chronic Migraine & Preventative Trial Timeline (DOC-NEURO-20260908-ML1)",
                "xml": _build_ccda_xml(
                    "DOC-NEURO-20260908-ML1", "Chronic Migraine Specialist Referral Summary", "20260908103000",
                    mrn, given, family, g_code, g_disp, dob, "1912345678", "Arthur", "Pendelton", "11488-4", "Consultation Note",
                    consult_title="Preventative Medication Chronology",
                    consult_paragraphs=[
                        f"Patient {p_name} (34F) referred for chronic intractable migraine (24 headache days/month) complicated by POTS.",
                        "Failed topiramate 100 mg/day due to cognitive slowing, and propranolol 40 mg BID due to orthostatic syncope. Marked improvement with quarterly PREEMPT Botox 155U paired with Aimovig 140 mg/mL monthly and sumatriptan 100 mg PRN.",
                    ],
                    problems=[{"code": "G43.719", "name": "Chronic migraine without aura, intractable"}, {"code": "G90.A", "name": "Postural orthostatic tachycardia syndrome"}],
                    medications=[
                        _med("2044819", "Aimovig 140 MG/ML Subcutaneous Pen Injector", "active", "CGRP receptor mAb"),
                        _med("859258", "Botox (onabotulinumtoxinA) 155 Units PREEMPT", "active", "Quarterly chemodenervation"),
                        _med("313142", "Sumatriptan 100 MG Oral Tablet", "active", "Acute rescue triptan"),
                        _med("202446", "Topiramate 50 MG Oral Tablet", "completed", "Discontinued: cognitive side effects"),
                        _med("856480", "Propranolol 40 MG Oral Tablet", "completed", "Discontinued: POTS orthostatic hypotension"),
                    ],
                ),
            },
            {
                "key": "brain_mri",
                "doc_id": "DOC-RAD-20260725-ML2",
                "date": "2026-07-25",
                "title": "Neuroradiology Package: MRI Brain, MRA Head/Neck & MRV Head",
                "facility": "Heartland Diagnostic Imaging",
                "author": "Dr. Alan Grant, MD",
                "loinc_type": "Diagnostic Imaging",
                "label": "External Radiology · MRI Brain, MRA Head/Neck & MRV Head (DOC-RAD-20260725-ML2)",
                "xml": _build_ccda_xml(
                    "DOC-RAD-20260725-ML2", "Neuroradiology Migraine Workup: MRI, MRA & MRV", "20260725151500",
                    mrn, given, family, g_code, g_disp, dob, "1223344556", "Alan", "Grant", "18748-4", "Diagnostic Imaging Report",
                    radiology_sections=[
                        {
                            "title": "Radiology Report: MRI Brain",
                            "paragraphs": [f"MRI Brain for Patient {p_name}: Normal parenchyma, ventricles, and pituitary height; zero microvascular white matter hyperintensities or Chiari malformation."],
                        },
                        {
                            "title": "Radiology Report: MRA Head and Neck",
                            "paragraphs": ["MRA Head and Neck: Normal Circle of Willis and cervical carotids; no saccular aneurysm or reversible cerebral vasoconstriction syndrome (RCVS)."],
                        },
                        {
                            "title": "Radiology Report: MRV Head",
                            "paragraphs": ["MRV Head: Patent superior sagittal, straight, and bilateral transverse/sigmoid dural venous sinuses; no cerebral venous thrombosis."],
                        },
                    ],
                ),
            },
            {
                "key": "ed_status_migrainosus",
                "doc_id": "DOC-ED-20260819-ML3",
                "date": "2026-08-19",
                "title": "Mercy General ED 96-Hour Status Migrainosus Summary",
                "facility": "Mercy General Hospital ED",
                "author": "Dr. Robert Carter, MD",
                "loinc_type": "ED Encounter Summary",
                "label": "External ED · Mercy General 96-Hr Status Migrainosus Note (DOC-ED-20260819-ML3)",
                "xml": _build_ccda_xml(
                    "DOC-ED-20260819-ML3", "ED Status Migrainosus Treatment Record", "20260819220000",
                    mrn, given, family, g_code, g_disp, dob, "1987654321", "Robert", "Carter", "34111-5", "Emergency Department Note",
                    consult_title="ED Status Migrainosus Treatment",
                    consult_paragraphs=[
                        f"Patient {p_name} treated in ED for 96-hour intractable hemicranial headache with photophobia and nausea; IV prochlorperazine + diphenhydramine + 1L NS bolus improved pain from 9/10 to 3/10 before outpatient bridge infusion.",
                    ],
                ),
            },
            {
                "key": "autonomic_tilt",
                "doc_id": "DOC-AUT-20260630-ML4",
                "date": "2026-06-30",
                "title": "Heartland Autonomic Lab Head-Up Tilt Table Confirmation (POTS)",
                "facility": "Heartland Autonomic Testing Center",
                "author": "Dr. Elena Foster, MD",
                "loinc_type": "Autonomic Procedure",
                "label": "External Autonomic Lab · Tilt Table Test Confirming POTS (DOC-AUT-20260630-ML4)",
                "xml": _build_ccda_xml(
                    "DOC-AUT-20260630-ML4", "Head-Up Tilt Table Autonomic Report", "20260630133000",
                    mrn, given, family, g_code, g_disp, dob, "1334455667", "Elena", "Foster", "11488-4", "Consultation Note",
                    consult_title="70-Degree Head-Up Tilt Table Findings",
                    consult_paragraphs=[
                        f"Patient {p_name} demonstrated sustained sinus tachycardia from 76 bpm supine to 118 bpm (+42 bpm) during 10-minute 70-degree head-up tilt without orthostatic hypotension, confirming Postural Orthostatic Tachycardia Syndrome (POTS) and explaining beta-blocker intolerance.",
                    ],
                ),
            },
        ]

    if prof["mrn"] == "MRN589210":
        return [
            {
                "key": "neuro_consult",
                "doc_id": "DOC-NEURO-20260818-MT1",
                "date": "2026-08-18",
                "title": "NMOSD AQP4-IgG+ Myelitis Inpatient Consultation & CSF Workup",
                "facility": "University Medical Center Neuro-Immunology",
                "author": "Dr. Evelyn Cole, MD",
                "loinc_type": "Neuro-Immunology Consult",
                "label": "External Consult · NMOSD AQP4-IgG+ Workup & CSF Panel (DOC-NEURO-20260818-MT1)",
                "xml": _build_ccda_xml(
                    "DOC-NEURO-20260818-MT1", "NMOSD Longitudinal Myelitis Specialist Note", "20260818140000",
                    mrn, given, family, g_code, g_disp, dob, "1823456789", "Evelyn", "Cole", "11488-4", "Consultation Note",
                    consult_title="AQP4-IgG+ NMOSD Diagnosis & DMT Selection",
                    consult_paragraphs=[
                        f"Patient {p_name} (58M) developed subacute T4 sensory level and paraparesis. Serum cell-based assay returned strongly positive Aquaporin-4 (AQP4) IgG 1:1000. CSF demonstrated pleocytosis (48 WBC/uL) and elevated protein (94 mg/dL) with ABSENCE of CSF oligoclonal bands, distinguishing NMOSD from MS.",
                        "Historically worsened on Interferon beta-1a prior to serologic re-evaluation; transitioned after 5 PLEX sessions to Ocrevus (ocrelizumab) 300 mg IV anti-CD20 maintenance.",
                    ],
                    problems=[{"code": "G36.0", "name": "Neuromyelitis optica spectrum disorder (NMOSD)"}, {"code": "G37.3", "name": "Longitudinally extensive transverse myelitis C4-T2"}],
                    medications=[
                        _med("1873983", "Ocrevus (ocrelizumab) 300 mg/10 mL IV", "active", "Anti-CD20 relapse prevention in NMOSD"),
                        _med("197381", "Baclofen 20 MG Oral Tablet", "active", "Paraparetic spasticity control"),
                    ],
                    labs=[
                        _obs("18282-4", "Oligoclonal Bands in CSF", "0 bands (Negative - favors NMOSD)", "bands", "20260810"),
                        _obs("18283-2", "IgG Index in CSF", "0.52 (Normal)", "ratio", "20260810"),
                        _obs("24360-0", "Myelin Basic Protein in CSF", "11.4 (Marked cord myelin injury)", "ng/mL", "20260810"),
                        _obs("2841-5", "Total Protein in CSF", "94 (Elevated)", "mg/dL", "20260810"),
                        _obs("26477-0", "White Blood Cells in CSF", "48 (Neutrophilic/lymphocytic pleocytosis)", "/uL", "20260810"),
                    ],
                ),
            },
            {
                "key": "brain_mri",
                "doc_id": "DOC-RAD-20260811-MT2",
                "date": "2026-08-11",
                "title": "Whole-Neuraxis MRI Package (Brain, C-Spine & T-Spine C4–T2 LETM)",
                "facility": "University Hospital Neuroradiology",
                "author": "Dr. Alan Grant, MD",
                "loinc_type": "Diagnostic Imaging",
                "label": "External Radiology · MRI Brain + C-Spine + T-Spine LETM (DOC-RAD-20260811-MT2)",
                "xml": _build_ccda_xml(
                    "DOC-RAD-20260811-MT2", "Neuroradiology: Brain, C-Spine and T-Spine MRI", "20260811110000",
                    mrn, given, family, g_code, g_disp, dob, "1223344556", "Alan", "Grant", "18748-4", "Diagnostic Imaging Report",
                    radiology_sections=[
                        {"title": "Radiology Report: MRI Cervical Spine w/wo Contrast", "paragraphs": [f"MRI Cervical Spine w/wo Contrast for Patient {p_name}: Central gray-matter T2 hyperintense expansile lesion beginning at C4 and extending inferiorly with bright spotty lesions and patchy gadolinium enhancement."]},
                        {"title": "Radiology Report: MRI Thoracic Spine w/wo Contrast", "paragraphs": ["MRI Thoracic Spine w/wo Contrast: Contiguous extension of myelitis through T2 spanning 6 vertebral segments (Longitudinally Extensive Transverse Myelitis, LETM), pathognomonic for NMOSD."]},
                        {"title": "Radiology Report: MRI Brain w/wo Contrast", "paragraphs": ["MRI Brain w/wo Contrast: Faint T2 hyperintensity near area postrema and periaqueductal gray; absence of perpendicular Dawson's fingers."]},
                    ],
                ),
            },
            {
                "key": "inpatient_plex",
                "doc_id": "DOC-HOSP-20260819-MT3",
                "date": "2026-08-19",
                "title": "University Medical Center 5-Session Plasmapheresis (PLEX) Discharge Summary",
                "facility": "University Medical Center Inpatient Neurology",
                "author": "Dr. Thomas Lindholm, MD",
                "loinc_type": "Inpatient Discharge",
                "label": "External Hospital · 5-Session PLEX Acute Myelitis Rescue (DOC-HOSP-20260819-MT3)",
                "xml": _build_ccda_xml(
                    "DOC-HOSP-20260819-MT3", "Inpatient Apheresis & Neurorehabilitation Discharge", "20260819150000",
                    mrn, given, family, g_code, g_disp, dob, "1445566778", "Thomas", "Lindholm", "18842-5", "Discharge Summary",
                    consult_title="Hospital Course: IV Solu-Medrol + PLEX Rescue",
                    consult_paragraphs=[
                        f"Patient {p_name} had incomplete motor recovery after 5g IV methylprednisolone; underwent 5 alternate-day therapeutic plasma exchange (PLEX) sessions via temporary right internal jugular catheter with motor strength recovery from 2/5 to 4/5 prior to discharge.",
                    ],
                ),
            },
            {
                "key": "urology_consult",
                "doc_id": "DOC-URO-20260916-MT4",
                "date": "2026-09-16",
                "title": "Neurourology Urodynamics & Neurogenic Bladder Consult",
                "facility": "Midwest Urology & Pelvic Health",
                "author": "Dr. Gregory Chen, MD",
                "loinc_type": "Urology Consult",
                "label": "External Urology · Urodynamics & Bladder Management Note (DOC-URO-20260916-MT4)",
                "xml": _build_ccda_xml(
                    "DOC-URO-20260916-MT4", "Neurourology Urodynamics Consult", "20260916100000",
                    mrn, given, family, g_code, g_disp, dob, "1556677889", "Gregory", "Chen", "11488-4", "Consultation Note",
                    consult_title="Urodynamic Profile",
                    consult_paragraphs=[
                        f"Patient {p_name} demonstrates detrusor overactivity with mild dyssynergia secondary to C4–T2 myelitis; managed safely with mirabegron 50 mg daily and clean intermittent catheterization q12h (PVR < 100 mL).",
                    ],
                ),
            },
        ]

    if prof["mrn"] == "MRN673419":
        return [
            {
                "key": "neuro_consult",
                "doc_id": "DOC-NEURO-20261020-SA1",
                "date": "2026-10-20",
                "title": "JME Epilepsy Pre-Conception Cross-Taper Consult & ASM Levels",
                "facility": "Prairie State Women's Neurology Clinic",
                "author": "Dr. Raymond Holt, MD",
                "loinc_type": "Epilepsy Consult",
                "label": "External Consult · JME Valproate Washout & ASM Levels (DOC-NEURO-20261020-SA1)",
                "xml": _build_ccda_xml(
                    "DOC-NEURO-20261020-SA1", "Juvenile Myoclonic Epilepsy Consultation", "20261020113000",
                    mrn, given, family, g_code, g_disp, dob, "1734567890", "Raymond", "Holt", "11488-4", "Consultation Note",
                    consult_title="JME Clinical Course & ASM Transition",
                    consult_paragraphs=[
                        f"Patient {p_name} (25F) with classic adolescent-onset Juvenile Myoclonic Epilepsy (morning myoclonic jerks and rare sleep-deprivation GTCs). Last breakthrough GTC occurred 2026-05-12 during university finals.",
                        "Successfully cross-tapered off teratogenic valproate onto therapeutic Lamictal (9.8 ug/mL) + Keppra (24.2 ug/mL) with high-dose folate.",
                    ],
                    problems=[{"code": "G40.B09", "name": "Juvenile myoclonic epilepsy (Janz syndrome)"}],
                    procedures_title="Routine & Ambulatory EEG Summary",
                    procedures_paragraphs=["Routine EEG & Ambulatory EEG: Generalized 4–6 Hz polyspike-and-wave bursts maximal bifrontally with >85% reduction on Lamictal/Keppra."],
                    medications=[
                        _med("199904", "Lamictal (lamotrigine) 200 MG Oral Tablet", "active", "Teratogen-favorable maintenance ASM"),
                        _med("311354", "Keppra (levetiracetam) 1000 MG Oral Tablet", "active", "Myoclonic jerk control"),
                        _med("198332", "Valproic Acid 250 MG Oral Capsule", "completed", "Discontinued for pregnancy safety"),
                    ],
                    labs=[
                        _obs("14830-4", "Levetiracetam (Keppra) Level", "24.2 (Therapeutic)", "ug/mL", "20261018"),
                        _obs("3742-4", "Lamotrigine (Lamictal) Level", "9.8 (Therapeutic)", "ug/mL", "20261018"),
                        _obs("3432-2", "Carbamazepine Level", "< 0.5 (Not on therapy)", "ug/mL", "20261018"),
                    ],
                ),
            },
            {
                "key": "brain_mri",
                "doc_id": "DOC-RAD-20260602-SA2",
                "date": "2026-06-02",
                "title": "Diagnostic 3T Epilepsy-Protocol Brain MRI (Non-Lesional Baseline)",
                "facility": "Midwest 3T Neuro-Radiology",
                "author": "Dr. Alan Grant, MD",
                "loinc_type": "Diagnostic Imaging",
                "label": "External Radiology · 3T HARNESS Epilepsy Brain MRI (DOC-RAD-20260602-SA2)",
                "xml": _build_ccda_xml(
                    "DOC-RAD-20260602-SA2", "3T HARNESS Epilepsy-Protocol Brain MRI", "20260602140000",
                    mrn, given, family, g_code, g_disp, dob, "1223344556", "Alan", "Grant", "18748-4", "Diagnostic Imaging Report",
                    radiology_sections=[{
                        "title": "Radiology Report: MRI Brain Epilepsy Protocol (3T Coronal T2 / FLAIR)",
                        "paragraphs": [
                            f"EXAMINATION: 3-Tesla MRI Brain Epilepsy Protocol (3T Coronal T2 / FLAIR) for Patient {p_name}.",
                            "IMPRESSION: Structurally normal non-lesional brain MRI without hippocampal atrophy, focal cortical dysplasia, or heterotopia, typical for primary generalized Juvenile Myoclonic Epilepsy.",
                        ],
                    }],
                ),
            },
            {
                "key": "obgyn_preconception",
                "doc_id": "DOC-OB-20260705-SA3",
                "date": "2026-07-05",
                "title": "Maternal-Fetal Medicine Pre-Conception Neurology Co-Management Note",
                "facility": "Springfield Women's & MFM Pavilion",
                "author": "Dr. Michelle Park, MD",
                "loinc_type": "MFM Consult",
                "label": "External MFM · Pre-Conception ASM Safety Consultation (DOC-OB-20260705-SA3)",
                "xml": _build_ccda_xml(
                    "DOC-OB-20260705-SA3", "Maternal-Fetal Medicine Pre-Conception Consult", "20260705093000",
                    mrn, given, family, g_code, g_disp, dob, "1667788990", "Michelle", "Park", "11488-4", "Consultation Note",
                    consult_title="Maternal-Fetal Medicine Recommendations",
                    consult_paragraphs=[
                        f"Co-managing Patient {p_name} prior to planned conception. Recommend valproate discontinuation, 4 mg/day folic acid supplementation, and pre-pregnancy baseline lamotrigine/levetiracetam serum levels to guide gestational clearance increases.",
                    ],
                ),
            },
            {
                "key": "ed_gtcs",
                "doc_id": "DOC-ED-20260512-SA4",
                "date": "2026-05-12",
                "title": "Mercy General ED Sleep-Deprivation GTC Seizure Summary",
                "facility": "Mercy General Hospital ED",
                "author": "Dr. Robert Carter, MD",
                "loinc_type": "ED Encounter Summary",
                "label": "External ED · Mercy General GTC Seizure Presentation (DOC-ED-20260512-SA4)",
                "xml": _build_ccda_xml(
                    "DOC-ED-20260512-SA4", "ED Generalized Tonic-Clonic Seizure Note", "20260512081500",
                    mrn, given, family, g_code, g_disp, dob, "1987654321", "Robert", "Carter", "34111-5", "Emergency Department Note",
                    consult_title="ED Course",
                    consult_paragraphs=[
                        f"Patient {p_name} brought in after morning generalized tonic-clonic seizure following missed night sleep; urine beta-hCG negative, BMP normal, rapid return to baseline.",
                    ],
                ),
            },
        ]

    # MRN734901 — Robert Kowalski
    return [
        {
            "key": "neuro_consult",
            "doc_id": "DOC-NEURO-20261014-RK1",
            "date": "2026-10-14",
            "title": "Cranial Neuralgia Consult — Preventative Trials & Carbamazepine Level",
            "facility": "Capitol City Facial Pain & Spine Clinic",
            "author": "Dr. Arthur Pendelton, MD",
            "loinc_type": "Facial Pain Consult",
            "label": "External Consult · Trigeminal Neuralgia & Drug Trial History (DOC-NEURO-20261014-RK1)",
            "xml": _build_ccda_xml(
                "DOC-NEURO-20261014-RK1", "Classical Trigeminal Neuralgia Consultation", "20261014130000",
                mrn, given, family, g_code, g_disp, dob, "1912345678", "Arthur", "Pendelton", "11488-4", "Consultation Note",
                consult_title="Trigeminal Neuralgia Medication Chronology",
                consult_paragraphs=[
                    f"Patient {p_name} (72M) referred for classic right V2/V3 lancinating facial pain refractory to prior sumatriptan and topiramate 25mg.",
                    "Previously developed Na 122 mmol/L SIADH on oxcarbazepine; switched to Tegretol-XR 400mg BID (carbamazepine level 11.4 ug/mL) plus baclofen and gabapentin 600mg TID while coordinating surgical decompression.",
                ],
                problems=[{"code": "G50.0", "name": "Classical trigeminal neuralgia"}, {"code": "E87.1", "name": "Mild carbamazepine hyponatremia"}],
                medications=[
                    _med("860220", "Carbamazepine (Tegretol-XR) 400 MG Extended Release Tablet", "active", "Primary voltage-gated sodium blocker (level 11.4)"),
                    _med("197381", "Baclofen 10 MG Oral Tablet", "active", "Trigeminal adjunctive agent"),
                    _med("202446", "Topiramate 25 MG Oral Tablet", "completed", "Prior trial - minimal efficacy"),
                    _med("313142", "Sumatriptan 50 MG Oral Tablet", "completed", "Ineffective prior to TN diagnosis"),
                ],
                labs=[_obs("3432-2", "Carbamazepine Level", "11.4 (Therapeutic - capped by Na 128)", "ug/mL", "20261010")],
            ),
        },
        {
            "key": "brain_mri",
            "doc_id": "DOC-RAD-20260925-RK2",
            "date": "2026-09-25",
            "title": "3T FIESTA Skull-Base MRI Brain + MRA Head & Neck (Right SCA Loop)",
            "facility": "Midwest 3T Neuro-Radiology",
            "author": "Dr. Alan Grant, MD",
            "loinc_type": "Diagnostic Imaging",
            "label": "External Radiology · 3T FIESTA MRI Brain + MRA Vascular Loop (DOC-RAD-20260925-RK2)",
            "xml": _build_ccda_xml(
                "DOC-RAD-20260925-RK2", "Skull Base 3T FIESTA MRI Brain & MRA Report", "20260925104500",
                mrn, given, family, g_code, g_disp, dob, "1223344556", "Alan", "Grant", "18748-4", "Diagnostic Imaging Report",
                radiology_sections=[
                    {"title": "Radiology Report: MRI Brain", "paragraphs": [f"3T FIESTA/CISS Skull-Base MRI Brain for Patient {p_name}: Ectatic loop of the right superior cerebellar artery (SCA) directly indents and displaces the superomedial root entry zone of the right cisternal trigeminal nerve (CN V). Zero CP angle schwannoma, meningioma, or pontine MS plaque."]},
                    {"title": "Radiology Report: MRA Head and Neck", "paragraphs": ["3D Time-of-Flight MRA Head and Neck: Confirms arterial loop compression by right SCA; no saccular basilar aneurysm or vertebral dissection."]},
                ],
            ),
        },
        {
            "key": "neurosurgery_mvd",
            "doc_id": "DOC-NSG-20261018-RK3",
            "date": "2026-10-18",
            "title": "Skull Base Neurosurgery — Retrosigmoid MVD Surgical Evaluation",
            "facility": "Midwest Cranial Neurosurgery Associates",
            "author": "Dr. Kenneth Vance, MD",
            "loinc_type": "Neurosurgery Consult",
            "label": "External Neurosurgery · Retrosigmoid MVD Candidacy Note (DOC-NSG-20261018-RK3)",
            "xml": _build_ccda_xml(
                "DOC-NSG-20261018-RK3", "Neurosurgery MVD Evaluation Note", "20261018153000",
                mrn, given, family, g_code, g_disp, dob, "1778899001", "Kenneth", "Vance", "11488-4", "Consultation Note",
                consult_title="Microvascular Decompression (MVD) Surgical Plan",
                consult_paragraphs=[
                    f"Evaluated Patient {p_name} and reviewed 3T FIESTA MRI showing clear arterial compression of right CN V root entry zone by the SCA. Cleared for elective right retrosigmoid craniotomy and Teflon felt microvascular decompression once preoperative Na is >= 132 mmol/L.",
                ],
            ),
        },
        {
            "key": "dental_exclusion",
            "doc_id": "DOC-OMS-20260715-RK4",
            "date": "2026-07-15",
            "title": "Oral & Maxillofacial Surgery CBCT Dental Pathology Exclusion",
            "facility": "Springfield Oral & Maxillofacial Associates",
            "author": "Dr. Laura Bennett, DDS, MD",
            "loinc_type": "Dental/OMS Consult",
            "label": "External OMS · CBCT Dental Exclusion Prior to TN Dx (DOC-OMS-20260715-RK4)",
            "xml": _build_ccda_xml(
                "DOC-OMS-20260715-RK4", "OMS Cone-Beam CT Exclusion Note", "20260715140000",
                mrn, given, family, g_code, g_disp, dob, "1889900112", "Laura", "Bennett", "11488-4", "Consultation Note",
                consult_title="Odontogenic Pain Exclusion",
                consult_paragraphs=[
                    f"3D Cone-Beam CT of maxilla and mandible for Patient {p_name} confirms healthy prior endodontic sites #3–#5 with zero periapical abscess or osteitis; facial lancinating pain is non-odontogenic (neuropathic).",
                ],
            ),
        },
    ]


def _bind_static_xml(xml_text: str, patient: Dict[str, Any]) -> str:
    """Rewrites disk C-CDA identifiers only when bound to an unfamiliar ad-hoc patient."""
    import re

    given = (patient.get("given") or "").strip()
    family = (patient.get("family") or "").strip()
    mrn = (patient.get("mrn") or "").strip()
    if not (given and family):
        return xml_text
    updated = xml_text
    if mrn:
        updated = re.sub(
            r'extension="(?:PT-98234|PT-44102|MRN298678|MRN105955)"',
            f'extension="{mrn}"',
            updated,
        )
    updated = re.sub(r"<given>(?:Eleanor|Jonathan|Arthur)</given>", f"<given>{given}</given>", updated)
    updated = re.sub(r"<family>(?:Vance|Meyers|Sterling)</family>", f"<family>{family}</family>", updated)
    updated = re.sub(
        r"Patient (?:Eleanor Vance|Eleanor Sterling|Arthur Vance)",
        f"Patient {given} {family}",
        updated,
    )
    return updated


def _enrich_doc_with_external_identity(
    doc: Dict[str, Any],
    prof: Dict[str, Any],
    idx: int,
) -> Dict[str, Any]:
    """Assigns each external C-CDA document a distinct outside-facility MRN and Assigning Authority OID."""
    facility = doc["facility"]
    dir_entry = EXTERNAL_FACILITY_DIRECTORY.get(
        facility,
        {"prefix": f"HIE{idx}", "oid": f"2.16.840.1.113883.3.441.{200 + idx}"},
    )
    suffix_digits = "".join(ch for ch in prof["mrn"] if ch.isdigit())[-4:] or "1000"
    external_mrn = f"{dir_entry['prefix']}-{int(suffix_digits) + idx * 17}"
    facility_oid = dir_entry["oid"]

    enriched = dict(doc)
    enriched["external_mrn"] = external_mrn
    enriched["facility_oid"] = facility_oid
    enriched["xds_home_community_id"] = f"urn:oid:{facility_oid}"
    enriched["match_confidence"] = "99.8% Deterministic (PDQ Name+DOB+Sex+Telecom)"
    enriched["xml_text"] = re.sub(
        r'(<patientRole>\s*<id\s+root=")[^"]*("\s+extension=")[^"]*(")',
        rf'\g<1>{facility_oid}\g<2>{external_mrn}\g<3>',
        enriched["xml_text"],
        count=1,
    )
    return enriched


def get_patient_ccda_catalog(patient: Dict[str, Any], samples_dir: Path) -> Dict[str, Any]:
    """Queries external HIE documents via patient identifiers & MPI cross-walk for the active chart patient."""
    prof = get_patient_clinical_profile(patient)
    if not prof:
        gender = str(patient.get("gender") or "").strip().lower()
        prof = SEED_PATIENTS["MRN105955"] if gender.startswith("m") else SEED_PATIENTS["MRN298678"]

    given = (patient.get("given") or prof["given"]).strip()
    family = (patient.get("family") or prof["family"]).strip()
    mrn = (patient.get("mrn") or prof["mrn"]).strip()
    is_custom_patient = get_patient_clinical_profile(patient) is None

    documents: List[Dict[str, Any]] = []
    if prof["mrn"] == "MRN298678":
        consult_xml = (samples_dir / "sample_ms_consult_sterling.xml").read_text(encoding="utf-8")
        mri_xml = (samples_dir / "sample_ms_mri_sterling.xml").read_text(encoding="utf-8")
        consult_xml = (
            consult_xml.replace('extension="1234567890"', 'extension="1823456789"')
            .replace("<given>Marcus</given>", "<given>Evelyn</given>")
            .replace("<family>Welch</family>", "<family>Cole</family>")
        )
        if is_custom_patient:
            consult_xml = _bind_static_xml(consult_xml, patient)
            mri_xml = _bind_static_xml(mri_xml, patient)
        documents.extend([
            {
                "key": "neuro_consult",
                "doc_id": "DOC-NEURO-20261001-ES1",
                "date": "2026-10-01",
                "title": "Comprehensive Multiple Sclerosis Consult & CSF Panel",
                "facility": "Regional MS & Neuro-Immunology Center",
                "author": "Dr. Evelyn Cole, MD",
                "loinc_type": "Consult Note + CSF",
                "label": "C-CDA Consult Note Only (sample_ms_consult_sterling.xml)",
                "xml_text": consult_xml,
            },
            {
                "key": "brain_mri",
                "doc_id": "DOC-RAD-20260920-ES2",
                "date": "2026-09-20",
                "title": "MRI Brain, MRI C-Spine & MRA Head/Neck Radiology Package",
                "facility": "Midwest Advanced Neuro-Imaging",
                "author": "Dr. Alan Grant, MD",
                "loinc_type": "Diagnostic Imaging",
                "label": "C-CDA Radiology Report Only (sample_ms_mri_sterling.xml)",
                "xml_text": mri_xml,
            },
        ])
    elif prof["mrn"] == "MRN105955":
        consult_xml = (samples_dir / "sample_epilepsy_consult_vance.xml").read_text(encoding="utf-8")
        mri_xml = (samples_dir / "sample_epilepsy_mri_vance.xml").read_text(encoding="utf-8")
        consult_xml = (
            consult_xml.replace('extension="1122334455"', 'extension="1734567890"')
            .replace("<given>David</given>", "<given>Raymond</given>")
            .replace("<family>Evans</family>", "<family>Holt</family>")
        )
        if is_custom_patient:
            consult_xml = _bind_static_xml(consult_xml, patient)
            mri_xml = _bind_static_xml(mri_xml, patient)
        documents.extend([
            {
                "key": "neuro_consult",
                "doc_id": "DOC-NEURO-20261102-AV1",
                "date": "2026-11-02",
                "title": "Comprehensive Epilepsy Consult, EEG & Renal ASM Levels",
                "facility": "Comprehensive Epilepsy Transfer Clinic",
                "author": "Dr. Raymond Holt, MD",
                "loinc_type": "Consult Note + EEG/ASM",
                "label": "C-CDA Consult Note Only (sample_epilepsy_consult_vance.xml)",
                "xml_text": consult_xml,
            },
            {
                "key": "brain_mri",
                "doc_id": "DOC-RAD-20261029-AV2",
                "date": "2026-10-29",
                "title": "3T HARNESS Epilepsy-Protocol Brain MRI (Non-Contrast)",
                "facility": "Midwest 3T Neuro-Radiology",
                "author": "Dr. Alan Grant, MD",
                "loinc_type": "Diagnostic Imaging",
                "label": "C-CDA Radiology Report Only (sample_epilepsy_mri_vance.xml)",
                "xml_text": mri_xml,
            },
        ])

    for extra in _extra_ccda_docs_for_profile(prof, mrn, given, family):
        documents.append({
            "key": extra["key"],
            "doc_id": extra["doc_id"],
            "date": extra["date"],
            "title": extra["title"],
            "facility": extra["facility"],
            "author": extra["author"],
            "loinc_type": extra["loinc_type"],
            "label": extra["label"],
            "xml_text": extra["xml"],
        })

    enriched_docs = [_enrich_doc_with_external_identity(d, prof, idx) for idx, d in enumerate(documents, start=1)]

    doc_labels: Dict[str, str] = {
        "combined": f"Combined CareEverywhere Package (All {len(enriched_docs)} C-CDA Encounters)",
    }
    for doc_item in enriched_docs:
        doc_labels[doc_item["key"]] = doc_item["label"]

    empi_num = prof["id"].replace("pt-", "")
    mpi_crosswalk = {
        "local_mrn": mrn,
        "local_assigning_authority": "urn:oid:2.16.840.1.113883.19.5.1 (St. Jude Neurology EHR)",
        "empi_id": f"EMPI-900{empi_num}",
        "query_protocol": "IHE PIXv3 / PDQv3 + XDS.b Registry Stored Query (ITI-18)",
        "demographics_matched": f"{given} {family} · DOB {prof['dob']} · {prof['gender']}",
        "external_links": [
            {
                "facility": d["facility"],
                "external_mrn": d["external_mrn"],
                "facility_oid": d["facility_oid"],
            }
            for d in enriched_docs
        ],
    }

    return {
        "default_provider_npi": prof["default_provider_npi"],
        "documents": enriched_docs,
        "doc_labels": doc_labels,
        "mpi_crosswalk": mpi_crosswalk,
    }


def _http_fhir_json(url: str, method: str = "GET", payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    body_bytes = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Accept": "application/fhir+json, application/json"}
    if body_bytes is not None:
        headers["Content-Type"] = "application/fhir+json"
    req = urllib.request.Request(url, data=body_bytes, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=5.0) as resp:
        return json.loads(resp.read().decode("utf-8"))


def ensure_seeded_in_hapi_fhir(base_url: str = "http://127.0.0.1:8082/fhir") -> Dict[str, Any]:
    """Idempotently upserts all 6 seeded neurology patients and baseline observations into HAPI FHIR."""
    base = base_url.rstrip("/")
    patients_seeded = 0
    observations_seeded = 0

    for prof in SEED_PATIENTS.values():
        pid = prof["id"]
        patient_res = {
            "resourceType": "Patient",
            "id": pid,
            "identifier": [
                {
                    "use": "usual",
                    "type": {
                        "coding": [
                            {
                                "system": "http://terminology.hl7.org/CodeSystem/v2-0203",
                                "code": "MR",
                                "display": "Medical Record Number",
                            }
                        ]
                    },
                    "system": "urn:oid:enterprise.hospital.mrn",
                    "value": prof["mrn"],
                }
            ],
            "active": True,
            "name": [{"use": "official", "family": prof["family"], "given": [prof["given"]]}],
            "telecom": [{"system": "phone", "value": prof["phone"], "use": "home"}],
            "gender": prof["gender"].lower(),
            "birthDate": prof["dob"],
            "address": [
                {
                    "use": "home",
                    "line": [prof["address_line"]],
                    "city": prof["city"],
                    "state": prof["state"],
                    "postalCode": prof["postalCode"],
                    "country": "USA",
                }
            ],
        }
        _http_fhir_json(f"{base}/Patient/{pid}", method="PUT", payload=patient_res)
        patients_seeded += 1

        baseline = prof.get("baseline_observations", [])
        if not baseline:
            continue
        for idx, obs_spec in enumerate(baseline, start=1):
            obs_id = f"seed-{pid}-{idx}"
            obs_res = {
                "resourceType": "Observation",
                "id": obs_id,
                "status": "final",
                "category": [
                    {
                        "coding": [
                            {
                                "system": "http://terminology.hl7.org/CodeSystem/observation-category",
                                "code": "laboratory",
                                "display": "Laboratory",
                            }
                        ]
                    }
                ],
                "code": {
                    "coding": [
                        {
                            "system": "http://loinc.org",
                            "code": obs_spec["loinc"],
                            "display": obs_spec["name"],
                        }
                    ],
                    "text": obs_spec["name"],
                },
                "subject": {"reference": f"Patient/{pid}"},
                "effectiveDateTime": "2026-11-18T14:00:00Z",
                "valueQuantity": {
                    "value": obs_spec["val"],
                    "unit": obs_spec["unit"],
                    "system": "http://unitsofmeasure.org",
                    "code": obs_spec["unit"],
                },
                "interpretation": [
                    {
                        "coding": [
                            {
                                "system": "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation",
                                "code": obs_spec["flag"],
                                "display": "Normal" if obs_spec["flag"] == "N" else "Abnormal",
                            }
                        ]
                    }
                ],
                "referenceRange": [{"text": obs_spec["ref"]}],
            }
            _http_fhir_json(f"{base}/Observation/{obs_id}", method="PUT", payload=obs_res)
            observations_seeded += 1

    return {"patients_seeded": patients_seeded, "observations_seeded": observations_seeded}

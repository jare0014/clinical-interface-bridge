"""AthenaPractice Clinical Portal & Mock Health Information Exchange (HIE).

FastAPI application providing an authentic, physician- and staff-friendly clinical interface
(AthenaPractice layout, demographic banner, flowsheet, and HIE audit trail)
connected dynamically to live HAPI FHIR JPA and Mirth Connect MLLP channels.
"""

import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.fhir_client import FHIRClient
from app.hie_simulator import simulator
from app.templates import (
    render_shell,
    render_chart_summary_page,
    render_flowsheet_page,
    render_referrals_page,
    render_audit_page,
    render_engineering_page,
)
from scripts.ccda_parser import CCDADocument, CCDAParser
from scripts.local_vector_indexer import LocalVectorIndexer
from scripts.provider_filter import ProviderFilterEngine

app = FastAPI(
    title="AthenaPractice Clinical Portal & Mock HIE",
    description="Physician and Practice Staff Interface for Clinical Interface Bridge",
    version="1.0.0"
)

fhir_client = FHIRClient(base_url="http://127.0.0.1:8082/fhir")


@app.get("/", response_class=HTMLResponse)
def index():
    return RedirectResponse(url="/chart")


@app.get("/chart", response_class=HTMLResponse)
def chart_summary(patient_id: Optional[str] = None, mrn: Optional[str] = None):
    patients = fhir_client.get_patients(limit=50)
    
    current_patient = None
    if patient_id:
        current_patient = next((p for p in patients if p["id"] == patient_id), None)
        if not current_patient:
            current_patient = fhir_client.get_patient_by_id(patient_id)
    elif mrn:
        current_patient = next((p for p in patients if p["mrn"] == mrn), None)
        if not current_patient:
            current_patient = fhir_client.get_patient_by_mrn(mrn)
    elif patients:
        current_patient = patients[0]

    if not current_patient:
        body = """
        <div class="card-panel" style="text-align:center; padding:50px 20px;">
          <h2 style="color:var(--athena-navy); margin-bottom:8px;">No Patients in Datastore</h2>
          <p style="color:var(--text-muted); max-width:500px; margin:0 auto 20px auto;">
            The HAPI FHIR database does not currently contain any registered patients. You can admit a synthetic patient over MLLP to get started.
          </p>
          <button type="button" class="btn btn-primary" onclick="openModal('modal-admit-patient')">
            + Admit Initial Patient via MLLP (ADT A01)
          </button>
        </div>
        """
        return render_shell("Chart Summary", body, active_nav="chart", patients=[], current_patient=None)

    fulfilled = simulator.check_and_fulfill_due_orders(
        patient_id=current_patient.get("id"),
        mrn=current_patient.get("mrn"),
    )
    if fulfilled:
        time.sleep(0.8)

    observations = fhir_client.get_observations(
        patient_mrn=current_patient.get("mrn"),
        patient_id=current_patient.get("id"),
    )
    pending_orders = simulator.get_pending_orders(
        patient_id=current_patient.get("id"),
        mrn=current_patient.get("mrn"),
    )
    audit_trail = simulator.get_audit_trail()
    
    body = render_chart_summary_page(
        patient=current_patient,
        observations=observations,
        recent_audit=audit_trail,
        pending_orders=pending_orders,
    )
    return render_shell(
        title=f"Chart: {current_patient['name']}",
        body_content=body,
        active_nav="chart",
        patients=patients,
        current_patient=current_patient,
        docs_for_edit_count=len(observations)
    )


@app.get("/chart/flowsheet", response_class=HTMLResponse)
def flowsheet(patient_id: Optional[str] = None, mrn: Optional[str] = None):
    patients = fhir_client.get_patients(limit=50)
    current_patient = None
    if patient_id:
        current_patient = next((p for p in patients if p["id"] == patient_id), None)
        if not current_patient:
            current_patient = fhir_client.get_patient_by_id(patient_id)
    elif mrn:
        current_patient = next((p for p in patients if p["mrn"] == mrn), None)
        if not current_patient:
            current_patient = fhir_client.get_patient_by_mrn(mrn)
    elif patients:
        current_patient = patients[0]

    if current_patient:
        fulfilled = simulator.check_and_fulfill_due_orders(
            patient_id=current_patient.get("id"),
            mrn=current_patient.get("mrn"),
        )
        if fulfilled:
            time.sleep(0.8)
        observations = fhir_client.get_observations(
            patient_mrn=current_patient.get("mrn"),
            patient_id=current_patient.get("id"),
        )
        pending_orders = simulator.get_pending_orders(
            patient_id=current_patient.get("id"),
            mrn=current_patient.get("mrn"),
        )
        display_patient = current_patient
    else:
        observations = fhir_client.get_observations(limit=50)
        pending_orders = []
        display_patient = {
            "id": "",
            "mrn": "UNASSIGNED",
            "name": "No Active Patient Selected",
            "dob": "—",
            "age": "—",
            "gender": "—",
            "phone": "—",
            "address": "—",
        }

    body = render_flowsheet_page(
        patient=display_patient,
        observations=observations,
        pending_orders=pending_orders,
    )
    
    return render_shell(
        title=f"Flowsheet: {display_patient['name']}",
        body_content=body,
        active_nav="flowsheet",
        patients=patients,
        current_patient=current_patient,
        docs_for_edit_count=len(observations)
    )


def _bind_ccda_xml_to_patient(xml_text: str, patient: Dict[str, Any]) -> str:
    """Rewrites synthetic C-CDA header/narrative identifiers to match the active chart patient."""
    given = (patient.get("given") or "").strip()
    family = (patient.get("family") or "").strip()
    mrn = (patient.get("mrn") or "").strip()
    if not (given and family):
        return xml_text
    full_name = f"{given} {family}"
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
        f"Patient {full_name}",
        updated,
    )
    return updated


def _resolve_patient_ccda_paths(patient: Dict[str, Any], samples_dir: Path) -> Dict[str, Any]:
    """Selects patient-specific C-CDA consultation and neuroimaging fixtures."""
    pid = str(patient.get("id") or "").strip()
    mrn = str(patient.get("mrn") or "").strip().upper()
    family = str(patient.get("family") or "").strip().lower()
    gender = str(patient.get("gender") or "").strip().lower()

    if pid == "1002" or mrn == "MRN105955" or family == "vance" or gender.startswith("m"):
        return {
            "consult_path": samples_dir / "sample_epilepsy_consult_vance.xml",
            "mri_path": samples_dir / "sample_epilepsy_mri_vance.xml",
            "default_provider_npi": "1122334455",
            "doc_labels": {
                "combined": "Combined CareEverywhere Package (Epilepsy Consult + 3T Epilepsy Brain MRI)",
                "neuro_consult": "C-CDA Consult Note Only (sample_epilepsy_consult_vance.xml)",
                "brain_mri": "C-CDA Radiology Report Only (sample_epilepsy_mri_vance.xml)",
            },
        }

    return {
        "consult_path": samples_dir / "sample_ms_consult_sterling.xml",
        "mri_path": samples_dir / "sample_ms_mri_sterling.xml",
        "default_provider_npi": "1234567890",
        "doc_labels": {
            "combined": "Combined CareEverywhere Package (MS Consult Note + Brain/C-Spine MRI & MRA)",
            "neuro_consult": "C-CDA Consult Note Only (sample_ms_consult_sterling.xml)",
            "brain_mri": "C-CDA Radiology Report Only (sample_ms_mri_sterling.xml)",
        },
    }


@app.get("/chart/referrals", response_class=HTMLResponse)
def chart_referrals(
    patient_id: Optional[str] = None,
    mrn: Optional[str] = None,
    provider_npi: Optional[str] = None,
    doc_source: str = "combined",
):
    patients = fhir_client.get_patients(limit=50)
    current_patient = None
    if patient_id:
        current_patient = next((p for p in patients if p["id"] == patient_id), None) or fhir_client.get_patient_by_id(patient_id)
    elif mrn:
        current_patient = next((p for p in patients if p["mrn"] == mrn), None) or fhir_client.get_patient_by_mrn(mrn)
    elif patients:
        current_patient = patients[0]

    display_patient = current_patient or {
        "id": "",
        "mrn": "PT-98234",
        "name": "Sterling, Eleanor",
        "given": "Eleanor",
        "family": "Sterling",
        "dob": "1988-04-12",
        "age": "38y",
        "gender": "Female",
        "phone": "555-010-0000",
        "address": "CareEverywhere HIE Gateway",
        "lastUpdated": "",
        "rawJson": "{}",
    }
    observations = (
        fhir_client.get_observations(patient_mrn=current_patient.get("mrn"), patient_id=current_patient.get("id"))
        if current_patient
        else []
    )

    samples_dir = PROJECT_ROOT / "tests" / "samples"
    pkg = _resolve_patient_ccda_paths(display_patient, samples_dir)
    if not provider_npi:
        provider_npi = pkg["default_provider_npi"]
    consult_path = pkg["consult_path"]
    mri_path = pkg["mri_path"]
    parser = CCDAParser()

    docs: List[CCDADocument] = []
    raw_chunks_xml: List[str] = []
    if doc_source in ("combined", "neuro_consult") and consult_path.exists():
        xml_str = _bind_ccda_xml_to_patient(consult_path.read_text(encoding="utf-8"), display_patient)
        raw_chunks_xml.append(xml_str)
        docs.append(parser.parse_string(xml_str))
    if doc_source in ("combined", "brain_mri") and mri_path.exists():
        xml_str = _bind_ccda_xml_to_patient(mri_path.read_text(encoding="utf-8"), display_patient)
        raw_chunks_xml.append(xml_str)
        docs.append(parser.parse_string(xml_str))

    combined_doc = docs[0] if docs else CCDADocument(document_id="EMPTY", title="No C-CDA Samples")
    if len(docs) > 1:
        merged_sections = []
        for d in docs:
            merged_sections.extend(d.sections)
        combined_doc = CCDADocument(
            document_id=docs[0].document_id,
            title=f"{docs[0].title} + Diagnostic Radiology",
            effective_time=docs[0].effective_time,
            patient_id=docs[0].patient_id,
            patient_name=docs[0].patient_name,
            patient_dob=docs[0].patient_dob,
            patient_gender=docs[0].patient_gender,
            author_name=docs[0].author_name,
            sections=merged_sections,
        )

    indexer = LocalVectorIndexer(db_path=":memory:")
    indexer.use_ollama = False
    for d in docs:
        indexer.index_document(d)

    query_map = {
        "1234567890": "relapsing-remitting multiple sclerosis oligoclonal bands CSF MRI contrast DMT ocrelizumab",
        "1122334455": "epilepsy seizure EEG LTM levetiracetam lamotrigine mesial temporal sclerosis MRI",
        "9876543210": "migraine aneurysm MRA Aimovig topiramate sumatriptan propranolol",
    }
    referral_reason = query_map.get(provider_npi, "neurology consultation MRI CSF medications")

    engine = ProviderFilterEngine()
    staging_bundle = engine.stage_previsit_brief(
        provider_npi=provider_npi,
        referral_reason=referral_reason,
        document=combined_doc,
        indexer=indexer,
        top_k=3,
    )

    raw_xml_preview = "\n\n<!-- === NEXT C-CDA R2.1 DOCUMENT === -->\n\n".join(raw_chunks_xml)
    body = render_referrals_page(
        patient=display_patient,
        provider_npi=provider_npi,
        doc_source=doc_source,
        staging_bundle=staging_bundle,
        semantic_chunks=staging_bundle.semantic_chunks,
        raw_xml_preview=raw_xml_preview,
        observations=observations,
        doc_labels=pkg["doc_labels"],
    )
    return render_shell(
        title=f"C-CDA Referrals: {display_patient['name']}",
        body_content=body,
        active_nav="referrals",
        patients=patients,
        current_patient=current_patient,
        docs_for_edit_count=len(docs),
    )


@app.get("/hie/audit", response_class=HTMLResponse)
def hie_audit():
    patients = fhir_client.get_patients(limit=50)
    current_patient = patients[0] if patients else None
    audit_trail = simulator.get_audit_trail(limit=50)
    sample_mrn = current_patient.get("mrn", "MRN105955") if current_patient else "MRN105955"

    body = render_audit_page(audit_trail=audit_trail, sample_mrn=sample_mrn)
    return render_shell(
        title="HIE Transmission Wire Audit",
        body_content=body,
        active_nav="audit",
        patients=patients,
        current_patient=current_patient,
        docs_for_edit_count=len(audit_trail)
    )


@app.get("/engineering", response_class=HTMLResponse)
def engineering():
    health = fhir_client.check_health()
    patients = fhir_client.get_patients(limit=100)
    observations = fhir_client.get_observations(limit=100)
    current_patient = patients[0] if patients else None

    body = render_engineering_page(
        health=health,
        patient_count=len(patients),
        observation_count=len(observations)
    )
    return render_shell(
        title="Engineering Console & Health",
        body_content=body,
        active_nav="engineering",
        patients=patients,
        current_patient=current_patient,
        docs_for_edit_count=len(patients)
    )


@app.post("/api/hie/admit")
def api_admit_patient(
    first_name: str = Form("Eleanor"),
    last_name: str = Form("Sterling"),
    dob: str = Form("19840615"),
    gender: str = Form("F"),
    phone: str = Form("555-019-8822"),
    address: str = Form("1042 Medical Parkway^^Springfield^IL^62704^USA")
):
    """Generates and transmits an ADT A01 message over MLLP to Port 6661."""
    tx = simulator.transmit_adt_admission(
        first_name=first_name,
        last_name=last_name,
        dob=dob,
        gender=gender,
        phone=phone,
        address=address
    )
    # Brief yield for Mirth -> HAPI async HTTP commit
    time.sleep(1.0)
    
    new_patient = fhir_client.get_patient_by_mrn(tx["mrn"])
    redirect_target = f"/chart?patient_id={new_patient['id']}" if new_patient else "/chart"
    return RedirectResponse(url=redirect_target, status_code=303)


@app.post("/api/hie/lab")
def api_transmit_lab(
    patient_id: str = Form(""),
    mrn: str = Form(""),
    test_type: str = Form("bmp_renal_hyperkalemia"),
    fulfillment_mode: str = Form("delayed_8s"),
    ordering_provider: str = Form("1234567890^Welch^Marcus^MD"),
    order_priority: str = Form("STAT"),
    icd10_reason: str = Form("N17.9 / E87.5^Renal & Electrolyte Monitoring"),
    custom_k_val: str = Form(""),
    custom_cr_val: str = Form(""),
    custom_na_val: str = Form(""),
    custom_glu_val: str = Form(""),
):
    """Places a CPOE lab order (queued with turnaround delay/manual pull or immediate LIS return)."""
    patient_id = patient_id.strip()
    mrn = mrn.strip()
    if not patient_id and not mrn:
        return RedirectResponse(url="/chart", status_code=303)

    patient = fhir_client.get_patient_by_id(patient_id) if patient_id else None
    if not mrn and patient:
        mrn = (patient.get("mrn") or "").strip()
    if not mrn or mrn == "UNASSIGNED":
        return RedirectResponse(url="/chart", status_code=303)

    first_name = patient.get("given", "Patient") if patient else "Patient"
    last_name = patient.get("family", "Record") if patient else "Record"

    custom_analytes: Dict[str, str] = {}
    if custom_k_val.strip():
        custom_analytes["2823-3"] = custom_k_val.strip()
    if custom_cr_val.strip():
        custom_analytes["2160-0"] = custom_cr_val.strip()
    if custom_na_val.strip():
        custom_analytes["2951-2"] = custom_na_val.strip()
    if custom_glu_val.strip():
        custom_analytes["2345-7"] = custom_glu_val.strip()

    if fulfillment_mode in ("delayed_8s", "manual_only"):
        delay_seconds = 8 if fulfillment_mode == "delayed_8s" else 0
        simulator.create_pending_lab_order(
            patient_id=patient_id,
            mrn=mrn,
            first_name=first_name,
            last_name=last_name,
            test_type=test_type,
            custom_analytes=custom_analytes or None,
            order_priority=order_priority,
            ordering_provider=ordering_provider,
            icd10_reason=icd10_reason,
            delay_seconds=delay_seconds,
        )
    else:
        simulator.transmit_lab_result(
            mrn=mrn,
            first_name=first_name,
            last_name=last_name,
            test_type=test_type,
            custom_analytes=custom_analytes or None,
            order_priority=order_priority,
            ordering_provider=ordering_provider,
            icd10_reason=icd10_reason,
        )
        time.sleep(1.0)

    target_url = f"/chart/flowsheet?patient_id={patient_id}" if patient_id else f"/chart/flowsheet?mrn={mrn}"
    return RedirectResponse(url=target_url, status_code=303)


@app.post("/api/hie/orders/{order_id}/fulfill")
def api_fulfill_pending_order(order_id: str, patient_id: str = Form("")):
    """Manually pulls/triggers Reference Lab ORU^R01 fulfillment over MLLP Port 6662."""
    tx = simulator.fulfill_pending_order(order_id)
    if tx:
        time.sleep(1.0)
    target_url = f"/chart/flowsheet?patient_id={patient_id}" if patient_id.strip() else "/chart/flowsheet"
    return RedirectResponse(url=target_url, status_code=303)


@app.get("/api/hie/orders/poll")
def api_poll_pending_orders(patient_id: Optional[str] = None, mrn: Optional[str] = None):
    """Auto-fulfills any due LIS orders and reports remaining queue count to the browser poller."""
    fulfilled = simulator.check_and_fulfill_due_orders(patient_id=patient_id, mrn=mrn)
    if fulfilled:
        time.sleep(1.0)
    pending = simulator.get_pending_orders(patient_id=patient_id, mrn=mrn)
    return {"pendingCount": len(pending), "justFulfilledCount": len(fulfilled)}


@app.post("/api/hie/raw")
def api_transmit_raw_hl7(
    mllp_port: int = Form(6662),
    raw_er7: str = Form(""),
):
    """Transmits a user-authored raw HL7 v2.5.1 ER7 message over MLLP from the HIE workbench."""
    if raw_er7.strip():
        simulator.transmit_raw_hl7(port=mllp_port, raw_er7=raw_er7, event_label="EXTERNAL_LIS_RAW")
        time.sleep(0.8)
    return RedirectResponse(url="/hie/audit", status_code=303)


@app.get("/api/health")
def api_health():
    return {
        "status": "healthy",
        "fhir": fhir_client.check_health(),
        "auditLogCount": len(simulator.get_audit_trail())
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.portal:app", host="0.0.0.0", port=8086, reload=False)

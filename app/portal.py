"""AthenaPractice Clinical Portal & Mock Health Information Exchange (HIE).

FastAPI application providing an authentic, physician- and staff-friendly clinical interface
(AthenaPractice layout, demographic banner, flowsheet, and HIE audit trail)
connected dynamically to live HAPI FHIR JPA and Mirth Connect MLLP channels.
"""

import os
import re
import sys
import time
import urllib.parse
from urllib.parse import quote_plus
from datetime import datetime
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

from app.clinical_seed_data import (
    SEED_PATIENTS,
    ensure_seeded_in_hapi_fhir,
    get_patient_ccda_catalog,
    get_patient_clinic_encounters,
    get_patient_clinical_profile,
    get_reconciled_chart_items,
    reconcile_ccda_item_to_chart,
    store_ccda_section_as_encounter,
    store_order_result_as_encounter,
)
from app.fhir_client import FHIRClient
from app.hie_simulator import simulator
from app.roi_service import roi_service
from app.scheduling_workflow import scheduling_service, two_business_days_after
from app.templates import (
    render_shell,
    render_chart_summary_page,
    render_encounters_page,
    render_flowsheet_page,
    render_orders_page,
    render_referrals_page,
    render_scheduling_page,
    render_roi_page,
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


def _enrich_patient_context(patient: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Attaches seeded responsible provider, clinic facility, and clinical metadata to patient records."""
    if not patient:
        return None
    enriched = dict(patient)
    prof = get_patient_clinical_profile(enriched)
    if prof:
        enriched.setdefault("responsible_provider", prof["responsible_provider"])
        enriched.setdefault("facility", prof["facility"])
    return enriched


def _resolve_active_patient(
    patients: List[Dict[str, Any]],
    patient_id: Optional[str] = None,
    mrn: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    current_patient = None
    if patient_id:
        current_patient = next((p for p in patients if p["id"] == patient_id), None) or fhir_client.get_patient_by_id(patient_id)
    elif mrn:
        current_patient = next((p for p in patients if p["mrn"] == mrn), None) or fhir_client.get_patient_by_mrn(mrn)
    elif patients:
        current_patient = patients[0]
    return _enrich_patient_context(current_patient)


@app.get("/", response_class=HTMLResponse)
def index():
    return RedirectResponse(url="/chart")


@app.get("/chart", response_class=HTMLResponse)
def chart_summary(patient_id: Optional[str] = None, mrn: Optional[str] = None):
    patients = fhir_client.get_patients(limit=50)
    current_patient = _resolve_active_patient(patients, patient_id=patient_id, mrn=mrn)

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
        docs_for_edit_count=len(observations),
    )


@app.get("/chart/encounters", response_class=HTMLResponse)
def clinic_encounters(
    patient_id: Optional[str] = None,
    mrn: Optional[str] = None,
    encounter_id: Optional[str] = None,
    category: str = "all",
):
    patients = fhir_client.get_patients(limit=50)
    current_patient = _resolve_active_patient(patients, patient_id=patient_id, mrn=mrn)
    display_patient = current_patient or _enrich_patient_context({
        "id": "1000",
        "mrn": "MRN298678",
        "name": "Sterling, Eleanor",
        "given": "Eleanor",
        "family": "Sterling",
        "dob": "1984-06-15",
        "age": "42y",
        "gender": "Female",
        "phone": "555-019-8822",
        "address": "1042 Medical Parkway, Springfield, IL 62704",
        "lastUpdated": "",
        "rawJson": "{}",
    })

    observations = (
        fhir_client.get_observations(patient_mrn=current_patient.get("mrn"), patient_id=current_patient.get("id"))
        if current_patient
        else []
    )
    all_encounters = get_patient_clinic_encounters(display_patient, category="all")
    encounters = get_patient_clinic_encounters(display_patient, category=category)

    selected_encounter = None
    if encounter_id:
        selected_encounter = next((e for e in encounters if e["encounter_id"] == encounter_id), None)
        if not selected_encounter:
            selected_encounter = next((e for e in all_encounters if e["encounter_id"] == encounter_id), None)
    if not selected_encounter and encounters:
        selected_encounter = encounters[0]

    body = render_encounters_page(
        patient=display_patient,
        encounters=encounters,
        selected_encounter=selected_encounter,
        category=category,
        observations=observations,
        total_encounter_count=len(all_encounters),
    )
    return render_shell(
        title=f"Clinic Encounters: {display_patient['name']}",
        body_content=body,
        active_nav="encounters",
        patients=patients,
        current_patient=current_patient,
        docs_for_edit_count=len(all_encounters),
    )


@app.get("/chart/flowsheet", response_class=HTMLResponse)
def flowsheet(patient_id: Optional[str] = None, mrn: Optional[str] = None):
    patients = fhir_client.get_patients(limit=50)
    current_patient = _resolve_active_patient(patients, patient_id=patient_id, mrn=mrn)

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
        docs_for_edit_count=len(observations),
    )


@app.get("/chart/orders", response_class=HTMLResponse)
def chart_orders(
    patient_id: Optional[str] = None,
    mrn: Optional[str] = None,
    flash: Optional[str] = None,
):
    patients = fhir_client.get_patients(limit=50)
    current_patient = _resolve_active_patient(patients, patient_id=patient_id, mrn=mrn)

    if current_patient:
        display_patient = _enrich_patient_context(current_patient)
        pid = display_patient["id"]
        pmrn = display_patient["mrn"]
        fulfilled = simulator.check_and_fulfill_due_orders(patient_id=pid, mrn=pmrn)
        for tx in fulfilled:
            if tx.get("completed_order"):
                store_order_result_as_encounter(display_patient, tx["completed_order"])
        if fulfilled:
            time.sleep(0.8)
        observations = fhir_client.get_observations(patient_id=pid, limit=50)
        pending_orders = simulator.get_pending_orders(patient_id=pid, mrn=pmrn)
        completed_orders = simulator.get_completed_orders(patient_id=pid, mrn=pmrn)
    else:
        observations = []
        pending_orders = []
        completed_orders = []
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

    body = render_orders_page(
        patient=display_patient,
        pending_orders=pending_orders,
        completed_orders=completed_orders,
        observations=observations,
        flash_msg=flash,
    )
    return render_shell(
        title=f"Orders & Pending Results: {display_patient['name']}",
        body_content=body,
        active_nav="orders",
        patients=patients,
        current_patient=current_patient,
        docs_for_edit_count=len(pending_orders) + len(completed_orders),
    )


def _run_ccda_staging_pipeline(
    display_patient: Dict[str, Any],
    provider_npi: Optional[str],
    doc_source: str,
) -> Dict[str, Any]:
    """Queries external HIE C-CDA documents, parses sections, and runs ProviderFilterEngine."""
    samples_dir = PROJECT_ROOT / "tests" / "samples"
    pkg = get_patient_ccda_catalog(display_patient, samples_dir)
    resolved_npi = provider_npi or pkg["default_provider_npi"]
    parser = CCDAParser()

    all_docs = pkg["documents"]
    if doc_source == "combined":
        selected_items = all_docs
    else:
        matched = [d for d in all_docs if d["key"] == doc_source]
        selected_items = matched or all_docs[:1]

    docs: List[CCDADocument] = []
    raw_chunks_xml: List[str] = []
    parsed_sections: List[Dict[str, Any]] = []
    for item in selected_items:
        xml_str = item["xml_text"]
        raw_chunks_xml.append(xml_str)
        parsed_doc = parser.parse_string(xml_str)
        docs.append(parsed_doc)
        for sec in parsed_doc.sections:
            if not (sec.text_content or "").strip():
                continue
            parsed_sections.append({
                "doc_id": item["doc_id"],
                "doc_key": item["key"],
                "doc_title": item["title"],
                "facility": item["facility"],
                "external_mrn": item["external_mrn"],
                "facility_oid": item["facility_oid"],
                "author": item["author"],
                "date": item["date"],
                "section_title": sec.title or sec.section_type,
                "section_type": sec.section_type,
                "text_content": sec.text_content,
            })

    combined_doc = docs[0] if docs else CCDADocument(document_id="EMPTY", title="No C-CDA Samples")
    if len(docs) > 1:
        merged_sections = []
        for d in docs:
            merged_sections.extend(d.sections)
        combined_doc = CCDADocument(
            document_id=docs[0].document_id,
            title=f"{docs[0].title} (+{len(docs) - 1} External C-CDA Docs)",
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
        "1234567890": "relapsing-remitting multiple sclerosis NMOSD AQP4 oligoclonal bands CSF MRI contrast DMT ocrelizumab",
        "1122334455": "epilepsy seizure EEG LTM levetiracetam lamotrigine mesial temporal sclerosis MRI",
        "9876543210": "migraine trigeminal neuralgia aneurysm MRA Aimovig topiramate carbamazepine sumatriptan propranolol",
    }
    referral_reason = query_map.get(resolved_npi, "neurology consultation MRI CSF medications")

    engine = ProviderFilterEngine()
    staging_bundle = engine.stage_previsit_brief(
        provider_npi=resolved_npi,
        referral_reason=referral_reason,
        document=combined_doc,
        indexer=indexer,
        top_k=3,
    )
    return {
        "pkg": pkg,
        "provider_npi": resolved_npi,
        "docs": docs,
        "parsed_sections": parsed_sections,
        "staging_bundle": staging_bundle,
        "raw_xml_preview": "\n\n<!-- === NEXT C-CDA R2.1 DOCUMENT === -->\n\n".join(raw_chunks_xml),
    }


def _log_hie_portal_event(
    event_type: str,
    patient: Dict[str, Any],
    summary_wire: str,
    ack_msg: str,
    mllp_port: int = 8443,
    storage_target: str = "LOCAL_CHART_RECONCILED",
) -> None:
    """Records HIE XDS.b query, C-CDA reconciliation, or section storage into Wire Audit log."""
    entry = {
        "id": f"TX-{event_type[:6]}-{int(time.time() * 1000) % 1000000}",
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "eventType": event_type,
        "patientName": str(patient.get("name", "Unknown")),
        "mrn": str(patient.get("mrn", "")),
        "mllpPort": mllp_port,
        "latencyMs": 14.2,
        "success": True,
        "sourceSystem": "CareEverywhere HIE Gateway (PIX/PDQ + XDS.b)",
        "rawEr7": summary_wire,
        "rawAck": ack_msg,
        "security": "AUTHORIZED_HIE_PHI_LOOPBACK",
        "storageTarget": storage_target,
    }
    simulator.audit_log.insert(0, entry)


@app.get("/chart/referrals", response_class=HTMLResponse)
def chart_referrals(
    patient_id: Optional[str] = None,
    mrn: Optional[str] = None,
    provider_npi: Optional[str] = None,
    doc_source: str = "combined",
    flash: Optional[str] = None,
):
    patients = fhir_client.get_patients(limit=50)
    current_patient = _resolve_active_patient(patients, patient_id=patient_id, mrn=mrn)

    display_patient = current_patient or _enrich_patient_context({
        "id": "",
        "mrn": "MRN298678",
        "name": "Sterling, Eleanor",
        "given": "Eleanor",
        "family": "Sterling",
        "dob": "1984-06-15",
        "age": "42y",
        "gender": "Female",
        "phone": "555-019-8822",
        "address": "1042 Medical Parkway, Springfield, IL 62704",
        "lastUpdated": "",
        "rawJson": "{}",
    })
    observations = (
        fhir_client.get_observations(patient_mrn=current_patient.get("mrn"), patient_id=current_patient.get("id"))
        if current_patient
        else []
    )

    staged = _run_ccda_staging_pipeline(display_patient, provider_npi, doc_source)
    pkg = staged["pkg"]
    resolved_npi = staged["provider_npi"]
    staging_bundle = staged["staging_bundle"]

    body = render_referrals_page(
        patient=display_patient,
        provider_npi=resolved_npi,
        doc_source=doc_source,
        staging_bundle=staging_bundle,
        semantic_chunks=staging_bundle.semantic_chunks,
        raw_xml_preview=staged["raw_xml_preview"],
        observations=observations,
        doc_labels=pkg["doc_labels"],
        ccda_catalog=pkg["documents"],
        mpi_crosswalk=pkg["mpi_crosswalk"],
        parsed_sections=staged["parsed_sections"],
        reconciled_items=get_reconciled_chart_items(display_patient),
        stored_ccda_encounters=get_patient_clinic_encounters(display_patient, category="external_ccda"),
        flash_msg=flash,
    )
    return render_shell(
        title=f"C-CDA Referrals: {display_patient['name']}",
        body_content=body,
        active_nav="scheduling",
        patients=patients,
        current_patient=current_patient,
        docs_for_edit_count=len(staged["docs"]),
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
    fulfillment_mode: str = Form("manual_only"),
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
        order_rec = simulator.create_pending_lab_order(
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
        msg = quote_plus(f"Placed CPOE Order {order_rec['order_id']} ({order_rec['panel_name']}) — awaiting outside result.")
        target_url = (
            f"/chart/orders?patient_id={patient_id}&flash={msg}"
            if patient_id
            else f"/chart/orders?mrn={mrn}&flash={msg}"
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
def api_fulfill_pending_order(
    order_id: str,
    patient_id: str = Form(""),
    next_url: str = Form(""),
):
    """Queries QIE for a pending order's result, attaches it to the order, files a Source Document, and syncs Flowsheet."""
    tx = simulator.fulfill_pending_order(order_id, route="QIE Query -> Attached Result")
    completed = tx.get("completed_order") if tx else None
    if completed:
        pat = fhir_client.get_patient_by_id(patient_id.strip()) if patient_id.strip() else None
        if not pat and completed.get("mrn"):
            pat = _resolve_active_patient(fhir_client.get_patients(limit=50), mrn=completed["mrn"])
        if pat:
            store_order_result_as_encounter(_enrich_patient_context(pat), completed)
        time.sleep(0.8)
    if next_url.strip():
        target_url = next_url.strip()
    else:
        msg = quote_plus(f"Attached QIE result & created Source Document DOC-{order_id} for Order {order_id}.")
        target_url = (
            f"/chart/orders?patient_id={patient_id}&flash={msg}"
            if patient_id.strip()
            else f"/chart/orders?flash={msg}"
        )
    return RedirectResponse(url=target_url, status_code=303)


@app.get("/api/hie/orders/poll")
def api_poll_pending_orders(patient_id: Optional[str] = None, mrn: Optional[str] = None):
    """Auto-fulfills any due LIS orders and reports remaining queue count to the browser poller."""
    fulfilled = simulator.check_and_fulfill_due_orders(patient_id=patient_id, mrn=mrn)
    if fulfilled:
        pat = fhir_client.get_patient_by_id(patient_id) if patient_id else None
        if not pat and mrn:
            pat = _resolve_active_patient(fhir_client.get_patients(limit=50), mrn=mrn)
        for tx in fulfilled:
            if pat and tx.get("completed_order"):
                store_order_result_as_encounter(_enrich_patient_context(pat), tx["completed_order"])
        time.sleep(0.8)
    pending = simulator.get_pending_orders(patient_id=patient_id, mrn=mrn)
    return {"pendingCount": len(pending), "justFulfilledCount": len(fulfilled)}


@app.post("/api/hie/xds/query")
def api_xds_query(
    patient_id: str = Form(""),
    mrn: str = Form(""),
    provider_npi: str = Form(""),
    doc_source: str = Form("combined"),
):
    """Executes an IHE PIX/PDQ + XDS.b ITI-18 document registry query using patient identifiers."""
    patients = fhir_client.get_patients(limit=50)
    current_patient = _resolve_active_patient(patients, patient_id=patient_id or None, mrn=mrn or None)
    display_patient = current_patient or _enrich_patient_context({
        "id": patient_id,
        "mrn": mrn or "MRN298678",
        "name": "Sterling, Eleanor",
        "given": "Eleanor",
        "family": "Sterling",
        "gender": "Female",
    })
    pkg = get_patient_ccda_catalog(display_patient, PROJECT_ROOT / "tests" / "samples")
    cw = pkg["mpi_crosswalk"]
    resolved_npi = provider_npi or pkg["default_provider_npi"]
    _log_hie_portal_event(
        event_type="XDS_ITI18_QUERY",
        patient=display_patient,
        summary_wire=(
            f"PIXv3/PDQv3 Cross-Walk Local={cw['local_mrn']} -> {cw['empi_id']}\n"
            f"Matched {len(pkg['documents'])} External C-CDA R2.1 Manifests: "
            + ", ".join(f"{l['facility']}[{l['external_mrn']}]" for l in cw["external_links"])
        ),
        ack_msg=f"ITI-18 Registry Query OK · {len(pkg['documents'])} XDSDocumentEntry objects returned",
        storage_target="HIE_XDS_MANIFEST",
    )
    flash = urllib.parse.quote_plus(
        f"Queried Regional HIE Registry (PIX/PDQ + XDS.b ITI-18): Matched {cw['empi_id']} across {len(pkg['documents'])} external facility records."
    )
    pid_q = urllib.parse.quote_plus(str(display_patient.get("id", patient_id)))
    return RedirectResponse(
        url=f"/chart/referrals?patient_id={pid_q}&provider_npi={resolved_npi}&doc_source={doc_source}&flash={flash}",
        status_code=303,
    )


@app.post("/api/hie/ccda/reconcile")
def api_reconcile_ccda(
    patient_id: str = Form(""),
    mrn: str = Form(""),
    provider_npi: str = Form(""),
    doc_source: str = Form("combined"),
    reconcile_type: str = Form("lab"),
    code: str = Form(""),
    name: str = Form(""),
    value: str = Form(""),
    unit: str = Form(""),
    date: str = Form(""),
    matched_class: str = Form(""),
    source_doc_id: str = Form(""),
    source_facility: str = Form("External HIE"),
    external_mrn: str = Form(""),
):
    """Accepts and reconciles C-CDA labs or medications from the HIE parser into the local patient chart."""
    patients = fhir_client.get_patients(limit=50)
    current_patient = _resolve_active_patient(patients, patient_id=patient_id or None, mrn=mrn or None)
    display_patient = current_patient or _enrich_patient_context({
        "id": patient_id,
        "mrn": mrn or "MRN298678",
        "name": "Sterling, Eleanor",
        "given": "Eleanor",
        "family": "Sterling",
        "gender": "Female",
    })
    staged = _run_ccda_staging_pipeline(display_patient, provider_npi or None, doc_source)
    resolved_npi = staged["provider_npi"]
    bundle = staged["staging_bundle"]

    count = 0
    if reconcile_type == "lab":
        reconcile_ccda_item_to_chart(
            display_patient,
            "lab",
            {
                "code": code,
                "name": name,
                "value": value,
                "unit": unit,
                "date": date,
                "source_doc_id": source_doc_id,
                "source_facility": source_facility,
                "external_mrn": external_mrn,
            },
        )
        count = 1
        flash_text = f"Accepted & reconciled {name} ({code}) into local Clinical Flowsheet."
    elif reconcile_type == "med":
        reconcile_ccda_item_to_chart(
            display_patient,
            "medication",
            {
                "name": name,
                "status": value or "Active",
                "matched_class": matched_class,
                "source_doc_id": source_doc_id,
                "source_facility": source_facility,
            },
        )
        count = 1
        flash_text = f"Accepted & reconciled {name} into Active Medications."
    elif reconcile_type in ("all_labs", "all_findings"):
        default_meta = (staged["pkg"]["documents"] or [{}])[0]
        for lab in bundle.deterministic_labs:
            reconcile_ccda_item_to_chart(
                display_patient,
                "lab",
                {
                    "code": lab.get("code", ""),
                    "name": lab.get("name", ""),
                    "value": lab.get("value", ""),
                    "unit": lab.get("unit", ""),
                    "date": lab.get("date", ""),
                    "source_doc_id": default_meta.get("doc_id", ""),
                    "source_facility": default_meta.get("facility", "External HIE"),
                    "external_mrn": default_meta.get("external_mrn", ""),
                },
            )
            count += 1
        if reconcile_type == "all_findings":
            for med in bundle.deterministic_meds:
                reconcile_ccda_item_to_chart(
                    display_patient,
                    "medication",
                    {
                        "name": med.get("name", ""),
                        "status": med.get("status", "Active"),
                        "matched_class": med.get("matched_class", ""),
                        "source_doc_id": default_meta.get("doc_id", ""),
                        "source_facility": default_meta.get("facility", "External HIE"),
                    },
                )
                count += 1
        flash_text = f"Accepted & reconciled {count} filtered C-CDA finding(s) into local chart."
    else:
        flash_text = "No reconciliation changes applied."

    _log_hie_portal_event(
        event_type="HIE_CCDA_RECONCILE",
        patient=display_patient,
        summary_wire=f"Reconciled {count} item(s) [type={reconcile_type}, code={code or 'batch'}, name={name or 'batch'}]",
        ack_msg="CLINICAL_RECONCILIATION_COMMITTED",
        storage_target="LOCAL_FLOWSHEET_AND_MED_LIST",
    )
    flash = urllib.parse.quote_plus(flash_text)
    pid_q = urllib.parse.quote_plus(str(display_patient.get("id", patient_id)))
    return RedirectResponse(
        url=f"/chart/referrals?patient_id={pid_q}&provider_npi={resolved_npi}&doc_source={doc_source}&flash={flash}",
        status_code=303,
    )


@app.post("/api/hie/ccda/store-section")
def api_store_ccda_section(
    patient_id: str = Form(""),
    mrn: str = Form(""),
    provider_npi: str = Form(""),
    doc_source: str = Form("combined"),
    doc_key: str = Form("neuro_consult"),
    section_title: str = Form("External C-CDA Section"),
    section_type: str = Form("clinical_section"),
    section_text: str = Form(""),
    open_side_by_side: str = Form("0"),
):
    """Copies a selected C-CDA section into Clinic Encounters for side-by-side navigation."""
    patients = fhir_client.get_patients(limit=50)
    current_patient = _resolve_active_patient(patients, patient_id=patient_id or None, mrn=mrn or None)
    display_patient = current_patient or _enrich_patient_context({
        "id": patient_id,
        "mrn": mrn or "MRN298678",
        "name": "Sterling, Eleanor",
        "given": "Eleanor",
        "family": "Sterling",
        "gender": "Female",
    })
    pkg = get_patient_ccda_catalog(display_patient, PROJECT_ROOT / "tests" / "samples")
    resolved_npi = provider_npi or pkg["default_provider_npi"]
    all_docs = pkg["documents"]
    doc_meta = next((d for d in all_docs if d["key"] == doc_key), None) or (all_docs[0] if all_docs else {})

    stored_enc = store_ccda_section_as_encounter(
        patient=display_patient,
        doc_meta=doc_meta,
        section_title=section_title,
        section_type=section_type,
        section_text=section_text,
    )
    _log_hie_portal_event(
        event_type="HIE_CCDA_SECTION_STORE",
        patient=display_patient,
        summary_wire=(
            f"Stored C-CDA Section '{section_title}' from {doc_meta.get('doc_id', '')} "
            f"({doc_meta.get('facility', '')} / Ext MRN {doc_meta.get('external_mrn', '')}) -> Encounter {stored_enc['encounter_id']}"
        ),
        ack_msg=f"SECTION_FILED_IN_ENCOUNTERS ({stored_enc['encounter_id']})",
        storage_target="CLINIC_ENCOUNTERS_SIDE_BY_SIDE",
    )

    pid_q = urllib.parse.quote_plus(str(display_patient.get("id", patient_id)))
    if open_side_by_side == "1":
        enc_q = urllib.parse.quote_plus(stored_enc["encounter_id"])
        return RedirectResponse(
            url=f"/chart/encounters?patient_id={pid_q}&encounter_id={enc_q}",
            status_code=303,
        )

    flash = urllib.parse.quote_plus(
        f"Stored C-CDA section '{section_title}' as {stored_enc['encounter_id']} in Clinic Encounters."
    )
    return RedirectResponse(
        url=f"/chart/referrals?patient_id={pid_q}&provider_npi={resolved_npi}&doc_source={doc_source}&flash={flash}",
        status_code=303,
    )


@app.post("/api/hie/raw")
def api_transmit_raw_hl7(
    mllp_port: int = Form(6662),
    raw_er7: str = Form(""),
):
    """Transmits a user-authored raw HL7 v2.5.1 ER7 message over MLLP from the HIE workbench."""
    if raw_er7.strip():
        tx = simulator.transmit_raw_hl7(port=mllp_port, raw_er7=raw_er7, event_label="EXTERNAL_LIS_RAW")
        fulfilled_ord = tx.get("fulfilled_order") if tx else None
        if fulfilled_ord:
            pid_ord = str(fulfilled_ord.get("patient_id") or "").strip()
            mrn_ord = str(fulfilled_ord.get("mrn") or "").strip()
            pat = fhir_client.get_patient_by_id(pid_ord) if pid_ord else None
            if not pat and mrn_ord:
                pat = _resolve_active_patient(fhir_client.get_patients(limit=50), mrn=mrn_ord)
            if pat:
                store_order_result_as_encounter(_enrich_patient_context(pat), fulfilled_ord)
        time.sleep(0.8)
    return RedirectResponse(url="/hie/audit", status_code=303)


@app.get("/scheduling", response_class=HTMLResponse)
def clinic_scheduling(
    appointment_date: Optional[str] = None,
    provider_npi: str = "ALL",
    flash: Optional[str] = None,
):
    patients = fhir_client.get_patients(limit=50)
    current_patient = _resolve_active_patient(patients)
    target_sweep_date = two_business_days_after(scheduling_service.today).isoformat()
    selected_date = appointment_date or target_sweep_date
    all_appointments = scheduling_service.list_appointments()
    drafts = scheduling_service.list_drafts()

    body = render_scheduling_page(
        appointments=all_appointments,
        drafts=drafts,
        selected_date=selected_date,
        selected_provider_npi=provider_npi,
        target_sweep_date=target_sweep_date,
        flash_msg=flash,
    )
    return render_shell(
        title="Clinic Scheduling & Pre-Visit QIE Sweeper",
        body_content=body,
        active_nav="scheduling",
        patients=patients,
        current_patient=current_patient,
        docs_for_edit_count=len(drafts),
    )


@app.post("/api/scheduling/run-previsit-prep")
def api_run_previsit_prep(
    target_date: str = Form(""),
    selected_date: str = Form(""),
    provider_npi: str = Form("ALL"),
):
    """Runs the 2-business-day QIE C-CDA pre-visit sweeper across scheduled new consults."""
    summary = scheduling_service.run_two_day_previsit_sweep(
        target_date=target_date.strip() or None,
        samples_dir=PROJECT_ROOT / "tests" / "samples",
    )
    _log_hie_portal_event(
        event_type="QIE_PREVISIT_SWEEP",
        patient={"name": "Multi-Clinic Batch (2-Day Ahead)", "mrn": f"TARGET:{summary['target_date']}"},
        summary_wire=(
            f"QIE 2-Business-Day Pre-Visit Sweep for {summary['target_date']}: "
            f"eligible={summary['eligible']}, created={summary['created']}, "
            f"skipped_existing={summary['skipped_existing']}, "
            f"facilities={', '.join(summary['facilities_walked']) or 'None'}"
        ),
        ack_msg=f"STAGED_{summary['created']}_OUTSIDE_RECORDS_PREVISIT_DRAFTS",
        storage_target="MEDICAL_RECORDS_REVIEW_QUEUE",
    )
    flash = urllib.parse.quote_plus(
        f"Swept {summary['target_date']}: {summary['eligible']} eligible new consult(s), "
        f"{summary['created']} new 'Outside records - pre-visit' draft(s) staged, "
        f"{summary['skipped_existing']} existing skipped."
    )
    sel_q = urllib.parse.quote_plus(selected_date or summary["target_date"])
    prov_q = urllib.parse.quote_plus(provider_npi or "ALL")
    return RedirectResponse(
        url=f"/scheduling?appointment_date={sel_q}&provider_npi={prov_q}&flash={flash}",
        status_code=303,
    )


@app.get("/roi", response_class=HTMLResponse)
def him_roi_portal(
    status: str = "ALL",
    flash: Optional[str] = None,
):
    patients = fhir_client.get_patients(limit=50)
    current_patient = _resolve_active_patient(patients)
    data = roi_service.get_dashboard_data(status_filter=status)

    body = render_roi_page(
        requests_rows=data["requests"],
        audit_rows=data["audit_rows"],
        patients=list(SEED_PATIENTS.values()),
        profile_warnings=data["profile_warnings"],
        total_count=data["total_count"],
        urgent_count=data["urgent_count"],
        waived_count=data["waived_count"],
        status_filter=status,
        flash_msg=flash,
    )
    return render_shell(
        title="HIM ROI & Subpoena Portal",
        body_content=body,
        active_nav="roi",
        patients=patients,
        current_patient=current_patient,
        docs_for_edit_count=data["urgent_count"],
    )


@app.post("/api/roi/requests")
def api_create_roi_request(
    patient_mrn: str = Form(...),
    requestor_name: str = Form(...),
    requestor_type: str = Form("attorney"),
    purpose_of_disclosure: str = Form("Medical Record Release"),
    delivery_method: str = Form("Electronic / Portal"),
    page_count: int = Form(40),
    workplace_profile: str = Form("STATUTORY"),
    is_expedited: str = Form(""),
    is_public_assistance_appeal: str = Form(""),
    is_certified: str = Form(""),
    no_records_found: str = Form(""),
    clamp_to_statutory_ceiling: str = Form(""),
):
    """Logs a new MN Statute § 144.292 ROI/subpoena request and calculates allowable fees."""
    res = roi_service.create_and_price_request(
        patient_mrn=patient_mrn,
        requestor_name=requestor_name,
        requestor_type=requestor_type,
        purpose_of_disclosure=purpose_of_disclosure,
        records_scope=purpose_of_disclosure,
        delivery_method=delivery_method,
        page_count=page_count,
        workplace_profile=workplace_profile,
        is_expedited=is_expedited == "1",
        is_public_assistance_appeal=is_public_assistance_appeal == "1",
        is_certified=is_certified == "1",
        no_records_found=no_records_found == "1",
        clamp_to_statutory_ceiling=clamp_to_statutory_ceiling == "1",
    )
    fee_res = res["fee_result"]
    fee_note = "$0.00 (Waived)" if fee_res.is_waived else f"${fee_res.total_fee:.2f}"
    flash = urllib.parse.quote_plus(
        f"Created ROI request {res['request_id']} ({workplace_profile}): Calculated fee {fee_note}."
    )
    return RedirectResponse(url=f"/roi?flash={flash}", status_code=303)


@app.post("/api/roi/requests/{request_id}/advance")
def api_advance_roi_request(
    request_id: str,
    status_filter: str = Form("ALL"),
):
    """Advances an ROI request across Received -> Auth Verified -> Pulled -> Invoiced -> Dispatched."""
    new_status = roi_service.advance_status(request_id)
    flash = urllib.parse.quote_plus(f"Request {request_id} transitioned to '{new_status}'.")
    st_q = urllib.parse.quote_plus(status_filter or "ALL")
    return RedirectResponse(url=f"/roi?status={st_q}&flash={flash}", status_code=303)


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

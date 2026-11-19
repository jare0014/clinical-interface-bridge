"""AthenaPractice Clinical Portal & Mock Health Information Exchange (HIE).

FastAPI application providing an authentic, physician- and staff-friendly clinical interface
(AthenaPractice layout, demographic banner, flowsheet, and HIE audit trail)
connected dynamically to live HAPI FHIR JPA and Mirth Connect MLLP channels.
"""

import os
import sys
import time
from pathlib import Path
from typing import Optional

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
    render_audit_page,
    render_engineering_page,
)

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

    observations = fhir_client.get_observations(
        patient_mrn=current_patient.get("mrn"),
        patient_id=current_patient.get("id"),
    )
    audit_trail = simulator.get_audit_trail()
    
    body = render_chart_summary_page(
        patient=current_patient,
        observations=observations,
        recent_audit=audit_trail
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
        observations = fhir_client.get_observations(
            patient_mrn=current_patient.get("mrn"),
            patient_id=current_patient.get("id"),
        )
        display_patient = current_patient
    else:
        observations = fhir_client.get_observations(limit=50)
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

    body = render_flowsheet_page(patient=display_patient, observations=observations)
    
    return render_shell(
        title=f"Flowsheet: {display_patient['name']}",
        body_content=body,
        active_nav="flowsheet",
        patients=patients,
        current_patient=current_patient,
        docs_for_edit_count=len(observations)
    )


@app.get("/hie/audit", response_class=HTMLResponse)
def hie_audit():
    patients = fhir_client.get_patients(limit=50)
    current_patient = patients[0] if patients else None
    audit_trail = simulator.get_audit_trail(limit=50)
    
    body = render_audit_page(audit_trail=audit_trail)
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
    test_type: str = Form("potassium_critical")
):
    """Generates and transmits an ORU R01 lab observation over MLLP to Port 6662."""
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

    tx = simulator.transmit_lab_result(
        mrn=mrn,
        first_name=first_name,
        last_name=last_name,
        test_type=test_type
    )
    # Brief yield for Mirth -> HAPI async HTTP commit
    time.sleep(1.0)

    target_url = f"/chart/flowsheet?patient_id={patient_id}" if patient_id else f"/chart/flowsheet?mrn={mrn}"
    return RedirectResponse(url=target_url, status_code=303)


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

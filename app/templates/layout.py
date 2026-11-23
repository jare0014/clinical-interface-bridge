"""AthenaPractice Clinical Interface Desktop Shell & Patient Banner Layouts.

Defines the master desktop window frame, left navigation sidebar,
command ribbon, modal dialog triggers, and patient demographic banner.
"""

import html
import json
from typing import Any, Dict, List, Optional
from fastapi.responses import HTMLResponse

from app.templates.styles import CSS


def render_shell(
    title: str,
    body_content: str,
    active_nav: str = "chart",
    patients: Optional[List[Dict[str, Any]]] = None,
    current_patient: Optional[Dict[str, Any]] = None,
    docs_for_edit_count: int = 0
) -> HTMLResponse:
    """Renders the master AthenaPractice desktop frame with dynamic clinical data."""
    patients = patients or []
    current_pid = current_patient.get("id") if current_patient else ""
    current_mrn = current_patient.get("mrn") if current_patient else ""

    # Quick patient switcher options
    patient_options = "".join(
        f"<option value='{p['id']}' {'selected' if p['id'] == current_pid else ''}>{p['name']} (MRN: {p['mrn']})</option>"
        for p in patients
    )

    sidebar_html = f"""
    <aside class="athena-sidebar">
      <div class="sidebar-header">
        <span>St. Jude EHR</span>
        <span class="collapse-icon">&laquo;</span>
      </div>
      
      <div class="sidebar-box">
        <strong>Clinical Orders (CPOE)</strong>
        <button type="button" class="btn-small" onclick="openModal('modal-transmit-lab')">+ Create Order</button>
      </div>

      <nav class="chart-tree">
        <a class="section-head {'active' if active_nav == 'chart' else ''}" href="/chart?patient_id={current_pid}">Chart Summary</a>
        <a class="sub-link" href="/chart?patient_id={current_pid}#section-registration">Registration</a>
        <a class="sub-link" href="/chart?patient_id={current_pid}#section-alerts">Clinical Alerts</a>
        <a class="sub-link" href="/chart?patient_id={current_pid}#section-problems">Problem List</a>
        <a class="sub-link" href="/chart?patient_id={current_pid}#section-meds">Medications</a>
        <a class="sub-link" href="/chart?patient_id={current_pid}#section-meds">Allergies</a>
        <a class="{'active' if active_nav == 'encounters' else ''}" href="/chart/encounters?patient_id={current_pid}">Clinic Encounters &amp; Docs</a>
        <a class="{'active' if active_nav == 'flowsheet' else ''}" href="/chart/flowsheet?patient_id={current_pid}">Flowsheet / Labs</a>
        <a class="{'active' if active_nav == 'orders' else ''}" href="/chart/orders?patient_id={current_pid}">Orders &amp; Pending Results</a>
        <a class="{'active' if active_nav == 'scheduling' else ''}" href="/scheduling">Schedule &amp; QIE Prep</a>
        <a class="sub-link {'active' if active_nav == 'referrals' else ''}" href="/chart/referrals?patient_id={current_pid}">QIE C-CDA Referral Intake</a>
        <a class="{'active' if active_nav == 'roi' else ''}" href="/roi">HIM ROI &amp; Subpoenas</a>
        <a class="{'active' if active_nav == 'audit' else ''}" href="/hie/audit">HIE Wire Audit</a>
      </nav>

      <nav class="sidebar-app-tabs">
        <a class="{'active' if active_nav in ('chart', 'encounters', 'flowsheet', 'referrals') else ''}" href="/chart?patient_id={current_pid}">Chart</a>
        <a class="{'active' if active_nav == 'scheduling' else ''}" href="/scheduling">Scheduling &amp; QIE Sweeper</a>
        <a class="{'active' if active_nav == 'roi' else ''}" href="/roi">ROI &amp; Subpoena Portal</a>
        <a class="{'active' if active_nav == 'audit' else ''}" href="/hie/audit">HIE Transmission Audit</a>
        <a class="{'active' if active_nav == 'engineering' else ''}" href="/engineering">Engineering Console</a>
      </nav>
    </aside>
    """

    command_bar_html = f"""
    <header class="command-ribbon">
      <div class="ribbon-tabs-bar">
        <a class="{'active' if active_nav in ('chart', 'encounters', 'referrals') else ''}" href="/chart?patient_id={current_pid}">Home</a>
        <a class="{'active' if active_nav == 'flowsheet' else ''}" href="/chart/flowsheet?patient_id={current_pid}">Orders &amp; Labs</a>
        <a class="{'active' if active_nav == 'scheduling' else ''}" href="/scheduling">Scheduling &amp; QIE</a>
        <a class="{'active' if active_nav == 'roi' else ''}" href="/roi">HIM ROI</a>
        <a class="{'active' if active_nav == 'audit' else ''}" href="/hie/audit">HIE Exchange</a>
        <a class="{'active' if active_nav == 'engineering' else ''}" href="/engineering">System Admin</a>
      </div>
      
      <div class="ribbon-action-bar">
        <button type="button" class="ribbon-btn primary" onclick="openModal('modal-admit-patient')">
          <b>➕</b>Admit Patient (ADT)
        </button>
        <button type="button" class="ribbon-btn alert" onclick="openModal('modal-transmit-lab')">
          <b>📋</b>Create Order (CPOE)
        </button>
        <div class="ribbon-spacer"></div>
        <a class="ribbon-btn" href="/chart?patient_id={current_pid}">
          <b>▤</b>Chart Summary
        </a>
        <a class="ribbon-btn" href="/chart/encounters?patient_id={current_pid}">
          <b>📄</b>Clinic Docs
        </a>
        <a class="ribbon-btn" href="/chart/flowsheet?patient_id={current_pid}">
          <b>☷</b>Flowsheet / Labs
        </a>
        <a class="ribbon-btn" href="/chart/referrals?patient_id={current_pid}">
          <b>🗂️</b>C-CDA Referrals
        </a>
        <a class="ribbon-btn" href="/scheduling">
          <b>📅</b>Schedule &amp; QIE
        </a>
        <a class="ribbon-btn" href="/roi">
          <b>⚖️</b>ROI Portal
        </a>
        <a class="ribbon-btn" href="/hie/audit">
          <b>🔀</b>HIE Wire Audit
        </a>
        <div class="ribbon-spacer"></div>
        <a class="ribbon-btn" href="/engineering">
          <b>⚙️</b>Eng Console
        </a>
        <a class="ribbon-btn" href="http://localhost:8082" target="_blank">
          <b>🌐</b>HAPI UI
        </a>
        <a class="ribbon-btn" href="https://localhost:8443" target="_blank" title="Mirth Connect 4.5.2 REST API &amp; Launcher (Default login: admin / admin)">
          <b>🔀</b>Mirth Admin
        </a>

        <div class="patient-quick-select">
          <label style="font-size:11px; font-weight:600; color:var(--text-muted);">PATIENT:</label>
          <select onchange="const p = window.location.pathname; window.location.href = (p.startsWith('/chart/') ? p : '/chart') + '?patient_id=' + this.value;">
            {patient_options}
          </select>
        </div>
      </div>
    </header>
    """

    # Admit Modal
    admit_modal = f"""
    <div id="modal-admit-patient" class="modal-overlay">
      <div class="modal-content">
        <div class="modal-header">
          <span>Admit New Patient via HL7 v2 ADT A01 (Port 6661)</span>
          <button class="close-btn" onclick="closeModal('modal-admit-patient')">&times;</button>
        </div>
        <form method="post" action="/api/hie/admit">
          <div class="modal-body">
            <p style="color:var(--text-muted); margin-top:0;">
              This generates an HL7 v2.5.1 ADT_A01 admission frame, transmits it over MLLP to <code>localhost:6661</code>, parses it in Mirth Connect, and stores the resulting FHIR R4 Patient resource into HAPI FHIR JPA.
            </p>
            <div style="display:grid; grid-template-columns:1fr 1fr; gap:10px;">
              <div class="form-group">
                <label>First Name</label>
                <input type="text" name="first_name" value="Eleanor" required>
              </div>
              <div class="form-group">
                <label>Last Name</label>
                <input type="text" name="last_name" value="Sterling" required>
              </div>
            </div>
            <div style="display:grid; grid-template-columns:1fr 1fr; gap:10px;">
              <div class="form-group">
                <label>Date of Birth (YYYYMMDD)</label>
                <input type="text" name="dob" value="19840615" required>
              </div>
              <div class="form-group">
                <label>Gender</label>
                <select name="gender">
                  <option value="F">Female (F)</option>
                  <option value="M">Male (M)</option>
                  <option value="O">Other (O)</option>
                </select>
              </div>
            </div>
            <div class="form-group">
              <label>Phone Number</label>
              <input type="text" name="phone" value="555-019-8822">
            </div>
            <div class="form-group">
              <label>Address</label>
              <input type="text" name="address" value="1042 Medical Parkway^^Springfield^IL^62704^USA">
            </div>
          </div>
          <div class="modal-footer">
            <button type="button" class="btn btn-secondary" onclick="closeModal('modal-admit-patient')">Cancel</button>
            <button type="submit" class="btn btn-primary">Transmit MLLP ADT Frame</button>
          </div>
        </form>
      </div>
    </div>
    """

    # Lab Modal (CPOE Order -> LIS ORU Fulfillment)
    has_active_patient = bool(current_pid and current_mrn)
    if has_active_patient:
        lab_modal_body = f"""
        <form method="post" action="/api/hie/lab">
          <input type="hidden" name="patient_id" value="{current_pid}">
          <input type="hidden" name="mrn" value="{current_mrn}">
          <div class="modal-body">
            <p style="color:var(--text-muted); margin-top:0;">
              Places a signed clinical order (<code>ORM^O01</code>) for reference lab panels, neuroimaging (<code>3T MRI</code>, <code>DaTscan</code>, <code>MRA</code>), neurodiagnostics (<code>EEG</code>, <code>EMG/NCS</code>), or outside specialty consults (<code>Neurosurgery</code>, <code>Neuro-Ophthalmology</code>).
            </p>
            <div style="display:grid; grid-template-columns:1fr 1fr; gap:10px;">
              <div class="form-group">
                <label>Target Patient</label>
                <input type="text" value="{current_patient.get('name', '')} (MRN: {current_mrn})" disabled>
              </div>
              <div class="form-group">
                <label>Ordering Provider (NPI)</label>
                <select name="ordering_provider">
                  <option value="1234567890^Welch^Marcus^MD">Dr. Marcus Welch, MD (1234567890)</option>
                  <option value="1122334455^Evans^David^MD">Dr. David Evans, MD (1122334455)</option>
                  <option value="9876543210^Lin^Sarah^MD">Dr. Sarah Lin, MD (9876543210)</option>
                </select>
              </div>
            </div>
            <div style="display:grid; grid-template-columns:1fr 2fr; gap:10px;">
              <div class="form-group">
                <label>Order Priority</label>
                <select name="order_priority">
                  <option value="STAT">STAT (Immediate)</option>
                  <option value="ROUTINE">Routine</option>
                  <option value="TIMED">Timed / AM Draw</option>
                </select>
              </div>
              <div class="form-group">
                <label>Clinical Indication (ICD-10)</label>
                <select name="icd10_reason">
                  <option value="N17.9 / E87.5^Renal & Electrolyte Monitoring">N17.9 / E87.5 — Renal &amp; Electrolyte Monitoring</option>
                  <option value="G35^Multiple Sclerosis DMT Monitoring">G35 — Multiple Sclerosis DMT Monitoring</option>
                  <option value="G40.909^Epilepsy ASM Therapeutic Monitoring">G40.909 — Epilepsy ASM Therapeutic Monitoring</option>
                  <option value="I10^Essential Hypertension Baseline">I10 — Essential Hypertension Baseline</option>
                </select>
              </div>
            </div>
            <div class="form-group">
              <label>Orderable Lab Panel, Diagnostic Imaging, or Outside Consult</label>
              <select name="test_type">
                <optgroup label="Reference Lab Panels (HL7 ORU^R01 + Flowsheet + Source Lab Doc)">
                  <option value="bmp_renal_hyperkalemia">Basic Metabolic Panel (BMP · 7 Analytes) — Acute Renal / Critical K+ 6.9 HH</option>
                  <option value="bmp_routine">Basic Metabolic Panel (BMP · 8 Analytes) — Normal Outpatient Baseline</option>
                  <option value="cmp_metabolic">Comprehensive Metabolic Panel (CMP · 7 Analytes) — Hyperglycemia (Glu 214 H)</option>
                  <option value="neuro_asm_panel">Neurology ASM &amp; Electrolyte Panel (5 Analytes) — Therapeutic Keppra/Depakote</option>
                  <option value="csf_ms_oligoclonal_panel">CSF Multiple Sclerosis &amp; Oligoclonal Bands Panel (4 Analytes)</option>
                </optgroup>
                <optgroup label="Outside Diagnostic Imaging &amp; Neurodiagnostics (QIE Document)">
                  <option value="datscan_spect_order">Ioflupane I-123 Dopamine Transporter SPECT (DaTscan)</option>
                  <option value="mri_brain_3t_order">3T Brain MRI w/ &amp; w/o Gadolinium (IAC / CN V Protocol)</option>
                  <option value="mra_head_neck_order">3D Time-of-Flight MRA Head &amp; Neck</option>
                  <option value="ambulatory_eeg_order">24-Hr Ambulatory Video-EEG Monitoring</option>
                  <option value="emg_ncs_order">Electromyography &amp; Nerve Conduction Study (EMG / NCS)</option>
                </optgroup>
                <optgroup label="Outside Specialty Consults (QIE Consult Note)">
                  <option value="neurosurgery_consult_order">Neurosurgery MVD Evaluation Consult</option>
                  <option value="ophtho_consult_order">Neuro-Ophthalmology Outside Consult &amp; OCT/VEP</option>
                </optgroup>
              </select>
            </div>
            <div class="form-group">
              <label>Outside Result Fulfillment Mode</label>
              <select name="fulfillment_mode">
                <option value="manual_only">Hold as Pending Outside Result (Check QIE for Order Result or Receive HL7 :6662)</option>
                <option value="delayed_8s">Queue Order at LIS (Auto-push ORU^R01 after ~8s turnaround or Check QIE)</option>
                <option value="immediate">Immediate Synchronous LIS Return</option>
              </select>
            </div>
            <div style="background:#f5f9fc; border:1px solid #d5e3ef; border-radius:4px; padding:10px; margin-bottom:4px;">
              <div style="font-size:11px; font-weight:700; color:var(--athena-navy); margin-bottom:6px;">
                Optional LIS Reference Analyzer Overrides (Leave blank to use panel defaults):
              </div>
              <div style="display:grid; grid-template-columns:repeat(4, 1fr); gap:8px;">
                <div class="form-group" style="margin-bottom:0;">
                  <label>K+ (mmol/L)</label>
                  <input type="text" name="custom_k_val" placeholder="e.g. 6.9">
                </div>
                <div class="form-group" style="margin-bottom:0;">
                  <label>Cr (mg/dL)</label>
                  <input type="text" name="custom_cr_val" placeholder="e.g. 2.3">
                </div>
                <div class="form-group" style="margin-bottom:0;">
                  <label>Na+ (mmol/L)</label>
                  <input type="text" name="custom_na_val" placeholder="e.g. 137">
                </div>
                <div class="form-group" style="margin-bottom:0;">
                  <label>Glucose (mg/dL)</label>
                  <input type="text" name="custom_glu_val" placeholder="e.g. 185">
                </div>
              </div>
            </div>
          </div>
          <div class="modal-footer">
            <button type="button" class="btn btn-secondary" onclick="closeModal('modal-transmit-lab')">Cancel</button>
            <button type="submit" class="btn btn-primary">Sign &amp; Create Order</button>
          </div>
        </form>"""
    else:
        lab_modal_body = """
          <div class="modal-body">
            <p style="color:var(--color-critical); font-weight:600; margin-top:0;">
              No active patient selected.
            </p>
            <p style="color:var(--text-muted); margin-bottom:0;">
              Admit or select a patient with a valid FHIR ID and MRN via HL7 v2 ADT A01 before placing diagnostic CPOE lab orders.
            </p>
          </div>
          <div class="modal-footer">
            <button type="button" class="btn btn-secondary" onclick="closeModal('modal-transmit-lab')">Close</button>
            <button type="button" class="btn btn-primary" onclick="closeModal('modal-transmit-lab'); openModal('modal-admit-patient');">+ Admit Patient First</button>
          </div>"""

    lab_modal = f"""
    <div id="modal-transmit-lab" class="modal-overlay">
      <div class="modal-content">
        <div class="modal-header">
          <span>Create Clinical Order (Labs, Imaging, DaTscan, Neurodiagnostics &amp; Consults)</span>
          <button class="close-btn" onclick="closeModal('modal-transmit-lab')">&times;</button>
        </div>
        {lab_modal_body}
      </div>
    </div>
    """

    full_html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>{title} · Clinical Integration Bridge</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <style>{CSS}</style>
  <script>
    function openModal(id) {{
      const el = document.getElementById(id);
      if (el) el.classList.add('active');
    }}
    function closeModal(id) {{
      const el = document.getElementById(id);
      if (el) el.classList.remove('active');
    }}
    function toggleRaw(id) {{
      const el = document.getElementById(id);
      if (el) el.style.display = (el.style.display === 'none' || !el.style.display) ? 'block' : 'none';
    }}
  </script>
</head>
<body>
  <div class="app-container">
    {sidebar_html}
    <div class="workspace-wrapper">
      {command_bar_html}
      <main class="workspace-content">
        {body_content}
      </main>
    </div>
  </div>
  {admit_modal}
  {lab_modal}
</body>
</html>
"""
    return HTMLResponse(full_html)


def render_patient_banner(
    patient: Dict[str, Any],
    active_subtab: str = "summary",
    observations: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Renders the authentic AthenaPractice demographic banner and linked FHIR R4 inspector."""
    pid = patient.get("id", "")
    obs_list = observations or []
    linked_obs_section = ""
    if obs_list:
        parsed_obs = []
        for obs in obs_list:
            raw = obs.get("rawJson", "")
            if raw:
                try:
                    parsed_obs.append(json.loads(raw))
                    continue
                except Exception:
                    pass
            parsed_obs.append({
                "resourceType": "Observation",
                "id": obs.get("id", ""),
                "status": str(obs.get("status", "final")).lower(),
                "code": {"coding": [{"system": "http://loinc.org", "code": obs.get("loinc", ""), "display": obs.get("testName", "")}]},
                "subject": {"reference": f"Patient/{pid}"},
                "valueQuantity": {"value": obs.get("value", ""), "unit": obs.get("units", "")},
            })
        obs_json_text = html.escape(json.dumps(parsed_obs, indent=2))
        linked_obs_section = f"""
      <div style="margin-top:10px;">
        <div style="font-size:11.5px; font-weight:700; color:var(--athena-navy); margin-bottom:4px;">
          2. Linked FHIR R4 <code>Observation</code> Resources (<code>GET /fhir/Observation?subject=Patient/{html.escape(str(pid))}</code> &middot; {len(obs_list)} linked)
        </div>
        <pre class="wire-box" style="max-height:300px;">{obs_json_text}</pre>
      </div>"""
    else:
        linked_obs_section = f"""
      <div style="margin-top:10px; font-size:11.5px; color:var(--text-muted);">
        <strong>2. Linked FHIR R4 <code>Observation</code> Resources:</strong> No observations currently linked to <code>Patient/{html.escape(str(pid))}</code>.
      </div>"""

    raw_btn_label = f"Raw FHIR Resource ({1 + len(obs_list)})"
    return f"""
    <section id="section-registration" class="patient-banner">
      <div class="banner-top">
        <div>
          <span class="banner-name">{patient.get('name', 'Unknown')}</span>
          <span class="banner-mrn-badge">MRN: {patient.get('mrn', 'N/A')}</span>
        </div>
        <div class="banner-provenance">
          HAPI JPA Resource: <code>Patient/{patient.get('id', '')}</code> · Last Synced: {patient.get('lastUpdated', '')[:19].replace('T', ' ')}
        </div>
      </div>
      <div class="banner-grid">
        <div class="banner-cell">
          <label>DOB (Age)</label>
          <span>{patient.get('dob', 'N/A')} ({patient.get('age', 'N/A')})</span>
        </div>
        <div class="banner-cell">
          <label>Gender</label>
          <span>{patient.get('gender', 'Unknown')}</span>
        </div>
        <div class="banner-cell">
          <label>Account ID</label>
          <span>ACT-{patient.get('mrn', '')}</span>
        </div>
        <div class="banner-cell">
          <label>Phone</label>
          <span>{patient.get('phone', 'None on file')}</span>
        </div>
        <div class="banner-cell">
          <label>Responsible Provider</label>
          <span>{html.escape(str(patient.get('responsible_provider', 'Dr. Marcus Welch, MD')))}</span>
        </div>
        <div class="banner-cell">
          <label>Primary Facility</label>
          <span>{html.escape(str(patient.get('facility', 'St. Jude Neurology Clinic')))}</span>
        </div>
      </div>
      <div style="margin-top:8px; font-size:11.5px; color:var(--text-muted);">
        <strong>Address:</strong> {patient.get('address', 'None specified')}
      </div>
    </section>

    <nav class="patient-subtabs">
      <a class="{'active' if active_subtab == 'summary' else ''}" href="/chart?patient_id={pid}">Chart Summary</a>
      <a class="{'active' if active_subtab == 'encounters' else ''}" href="/chart/encounters?patient_id={pid}">Clinic Encounters &amp; Docs</a>
      <a class="{'active' if active_subtab == 'flowsheet' else ''}" href="/chart/flowsheet?patient_id={pid}">Flowsheet / Labs</a>
      <a class="{'active' if active_subtab == 'orders' else ''}" href="/chart/orders?patient_id={pid}">Orders &amp; Pending Results</a>
      <a class="{'active' if active_subtab == 'raw' else ''}" href="javascript:void(0)" onclick="toggleRaw('raw-patient-json')">{raw_btn_label}</a>
    </nav>

    <div id="raw-patient-json" style="display:none; margin-bottom:14px;" class="card-panel">
      <div style="font-size:11.5px; font-weight:700; color:var(--athena-navy); margin-bottom:4px;">
        1. FHIR R4 <code>Patient</code> Resource (<code>Patient/{html.escape(str(pid))}</code>)
      </div>
      <pre class="wire-box" style="max-height:240px;">{html.escape(str(patient.get('rawJson', '')))}</pre>
      {linked_obs_section}
    </div>
    """

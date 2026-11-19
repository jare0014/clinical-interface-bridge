"""AthenaPractice Clinical Interface Desktop Shell & Patient Banner Layouts.

Defines the master desktop window frame, left navigation sidebar,
command ribbon, modal dialog triggers, and patient demographic banner.
"""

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
        <span>AthenaPractice</span>
        <span class="collapse-icon">&laquo;</span>
      </div>
      
      <div class="sidebar-box">
        <strong>Documents for Edit ({docs_for_edit_count})</strong>
        <button type="button" class="btn-small" onclick="openModal('modal-transmit-lab')">+ Transmit Lab Result</button>
      </div>

      <nav class="chart-tree">
        <a class="section-head {'active' if active_nav == 'chart' else ''}" href="/chart?patient_id={current_pid}">Chart Summary</a>
        <a class="{'active' if active_nav == 'flowsheet' else ''}" href="/chart/flowsheet?patient_id={current_pid}">Flowsheet / Labs</a>
        <a href="/chart/flowsheet?patient_id={current_pid}">Orders</a>
        <a href="/chart?patient_id={current_pid}#section-problems">Histories</a>
        <a href="/chart?patient_id={current_pid}#section-registration">Registration</a>
        <a class="sub-link" href="/chart?patient_id={current_pid}#section-meds">Allergies</a>
        <a class="sub-link" href="/chart?patient_id={current_pid}#section-meds">Medications</a>
        <a class="sub-link" href="/chart?patient_id={current_pid}#section-problems">Problem List</a>
        <a class="sub-link" href="/chart?patient_id={current_pid}#section-alerts">Clinical Alerts</a>
        <a class="{'active' if active_nav == 'audit' else ''}" href="/hie/audit">HIE Wire Audit</a>
      </nav>

      <nav class="sidebar-app-tabs">
        <a class="{'active' if active_nav == 'chart' or active_nav == 'flowsheet' else ''}" href="/chart?patient_id={current_pid}">Chart</a>
        <a class="{'active' if active_nav == 'audit' else ''}" href="/hie/audit">HIE Transmission Audit</a>
        <a class="{'active' if active_nav == 'engineering' else ''}" href="/engineering">Engineering Console</a>
      </nav>
    </aside>
    """

    command_bar_html = f"""
    <header class="command-ribbon">
      <div class="ribbon-tabs-bar">
        <a class="{'active' if active_nav == 'chart' else ''}" href="/chart?patient_id={current_pid}">Home</a>
        <a class="{'active' if active_nav == 'flowsheet' else ''}" href="/chart/flowsheet?patient_id={current_pid}">Orders &amp; Labs</a>
        <a class="{'active' if active_nav == 'audit' else ''}" href="/hie/audit">HIE Exchange</a>
        <a class="{'active' if active_nav == 'engineering' else ''}" href="/engineering">System Admin</a>
      </div>
      
      <div class="ribbon-action-bar">
        <button type="button" class="ribbon-btn primary" onclick="openModal('modal-admit-patient')">
          <b>➕</b>Admit Patient (ADT)
        </button>
        <button type="button" class="ribbon-btn alert" onclick="openModal('modal-transmit-lab')">
          <b>🧪</b>Transmit Lab (ORU)
        </button>
        <div class="ribbon-spacer"></div>
        <a class="ribbon-btn" href="/chart?patient_id={current_pid}">
          <b>▤</b>Chart Summary
        </a>
        <a class="ribbon-btn" href="/chart/flowsheet?patient_id={current_pid}">
          <b>☷</b>Flowsheet / Labs
        </a>
        <a class="ribbon-btn" href="/hie/audit">
          <b>📋</b>HIE Wire Audit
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
          <select onchange="window.location.href='/chart?patient_id=' + this.value">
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

    # Lab Modal
    has_active_patient = bool(current_pid and current_mrn)
    if has_active_patient:
        lab_modal_body = f"""
        <form method="post" action="/api/hie/lab">
          <input type="hidden" name="patient_id" value="{current_pid}">
          <input type="hidden" name="mrn" value="{current_mrn}">
          <div class="modal-body">
            <p style="color:var(--text-muted); margin-top:0;">
              Transmits an HL7 v2.5.1 ORU_R01 observation packet over MLLP to <code>localhost:6662</code>. Mirth maps it into a FHIR R4 Observation resource, verifies panic flags, and commits it to HAPI FHIR JPA.
            </p>
            <div class="form-group">
              <label>Target Patient</label>
              <input type="text" value="{current_patient.get('name', '')} (MRN: {current_mrn})" disabled>
            </div>
            <div class="form-group">
              <label>Diagnostic Test to Transmit</label>
              <select name="test_type">
                <option value="potassium_critical">⚠️ Potassium (Serum) - 6.9 mmol/L [CRITICAL PANIC - HH]</option>
                <option value="potassium_normal">Potassium (Serum) - 4.2 mmol/L [Normal - N]</option>
                <option value="glucose_high">Glucose (Serum) - 185 mg/dL [Elevated - H]</option>
                <option value="creatinine_normal">Creatinine (Serum) - 0.9 mg/dL [Normal - N]</option>
              </select>
            </div>
          </div>
          <div class="modal-footer">
            <button type="button" class="btn btn-secondary" onclick="closeModal('modal-transmit-lab')">Cancel</button>
            <button type="submit" class="btn btn-primary">Transmit MLLP Lab Packet</button>
          </div>
        </form>"""
    else:
        lab_modal_body = """
          <div class="modal-body">
            <p style="color:var(--color-critical); font-weight:600; margin-top:0;">
              No active patient selected.
            </p>
            <p style="color:var(--text-muted); margin-bottom:0;">
              Admit or select a patient with a valid FHIR ID and MRN via HL7 v2 ADT A01 before transmitting lab observations.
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
          <span>Transmit Lab Results via HL7 v2 ORU R01 (Port 6662)</span>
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


def render_patient_banner(patient: Dict[str, Any], active_subtab: str = "summary") -> str:
    """Renders the authentic AthenaPractice demographic banner."""
    pid = patient.get("id", "")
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
          <span>Dr. Marcus Welch, MD</span>
        </div>
        <div class="banner-cell">
          <label>Primary Facility</label>
          <span>St. Jude Medical Hospital</span>
        </div>
      </div>
      <div style="margin-top:8px; font-size:11.5px; color:var(--text-muted);">
        <strong>Address:</strong> {patient.get('address', 'None specified')}
      </div>
    </section>

    <nav class="patient-subtabs">
      <a class="{'active' if active_subtab == 'summary' else ''}" href="/chart?patient_id={pid}">Chart Summary</a>
      <a class="{'active' if active_subtab == 'flowsheet' else ''}" href="/chart/flowsheet?patient_id={pid}">Flowsheet / Labs</a>
      <a class="{'active' if active_subtab == 'raw' else ''}" href="javascript:void(0)" onclick="toggleRaw('raw-patient-json')">Raw FHIR Resource</a>
    </nav>

    <div id="raw-patient-json" style="display:none; margin-bottom:14px;">
      <pre class="wire-box">{patient.get('rawJson', '')}</pre>
    </div>
    """

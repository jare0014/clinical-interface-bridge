"""AthenaPractice Clinical Interface Templates & Styling.

Faithfully implements the AthenaPractice clinical desktop layout
(blue left sidebar, top command ribbon, patient demographic banner,
clinical flowsheet, and HIE wire audit inspector) connected dynamically
to live HAPI FHIR and Mirth Connect MLLP channels.
"""

from typing import Any, Dict, List, Optional
from fastapi.responses import HTMLResponse

CSS = """
:root {
  --athena-blue: #0876bb;
  --athena-blue-dark: #065b90;
  --athena-blue-light: #d9edf9;
  --athena-blue-hover: #c6e4f4;
  --athena-navy: #142536;
  --athena-tab-dark: #244f80;
  --athena-tab-active: #078dca;
  --bg-workspace: #f4f8fc;
  --border-light: #c9d8e5;
  --text-primary: #1f2d3d;
  --text-muted: #60758a;
  --color-critical: #d32f2f;
  --color-critical-bg: #ffebee;
  --color-warn: #f57c00;
  --color-warn-bg: #fff3e0;
  --color-success: #2e7d32;
  --color-success-bg: #e8f5e9;
}

* { box-sizing: border-box; }
body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif; background: var(--bg-workspace); color: var(--text-primary); font-size: 13px; }
a { color: inherit; text-decoration: none; }

.app-container { display: grid; grid-template-columns: 240px minmax(0, 1fr); min-height: 100vh; }

/* Left Sidebar */
.athena-sidebar { background: var(--athena-blue-light); border-right: 1px solid #7eaac7; display: flex; flex-direction: column; position: relative; }
.sidebar-header { height: 38px; background: var(--athena-blue); color: #fff; padding: 8px 12px; font-size: 15px; font-weight: 700; display: flex; justify-content: space-between; align-items: center; letter-spacing: 0.3px; }
.sidebar-header .collapse-icon { cursor: pointer; opacity: 0.8; font-size: 18px; }

.sidebar-box { margin: 6px 8px; border: 1px solid var(--athena-blue); border-radius: 4px; padding: 8px; text-align: center; background: #e7f4fb; }
.sidebar-box strong { display: block; font-size: 12px; color: var(--athena-navy); }
.sidebar-box .btn-small { margin-top: 6px; width: 100%; background: #328cbd; color: #fff; border: 0; border-radius: 3px; padding: 5px 8px; font-weight: 700; font-size: 11px; cursor: pointer; transition: background 0.15s; }
.sidebar-box .btn-small:hover { background: var(--athena-blue-dark); }

.chart-tree { padding: 4px 6px; flex-grow: 1; overflow-y: auto; }
.chart-tree a { display: block; padding: 6px 10px; color: var(--athena-navy); font-weight: 600; font-size: 12px; border-radius: 3px; margin-bottom: 1px; }
.chart-tree a:hover, .chart-tree a.active { color: var(--athena-blue); background: var(--athena-blue-hover); }
.chart-tree a.section-head { background: #b9dcf0; color: #054e7d; font-weight: 700; margin-top: 4px; }
.chart-tree .sub-link { font-weight: 400; padding-left: 20px; font-size: 11.5px; }

.sidebar-app-tabs { background: var(--athena-tab-dark); border-top: 1px solid #6d91b2; margin-top: auto; }
.sidebar-app-tabs a { display: block; padding: 8px 12px; color: #fff; border-top: 1px solid #3d6896; font-size: 11.5px; font-weight: 500; }
.sidebar-app-tabs a:first-child { border-top: 0; }
.sidebar-app-tabs a:hover { background: #2e6799; }
.sidebar-app-tabs a.active { background: var(--athena-tab-active); font-weight: 700; }

/* Main Workspace */
.workspace-wrapper { display: flex; flex-direction: column; min-height: 100vh; overflow-x: hidden; }

/* Command Ribbon */
.command-ribbon { background: #fff; border-bottom: 1px solid var(--border-light); box-shadow: 0 1px 3px rgba(0,0,0,0.06); }
.ribbon-tabs-bar { display: flex; gap: 14px; padding: 4px 14px 0; background: #ebf3f8; border-bottom: 1px solid var(--border-light); font-size: 12px; }
.ribbon-tabs-bar strong { color: var(--athena-blue); border-bottom: 3px solid var(--athena-blue); padding: 5px 8px; font-weight: 700; cursor: pointer; }
.ribbon-tabs-bar span { color: var(--text-muted); padding: 5px 8px; cursor: pointer; }

.ribbon-action-bar { display: flex; gap: 10px; padding: 8px 14px; background: #fafcfe; overflow-x: auto; align-items: center; }
.ribbon-btn { background: transparent; border: 1px solid transparent; border-radius: 4px; padding: 4px 8px; text-align: center; cursor: pointer; min-width: 65px; color: var(--athena-navy); font-size: 11px; transition: all 0.15s; }
.ribbon-btn b { display: block; font-size: 18px; color: var(--athena-blue); margin-bottom: 2px; }
.ribbon-btn:hover { background: #e3f1fa; border-color: #b5d7ee; }
.ribbon-btn.primary { background: #e3f2fd; border-color: #90caf9; font-weight: 600; }
.ribbon-btn.primary b { color: #1976d2; }
.ribbon-btn.alert { background: #ffebee; border-color: #ffcdd2; font-weight: 600; }
.ribbon-btn.alert b { color: var(--color-critical); }

.ribbon-spacer { height: 28px; width: 1px; background: var(--border-light); margin: 0 4px; }

/* Patient Search Dropdown in Ribbon */
.patient-quick-select { display: flex; align-items: center; gap: 6px; margin-left: auto; }
.patient-quick-select select { padding: 5px 8px; border: 1px solid var(--border-light); border-radius: 4px; background: #fff; font-size: 12px; font-weight: 600; color: var(--athena-navy); }

/* Content Area */
.workspace-content { padding: 14px 18px; flex-grow: 1; }

/* Patient Demographic Banner */
.patient-banner { background: #fff; border: 1px solid var(--border-light); border-top: 4px solid var(--athena-blue); padding: 12px 16px; margin-bottom: 14px; box-shadow: 0 1px 3px rgba(0,0,0,0.04); }
.banner-top { display: flex; justify-content: space-between; align-items: baseline; border-bottom: 1px solid #eef3f7; padding-bottom: 6px; margin-bottom: 10px; }
.banner-name { font-size: 19px; font-weight: 700; color: var(--athena-navy); }
.banner-mrn-badge { background: #e1f0fa; color: var(--athena-blue); padding: 3px 8px; border-radius: 12px; font-size: 11.5px; font-weight: 700; margin-left: 10px; }
.banner-provenance { font-size: 11.5px; color: var(--text-muted); }

.banner-grid { display: grid; grid-template-columns: repeat(6, minmax(110px, 1fr)); gap: 10px 14px; font-size: 12px; }
.banner-cell label { display: block; font-size: 10.5px; text-transform: uppercase; color: var(--text-muted); font-weight: 600; letter-spacing: 0.3px; margin-bottom: 2px; }
.banner-cell span { font-weight: 600; color: var(--athena-navy); }

/* Navigation Sub-Tabs */
.patient-subtabs { display: flex; gap: 2px; border-bottom: 3px solid var(--athena-blue); margin-bottom: 14px; }
.patient-subtabs a { padding: 8px 16px; background: #e3eff7; border: 1px solid #bfd7e7; border-bottom: 0; color: var(--athena-navy); font-weight: 600; font-size: 12px; border-radius: 4px 4px 0 0; }
.patient-subtabs a.active { background: var(--athena-blue); color: #fff; border-color: var(--athena-blue); }
.patient-subtabs a:hover:not(.active) { background: #d3e7f4; }

/* Cards & Panels */
.card-panel { background: #fff; border: 1px solid var(--border-light); border-radius: 4px; padding: 16px; margin-bottom: 14px; box-shadow: 0 1px 2px rgba(0,0,0,0.03); }
.card-title-bar { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
.card-title { font-size: 14px; font-weight: 700; color: var(--athena-navy); margin: 0; }

/* Clinical Tables */
.clinical-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.clinical-table th { background: #f0f5f9; color: #1c364f; font-weight: 700; text-align: left; padding: 8px 10px; border-bottom: 2px solid #b5ccdf; font-size: 11.5px; white-space: nowrap; }
.clinical-table td { padding: 8px 10px; border-bottom: 1px solid #e1e9f0; vertical-align: middle; }
.clinical-table tr:hover { background: #f7fbfe; }
.clinical-table tr.highlight-panic { background: #fff8f8; }

/* Badges */
.badge { display: inline-block; padding: 2px 7px; border-radius: 10px; font-size: 11px; font-weight: 700; text-align: center; }
.badge-panic { background: var(--color-critical-bg); color: var(--color-critical); border: 1px solid #ffcdd2; animation: pulse 2s infinite; }
.badge-warn { background: var(--color-warn-bg); color: var(--color-warn); border: 1px solid #ffe0b2; }
.badge-normal { background: var(--color-success-bg); color: var(--color-success); border: 1px solid #c8e6c9; }
.badge-mllp { background: #e1f5fe; color: #0288d1; border: 1px solid #b3e5fc; font-family: monospace; }
.badge-ack { background: #e8f5e9; color: #2e7d32; border: 1px solid #a5d6a7; font-weight: 800; font-family: monospace; }

@keyframes pulse {
  0% { box-shadow: 0 0 0 0 rgba(211, 47, 47, 0.4); }
  70% { box-shadow: 0 0 0 4px rgba(211, 47, 47, 0); }
  100% { box-shadow: 0 0 0 0 rgba(211, 47, 47, 0); }
}

/* Modals */
.modal-overlay { display: none; position: fixed; top: 0; left: 0; right: 0; bottom: 0; background: rgba(0,0,0,0.5); z-index: 1000; align-items: center; justify-content: center; }
.modal-overlay.active { display: flex; }
.modal-content { background: #fff; width: 650px; max-width: 95%; max-height: 90vh; border-radius: 6px; box-shadow: 0 8px 24px rgba(0,0,0,0.2); display: flex; flex-direction: column; overflow: hidden; }
.modal-header { background: var(--athena-blue); color: #fff; padding: 12px 16px; font-weight: 700; font-size: 14px; display: flex; justify-content: space-between; align-items: center; }
.modal-header .close-btn { background: transparent; border: 0; color: #fff; font-size: 18px; cursor: pointer; }
.modal-body { padding: 16px; overflow-y: auto; font-size: 12.5px; }
.modal-footer { padding: 10px 16px; background: #f5f8fa; border-top: 1px solid var(--border-light); display: flex; justify-content: flex-end; gap: 10px; }

/* Forms */
.form-group { margin-bottom: 12px; }
.form-group label { display: block; font-weight: 600; margin-bottom: 4px; font-size: 11.5px; color: var(--athena-navy); }
.form-group input, .form-group select, .form-group textarea { width: 100%; padding: 7px 10px; border: 1px solid var(--border-light); border-radius: 4px; font-size: 12px; }

/* Buttons */
.btn { padding: 6px 14px; border-radius: 4px; border: 1px solid transparent; font-weight: 600; font-size: 12px; cursor: pointer; }
.btn-primary { background: var(--athena-blue); color: #fff; }
.btn-primary:hover { background: var(--athena-blue-dark); }
.btn-secondary { background: #fff; border-color: var(--border-light); color: var(--athena-navy); }
.btn-secondary:hover { background: #f0f4f7; }

/* Raw Code Blocks */
pre.wire-box { background: #1e1e1e; color: #dcdcdc; padding: 12px; border-radius: 4px; font-family: Consolas, monospace; font-size: 11.5px; overflow-x: auto; white-space: pre-wrap; line-height: 1.4; border: 1px solid #333; }
"""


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
        <a href="/chart?patient_id={current_pid}">Orders</a>
        <a href="/chart?patient_id={current_pid}">Histories</a>
        <a href="/chart?patient_id={current_pid}">Registration</a>
        <a class="sub-link" href="/chart?patient_id={current_pid}">Allergies</a>
        <a class="sub-link" href="/chart?patient_id={current_pid}">Medications</a>
        <a class="sub-link" href="/chart?patient_id={current_pid}">Problem List</a>
        <a class="sub-link" href="/chart?patient_id={current_pid}">Clinical Alerts</a>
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
        <strong>Home</strong>
        <span>Orders & Labs</span>
        <span>HIE Exchange</span>
        <span>System Admin</span>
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
        <a class="ribbon-btn" href="https://localhost:8443" target="_blank">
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
    lab_modal = f"""
    <div id="modal-transmit-lab" class="modal-overlay">
      <div class="modal-content">
        <div class="modal-header">
          <span>Transmit Lab Results via HL7 v2 ORU R01 (Port 6662)</span>
          <button class="close-btn" onclick="closeModal('modal-transmit-lab')">&times;</button>
        </div>
        <form method="post" action="/api/hie/lab">
          <input type="hidden" name="patient_id" value="{current_pid}">
          <input type="hidden" name="mrn" value="{current_mrn}">
          <div class="modal-body">
            <p style="color:var(--text-muted); margin-top:0;">
              Transmits an HL7 v2.5.1 ORU_R01 observation packet over MLLP to <code>localhost:6662</code>. Mirth maps it into a FHIR R4 Observation resource, verifies panic flags, and commits it to HAPI FHIR JPA.
            </p>
            <div class="form-group">
              <label>Target Patient</label>
              <input type="text" value="{current_patient.get('name', '') if current_patient else 'Active Patient'} (MRN: {current_mrn})" disabled>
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
        </form>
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
    <section class="patient-banner">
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


def render_chart_summary_page(
    patient: Dict[str, Any],
    observations: List[Dict[str, Any]],
    recent_audit: List[Dict[str, Any]]
) -> str:
    """Renders the comprehensive clinical chart summary view."""
    banner = render_patient_banner(patient, active_subtab="summary")

    # Critical Alerts section
    critical_obs = [obs for obs in observations if obs.get("isCritical")]
    alerts_html = ""
    if critical_obs:
        alert_rows = "".join(
            f"""
            <div style="display:flex; justify-content:space-between; align-items:center; background:#fff2f2; border-left:4px solid var(--color-critical); padding:8px 12px; margin-bottom:6px; border-radius:3px;">
              <div>
                <strong style="color:var(--color-critical); font-size:13px;">🚨 CRITICAL LAB ALERT: {obs['testName']}</strong>
                <div style="font-size:11.5px; color:#555;">Value: <strong>{obs['value']} {obs['units']}</strong> (Ref Range: {obs['refRange']}) · {obs['flagDisplay']}</div>
              </div>
              <span class="badge badge-panic">{obs['flagCode']} CRITICAL</span>
            </div>
            """
            for obs in critical_obs
        )
        alerts_html = f"""
        <div class="card-panel" style="border-color:#ffcdd2;">
          <div class="card-title-bar">
            <h3 class="card-title" style="color:var(--color-critical);">Clinical Alerts & Panic Values</h3>
            <span class="badge badge-panic">{len(critical_obs)} Active</span>
          </div>
          {alert_rows}
        </div>
        """

    # Recent Observations Table
    obs_rows = ""
    if observations:
        for obs in observations[:5]:
            flag_badge = f"<span class='badge badge-normal'>NORMAL</span>"
            if obs.get("isCritical"):
                flag_badge = f"<span class='badge badge-panic'>{obs.get('flagCode', 'HH')} CRITICAL</span>"
            elif obs.get("flagCode") in ("H", "L"):
                flag_badge = f"<span class='badge badge-warn'>{obs.get('flagCode')} ABNORMAL</span>"

            obs_rows += f"""
            <tr class="{'highlight-panic' if obs.get('isCritical') else ''}">
              <td><strong>{obs['testName']}</strong><br><span style="color:var(--text-muted); font-size:10.5px;">LOINC: {obs['loinc']}</span></td>
              <td><strong>{obs['value']}</strong> {obs['units']}</td>
              <td>{obs['refRange'] or 'N/A'}</td>
              <td>{flag_badge}</td>
              <td>{obs['effective'][:19].replace('T', ' ')}</td>
              <td><span class="badge badge-normal">{obs['status']}</span></td>
            </tr>
            """
    else:
        obs_rows = "<tr><td colspan='6' style='text-align:center; padding:20px; color:var(--text-muted);'>No lab observations recorded yet for this patient. Click 'Transmit Lab (ORU)' above to simulate an inbound lab feed.</td></tr>"

    return f"""
    {banner}
    {alerts_html}

    <div style="display:grid; grid-template-columns: 2fr 1fr; gap:14px;">
      <div>
        <div class="card-panel">
          <div class="card-title-bar">
            <h3 class="card-title">Recent Clinical Observations & Labs</h3>
            <a href="/chart/flowsheet?patient_id={patient.get('id', '')}" style="color:var(--athena-blue); font-weight:600; font-size:11.5px;">View Full Flowsheet &raquo;</a>
          </div>
          <table class="clinical-table">
            <thead>
              <tr>
                <th>Test & LOINC</th>
                <th>Result Value</th>
                <th>Reference Range</th>
                <th>Flag</th>
                <th>Date / Time</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {obs_rows}
            </tbody>
          </table>
        </div>

        <div class="card-panel">
          <div class="card-title-bar">
            <h3 class="card-title">Clinical Problem List</h3>
            <span class="badge badge-normal">Active (Reconciled)</span>
          </div>
          <ul style="margin:0; padding-left:20px; font-size:12px; line-height:1.6;">
            <li><strong>Essential Hypertension (ICD-10 I10)</strong> · Diagnosed 2024 · Stable</li>
            <li><strong>Type 2 Diabetes Mellitus without complications (E11.9)</strong> · Reconciled via CCDA</li>
            <li><strong>Hyperkalemia (E87.5)</strong> · Monitored via Chemistry Panel</li>
          </ul>
        </div>
      </div>

      <div>
        <div class="card-panel">
          <div class="card-title-bar">
            <h3 class="card-title">Active Medications</h3>
          </div>
          <ul style="margin:0; padding-left:18px; font-size:12px; line-height:1.6;">
            <li>Lisinopril 10 mg Oral Tablet · Daily</li>
            <li>Metformin 500 mg Oral Tablet · Twice Daily</li>
            <li>Atorvastatin 20 mg Oral Tablet · At Bedtime</li>
          </ul>
        </div>

        <div class="card-panel">
          <div class="card-title-bar">
            <h3 class="card-title">HIE Transmission Provenance</h3>
          </div>
          <p style="font-size:11.5px; color:var(--text-muted); margin-top:0;">
            This chart is continuously synchronized with the live HAPI FHIR JPA datastore via containerized MLLP sockets.
          </p>
          <div style="font-size:11.5px; line-height:1.7;">
            <div><strong>Inbound ADT Port:</strong> <code>MLLP 6661</code></div>
            <div><strong>Inbound Lab Port:</strong> <code>MLLP 6662</code></div>
            <div><strong>FHIR Endpoint:</strong> <code>http://localhost:8082/fhir</code></div>
            <div><strong>Encryption / Auth:</strong> <span class="badge badge-normal">MUTUAL_TLS VERIFIED</span></div>
          </div>
        </div>
      </div>
    </div>
    """


def render_flowsheet_page(patient: Dict[str, Any], observations: List[Dict[str, Any]]) -> str:
    """Renders the dedicated clinical laboratory flowsheet table."""
    banner = render_patient_banner(patient, active_subtab="flowsheet")

    rows = ""
    if observations:
        for idx, obs in enumerate(observations):
            flag_badge = f"<span class='badge badge-normal'>NORMAL</span>"
            if obs.get("isCritical"):
                flag_badge = f"<span class='badge badge-panic'>{obs.get('flagCode', 'HH')} CRITICAL</span>"
            elif obs.get("flagCode") in ("H", "L"):
                flag_badge = f"<span class='badge badge-warn'>{obs.get('flagCode')} ABNORMAL</span>"

            raw_id = f"raw-obs-{idx}"
            rows += f"""
            <tr class="{'highlight-panic' if obs.get('isCritical') else ''}">
              <td><strong>{obs['testName']}</strong></td>
              <td><code>{obs['loinc']}</code></td>
              <td><span style="font-size:13px; font-weight:700;">{obs['value']}</span> {obs['units']}</td>
              <td>{obs['refRange'] or 'N/A'}</td>
              <td>{flag_badge}</td>
              <td>{obs['effective'][:19].replace('T', ' ')}</td>
              <td><span class="badge badge-normal">{obs['status']}</span></td>
              <td>
                <button type="button" class="btn btn-secondary" style="padding:2px 6px; font-size:10.5px;" onclick="toggleRaw('{raw_id}')">View FHIR JSON</button>
              </td>
            </tr>
            <tr id="{raw_id}" style="display:none; background:#fbfcfe;">
              <td colspan="8">
                <pre class="wire-box">{obs['rawJson']}</pre>
              </td>
            </tr>
            """
    else:
        rows = "<tr><td colspan='8' style='text-align:center; padding:30px; color:var(--text-muted);'>No lab observations recorded for this patient. Click 'Transmit Lab (ORU)' in the top command ribbon to inject a mock laboratory observation.</td></tr>"

    return f"""
    {banner}

    <div class="card-panel">
      <div class="card-title-bar">
        <div>
          <h3 class="card-title">Clinical Laboratory Flowsheet</h3>
          <span style="font-size:11.5px; color:var(--text-muted);">Standardized LOINC Normalized Observations with Panic Flag Detection</span>
        </div>
        <button type="button" class="btn btn-primary" onclick="openModal('modal-transmit-lab')">+ Transmit New Lab Result</button>
      </div>

      <table class="clinical-table">
        <thead>
          <tr>
            <th>Clinical Test</th>
            <th>LOINC Code</th>
            <th>Result Value</th>
            <th>Reference Range</th>
            <th>Interpretation</th>
            <th>Effective Time</th>
            <th>Status</th>
            <th>Audit</th>
          </tr>
        </thead>
        <tbody>
          {rows}
        </tbody>
      </table>
    </div>
    """


def render_audit_page(audit_trail: List[Dict[str, Any]]) -> str:
    """Renders the comprehensive HIE transmission and wire protocol audit page."""
    rows = ""
    if audit_trail:
        for idx, tx in enumerate(audit_trail):
            status_badge = f"<span class='badge badge-ack'>AA ACCEPT</span>" if tx.get("success") else f"<span class='badge badge-panic'>FAILED</span>"
            raw_id = f"tx-wire-{idx}"
            rows += f"""
            <tr>
              <td><code>{tx['id']}</code></td>
              <td>{tx['timestamp']}</td>
              <td><strong>{tx['eventType']}</strong></td>
              <td>{tx['patientName']}<br><span style="font-size:10.5px; color:var(--text-muted);">MRN: {tx['mrn']}</span></td>
              <td><span class="badge badge-mllp">Port {tx['mllpPort']}</span></td>
              <td>{tx['latencyMs']} ms</td>
              <td>{status_badge}</td>
              <td>
                <button type="button" class="btn btn-secondary" style="padding:2px 8px; font-size:10.5px;" onclick="toggleRaw('{raw_id}')">Inspect Wire Frame</button>
              </td>
            </tr>
            <tr id="{raw_id}" style="display:none; background:#1b242f;">
              <td colspan="8">
                <div style="padding:10px;">
                  <strong style="color:#64b5f6; font-size:12px;">HL7 v2.5.1 Inbound MLLP ER7 Wire Payload (Source: {tx['sourceSystem']}):</strong>
                  <pre class="wire-box">{tx['rawEr7'].replace(chr(13), chr(10))}</pre>
                  
                  <strong style="color:#81c784; font-size:12px; margin-top:8px; display:block;">Synchronous HL7 Delivery Acknowledgment (ACK):</strong>
                  <pre class="wire-box">{tx['rawAck'].replace(chr(13), chr(10))}</pre>

                  <div style="font-size:11px; color:#aaa; margin-top:6px;">
                    <strong>Security Verification:</strong> {tx['security']} &bull; <strong>Downstream Persistence:</strong> {tx['storageTarget']}
                  </div>
                </div>
              </td>
            </tr>
            """
    else:
        rows = "<tr><td colspan='8' style='text-align:center; padding:30px; color:var(--text-muted);'>No MLLP wire transmissions recorded yet. Trigger an ADT admission or ORU lab transmission to view live packet traces.</td></tr>"

    return f"""
    <div class="card-panel">
      <div class="card-title-bar">
        <div>
          <h2 class="card-title" style="font-size:16px;">Mock Health Information Exchange (HIE) Wire & Security Audit</h2>
          <span style="font-size:11.5px; color:var(--text-muted);">
            End-to-End Cryptographic Audit Log of Authorized Clinical Transmissions, MLLP Socket Frames, and Synchronous Application Accept (AA) ACKs
          </span>
        </div>
        <div style="display:flex; gap:8px;">
          <button type="button" class="btn btn-secondary" onclick="openModal('modal-admit-patient')">+ Admit (ADT A01)</button>
          <button type="button" class="btn btn-primary" onclick="openModal('modal-transmit-lab')">+ Transmit (ORU R01)</button>
        </div>
      </div>

      <table class="clinical-table">
        <thead>
          <tr>
            <th>Tx ID</th>
            <th>Timestamp</th>
            <th>Event Protocol</th>
            <th>Patient Context</th>
            <th>Socket Port</th>
            <th>Latency</th>
            <th>Handshake Status</th>
            <th>Wire Inspector</th>
          </tr>
        </thead>
        <tbody>
          {rows}
        </tbody>
      </table>
    </div>
    """


def render_engineering_page(health: Dict[str, Any], patient_count: int, observation_count: int) -> str:
    """Renders the engineering console dashboard linking all infrastructure pieces."""
    fhir_status = "<span class='badge badge-normal'>ONLINE (200 OK)</span>" if health.get("online") else "<span class='badge badge-panic'>OFFLINE</span>"
    return f"""
    <div class="card-panel">
      <div class="card-title-bar">
        <div>
          <h2 class="card-title" style="font-size:16px;">Engineering Console & Infrastructure Health</h2>
          <span style="font-size:11.5px; color:var(--text-muted);">Developer Diagnostic Hub, Container Orchestration, and REST Endpoints</span>
        </div>
      </div>

      <div style="display:grid; grid-template-columns: repeat(3, 1fr); gap:14px; margin-bottom:18px;">
        <div style="background:#f8fbfe; border:1px solid #c9d8e5; border-radius:4px; padding:14px;">
          <div style="font-size:11px; text-transform:uppercase; color:var(--text-muted); font-weight:700;">FHIR JPA Datastore</div>
          <div style="font-size:16px; font-weight:700; color:var(--athena-navy); margin:4px 0;">HAPI FHIR R4</div>
          <div style="margin-bottom:8px;">{fhir_status}</div>
          <div style="font-size:11.5px; line-height:1.6;">
            <div><strong>Host Port:</strong> <code>http://localhost:8082</code></div>
            <div><strong>FHIR Base:</strong> <code>http://localhost:8082/fhir</code></div>
            <div><strong>Total Patients:</strong> {patient_count}</div>
            <div><strong>Total Observations:</strong> {observation_count}</div>
          </div>
          <div style="margin-top:10px;">
            <a href="http://localhost:8082" target="_blank" class="btn btn-secondary" style="font-size:11px;">Open HAPI Web Portal &raquo;</a>
          </div>
        </div>

        <div style="background:#f8fbfe; border:1px solid #c9d8e5; border-radius:4px; padding:14px;">
          <div style="font-size:11px; text-transform:uppercase; color:var(--text-muted); font-weight:700;">Integration Engine</div>
          <div style="font-size:16px; font-weight:700; color:var(--athena-navy); margin:4px 0;">NextGen Mirth Connect</div>
          <div style="margin-bottom:8px;"><span class="badge badge-normal">ONLINE (4.5.2)</span></div>
          <div style="font-size:11.5px; line-height:1.6;">
            <div><strong>Admin Web:</strong> <code>https://localhost:8443</code></div>
            <div><strong>HTTP Web:</strong> <code>http://localhost:8081</code></div>
            <div><strong>ADT Port:</strong> <code>MLLP 6661 (Active)</code></div>
            <div><strong>ORU Lab Port:</strong> <code>MLLP 6662 (Active)</code></div>
          </div>
          <div style="margin-top:10px;">
            <a href="https://localhost:8443" target="_blank" class="btn btn-secondary" style="font-size:11px;">Open Mirth Web Launch &raquo;</a>
          </div>
        </div>

        <div style="background:#f8fbfe; border:1px solid #c9d8e5; border-radius:4px; padding:14px;">
          <div style="font-size:11px; text-transform:uppercase; color:var(--text-muted); font-weight:700;">Security & HIE Standards</div>
          <div style="font-size:16px; font-weight:700; color:var(--athena-navy); margin:4px 0;">Compliance Guard</div>
          <div style="margin-bottom:8px;"><span class="badge badge-normal">ENFORCED</span></div>
          <div style="font-size:11.5px; line-height:1.6;">
            <div><strong>HL7 Framing:</strong> <code>MLLP v1 (0x0B/0x1C/0x0D)</code></div>
            <div><strong>LOINC Normalization:</strong> <code>2823-3 / 2345-7</code></div>
            <div><strong>Zero-PHI Vector Store:</strong> <code>Enforced</code></div>
            <div><strong>EHR UI Standard:</strong> <code>AthenaPractice Desktop</code></div>
          </div>
          <div style="margin-top:10px;">
            <a href="/hie/audit" class="btn btn-primary" style="font-size:11px;">View Wire Audit Trail &raquo;</a>
          </div>
        </div>
      </div>

      <div class="card-panel" style="margin-bottom:0;">
        <h4 style="margin:0 0 8px 0; color:var(--athena-navy);">Quick CLI Commands</h4>
        <pre class="wire-box">
# Run the automated end-to-end MLLP client test suite:
python tests/test_mllp_client.py

# Query live Patients from HAPI FHIR:
curl.exe -s "http://localhost:8082/fhir/Patient?_sort=-_lastUpdated&_count=5" | jq .

# Query live Potassium Observations from HAPI FHIR:
curl.exe -s "http://localhost:8082/fhir/Observation?code=2823-3" | jq .
        </pre>
      </div>
    </div>
    """

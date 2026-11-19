"""AthenaPractice Clinical Chart Summary & Flowsheet Views.

Renders LOINC-normalized lab panels, critical panic value callouts,
active problem lists, medication summaries, and historical flowsheet grids.
"""

from typing import Any, Dict, List

from app.templates.layout import render_patient_banner


def render_chart_summary_page(
    patient: Dict[str, Any],
    observations: List[Dict[str, Any]],
    recent_audit: List[Dict[str, Any]]
) -> str:
    """Renders the comprehensive clinical chart summary view."""
    banner = render_patient_banner(patient, active_subtab="summary")

    # Critical Alerts section
    critical_obs = [obs for obs in observations if obs.get("isCritical")]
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
        <div id="section-alerts" class="card-panel" style="border-color:#ffcdd2;">
          <div class="card-title-bar">
            <h3 class="card-title" style="color:var(--color-critical);">Clinical Alerts & Panic Values</h3>
            <span class="badge badge-panic">{len(critical_obs)} Active</span>
          </div>
          {alert_rows}
        </div>
        """
    else:
        alerts_html = """
        <div id="section-alerts" class="card-panel" style="border-color:#c8e6c9; background:#fbfefb; padding:10px 16px;">
          <div class="card-title-bar" style="margin-bottom:0;">
            <h3 class="card-title" style="color:var(--color-success);">Clinical Alerts & Panic Values</h3>
            <span class="badge badge-normal">No Active Critical Alerts</span>
          </div>
        </div>
        """

    has_hyperkalemia = any(
        obs.get("loinc") == "2823-3"
        and (
            obs.get("isCritical")
            or obs.get("flagCode") in ("H", "HH", "HU", "PANIC", "CRIT")
        )
        for obs in observations
    )
    problem_items = [
        "<li><strong>Essential Hypertension (I10)</strong> · Active</li>",
        "<li><strong>Routine Outpatient Follow-Up (Z00.00)</strong> · Stable</li>",
    ]
    if has_hyperkalemia:
        problem_items.append(
            "<li><strong>Hyperkalemia (E87.5)</strong> · Flagged via Chemistry Panel <span class='badge badge-panic' style='margin-left:6px;'>Active Alert</span></li>"
        )
    problem_list_html = "\n            ".join(problem_items)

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
        <div id="section-labs" class="card-panel">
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

        <div id="section-problems" class="card-panel">
          <div class="card-title-bar">
            <h3 class="card-title">Clinical Problem List</h3>
            <span class="badge badge-normal">Active (Reconciled)</span>
          </div>
          <ul style="margin:0; padding-left:20px; font-size:12px; line-height:1.6;">
            {problem_list_html}
          </ul>
        </div>
      </div>

      <div>
        <div id="section-meds" class="card-panel">
          <div class="card-title-bar">
            <h3 class="card-title">Active Medications & Allergies</h3>
          </div>
          <ul style="margin:0; padding-left:18px; font-size:12px; line-height:1.6;">
            <li>Lisinopril 10 mg Oral Tablet · Daily</li>
            <li>Metformin 500 mg Oral Tablet · Twice Daily</li>
            <li>Atorvastatin 20 mg Oral Tablet · At Bedtime</li>
          </ul>
          <div style="margin-top:10px; padding-top:8px; border-top:1px solid #eef3f7; font-size:11.5px; color:var(--text-muted);">
            <strong>Allergies:</strong> No Known Drug Allergies (NKDA)
          </div>
        </div>

        <div id="section-wire" class="card-panel">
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
            <div><strong>Transport / Auth:</strong> <span class="badge badge-warn">PLAIN TCP MLLP (LOCAL DEV)</span></div>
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

    has_active_patient = bool(patient.get("id")) and patient.get("mrn") not in (None, "", "UNASSIGNED")
    transmit_btn = (
        '<button type="button" class="btn btn-primary" onclick="openModal(\'modal-transmit-lab\')">+ Transmit New Lab Result</button>'
        if has_active_patient
        else '<button type="button" class="btn btn-secondary" disabled title="Admit or select a patient first">+ Transmit New Lab Result</button>'
    )

    return f"""
    {banner}

    <div class="card-panel">
      <div class="card-title-bar">
        <div>
          <h3 class="card-title">Clinical Laboratory Flowsheet</h3>
          <span style="font-size:11.5px; color:var(--text-muted);">Standardized LOINC Normalized Observations with Panic Flag Detection</span>
        </div>
        {transmit_btn}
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

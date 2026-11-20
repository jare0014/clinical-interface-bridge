"""AthenaPractice Clinical Chart Summary & Flowsheet Views.

Renders LOINC-normalized lab panels, critical panic value callouts,
active problem lists, medication summaries, and historical flowsheet grids.
"""

import html
from typing import Any, Dict, List, Optional

from app.clinical_seed_data import SEED_PATIENTS, get_patient_clinic_encounters
from app.templates.layout import render_patient_banner


def render_pending_orders_panel(
    patient: Dict[str, Any],
    pending_orders: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Renders pending CPOE diagnostic lab orders awaiting Reference Lab (LIS) ORU^R01 fulfillment."""
    if not pending_orders:
        return ""
    pid = patient.get("id", "")
    mrn = patient.get("mrn", "")
    rows = ""
    for order in pending_orders:
        rem = order.get("remaining_seconds")
        if rem is not None:
            status_badge = (
                f"<span class='badge badge-warn'>Auto-arriving via MLLP :6662 in "
                f"<span class='lis-countdown' data-sec='{rem}'>{rem}</span>s</span>"
            )
        else:
            status_badge = "<span class='badge badge-mllp'>Held for Manual LIS Pull</span>"
        prov_raw = str(order.get("ordering_provider", "")).split("^")
        prov_label = f"Dr. {prov_raw[2]} {prov_raw[1]}" if len(prov_raw) >= 3 else str(order.get("ordering_provider", ""))
        rows += f"""
        <div style="display:flex; justify-content:space-between; align-items:center; gap:12px; background:#fffbeb; border:1px solid #fde68a; border-left:4px solid #d97706; border-radius:4px; padding:10px 12px; margin-bottom:8px;">
          <div>
            <div style="font-size:12.5px; font-weight:700; color:#92400e;">
              &#9203; Order <code>{html.escape(str(order.get('order_id', '')))}</code> &middot; {html.escape(str(order.get('panel_name', '')))} ({html.escape(str(order.get('analyte_count', '')))} analytes)
            </div>
            <div style="font-size:11.5px; color:#78350f; margin-top:2px;">
              Priority: <strong>{html.escape(str(order.get('order_priority', 'STAT')))}</strong> &middot; Ordered by {html.escape(prov_label)} at {html.escape(str(order.get('created_at', '')))} &middot; {status_badge}
            </div>
          </div>
          <form method="post" action="/api/hie/orders/{html.escape(str(order.get('order_id', '')))}/fulfill" style="margin:0;">
            <input type="hidden" name="patient_id" value="{html.escape(str(pid))}">
            <button type="submit" class="btn btn-primary" style="white-space:nowrap;">&#9889; Pull / Receive LIS Results Now (ORU^R01)</button>
          </form>
        </div>
        """

    return f"""
    <div class="card-panel" style="border-color:#fde68a; background:#fffdf5;">
      <div class="card-title-bar">
        <div>
          <h3 class="card-title" style="color:#92400e;">&#9203; Pending CPOE Diagnostic Lab Orders (Reference Lab LIS Queue)</h3>
          <span style="font-size:11.5px; color:#78350f;">Ordered via <code>ORM^O01</code> &mdash; awaiting Reference Lab analyzer run &amp; inbound <code>ORU^R01</code> over MLLP Port 6662</span>
        </div>
        <span class="badge badge-warn">{len(pending_orders)} In Progress</span>
      </div>
      {rows}
    </div>
    <script>
      (function() {{
        const els = document.querySelectorAll('.lis-countdown');
        if (els.length > 0) {{
          setInterval(() => {{
            els.forEach(el => {{
              const cur = parseInt(el.textContent || '0', 10);
              if (cur > 0) el.textContent = String(cur - 1);
            }});
          }}, 1000);
        }}
        const pollTimer = setInterval(async () => {{
          try {{
            const resp = await fetch('/api/hie/orders/poll?patient_id={html.escape(str(pid))}&mrn={html.escape(str(mrn))}');
            if (!resp.ok) return;
            const data = await resp.json();
            if (data.justFulfilledCount > 0) {{
              clearInterval(pollTimer);
              window.location.reload();
            }}
          }} catch (e) {{}}
        }}, 2000);
      }})();
    </script>
    """


def render_chart_summary_page(
    patient: Dict[str, Any],
    observations: List[Dict[str, Any]],
    recent_audit: List[Dict[str, Any]],
    pending_orders: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Renders the comprehensive clinical chart summary view."""
    banner = render_patient_banner(patient, active_subtab="summary", observations=observations)
    pending_html = render_pending_orders_panel(patient, pending_orders)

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
    mrn_key = str(patient.get("mrn") or "").strip().upper()
    seed_prof = SEED_PATIENTS.get(mrn_key)
    raw_problems = patient.get("problems") or (seed_prof.get("problems") if seed_prof else None)
    if raw_problems:
        problem_items = [
            f"<li><strong>{html.escape(str(p['name']))} ({html.escape(str(p['code']))})</strong> &middot; {html.escape(str(p.get('status', 'Active')))}</li>"
            for p in raw_problems
        ]
    else:
        problem_items = [
            "<li><strong>Essential Hypertension (I10)</strong> &middot; Active</li>",
            "<li><strong>Routine Outpatient Follow-Up (Z00.00)</strong> &middot; Stable</li>",
        ]
    if has_hyperkalemia:
        problem_items.append(
            "<li><strong>Hyperkalemia (E87.5)</strong> &middot; Flagged via Chemistry Panel <span class='badge badge-panic' style='margin-left:6px;'>Active Alert</span></li>"
        )
    problem_list_html = "\n            ".join(problem_items)

    meds_source = patient.get("medications") or (
        seed_prof.get("medications")
        if seed_prof
        else [
            "Lisinopril 10 mg Oral Tablet · Daily",
            "Metformin 500 mg Oral Tablet · Twice Daily",
            "Atorvastatin 20 mg Oral Tablet · At Bedtime",
        ]
    )
    meds_list_html = "\n            ".join(f"<li>{html.escape(str(m))}</li>" for m in meds_source)
    allergies_text = str(
        patient.get("allergies")
        or (seed_prof.get("allergies") if seed_prof else "No Known Drug Allergies (NKDA)")
    )

    clinic_encs = get_patient_clinic_encounters(patient)[:3]
    pid_esc = html.escape(str(patient.get("id", "")))
    if clinic_encs:
        enc_summary_rows = "".join(
            f"""
            <tr>
              <td style="white-space:nowrap;">{html.escape(str(e['date']))}</td>
              <td><span class="badge badge-mllp">{html.escape(str(e['encounter_type']))}</span></td>
              <td><strong>{html.escape(str(e['title']))}</strong><br><span style="color:var(--text-muted); font-size:10.5px;">{html.escape(str(e['provider']))} &middot; {html.escape(str(e['status']))}</span></td>
              <td style="white-space:nowrap;"><a class="btn btn-secondary" style="padding:3px 8px; font-size:11px; text-decoration:none;" href="/chart/encounters?patient_id={pid_esc}&amp;encounter_id={html.escape(str(e['encounter_id']))}">View Note</a></td>
            </tr>
            """
            for e in clinic_encs
        )
    else:
        enc_summary_rows = "<tr><td colspan='4' style='text-align:center; padding:14px; color:var(--text-muted);'>No direct clinic encounter notes filed yet.</td></tr>"

    # Recent Observations Table
    obs_rows = ""
    if observations:
        for obs in observations[:8]:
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
        obs_rows = "<tr><td colspan='6' style='text-align:center; padding:20px; color:var(--text-muted);'>No lab observations recorded yet for this patient. Click 'Order Lab Panel (CPOE)' above to place an order for LIS fulfillment.</td></tr>"

    return f"""
    {banner}
    {pending_html}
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

        <div id="section-encounters" class="card-panel">
          <div class="card-title-bar">
            <h3 class="card-title">Recent Direct Clinic Encounters &amp; Signed Notes</h3>
            <a href="/chart/encounters?patient_id={pid_esc}" style="color:var(--athena-blue); font-weight:600; font-size:11.5px;">Open All Clinic Docs &raquo;</a>
          </div>
          <table class="clinical-table">
            <thead>
              <tr>
                <th>Date</th>
                <th>Type / CPT</th>
                <th>Encounter Note &amp; Author</th>
                <th>Record</th>
              </tr>
            </thead>
            <tbody>
              {enc_summary_rows}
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
            {meds_list_html}
          </ul>
          <div style="margin-top:10px; padding-top:8px; border-top:1px solid #eef3f7; font-size:11.5px; color:var(--text-muted);">
            <strong>Allergies / Cautions:</strong> {html.escape(allergies_text)}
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


def render_flowsheet_page(
    patient: Dict[str, Any],
    observations: List[Dict[str, Any]],
    pending_orders: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Renders the dedicated clinical laboratory flowsheet table."""
    banner = render_patient_banner(patient, active_subtab="flowsheet", observations=observations)
    pending_html = render_pending_orders_panel(patient, pending_orders)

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
        rows = "<tr><td colspan='8' style='text-align:center; padding:30px; color:var(--text-muted);'>No lab observations recorded for this patient. Click 'Order Lab Panel (CPOE)' in the top command ribbon to place an order or use HIE Wire Audit to inject an external LIS ORU feed.</td></tr>"

    has_active_patient = bool(patient.get("id")) and patient.get("mrn") not in (None, "", "UNASSIGNED")
    transmit_btn = (
        '<button type="button" class="btn btn-primary" onclick="openModal(\'modal-transmit-lab\')">+ Order Lab Panel (CPOE)</button>'
        if has_active_patient
        else '<button type="button" class="btn btn-secondary" disabled title="Admit or select a patient first">+ Order Lab Panel (CPOE)</button>'
    )

    return f"""
    {banner}
    {pending_html}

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


def render_encounters_page(
    patient: Dict[str, Any],
    encounters: List[Dict[str, Any]],
    selected_encounter: Optional[Dict[str, Any]],
    category: str = "all",
    observations: Optional[List[Dict[str, Any]]] = None,
    total_encounter_count: int = 0,
) -> str:
    """Renders the EMR-native Direct Clinic Encounters & Signed Clinical Documents browser."""
    banner = render_patient_banner(patient, active_subtab="encounters", observations=observations)
    pid = html.escape(str(patient.get("id", "")))

    categories = [
        ("all", "All Clinic Records"),
        ("office_visit", "Office Visits"),
        ("procedure", "Procedures &amp; Infusions"),
        ("neurodiagnostics", "Neurodiagnostics (EEG/VEP)"),
        ("triage", "Triage &amp; Lab Calls"),
    ]
    filter_pills = "".join(
        f'<a class="btn {"btn-primary" if key == category else "btn-secondary"}" '
        f'style="text-decoration:none; padding:5px 11px; font-size:11.5px;" '
        f'href="/chart/encounters?patient_id={pid}&amp;category={key}">{label}</a>'
        for key, label in categories
    )

    sel_id = selected_encounter.get("encounter_id", "") if selected_encounter else ""
    enc_rows = ""
    if encounters:
        for enc in encounters:
            eid = enc.get("encounter_id", "")
            is_sel = eid == sel_id
            row_style = 'style="background:#eef6fd; border-left:3px solid var(--athena-blue);"' if is_sel else ""
            btn_cls = "btn-primary" if is_sel else "btn-secondary"
            btn_lbl = "Viewing Note" if is_sel else "View Signed Note"
            enc_rows += f"""
            <tr {row_style}>
              <td style="white-space:nowrap;"><code>{html.escape(str(eid))}</code><br><span style="font-size:11px; color:var(--text-muted);">{html.escape(str(enc.get('date', '')))}</span></td>
              <td><span class="badge badge-mllp">{html.escape(str(enc.get('encounter_type', '')))}</span></td>
              <td><strong>{html.escape(str(enc.get('title', '')))}</strong><br><span style="font-size:11px; color:var(--text-muted);">{html.escape(str(enc.get('department', '')))}</span></td>
              <td>{html.escape(str(enc.get('provider', '')))}</td>
              <td><span class="badge badge-normal">{html.escape(str(enc.get('status', 'Signed')))}</span></td>
              <td><a class="btn {btn_cls}" style="padding:3px 10px; font-size:11px; text-decoration:none; white-space:nowrap;" href="/chart/encounters?patient_id={pid}&amp;category={html.escape(category)}&amp;encounter_id={html.escape(str(eid))}">{btn_lbl}</a></td>
            </tr>
            """
    else:
        enc_rows = "<tr><td colspan='6' style='text-align:center; padding:24px; color:var(--text-muted);'>No direct clinic encounters match this filter category.</td></tr>"

    if selected_encounter:
        vitals = selected_encounter.get("vitals", {})
        vitals_cells = "".join(
            f'<div style="background:#f5f9fc; border:1px solid #d5e3ef; border-radius:4px; padding:6px 10px;">'
            f'<div style="font-size:10px; font-weight:700; color:var(--text-muted); text-transform:uppercase;">{html.escape(str(k))}</div>'
            f'<div style="font-size:12.5px; font-weight:700; color:var(--athena-navy);">{html.escape(str(v))}</div>'
            f'</div>'
            for k, v in vitals.items()
        )
        viewer_html = f"""
        <div class="card-panel" style="margin-top:14px; border-color:#b8d4ea;">
          <div class="card-title-bar">
            <div>
              <h3 class="card-title">Signed Clinical Encounter Note &middot; {html.escape(str(selected_encounter.get('title', '')))}</h3>
              <span style="font-size:11.5px; color:var(--text-muted);">
                <code>{html.escape(str(selected_encounter.get('encounter_id', '')))}</code> &middot;
                {html.escape(str(selected_encounter.get('encounter_type', '')))} &middot;
                {html.escape(str(selected_encounter.get('date', '')))} &middot;
                {html.escape(str(selected_encounter.get('department', '')))}
              </span>
            </div>
            <span class="badge badge-normal">{html.escape(str(selected_encounter.get('status', 'Signed & Locked')))}</span>
          </div>

          <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(110px, 1fr)); gap:8px; margin-bottom:14px;">
            {vitals_cells}
          </div>

          <div style="display:grid; grid-template-columns: 1fr 1fr; gap:12px;">
            <div style="background:#fbfcfe; border:1px solid #e1ebf2; border-radius:4px; padding:10px 12px;">
              <div style="font-size:11px; font-weight:700; color:var(--athena-navy); text-transform:uppercase; margin-bottom:5px;">1. Chief Complaint &amp; HPI</div>
              <div style="font-size:12px; margin-bottom:6px;"><strong>Chief Complaint:</strong> {html.escape(str(selected_encounter.get('chief_complaint', '')))}</div>
              <div style="font-size:12px; line-height:1.5; color:var(--text-primary);">{html.escape(str(selected_encounter.get('hpi', '')))}</div>
            </div>

            <div style="background:#fbfcfe; border:1px solid #e1ebf2; border-radius:4px; padding:10px 12px;">
              <div style="font-size:11px; font-weight:700; color:var(--athena-navy); text-transform:uppercase; margin-bottom:5px;">2. Neurological Exam / Procedure Findings</div>
              <div style="font-size:12px; line-height:1.5; color:var(--text-primary);">{html.escape(str(selected_encounter.get('exam_or_findings', '')))}</div>
            </div>

            <div style="background:#fbfcfe; border:1px solid #e1ebf2; border-radius:4px; padding:10px 12px;">
              <div style="font-size:11px; font-weight:700; color:var(--athena-navy); text-transform:uppercase; margin-bottom:5px;">3. Assessment &amp; Differential</div>
              <div style="font-size:12px; line-height:1.5; color:var(--text-primary);">{html.escape(str(selected_encounter.get('assessment', '')))}</div>
            </div>

            <div style="background:#eef6fd; border:1px solid #c5ddf0; border-radius:4px; padding:10px 12px;">
              <div style="font-size:11px; font-weight:700; color:var(--athena-navy); text-transform:uppercase; margin-bottom:5px;">4. Plan, Orders &amp; Disposition</div>
              <div style="font-size:12px; line-height:1.5; color:var(--text-primary);">{html.escape(str(selected_encounter.get('plan', '')))}</div>
            </div>
          </div>

          <div style="display:flex; justify-content:space-between; align-items:center; margin-top:12px; padding-top:10px; border-top:1px solid #eef3f7; font-size:11.5px; color:var(--text-muted);">
            <span>Electronically Signed by <strong>{html.escape(str(selected_encounter.get('provider', '')))}</strong> &middot; Native EMR Repository ({html.escape(str(selected_encounter.get('status', 'Signed & Locked')))})</span>
            <button type="button" class="btn btn-secondary" style="font-size:11px; padding:4px 10px;" onclick="toggleRaw('raw-enc-fhir-json')">Inspect Native FHIR R4 Encounter &amp; DocumentReference JSON</button>
          </div>
          <div id="raw-enc-fhir-json" style="display:none; margin-top:10px;">
            <pre class="wire-box" style="max-height:260px;">{html.escape(str(selected_encounter.get('fhirBundleJson', '{}')))}</pre>
          </div>
        </div>
        """
    else:
        viewer_html = ""

    return f"""
    {banner}

    <div class="card-panel">
      <div class="card-title-bar">
        <div>
          <h3 class="card-title">Direct Clinic EMR Encounters &amp; Signed Clinical Documents</h3>
          <span style="font-size:11.5px; color:var(--text-muted);">Internal Clinic Chart Longitudinal Records ({total_encounter_count or len(encounters)} encounters on file for <strong>{html.escape(str(patient.get('name', '')))}</strong>)</span>
        </div>
        <span class="badge badge-normal">NATIVE CLINIC EMR · INTERNAL EHR</span>
      </div>

      <div style="display:flex; flex-wrap:wrap; gap:8px; margin-bottom:12px;">
        {filter_pills}
      </div>

      <table class="clinical-table">
        <thead>
          <tr>
            <th>Encounter ID &amp; Date</th>
            <th>Encounter Type / CPT</th>
            <th>Document Title &amp; Clinic Unit</th>
            <th>Author / Provider</th>
            <th>Signature Status</th>
            <th>Action</th>
          </tr>
        </thead>
        <tbody>
          {enc_rows}
        </tbody>
      </table>
    </div>

    {viewer_html}
    """


def render_referrals_page(
    patient: Dict[str, Any],
    provider_npi: str,
    doc_source: str,
    staging_bundle: Any,
    semantic_chunks: List[Dict[str, Any]],
    raw_xml_preview: str,
    observations: Optional[List[Dict[str, Any]]] = None,
    doc_labels: Optional[Dict[str, str]] = None,
    ccda_catalog: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Renders the C-CDA R2.1 Referral Intake & Authorized Subspecialty Pre-Visit Staging view."""
    banner = render_patient_banner(patient, active_subtab="referrals", observations=observations)
    pid = patient.get("id", "")

    providers = [
        ("1234567890", "Dr. Marcus Welch, MD — Multiple Sclerosis & Neuro-Immunology"),
        ("1122334455", "Dr. David Evans, MD — Comprehensive Epilepsy"),
        ("9876543210", "Dr. Sarah Lin, MD — Headache Medicine & Facial Pain"),
    ]
    provider_opts = "".join(
        f'<option value="{npi}" {"selected" if npi == provider_npi else ""}>{html.escape(label)}</option>'
        for npi, label in providers
    )

    labels = doc_labels or {
        "combined": "Combined CareEverywhere Package (Neurology Consult + Brain MRA)",
        "neuro_consult": "C-CDA Consult Note (sample_neuro_consult.xml)",
        "brain_mri": "C-CDA Radiology Report (sample_brain_mri.xml)",
    }
    docs = list(labels.items())
    doc_opts = "".join(
        f'<option value="{html.escape(str(key))}" {"selected" if key == doc_source else ""}>{html.escape(label)}</option>'
        for key, label in docs
    )

    registry_html = ""
    if ccda_catalog:
        reg_rows = ""
        for item in ccda_catalog:
            dkey = item.get("key", "")
            is_sel = doc_source == dkey
            row_style = 'style="background:#eef6fd;"' if is_sel else ""
            btn_cls = "btn-primary" if is_sel else "btn-secondary"
            btn_lbl = "Selected" if is_sel else "Filter This C-CDA"
            reg_rows += f"""
            <tr {row_style}>
              <td style="white-space:nowrap;">{html.escape(str(item.get('date', '')))}</td>
              <td><code>{html.escape(str(item.get('doc_id', '')))}</code></td>
              <td><strong>{html.escape(str(item.get('title', '')))}</strong><br><span style="font-size:10.5px; color:var(--text-muted);">{html.escape(str(item.get('loinc_type', '')))}</span></td>
              <td>{html.escape(str(item.get('facility', '')))}</td>
              <td>{html.escape(str(item.get('author', '')))}</td>
              <td><a class="btn {btn_cls}" style="padding:3px 10px; font-size:11px; text-decoration:none; white-space:nowrap;" href="/chart/referrals?patient_id={html.escape(str(pid))}&amp;provider_npi={html.escape(str(provider_npi))}&amp;doc_source={html.escape(str(dkey))}">{btn_lbl}</a></td>
            </tr>
            """
        registry_html = f"""
        <div style="margin-bottom:14px;">
          <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">
            <strong style="font-size:12px; color:var(--athena-navy);">Inbound HIE / CareEverywhere C-CDA R2.1 Encounter Registry ({len(ccda_catalog)} External Documents)</strong>
            <a class="btn {"btn-primary" if doc_source == "combined" else "btn-secondary"}" style="padding:3px 10px; font-size:11px; text-decoration:none;" href="/chart/referrals?patient_id={html.escape(str(pid))}&amp;provider_npi={html.escape(str(provider_npi))}&amp;doc_source=combined">Combine All ({len(ccda_catalog)})</a>
          </div>
          <table class="clinical-table">
            <thead>
              <tr>
                <th>Date</th>
                <th>Document ID</th>
                <th>Document Title &amp; Type</th>
                <th>Originating External Facility</th>
                <th>Author</th>
                <th>Inspect</th>
              </tr>
            </thead>
            <tbody>{reg_rows}</tbody>
          </table>
        </div>
        """

    # Discrete LOINC Labs
    lab_rows = ""
    if staging_bundle.deterministic_labs:
        for lab in staging_bundle.deterministic_labs:
            lab_rows += f"""
            <tr>
              <td><code>{html.escape(str(lab.get('code', '-')))}</code></td>
              <td><strong>{html.escape(str(lab.get('name', '-')))}</strong></td>
              <td><strong>{html.escape(str(lab.get('value', '-')))}</strong> {html.escape(str(lab.get('unit', '')))}</td>
              <td>{html.escape(str(lab.get('date', '-')))}</td>
            </tr>
            """
    else:
        lab_rows = "<tr><td colspan='4' style='text-align:center; color:var(--text-muted); padding:14px;'>No specialty-mandatory CSF / ASM serum LOINC matches in selected C-CDA extract.</td></tr>"

    # Medications
    if staging_bundle.deterministic_meds:
        med_items = "".join(
            f"<li><strong>{html.escape(str(m.get('name', '')))}</strong> · {html.escape(str(m.get('status', 'Active')))} <span class='badge badge-mllp'>{html.escape(str(m.get('matched_class', '')))}</span></li>"
            for m in staging_bundle.deterministic_meds
        )
    else:
        med_items = "<li style='color:var(--text-muted);'>No targeted preventive / DMT medication classes matched this filter.</li>"

    # Imaging
    if staging_bundle.deterministic_imaging:
        img_items = "".join(
            f"<li><strong>{html.escape(str(img.get('modality', '')))}</strong> · {html.escape(str(img.get('summary', '')))}</li>"
            for img in staging_bundle.deterministic_imaging
        )
    else:
        img_items = "<li style='color:var(--text-muted);'>No mandatory specialty imaging modalities flagged for this subspecialty filter.</li>"

    # Full-Fidelity Authorized Semantic RAG Chunks (Loopback-Only)
    chunk_cards = ""
    if semantic_chunks:
        for idx, c in enumerate(semantic_chunks, start=1):
            sec_title = html.escape(str(c.get("section_title") or c.get("section_type", "Clinical Section")))
            score = c.get("score", 0.0)
            chunk_text = html.escape(str(c.get("text", "")))
            chunk_cards += f"""
            <div style="background:#f8fbfe; border:1px solid #d5e3ef; border-left:4px solid var(--athena-blue); border-radius:4px; padding:10px 12px; margin-bottom:10px;">
              <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">
                <strong style="color:var(--athena-navy); font-size:12px;">Chunk {idx}: {sec_title}</strong>
                <span class="badge badge-normal">Score: {score}</span>
              </div>
              <div style="font-size:12px; line-height:1.5; color:var(--text-primary);">{chunk_text}</div>
            </div>
            """
    else:
        chunk_cards = "<p style='color:var(--text-muted);'>No semantic narrative chunks matched retrieval threshold.</p>"

    return f"""
    {banner}

    <div class="card-panel">
      <div class="card-title-bar">
        <div>
          <h3 class="card-title">C-CDA R2.1 Referral Intake &amp; Subspecialty Pre-Visit Brief</h3>
          <span style="font-size:11.5px; color:var(--text-muted);">Deterministic Provider Preference Matrix (<code>config/provider_preferences.yaml</code>) + On-Premises Loopback SQLite Vector Retrieval</span>
        </div>
        <span class="badge badge-normal">AUTHORIZED HIE PHI · ZERO CLOUD EGRESS</span>
      </div>

      {registry_html}

      <form method="get" action="/chart/referrals" style="display:grid; grid-template-columns: 1.3fr 1.3fr auto; gap:10px; align-items:end; background:#f5f9fc; border:1px solid #d5e3ef; padding:12px; border-radius:4px; margin-bottom:14px;">
        <input type="hidden" name="patient_id" value="{html.escape(str(pid))}">
        <div class="form-group" style="margin-bottom:0;">
          <label>Attending Subspecialist Profile (Deterministic Filter)</label>
          <select name="provider_npi" onchange="this.form.submit()">
            {provider_opts}
          </select>
        </div>
        <div class="form-group" style="margin-bottom:0;">
          <label>Inbound C-CDA R2.1 CareEverywhere Document</label>
          <select name="doc_source" onchange="this.form.submit()">
            {doc_opts}
          </select>
        </div>
        <div>
          <button type="submit" class="btn btn-primary">Apply Filter</button>
        </div>
      </form>

      <div style="background:#eef6fd; border-left:4px solid var(--athena-blue); padding:10px 14px; border-radius:3px; margin-bottom:14px;">
        <div style="font-size:11.5px; font-weight:700; color:var(--athena-navy); margin-bottom:4px;">
          Clinical Prompt Directive · {html.escape(staging_bundle.provider_name)} ({html.escape(staging_bundle.provider_subspecialty)})
        </div>
        <div style="font-size:12px; color:var(--text-primary); line-height:1.5;">
          {html.escape(staging_bundle.prompt_directive.strip())}
        </div>
      </div>

      <div style="display:grid; grid-template-columns: 1fr 1fr; gap:14px;">
        <div>
          <div class="card-panel" style="margin-bottom:12px;">
            <div class="card-title-bar">
              <h4 class="card-title">Mandatory Discrete Labs (LOINC-Matched)</h4>
              <span class="badge badge-mllp">{len(staging_bundle.deterministic_labs)} Matched</span>
            </div>
            <table class="clinical-table">
              <thead>
                <tr><th>LOINC</th><th>Test Name</th><th>Value</th><th>Date</th></tr>
              </thead>
              <tbody>{lab_rows}</tbody>
            </table>
          </div>

          <div class="card-panel" style="margin-bottom:0;">
            <div class="card-title-bar">
              <h4 class="card-title">Mandatory Medications &amp; Imaging Matches</h4>
            </div>
            <strong style="font-size:11.5px; color:var(--athena-navy);">Targeted Medications / DMT Trials:</strong>
            <ul style="margin:6px 0 10px 0; padding-left:18px; font-size:12px; line-height:1.6;">{med_items}</ul>
            <strong style="font-size:11.5px; color:var(--athena-navy);">Targeted Neuro-Imaging &amp; Procedures:</strong>
            <ul style="margin:6px 0 0 0; padding-left:18px; font-size:12px; line-height:1.6;">{img_items}</ul>
          </div>
        </div>

        <div>
          <div id="authorized-phi-rag" class="card-panel" style="margin-bottom:12px;">
            <div class="card-title-bar">
              <h4 class="card-title">Pre-Visit RAG Context Staging (SQLite TF-IDF Cosine Retrieval)</h4>
              <span class="badge badge-ack">ON-PREM SQLITE · ZERO CLOUD EGRESS</span>
            </div>
            {chunk_cards}
          </div>

          <div class="card-panel" style="margin-bottom:0;">
            <div class="card-title-bar" style="margin-bottom:6px;">
              <h4 class="card-title">Inbound C-CDA R2.1 XML Source</h4>
              <button type="button" class="btn btn-secondary" style="font-size:11px; padding:3px 10px;" onclick="toggleRaw('raw-ccda-xml')">Toggle C-CDA XML</button>
            </div>
            <div id="raw-ccda-xml" style="display:none;">
              <pre class="wire-box" style="max-height:260px;">{html.escape(raw_xml_preview)}</pre>
            </div>
          </div>
        </div>
      </div>
    </div>
    """

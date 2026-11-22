"""AthenaPractice Clinical Chart Summary & Flowsheet Views.

Renders LOINC-normalized lab panels, critical panic value callouts,
active problem lists, medication summaries, and historical flowsheet grids.
"""

import html
import json
from typing import Any, Dict, List, Optional

from app.clinical_seed_data import (
    SEED_PATIENTS,
    get_patient_clinic_encounters,
    get_reconciled_chart_items,
)
from app.templates.layout import render_patient_banner


def _merge_reconciled_observations(
    patient: Dict[str, Any],
    observations: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Merges accepted HIE C-CDA discrete labs into the local observation list without duplicates."""
    merged = list(observations or [])
    reconciled = get_reconciled_chart_items(patient)
    seen = {(str(o.get("loinc", "")), str(o.get("effective", ""))[:10]) for o in merged}
    for idx, lab in enumerate(reconciled.get("labs", []), start=1):
        code = str(lab.get("code", "")).strip()
        raw_date = str(lab.get("date", "")).strip()
        iso_date = (
            f"{raw_date[:4]}-{raw_date[4:6]}-{raw_date[6:8]}"
            if len(raw_date) == 8 and raw_date.isdigit()
            else (raw_date[:10] or "2026-11-01")
        )
        if (code, iso_date) in seen:
            continue
        seen.add((code, iso_date))
        obs_dict = {
            "id": f"reconciled-{code}-{idx}",
            "testName": lab.get("name", code),
            "loinc": code,
            "value": str(lab.get("value", "-")),
            "units": str(lab.get("unit", "")),
            "refRange": "External C-CDA Ref",
            "isCritical": False,
            "flagCode": "N",
            "flagDisplay": "Reconciled from HIE C-CDA",
            "effective": f"{iso_date}T12:00:00Z",
            "status": "Reconciled",
            "isHieReconciled": True,
            "sourceDocId": lab.get("source_doc_id", "C-CDA"),
            "sourceFacility": lab.get("source_facility", "External HIE"),
        }
        obs_dict["rawJson"] = json.dumps(
            {
                "resourceType": "Observation",
                "id": obs_dict["id"],
                "status": "final",
                "code": {"coding": [{"system": "http://loinc.org", "code": code, "display": obs_dict["testName"]}]},
                "subject": {"reference": f"Patient/{patient.get('id', '')}"},
                "effectiveDateTime": obs_dict["effective"],
                "valueString": f"{obs_dict['value']} {obs_dict['units']}".strip(),
                "extension": [{"url": "urn:hie:reconciled-from-ccda", "valueString": f"{obs_dict['sourceFacility']} ({obs_dict['sourceDocId']})"}],
            },
            indent=2,
        )
        merged.insert(0, obs_dict)
    return merged


def render_pending_orders_panel(
    patient: Dict[str, Any],
    pending_orders: Optional[List[Dict[str, Any]]] = None,
    next_url: str = "",
) -> str:
    """Renders pending CPOE orders awaiting QIE result check or inbound HL7 ORU^R01 on Port 6662."""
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
            status_badge = "<span class='badge badge-mllp'>Pending Outside Result (Check QIE or Receive HL7 :6662)</span>"
        prov_raw = str(order.get("ordering_provider", "")).split("^")
        prov_label = f"Dr. {prov_raw[2]} {prov_raw[1]}" if len(prov_raw) >= 3 else str(order.get("ordering_provider", ""))
        order_kind = str(order.get("order_kind") or "lab").upper()
        next_input = f'<input type="hidden" name="next_url" value="{html.escape(next_url)}">' if next_url else ""
        rows += f"""
        <div style="display:flex; justify-content:space-between; align-items:center; gap:12px; background:#fffbeb; border:1px solid #fde68a; border-left:4px solid #d97706; border-radius:4px; padding:10px 12px; margin-bottom:8px;">
          <div>
            <div style="font-size:12.5px; font-weight:700; color:#92400e;">
              &#9203; Order <code>{html.escape(str(order.get('order_id', '')))}</code> &middot; <span class="badge badge-warn">{html.escape(order_kind)}</span> {html.escape(str(order.get('panel_name', '')))}
            </div>
            <div style="font-size:11.5px; color:#78350f; margin-top:2px;">
              Priority: <strong>{html.escape(str(order.get('order_priority', 'STAT')))}</strong> &middot; Ordered by {html.escape(prov_label)} &middot; Performing: {html.escape(str(order.get('performing_facility', 'External Reference Partner')))} &middot; {status_badge}
            </div>
          </div>
          <form method="post" action="/api/hie/orders/{html.escape(str(order.get('order_id', '')))}/fulfill" style="margin:0;">
            <input type="hidden" name="patient_id" value="{html.escape(str(pid))}">
            {next_input}
            <button type="submit" class="btn btn-primary" style="white-space:nowrap;">&#128269; Check QIE for Order Result</button>
          </form>
        </div>
        """

    return f"""
    <div class="card-panel" style="border-color:#fde68a; background:#fffdf5;">
      <div class="card-title-bar">
        <div>
          <h3 class="card-title" style="color:#92400e;">&#9203; Pending Orders &amp; Outside Results Queue (CPOE)</h3>
          <span style="font-size:11.5px; color:#78350f;">Ordered via <code>ORM^O01</code> &mdash; query QIE for the patient&apos;s order result or receive inbound HL7 <code>ORU^R01</code> on Mirth Port 6662</span>
        </div>
        <span class="badge badge-warn">{len(pending_orders)} Pending</span>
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


def render_orders_page(
    patient: Dict[str, Any],
    pending_orders: Optional[List[Dict[str, Any]]] = None,
    completed_orders: Optional[List[Dict[str, Any]]] = None,
    observations: Optional[List[Dict[str, Any]]] = None,
    flash_msg: Optional[str] = None,
) -> str:
    """Renders the dedicated Orders & Pending Results view showing Patient -> Order -> Attached Result linkage."""
    observations = _merge_reconciled_observations(patient, observations or [])
    banner = render_patient_banner(patient, active_subtab="orders", observations=observations)
    pid = str(patient.get("id", ""))
    pending_list = pending_orders or []
    completed_list = completed_orders or []

    flash_html = ""
    if flash_msg:
        flash_html = f"""
        <div style="background:#ecfdf5; border:1px solid #6ee7b7; border-left:4px solid #059669; border-radius:4px; padding:10px 14px; margin-bottom:14px; font-size:12px; color:#065f46;">
          <strong>&#10003; {html.escape(flash_msg)}</strong>
        </div>
        """

    pending_html = render_pending_orders_panel(
        patient,
        pending_list,
        next_url=f"/chart/orders?patient_id={pid}",
    )
    if not pending_html:
        pending_html = """
        <div class="card-panel" style="background:#fbfcfe;">
          <div class="card-title-bar">
            <div>
              <h3 class="card-title">Pending Orders &amp; Outside Results Queue (CPOE)</h3>
              <span style="font-size:11.5px; color:var(--text-muted);">No pending outside orders. Place a lab panel, imaging study, or outside consult to track fulfillment here.</span>
            </div>
            <button type="button" class="btn btn-primary" onclick="openModal('modal-transmit-lab')">+ Place CPOE Order</button>
          </div>
        </div>
        """

    completed_rows = ""
    if completed_list:
        for co in completed_list:
            oid = str(co.get("order_id", ""))
            doc_id = str(co.get("attached_doc_id") or f"DOC-{oid}")
            kind = str(co.get("order_kind") or "lab").lower()
            attached_results = co.get("attached_results") or []
            res_summary = "; ".join(
                f"{r.get('label', '')}: {r.get('value', '')} {r.get('unit', '')}".strip()
                for r in attached_results[:3]
            )
            if len(attached_results) > 3:
                res_summary += f" (+{len(attached_results) - 3} more)"
            flowsheet_link = (
                f'<a class="btn btn-secondary" style="padding:3px 8px; font-size:11px; text-decoration:none;" href="/chart/flowsheet?patient_id={html.escape(pid)}">&#128202; View in Flowsheet</a>'
                if kind == "lab"
                else ""
            )
            completed_rows += f"""
            <tr>
              <td><code>{html.escape(oid)}</code><br><span class="badge badge-normal">{html.escape(kind.upper())}</span></td>
              <td><strong>{html.escape(str(co.get('panel_name', '')))}</strong><br><span style="font-size:11px; color:var(--text-muted);">{html.escape(str(co.get('performing_facility', '')))}</span></td>
              <td><span class="badge badge-mllp">{html.escape(str(co.get('fulfillment_route', 'QIE Query')))}</span><br><span style="font-size:11px; color:var(--text-muted);">{html.escape(str(co.get('fulfilled_at', '')))}</span></td>
              <td style="font-size:11.5px;">{html.escape(res_summary or str(co.get('attached_report', ''))[:120])}</td>
              <td>
                <div style="display:flex; gap:6px; flex-wrap:wrap;">
                  <a class="btn btn-primary" style="padding:3px 8px; font-size:11px; text-decoration:none;" href="/chart/encounters?patient_id={html.escape(pid)}&doc_id={html.escape(doc_id)}">&#128196; Source Lab/Doc Report</a>
                  {flowsheet_link}
                </div>
              </td>
            </tr>
            """
    else:
        completed_rows = "<tr><td colspan='5' style='text-align:center; padding:24px; color:var(--text-muted);'>No completed outside orders yet. Click <strong>Check QIE for Order Result</strong> on a pending order or send an HL7 <code>ORU^R01</code> to Port 6662.</td></tr>"

    return f"""
    {banner}
    {flash_html}
    {pending_html}

    <div class="card-panel">
      <div class="card-title-bar">
        <div>
          <h3 class="card-title">Completed Orders &amp; Attached Outside Results (<code>Patient/{html.escape(pid)}</code> &rarr; <code>Order</code> &rarr; <code>Document + Flowsheet</code>)</h3>
          <span style="font-size:11.5px; color:var(--text-muted);">Every fulfilled order attaches its structured result, creates a formal <code>DOC-&lt;order_id&gt;</code> report in Clinic Encounters &amp; Docs, and syncs lab analytes to Flowsheet / Labs.</span>
        </div>
        <button type="button" class="btn btn-primary" onclick="openModal('modal-transmit-lab')">+ Place New CPOE Order</button>
      </div>
      <table class="clinical-table">
        <thead>
          <tr>
            <th>Order ID</th>
            <th>Orderable &amp; Performing Facility</th>
            <th>Fulfillment Route</th>
            <th>Attached Result Summary</th>
            <th>Linked Chart Artifacts</th>
          </tr>
        </thead>
        <tbody>
          {completed_rows}
        </tbody>
      </table>
    </div>
    """


def render_chart_summary_page(
    patient: Dict[str, Any],
    observations: List[Dict[str, Any]],
    recent_audit: List[Dict[str, Any]],
    pending_orders: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Renders the comprehensive clinical chart summary view."""
    observations = _merge_reconciled_observations(patient, observations)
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
    reconciled = get_reconciled_chart_items(patient)
    if has_hyperkalemia:
        problem_items.append(
            "<li><strong>Hyperkalemia (E87.5)</strong> &middot; Flagged via Chemistry Panel <span class='badge badge-panic' style='margin-left:6px;'>Active Alert</span></li>"
        )
    existing_prob_codes = {str(p.get("code", "")).upper() for p in (raw_problems or [])}
    for rprob in reconciled.get("problems", []):
        pcode = str(rprob.get("code", "")).strip()
        if pcode.upper() not in existing_prob_codes:
            problem_items.append(
                f"<li><strong>{html.escape(str(rprob.get('name', '')))} ({html.escape(pcode)})</strong> "
                f"<span class='badge badge-normal' style='margin-left:6px;'>&#10003; Reconciled from HIE C-CDA</span></li>"
            )
    problem_list_html = "\n            ".join(problem_items)

    meds_source = list(
        patient.get("medications")
        or (
            seed_prof.get("medications")
            if seed_prof
            else [
                "Lisinopril 10 mg Oral Tablet · Daily",
                "Metformin 500 mg Oral Tablet · Twice Daily",
                "Atorvastatin 20 mg Oral Tablet · At Bedtime",
            ]
        )
    )
    meds_li_list = [f"<li>{html.escape(str(m))}</li>" for m in meds_source]
    for rmed in reconciled.get("medications", []):
        mname = str(rmed.get("name", "")).strip()
        if mname:
            meds_li_list.append(
                f"<li><strong>{html.escape(mname)}</strong> &middot; {html.escape(str(rmed.get('status', 'Active')))} "
                f"<span class='badge badge-normal' style='margin-left:6px;'>&#10003; Reconciled from HIE C-CDA</span></li>"
            )
    meds_list_html = "\n            ".join(meds_li_list)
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
              <td><span class="badge {'badge-warn' if e.get('is_external_ccda') else 'badge-mllp'}">{html.escape(str(e['encounter_type']))}</span></td>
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
            if obs.get("isHieReconciled"):
                flag_badge = "<span class='badge badge-mllp'>HIE C-CDA RECONCILED</span>"
            elif obs.get("isCritical"):
                flag_badge = f"<span class='badge badge-panic'>{obs.get('flagCode', 'HH')} CRITICAL</span>"
            elif obs.get("flagCode") in ("H", "L"):
                flag_badge = f"<span class='badge badge-warn'>{obs.get('flagCode')} ABNORMAL</span>"
            else:
                flag_badge = "<span class='badge badge-normal'>NORMAL</span>"

            src_doc_id = obs.get("source_doc_id") or f"ENC-LAB-BASE-{patient.get('id', '')}"
            obs_rows += f"""
            <tr class="{'highlight-panic' if obs.get('isCritical') else ''}">
              <td><strong>{html.escape(str(obs['testName']))}</strong><br><span style="color:var(--text-muted); font-size:10.5px;">LOINC: {html.escape(str(obs['loinc']))}</span></td>
              <td><strong>{html.escape(str(obs['value']))}</strong> {html.escape(str(obs['units']))}</td>
              <td>{html.escape(str(obs['refRange'] or 'N/A'))}</td>
              <td>{flag_badge}</td>
              <td>{html.escape(str(obs['effective'][:19].replace('T', ' ')))}</td>
              <td><a href="/chart/encounters?patient_id={html.escape(str(patient.get('id', '')))}&doc_id={html.escape(str(src_doc_id))}" style="font-size:11px; color:var(--athena-blue); font-weight:600; text-decoration:none;">&#128196; Source Lab Doc</a></td>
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
    observations = _merge_reconciled_observations(patient, observations)
    banner = render_patient_banner(patient, active_subtab="flowsheet", observations=observations)
    pending_html = render_pending_orders_panel(patient, pending_orders)

    rows = ""
    if observations:
        for idx, obs in enumerate(observations):
            if obs.get("isHieReconciled"):
                flag_badge = "<span class='badge badge-mllp'>HIE C-CDA RECONCILED</span>"
            elif obs.get("isCritical"):
                flag_badge = f"<span class='badge badge-panic'>{obs.get('flagCode', 'HH')} CRITICAL</span>"
            elif obs.get("flagCode") in ("H", "L"):
                flag_badge = f"<span class='badge badge-warn'>{obs.get('flagCode')} ABNORMAL</span>"
            else:
                flag_badge = "<span class='badge badge-normal'>NORMAL</span>"

            raw_id = f"raw-obs-{idx}"
            src_doc_id = obs.get("source_doc_id") or f"ENC-LAB-BASE-{patient.get('id', '')}"
            rows += f"""
            <tr class="{'highlight-panic' if obs.get('isCritical') else ''}">
              <td><strong>{html.escape(str(obs['testName']))}</strong></td>
              <td><code>{html.escape(str(obs['loinc']))}</code></td>
              <td><span style="font-size:13px; font-weight:700;">{html.escape(str(obs['value']))}</span> {html.escape(str(obs['units']))}</td>
              <td>{html.escape(str(obs['refRange'] or 'N/A'))}</td>
              <td>{flag_badge}</td>
              <td>{html.escape(str(obs['effective'][:19].replace('T', ' ')))}</td>
              <td><a href="/chart/encounters?patient_id={html.escape(str(patient.get('id', '')))}&doc_id={html.escape(str(src_doc_id))}" style="font-size:11px; color:var(--athena-blue); font-weight:600; text-decoration:none;">&#128196; Source Lab Doc</a></td>
              <td>
                <button type="button" class="btn btn-secondary" style="padding:2px 6px; font-size:10.5px;" onclick="toggleRaw('{raw_id}')">View FHIR JSON</button>
              </td>
            </tr>
            <tr id="{raw_id}" style="display:none; background:#fbfcfe;">
              <td colspan="8">
                <pre class="wire-box">{html.escape(str(obs['rawJson']))}</pre>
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


def _render_document_viewer_beneath(
    patient: Dict[str, Any],
    enc: Dict[str, Any],
) -> str:
    """Renders the embedded multi-format Document Viewer beneath the clinical file list."""
    is_ext = bool(enc.get("is_external_ccda"))
    doc_format = str(enc.get("doc_format") or ("PDF" if enc.get("category") in ("procedure", "neurodiagnostics") else "TXT"))
    is_pdf = "PDF" in doc_format.upper()
    dos = str(enc.get("date_of_service") or str(enc.get("date", ""))[:10])
    facility = str(enc.get("facility") or "St. Jude Neurology Clinic")
    provider = str(enc.get("provider") or "Dr. Marcus Welch, MD")
    eid = str(enc.get("encounter_id") or "")

    if is_ext:
        toolbar_badge = '<span class="badge badge-warn">&#127760; OUTSIDE HIE RECORD VIEWER</span>'
    elif is_pdf:
        toolbar_badge = '<span class="badge badge-panic" style="background:#dc2626; color:#fff;">&#128209; PDF DOCUMENT VIEWER</span>'
    else:
        toolbar_badge = '<span class="badge badge-mllp">&#128196; PLAIN-TEXT NOTE VIEWER</span>'

    vitals = enc.get("vitals", {})
    vitals_line = " | ".join(f"{k}: {v}" for k, v in vitals.items())

    raw_text_doc = (
        f"========================================================================\n"
        f"ORIGIN      : {'OUTSIDE HIE RECORD (Ext MRN: ' + str(enc.get('external_mrn', '')) + ')' if is_ext else 'INTERNAL CLINIC EMR'}\n"
        f"FACILITY    : {facility}\n"
        f"PROVIDER    : {provider}\n"
        f"DATE OF SVC : {dos} ({enc.get('date', '')})\n"
        f"DOCUMENT ID : {eid} | TYPE: {enc.get('encounter_type', '')} | FORMAT: {doc_format}\n"
        f"PATIENT     : {patient.get('name', '')} (MRN: {patient.get('mrn', '')}, DOB: {patient.get('dob', '')})\n"
        f"VITALS/META : {vitals_line}\n"
        f"========================================================================\n\n"
        f"1. CHIEF COMPLAINT / SUMMARY\n{enc.get('chief_complaint', '')}\n\n"
        f"2. CLINICAL NARRATIVE / HPI\n{enc.get('hpi', '')}\n\n"
        f"3. NEUROLOGICAL EXAM / PROCEDURE FINDINGS\n{enc.get('exam_or_findings', '')}\n\n"
        f"4. ASSESSMENT & DIFFERENTIAL\n{enc.get('assessment', '')}\n\n"
        f"5. PLAN, ORDERS & DISPOSITION\n{enc.get('plan', '')}\n\n"
        f"------------------------------------------------------------------------\n"
        f"SIGNATURE   : {provider} | Status: {enc.get('status', 'Signed & Locked')}\n"
    )

    if is_pdf or is_ext:
        ext_banner = ""
        if is_ext:
            ext_banner = f"""
            <div style="background:#fffbeb; border:1px solid #fcd34d; border-left:4px solid #d97706; border-radius:4px; padding:8px 12px; margin-bottom:14px; font-size:11.5px; color:#92400e;">
              <strong>&#127760; OUTSIDE HIE RECORD</strong> &middot;
              Originating Facility: <strong>{html.escape(facility)}</strong> &middot;
              Ext MRN: <code>{html.escape(str(enc.get('external_mrn', '')))}</code> &middot;
              Facility OID: <code>{html.escape(str(enc.get('facility_oid', '')))}</code> &middot;
              Source C-CDA: <code>{html.escape(str(enc.get('source_doc_id', '')))}</code>
            </div>
            """
        vitals_pills = "".join(
            f'<span style="background:#f1f5f9; border:1px solid #cbd5e1; border-radius:3px; padding:3px 8px; font-size:11px;">'
            f'<strong>{html.escape(str(k))}:</strong> {html.escape(str(v))}</span>'
            for k, v in vitals.items()
        )
        formatted_canvas = f"""
        <div style="background:#e2e8f0; padding:18px; border-radius:4px;">
          <div style="max-width:860px; margin:0 auto; background:#ffffff; border:1px solid #cbd5e1; box-shadow:0 4px 14px rgba(15,23,42,0.12); border-radius:3px; padding:24px 28px;">
            <div style="display:flex; justify-content:space-between; align-items:flex-start; border-bottom:2px solid #0f172a; padding-bottom:10px; margin-bottom:14px;">
              <div>
                <div style="font-size:13px; font-weight:800; letter-spacing:0.04em; color:#0f172a; text-transform:uppercase;">
                  {('&#127760; ' + html.escape(facility)) if is_ext else '&#127973; ST. JUDE NEUROLOGY CLINIC'}
                </div>
                <div style="font-size:11px; color:#475569;">{html.escape(str(enc.get('department', '')))} &middot; {html.escape(str(enc.get('encounter_type', '')))}</div>
              </div>
              <div style="text-align:right; font-size:11px; color:#475569;">
                <div><strong>Page 1 of 1</strong> &middot; {html.escape(doc_format)}</div>
                <div>Doc ID: <code>{html.escape(eid)}</code></div>
              </div>
            </div>

            {ext_banner}

            <div style="display:grid; grid-template-columns:repeat(3, 1fr); gap:8px; background:#f8fafc; border:1px solid #e2e8f0; padding:10px 12px; border-radius:4px; margin-bottom:14px; font-size:11.5px;">
              <div><strong>Patient:</strong> {html.escape(str(patient.get('name', '')))}</div>
              <div><strong>Local MRN:</strong> <code>{html.escape(str(patient.get('mrn', '')))}</code></div>
              <div><strong>DOB:</strong> {html.escape(str(patient.get('dob', '')))}</div>
              <div><strong>Date of Service:</strong> {html.escape(dos)}</div>
              <div><strong>Facility:</strong> {html.escape(facility)}</div>
              <div><strong>Provider:</strong> {html.escape(provider)}</div>
            </div>

            <div style="display:flex; flex-wrap:wrap; gap:6px; margin-bottom:14px;">
              {vitals_pills}
            </div>

            <h4 style="margin:0 0 8px 0; font-size:14px; color:#0f172a;">{html.escape(str(enc.get('title', '')))}</h4>

            <div style="font-size:12.5px; line-height:1.6; color:#1e293b;">
              <p style="margin:0 0 10px 0;"><strong>Indication / Summary:</strong> {html.escape(str(enc.get('chief_complaint', '')))}</p>
              <p style="margin:0 0 10px 0;"><strong>Clinical History / Narrative:</strong> {html.escape(str(enc.get('hpi', '')))}</p>
              <p style="margin:0 0 10px 0;"><strong>Procedure / Exam Findings:</strong> {html.escape(str(enc.get('exam_or_findings', '')))}</p>
              <p style="margin:0 0 10px 0;"><strong>Impression / Assessment:</strong> {html.escape(str(enc.get('assessment', '')))}</p>
              <p style="margin:0 0 0 0;"><strong>Recommendations &amp; Plan:</strong> {html.escape(str(enc.get('plan', '')))}</p>
            </div>

            <div style="margin-top:18px; padding-top:10px; border-top:1px solid #cbd5e1; display:flex; justify-content:space-between; font-size:11.5px; color:#475569;">
              <span>Electronically Authenticated by <strong>{html.escape(provider)}</strong></span>
              <span>Status: <strong>{html.escape(str(enc.get('status', 'Signed & Locked')))}</strong></span>
            </div>
          </div>
        </div>
        """
    else:
        formatted_canvas = f"""
        <div style="background:#f8fafc; border:1px solid #cbd5e1; border-radius:4px; padding:18px 22px;">
          <div style="border-bottom:1px solid #cbd5e1; padding-bottom:10px; margin-bottom:12px; display:flex; justify-content:space-between; flex-wrap:wrap; gap:8px;">
            <div>
              <strong style="font-size:13.5px; color:var(--athena-navy);">{html.escape(str(enc.get('title', '')))}</strong>
              <div style="font-size:11.5px; color:var(--text-muted);">
                Facility: <strong>{html.escape(facility)}</strong> &middot;
                Provider: <strong>{html.escape(provider)}</strong> &middot;
                Date of Service: <strong>{html.escape(dos)}</strong> &middot;
                <code>{html.escape(eid)}</code>
              </div>
            </div>
            <span class="badge badge-normal">{html.escape(str(enc.get('status', 'Signed & Locked')))}</span>
          </div>
          <div style="font-family: 'Consolas', 'Courier New', monospace; font-size:12px; line-height:1.65; color:#0f172a; background:#ffffff; border:1px solid #e2e8f0; border-radius:4px; padding:14px 16px;">
            <div style="color:#475569; margin-bottom:8px;">VITALS: {html.escape(vitals_line)}</div>
            <div style="margin-bottom:8px;"><strong>CHIEF COMPLAINT:</strong> {html.escape(str(enc.get('chief_complaint', '')))}</div>
            <div style="margin-bottom:8px;"><strong>HPI / INTERVAL HISTORY:</strong> {html.escape(str(enc.get('hpi', '')))}</div>
            <div style="margin-bottom:8px;"><strong>NEUROLOGICAL EXAM / FINDINGS:</strong> {html.escape(str(enc.get('exam_or_findings', '')))}</div>
            <div style="margin-bottom:8px;"><strong>ASSESSMENT:</strong> {html.escape(str(enc.get('assessment', '')))}</div>
            <div style="margin-bottom:10px;"><strong>PLAN &amp; ORDERS:</strong> {html.escape(str(enc.get('plan', '')))}</div>
            <div style="border-top:1px dashed #cbd5e1; padding-top:8px; color:#475569;">SIGNED: {html.escape(provider)} ({html.escape(str(enc.get('status', 'Signed & Locked')))})</div>
          </div>
        </div>
        """

    return f"""
    <div class="card-panel" style="margin-top:14px; padding:0; overflow:hidden; border-color:#94a3b8;">
      <div style="background:#1e293b; color:#f8fafc; padding:10px 14px; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
        <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
          {toolbar_badge}
          <strong style="font-size:12.5px;">{html.escape(str(enc.get('title', '')))}</strong>
          <span style="font-size:11px; color:#cbd5e1;">&middot; DOS: {html.escape(dos)} &middot; {html.escape(facility)} &middot; {html.escape(provider)}</span>
        </div>
        <div style="display:flex; gap:6px; flex-wrap:wrap;">
          <button type="button" class="btn btn-primary" style="font-size:11px; padding:3px 9px;" onclick="document.getElementById('viewer-doc-pane').style.display='block'; document.getElementById('viewer-raw-txt-pane').style.display='none'; document.getElementById('raw-enc-fhir-json').style.display='none';">&#128196; Document View</button>
          <button type="button" class="btn btn-secondary" style="font-size:11px; padding:3px 9px;" onclick="document.getElementById('viewer-doc-pane').style.display='none'; document.getElementById('viewer-raw-txt-pane').style.display='block'; document.getElementById('raw-enc-fhir-json').style.display='none';">&#9000;&#65039; Raw Monospace Text</button>
          <button type="button" class="btn btn-secondary" style="font-size:11px; padding:3px 9px;" onclick="toggleRaw('raw-enc-fhir-json')">&#123; &#125; FHIR DocumentReference JSON</button>
        </div>
      </div>

      <div id="viewer-doc-pane" style="padding:12px;">
        {formatted_canvas}
      </div>

      <div id="viewer-raw-txt-pane" style="display:none; padding:12px;">
        <pre class="wire-box" style="max-height:420px;">{html.escape(raw_text_doc)}</pre>
      </div>

      <div id="raw-enc-fhir-json" style="display:none; padding:0 12px 12px 12px;">
        <pre class="wire-box" style="max-height:260px;">{html.escape(str(enc.get('fhirBundleJson', '{}')))}</pre>
      </div>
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
    """Renders the EMR clinical document file list with an embedded multi-format viewer beneath."""
    observations = _merge_reconciled_observations(patient, observations or [])
    banner = render_patient_banner(patient, active_subtab="encounters", observations=observations)
    pid = html.escape(str(patient.get("id", "")))

    categories = [
        ("all", "All Documents &amp; Encounters"),
        ("office_visit", "Office Visit Notes (TXT)"),
        ("procedure", "Procedure &amp; Infusion Reports (PDF)"),
        ("neurodiagnostics", "Neurodiagnostics &middot; EEG / EMG (PDF)"),
        ("triage", "Triage &amp; Lab Calls (TXT)"),
        ("external_ccda", "&#127760; Outside HIE Records"),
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
            is_ext = bool(enc.get("is_external_ccda"))
            dos = str(enc.get("date_of_service") or str(enc.get("date", ""))[:10])
            facility = str(enc.get("facility") or "St. Jude Neurology Clinic")
            provider = str(enc.get("provider") or "Dr. Marcus Welch, MD")
            doc_fmt = str(enc.get("doc_format") or "TXT")

            row_style = (
                'style="background:#eef6fd; border-left:3px solid var(--athena-blue);"'
                if is_sel
                else ('style="border-left:3px solid #d97706; background:#fffdf7;"' if is_ext else "")
            )
            origin_badge = (
                '<span class="badge badge-warn" title="Pulled from External HIE C-CDA">&#127760; OUTSIDE HIE</span>'
                if is_ext
                else '<span class="badge badge-normal" title="Internal Clinic Record">&#127973; INTERNAL</span>'
            )
            fac_extra = (
                f'<div style="font-size:10.5px; color:var(--text-muted);">Ext MRN: <code>{html.escape(str(enc.get("external_mrn", "")))}</code></div>'
                if is_ext
                else f'<div style="font-size:10.5px; color:var(--text-muted);">{html.escape(str(enc.get("department", "")))}</div>'
            )
            fmt_badge_cls = "badge-panic" if "PDF" in doc_fmt and not is_ext else ("badge-warn" if is_ext else "badge-mllp")
            btn_cls = "btn-primary" if is_sel else "btn-secondary"
            btn_lbl = "Viewing Below" if is_sel else "Open in Viewer"
            enc_rows += f"""
            <tr {row_style}>
              <td style="white-space:nowrap;">{origin_badge}</td>
              <td style="white-space:nowrap;"><strong>{html.escape(dos)}</strong><br><span style="font-size:10.5px; color:var(--text-muted);"><code>{html.escape(str(eid))}</code></span></td>
              <td><strong>{html.escape(facility)}</strong>{fac_extra}</td>
              <td style="white-space:nowrap;">{html.escape(provider)}</td>
              <td>
                <span class="badge {fmt_badge_cls}" style="font-size:10px; margin-right:4px;">{html.escape(doc_fmt)}</span>
                <strong>{html.escape(str(enc.get('title', '')))}</strong>
                <div style="font-size:10.5px; color:var(--text-muted);">{html.escape(str(enc.get('encounter_type', '')))}</div>
              </td>
              <td style="white-space:nowrap;">
                <a class="btn {btn_cls}" style="padding:3px 10px; font-size:11px; text-decoration:none;" href="/chart/encounters?patient_id={pid}&amp;category={html.escape(category)}&amp;encounter_id={html.escape(str(eid))}">{btn_lbl}</a>
              </td>
            </tr>
            """
    else:
        enc_rows = "<tr><td colspan='6' style='text-align:center; padding:24px; color:var(--text-muted);'>No clinic documents or outside HIE records match this filter category.</td></tr>"

    viewer_html = _render_document_viewer_beneath(patient, selected_encounter) if selected_encounter else ""

    return f"""
    {banner}

    <div class="card-panel">
      <div class="card-title-bar">
        <div>
          <h3 class="card-title">Direct Clinic EMR Encounters &amp; Clinical Document List</h3>
          <span style="font-size:11.5px; color:var(--text-muted);">St. Jude Neurology Clinic Longitudinal Records &amp; Pulled Outside HIE Documents ({total_encounter_count or len(encounters)} files for <strong>{html.escape(str(patient.get('name', '')))}</strong>)</span>
        </div>
        <span class="badge badge-normal">ST. JUDE NEUROLOGY CLINIC · DOCUMENT REPOSITORY</span>
      </div>

      <div style="display:flex; flex-wrap:wrap; gap:8px; margin-bottom:12px;">
        {filter_pills}
      </div>

      <table class="clinical-table">
        <thead>
          <tr>
            <th>Origin</th>
            <th>Date of Service</th>
            <th>Facility</th>
            <th>Provider</th>
            <th>Document / Format</th>
            <th>Viewer</th>
          </tr>
        </thead>
        <tbody>
          {enc_rows}
        </tbody>
      </table>
    </div>

    {viewer_html}
    """


def _render_store_section_buttons(
    pid: str,
    mrn: str,
    provider_npi: str,
    doc_source: str,
    doc_key: str,
    section_title: str,
    section_type: str,
    section_text: str,
    stored_match: Optional[Dict[str, Any]],
) -> str:
    """Renders controls to save an outside C-CDA section copy into the Clinic Document List."""
    if stored_match:
        stored_id = html.escape(str(stored_match.get("encounter_id", "")))
        return f"""
        <div style="display:flex; flex-wrap:wrap; gap:6px; align-items:center; margin-top:8px;">
          <span class="badge badge-normal">&#10003; In Document List ({stored_id})</span>
          <a class="btn btn-primary" style="padding:3px 9px; font-size:11px; text-decoration:none;" href="/chart/encounters?patient_id={html.escape(pid)}&amp;encounter_id={stored_id}">&#128194; Open in Document Viewer</a>
        </div>
        """

    return f"""
    <form method="post" action="/api/hie/ccda/store-section" style="display:flex; flex-wrap:wrap; gap:6px; margin-top:8px;">
      <input type="hidden" name="patient_id" value="{html.escape(pid)}">
      <input type="hidden" name="mrn" value="{html.escape(mrn)}">
      <input type="hidden" name="provider_npi" value="{html.escape(provider_npi)}">
      <input type="hidden" name="doc_source" value="{html.escape(doc_source)}">
      <input type="hidden" name="doc_key" value="{html.escape(doc_key)}">
      <input type="hidden" name="section_title" value="{html.escape(section_title)}">
      <input type="hidden" name="section_type" value="{html.escape(section_type)}">
      <input type="hidden" name="section_text" value="{html.escape(section_text)}">
      <button type="submit" name="open_side_by_side" value="0" class="btn btn-secondary" style="padding:3px 9px; font-size:11px;">&#128229; Save to Document List</button>
      <button type="submit" name="open_side_by_side" value="1" class="btn btn-primary" style="padding:3px 9px; font-size:11px;">&#128194; Save &amp; Open in Document Viewer</button>
    </form>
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
    mpi_crosswalk: Optional[Dict[str, Any]] = None,
    parsed_sections: Optional[List[Dict[str, Any]]] = None,
    reconciled_items: Optional[Dict[str, List[Dict[str, Any]]]] = None,
    stored_ccda_encounters: Optional[List[Dict[str, Any]]] = None,
    flash_msg: Optional[str] = None,
) -> str:
    """Renders the HIE PIX/PDQ + XDS.b C-CDA Referral Intake, Reconciliation & Encounter Filing view."""
    observations = _merge_reconciled_observations(patient, observations or [])
    banner = render_patient_banner(patient, active_subtab="referrals", observations=observations)
    pid = str(patient.get("id", ""))
    mrn = str(patient.get("mrn", ""))
    reconciled = reconciled_items or {"labs": [], "medications": [], "problems": []}
    stored_list = stored_ccda_encounters or []

    sched_tabs_html = f"""
    <div style="display:flex; gap:8px; margin-bottom:12px; border-bottom:1px solid var(--border-light); padding-bottom:10px;">
      <a href="/scheduling" class="btn btn-secondary" style="text-decoration:none; font-size:12px;">&#128197; Clinic Schedule Grid &amp; 2-Business-Day QIE Sweeper</a>
      <a href="/chart/referrals?patient_id={html.escape(pid)}" class="btn btn-primary" style="text-decoration:none; font-size:12px;">&#128450;&#65039; Patient QIE / C-CDA Referral Inspector &amp; Reconciler</a>
    </div>
    """

    flash_html = ""
    if flash_msg:
        flash_html = f"""
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; background:#ecfdf5; border:1px solid #6ee7b7; border-left:4px solid #059669; border-radius:4px; padding:10px 14px; margin-bottom:14px; font-size:12px; color:#065f46;">
          <div><strong>&#10003; {html.escape(flash_msg)}</strong></div>
          <div style="display:flex; gap:8px;">
            <a class="btn btn-secondary" style="padding:3px 9px; font-size:11px; text-decoration:none;" href="/chart/flowsheet?patient_id={html.escape(pid)}">View Flowsheet</a>
            <a class="btn btn-secondary" style="padding:3px 9px; font-size:11px; text-decoration:none;" href="/chart/encounters?patient_id={html.escape(pid)}">View Clinic Encounters</a>
          </div>
        </div>
        """

    mpi_html = ""
    if mpi_crosswalk:
        ext_badges = "".join(
            f'<span class="badge badge-mllp" style="font-size:10.5px;">{html.escape(str(lnk["facility"]))}: <code>{html.escape(str(lnk["external_mrn"]))}</code> (OID {html.escape(str(lnk["facility_oid"]))})</span>'
            for lnk in mpi_crosswalk.get("external_links", [])
        )
        mpi_html = f"""
        <div style="background:#f5f9fc; border:1px solid #c5ddf0; border-left:4px solid var(--athena-navy); border-radius:4px; padding:10px 12px; margin-bottom:14px;">
          <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; margin-bottom:6px;">
            <div>
              <strong style="font-size:12px; color:var(--athena-navy);">HIE Master Patient Index (PIX/PDQ) &amp; XDS.b Identifier Cross-Walk</strong>
              <div style="font-size:11px; color:var(--text-muted);">{html.escape(str(mpi_crosswalk.get('query_protocol', '')))} &middot; Matched on {html.escape(str(mpi_crosswalk.get('demographics_matched', '')))}</div>
            </div>
            <form method="post" action="/api/hie/xds/query" style="margin:0;">
              <input type="hidden" name="patient_id" value="{html.escape(pid)}">
              <input type="hidden" name="mrn" value="{html.escape(mrn)}">
              <input type="hidden" name="provider_npi" value="{html.escape(provider_npi)}">
              <input type="hidden" name="doc_source" value="{html.escape(doc_source)}">
              <button type="submit" class="btn btn-secondary" style="padding:4px 10px; font-size:11px;">&#128260; Re-Query Regional HIE Registry (ITI-18)</button>
            </form>
          </div>
          <div style="font-size:11.5px; margin-bottom:6px;">
            <strong>Local Clinic Identifier:</strong> <code>St. Jude MRN {html.escape(str(mpi_crosswalk.get('local_mrn', '')))}</code>
            (<code>{html.escape(str(mpi_crosswalk.get('local_assigning_authority', '')))}</code>) &rarr;
            <strong>Regional Enterprise MPI:</strong> <span class="badge badge-normal">{html.escape(str(mpi_crosswalk.get('empi_id', '')))}</span>
          </div>
          <div style="display:flex; flex-wrap:wrap; gap:5px; align-items:center;">
            <strong style="font-size:11px; color:var(--text-muted);">Cross-Walked External Facility Patient IDs:</strong>
            {ext_badges}
          </div>
        </div>
        """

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

    doc_lookup_by_id = {d.get("doc_id", ""): d for d in (ccda_catalog or [])}
    default_doc_meta = (
        next((d for d in (ccda_catalog or []) if d.get("key") == doc_source), None)
        or ((ccda_catalog or [{}])[0] if ccda_catalog else {})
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
              <td>{html.escape(str(item.get('facility', '')))}<br><span class="badge badge-mllp" style="font-size:10px;">Ext MRN: {html.escape(str(item.get('external_mrn', '')))}</span> <span style="font-size:10px; color:var(--text-muted);">OID {html.escape(str(item.get('facility_oid', '')))}</span></td>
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
                <th>External Facility &amp; Ext MRN</th>
                <th>Author</th>
                <th>Inspect</th>
              </tr>
            </thead>
            <tbody>{reg_rows}</tbody>
          </table>
        </div>
        """

    reconciled_lab_keys = {(str(x.get("code", "")), str(x.get("date", ""))) for x in reconciled.get("labs", [])}
    reconciled_lab_codes = {str(x.get("code", "")) for x in reconciled.get("labs", [])}

    # Discrete LOINC Labs with Accept & Reconcile controls
    lab_rows = ""
    if staging_bundle.deterministic_labs:
        for lab in staging_bundle.deterministic_labs:
            lcode = str(lab.get("code", "-"))
            ldate = str(lab.get("date", "-"))
            is_rec = (lcode, ldate) in reconciled_lab_keys or lcode in reconciled_lab_codes
            if is_rec:
                rec_cell = "<span class='badge badge-normal'>&#10003; Reconciled in Flowsheet</span>"
            else:
                rec_cell = f"""
                <form method="post" action="/api/hie/ccda/reconcile" style="margin:0;">
                  <input type="hidden" name="patient_id" value="{html.escape(pid)}">
                  <input type="hidden" name="mrn" value="{html.escape(mrn)}">
                  <input type="hidden" name="provider_npi" value="{html.escape(provider_npi)}">
                  <input type="hidden" name="doc_source" value="{html.escape(doc_source)}">
                  <input type="hidden" name="reconcile_type" value="lab">
                  <input type="hidden" name="code" value="{html.escape(lcode)}">
                  <input type="hidden" name="name" value="{html.escape(str(lab.get('name', '-')))}">
                  <input type="hidden" name="value" value="{html.escape(str(lab.get('value', '-')))}">
                  <input type="hidden" name="unit" value="{html.escape(str(lab.get('unit', '')))}">
                  <input type="hidden" name="date" value="{html.escape(ldate)}">
                  <input type="hidden" name="source_doc_id" value="{html.escape(str(default_doc_meta.get('doc_id', '')))}">
                  <input type="hidden" name="source_facility" value="{html.escape(str(default_doc_meta.get('facility', 'External HIE')))}">
                  <input type="hidden" name="external_mrn" value="{html.escape(str(default_doc_meta.get('external_mrn', '')))}">
                  <button type="submit" class="btn btn-primary" style="padding:2px 8px; font-size:10.5px; white-space:nowrap;">&#10003; Accept to Flowsheet</button>
                </form>
                """
            lab_rows += f"""
            <tr>
              <td><code>{html.escape(lcode)}</code></td>
              <td><strong>{html.escape(str(lab.get('name', '-')))}</strong></td>
              <td><strong>{html.escape(str(lab.get('value', '-')))}</strong> {html.escape(str(lab.get('unit', '')))}</td>
              <td>{html.escape(ldate)}</td>
              <td>{rec_cell}</td>
            </tr>
            """
    else:
        lab_rows = "<tr><td colspan='5' style='text-align:center; color:var(--text-muted); padding:14px;'>No specialty-mandatory CSF / ASM serum LOINC matches in selected C-CDA extract.</td></tr>"

    reconcile_all_labs_btn = ""
    if staging_bundle.deterministic_labs:
        reconcile_all_labs_btn = f"""
        <form method="post" action="/api/hie/ccda/reconcile" style="margin:0;">
          <input type="hidden" name="patient_id" value="{html.escape(pid)}">
          <input type="hidden" name="mrn" value="{html.escape(mrn)}">
          <input type="hidden" name="provider_npi" value="{html.escape(provider_npi)}">
          <input type="hidden" name="doc_source" value="{html.escape(doc_source)}">
          <input type="hidden" name="reconcile_type" value="all_labs">
          <button type="submit" class="btn btn-primary" style="padding:3px 9px; font-size:11px;">&#10003; Accept &amp; Reconcile All Labs to Flowsheet</button>
        </form>
        """

    # Medications with Accept & Reconcile controls
    reconciled_med_names = {str(m.get("name", "")).strip().lower() for m in reconciled.get("medications", [])}
    if staging_bundle.deterministic_meds:
        med_items_list = []
        for m in staging_bundle.deterministic_meds:
            mname = str(m.get("name", ""))
            mstatus = str(m.get("status", "Active"))
            mclass = str(m.get("matched_class", ""))
            is_mrec = mname.strip().lower() in reconciled_med_names
            med_ctrl = (
                "<span class='badge badge-normal' style='margin-left:6px;'>&#10003; Reconciled in Chart</span>"
                if is_mrec
                else f"""
                <form method="post" action="/api/hie/ccda/reconcile" style="display:inline; margin-left:6px;">
                  <input type="hidden" name="patient_id" value="{html.escape(pid)}">
                  <input type="hidden" name="mrn" value="{html.escape(mrn)}">
                  <input type="hidden" name="provider_npi" value="{html.escape(provider_npi)}">
                  <input type="hidden" name="doc_source" value="{html.escape(doc_source)}">
                  <input type="hidden" name="reconcile_type" value="med">
                  <input type="hidden" name="name" value="{html.escape(mname)}">
                  <input type="hidden" name="value" value="{html.escape(mstatus)}">
                  <input type="hidden" name="matched_class" value="{html.escape(mclass)}">
                  <input type="hidden" name="source_doc_id" value="{html.escape(str(default_doc_meta.get('doc_id', '')))}">
                  <input type="hidden" name="source_facility" value="{html.escape(str(default_doc_meta.get('facility', 'External HIE')))}">
                  <button type="submit" class="btn btn-secondary" style="padding:1px 7px; font-size:10.5px;">&#10003; Accept to Chart</button>
                </form>
                """
            )
            med_items_list.append(
                f"<li><strong>{html.escape(mname)}</strong> · {html.escape(mstatus)} "
                f"<span class='badge badge-mllp'>{html.escape(mclass)}</span>{med_ctrl}</li>"
            )
        med_items = "".join(med_items_list)
    else:
        med_items = "<li style='color:var(--text-muted);'>No targeted preventive / DMT medication classes matched this filter.</li>"

    reconcile_all_btn = ""
    if staging_bundle.deterministic_labs or staging_bundle.deterministic_meds:
        reconcile_all_btn = f"""
        <form method="post" action="/api/hie/ccda/reconcile" style="margin:0;">
          <input type="hidden" name="patient_id" value="{html.escape(pid)}">
          <input type="hidden" name="mrn" value="{html.escape(mrn)}">
          <input type="hidden" name="provider_npi" value="{html.escape(provider_npi)}">
          <input type="hidden" name="doc_source" value="{html.escape(doc_source)}">
          <input type="hidden" name="reconcile_type" value="all_findings">
          <button type="submit" class="btn btn-primary" style="padding:3px 9px; font-size:11px;">&#10003; Accept &amp; Reconcile All Filtered Findings</button>
        </form>
        """

    # Imaging
    if staging_bundle.deterministic_imaging:
        img_items = "".join(
            f"<li><strong>{html.escape(str(img.get('modality', '')))}</strong> · {html.escape(str(img.get('summary', '')))}</li>"
            for img in staging_bundle.deterministic_imaging
        )
    else:
        img_items = "<li style='color:var(--text-muted);'>No mandatory specialty imaging modalities flagged for this subspecialty filter.</li>"

    # Full-Fidelity Authorized Semantic RAG Chunks (Loopback-Only) + Store-Section actions
    chunk_cards = ""
    if semantic_chunks:
        for idx, c in enumerate(semantic_chunks, start=1):
            sec_title_raw = str(c.get("section_title") or c.get("section_type", "Clinical Section"))
            sec_type_raw = str(c.get("section_type") or "clinical_section")
            chunk_text_raw = str(c.get("text", ""))
            score = c.get("score", 0.0)
            chunk_doc_id = str(c.get("metadata", {}).get("doc_id") or "")
            chunk_doc_meta = doc_lookup_by_id.get(chunk_doc_id, default_doc_meta)
            chunk_doc_key = str(chunk_doc_meta.get("key") or doc_source)
            stored_match = next(
                (s for s in stored_list if s.get("source_doc_id") == chunk_doc_meta.get("doc_id") and s.get("section_title") == sec_title_raw),
                None,
            )
            store_btns = _render_store_section_buttons(
                pid, mrn, provider_npi, doc_source, chunk_doc_key,
                sec_title_raw, sec_type_raw, chunk_text_raw, stored_match,
            )
            chunk_cards += f"""
            <div style="background:#f8fbfe; border:1px solid #d5e3ef; border-left:4px solid var(--athena-blue); border-radius:4px; padding:10px 12px; margin-bottom:10px;">
              <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">
                <strong style="color:var(--athena-navy); font-size:12px;">Chunk {idx}: {html.escape(sec_title_raw)}</strong>
                <span class="badge badge-normal">Score: {score}</span>
              </div>
              <div style="font-size:12px; line-height:1.5; color:var(--text-primary);">{html.escape(chunk_text_raw)}</div>
              {store_btns}
            </div>
            """
    else:
        chunk_cards = "<p style='color:var(--text-muted);'>No semantic narrative chunks matched retrieval threshold.</p>"

    parsed_sections_html = ""
    if parsed_sections:
        sec_cards = ""
        for psec in parsed_sections:
            stitle = str(psec.get("section_title") or psec.get("section_type", "C-CDA Section"))
            stype = str(psec.get("section_type") or "section")
            stext = str(psec.get("text_content") or "")
            sdoc_id = str(psec.get("doc_id") or "")
            sdoc_key = str(psec.get("doc_key") or doc_source)
            stored_match = next(
                (s for s in stored_list if s.get("source_doc_id") == sdoc_id and s.get("section_title") == stitle),
                None,
            )
            store_btns = _render_store_section_buttons(
                pid, mrn, provider_npi, doc_source, sdoc_key,
                stitle, stype, stext, stored_match,
            )
            preview = stext if len(stext) <= 280 else stext[:277] + "..."
            sec_cards += f"""
            <div style="border:1px solid #d5e3ef; border-radius:4px; padding:9px 11px; margin-bottom:8px; background:#fbfcfe;">
              <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px;">
                <strong style="font-size:11.5px; color:var(--athena-navy);">{html.escape(stitle)}</strong>
                <span class="badge badge-mllp">{html.escape(sdoc_id)} &middot; Ext MRN {html.escape(str(psec.get('external_mrn', '')))}</span>
              </div>
              <div style="font-size:11.5px; color:var(--text-muted); margin-top:4px;">{html.escape(preview)}</div>
              {store_btns}
            </div>
            """
        parsed_sections_html = f"""
        <div class="card-panel" style="margin-bottom:12px;">
          <div class="card-title-bar">
            <h4 class="card-title">Parsed C-CDA Sections Available for Encounter Filing</h4>
            <span class="badge badge-mllp">{len(parsed_sections)} Sections</span>
          </div>
          <div style="max-height:320px; overflow-y:auto;">
            {sec_cards}
          </div>
        </div>
        """

    return f"""
    {sched_tabs_html}
    {banner}

    <div class="card-panel">
      <div class="card-title-bar">
        <div>
          <h3 class="card-title">C-CDA R2.1 Referral Intake &amp; Subspecialty Pre-Visit Brief</h3>
          <span style="font-size:11.5px; color:var(--text-muted);">Deterministic Provider Preference Matrix (<code>config/provider_preferences.yaml</code>) + On-Premises Loopback SQLite Vector Retrieval</span>
        </div>
        <span class="badge badge-normal">AUTHORIZED HIE PHI · ZERO CLOUD EGRESS</span>
      </div>

      {flash_html}
      {mpi_html}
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
            <div class="card-title-bar" style="flex-wrap:wrap; gap:6px;">
              <h4 class="card-title">Mandatory Discrete Labs (LOINC-Matched)</h4>
              <div style="display:flex; gap:6px; align-items:center;">
                <span class="badge badge-mllp">{len(staging_bundle.deterministic_labs)} Matched</span>
                {reconcile_all_labs_btn}
              </div>
            </div>
            <table class="clinical-table">
              <thead>
                <tr><th>LOINC</th><th>Test Name</th><th>Value</th><th>Date</th><th>Reconcile</th></tr>
              </thead>
              <tbody>{lab_rows}</tbody>
            </table>
          </div>

          <div class="card-panel" style="margin-bottom:0;">
            <div class="card-title-bar" style="flex-wrap:wrap; gap:6px;">
              <h4 class="card-title">Mandatory Medications &amp; Imaging Matches</h4>
              {reconcile_all_btn}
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

          {parsed_sections_html}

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

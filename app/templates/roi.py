"""AthenaPractice HIM Release of Information (ROI) & Subpoena Portal Views.

Renders the Minnesota Statute § 144.292 statutory deadline countdown dashboard,
Subd. 6 & HIPAA electronic / St. Jude Clinic workplace fee calculator, pipeline status
transitions, and immutable disclosures_audit_log ledger.
"""

from __future__ import annotations

import html
from typing import Any, Dict, List, Optional


def _urgency_badge(tier: str, days_remaining: int) -> str:
    if tier == "COMPLETED":
        return "<span class='badge badge-normal'>COMPLETED</span>"
    if tier == "OVERDUE":
        return f"<span class='badge badge-panic'>OVERDUE ({days_remaining}d)</span>"
    if tier == "CRITICAL":
        return f"<span class='badge badge-panic'>CRITICAL ({days_remaining}d left)</span>"
    if tier == "WARNING":
        return f"<span class='badge badge-warn'>WARNING ({days_remaining}d left)</span>"
    return f"<span class='badge badge-normal'>NORMAL ({days_remaining}d left)</span>"


def _status_badge(status: str) -> str:
    if status in ("Dispatched", "Closed"):
        return f"<span class='badge badge-normal'>{html.escape(status)}</span>"
    if status in ("Invoiced", "Pulled"):
        return f"<span class='badge badge-mllp'>{html.escape(status)}</span>"
    if status == "Cancelled":
        return f"<span class='badge badge-panic'>{html.escape(status)}</span>"
    return f"<span class='badge badge-warn'>{html.escape(status)}</span>"


def render_roi_page(
    requests_rows: List[Dict[str, Any]],
    audit_rows: List[Dict[str, Any]],
    patients: List[Dict[str, Any]],
    profile_warnings: Optional[Dict[str, List[str]]] = None,
    total_count: int = 0,
    urgent_count: int = 0,
    waived_count: int = 0,
    status_filter: str = "ALL",
    flash_msg: Optional[str] = None,
) -> str:
    """Render the MN Statute § 144.292 ROI & Subpoena Tracking dashboard."""
    profile_warnings = profile_warnings or {}

    flash_html = ""
    if flash_msg:
        flash_html = f"""
        <div class="card-panel" style="background:#e8f5e9; border-color:#a5d6a7; color:#1b5e20; padding:10px 14px;">
          <strong>&#10004; HIM ROI Engine:</strong> {html.escape(flash_msg)}
        </div>
        """

    warning_banner = ""
    if profile_warnings:
        items_html = ""
        for prof_name, msgs in profile_warnings.items():
            for msg in msgs:
                items_html += f"<li><strong>{html.escape(prof_name)}:</strong> {html.escape(msg)}</li>"
        warning_banner = f"""
        <div class="card-panel" style="background:#fffbeb; border-color:#fde68a; border-left:4px solid #d97706; padding:10px 14px;">
          <div style="font-size:12px; font-weight:700; color:#92400e; margin-bottom:4px;">
            &#9888; Statutory Ceiling Profile Linter Advisory (Minn. Stat. &sect; 144.292 Subd. 6)
          </div>
          <ul style="margin:0; padding-left:18px; font-size:11.5px; color:#78350f;">{items_html}</ul>
        </div>
        """

    patient_options = "".join(
        f"<option value='{html.escape(p['mrn'])}'>{html.escape(p['family'])}, {html.escape(p['given'])} (MRN: {html.escape(p['mrn'])})</option>"
        for p in patients
    )

    statuses = ["ALL", "Received", "Auth Verified", "Pulled", "Invoiced", "Dispatched"]
    filter_links = "".join(
        f"<a class='btn {'btn-primary' if status_filter == st else 'btn-secondary'}' "
        f"style='padding:4px 10px; font-size:11px;' href='/roi?status={html.escape(st)}'>{html.escape(st)}</a>"
        for st in statuses
    )

    if requests_rows:
        req_rows_html = ""
        for r in requests_rows:
            urg_html = _urgency_badge(r["urgency_tier"], r["days_remaining"])
            st_html = _status_badge(r["status"])
            exp_tag = "<span class='badge badge-warn'>15d Expedited</span>" if r["is_expedited"] else "<span class='badge badge-mllp'>30d Standard</span>"

            if r["fee_waived"]:
                fee_html = f"<strong style='color:var(--color-success);'>$0.00 (Waived)</strong><br><span style='font-size:10.5px; color:var(--text-muted);'>{html.escape(str(r.get('waiver_reason') or ''))}</span>"
            else:
                fee_html = (
                    f"<strong>${r['fee_total']:.2f}</strong> "
                    f"<span class='badge badge-mllp'>{html.escape(str(r['invoice_status']))}</span><br>"
                    f"<span style='font-size:10.5px; color:var(--text-muted);'>Ret: ${r['fee_retrieval']:.2f} &middot; Pg/Cert: ${r['fee_pages']:.2f}</span>"
                )

            if r["status"] not in ("Dispatched", "Closed", "Cancelled"):
                action_html = f"""
                <form method="post" action="/api/roi/requests/{html.escape(r['request_id'])}/advance" style="margin:0;">
                  <input type="hidden" name="status_filter" value="{html.escape(status_filter)}">
                  <button type="submit" class="btn btn-primary" style="padding:3px 9px; font-size:11px; white-space:nowrap;">
                    Advance &raquo;
                  </button>
                </form>
                """
            else:
                action_html = "<span style='font-size:11px; color:var(--text-muted);'>Disclosed</span>"

            req_rows_html += f"""
            <tr>
              <td><code>{html.escape(r['request_id'])}</code></td>
              <td>
                <strong>{html.escape(r['patient_last_name'])}, {html.escape(r['patient_first_name'])}</strong><br>
                <span style="font-size:10.5px; color:var(--text-muted);">MRN: {html.escape(r['mrn'])}</span>
              </td>
              <td>
                <strong>{html.escape(r['requestor_name'])}</strong><br>
                <span style="font-size:10.5px; color:var(--text-muted);">Type: {html.escape(r['requestor_type'])} &middot; Auth: {html.escape(r['authorization_status'])}</span>
              </td>
              <td style="max-width:240px; font-size:11.5px;">
                {html.escape(str(r.get('purpose_of_disclosure') or 'Medical Record Disclosure'))}<br>
                <span style="font-size:10.5px; color:var(--text-muted);">{r['page_count']} pp &middot; {html.escape(r['delivery_method'])}</span>
              </td>
              <td>
                <div><strong>{html.escape(r['statutory_deadline'])}</strong></div>
                <div style="margin-top:2px;">{exp_tag} {urg_html}</div>
              </td>
              <td>{fee_html}</td>
              <td>{st_html}</td>
              <td>{action_html}</td>
            </tr>
            """
    else:
        req_rows_html = "<tr><td colspan='8' style='text-align:center; padding:24px; color:var(--text-muted);'>No ROI requests match this filter.</td></tr>"

    if audit_rows:
        audit_html = "".join(
            f"<tr>"
            f"<td><code>{html.escape(a['log_id'])}</code></td>"
            f"<td><code>{html.escape(a['request_id'])}</code></td>"
            f"<td>{html.escape(a['mrn'])}</td>"
            f"<td><span class='badge badge-mllp'>{html.escape(a['action'])}</span></td>"
            f"<td>{html.escape(a['actor'])}</td>"
            f"<td style='font-size:11.5px;'>{html.escape(a['details'])}</td>"
            f"<td>{html.escape(a['timestamp'][:19].replace('T', ' '))}</td>"
            f"</tr>"
            for a in audit_rows[:25]
        )
    else:
        audit_html = "<tr><td colspan='7' style='text-align:center; padding:20px; color:var(--text-muted);'>No disclosure audit events recorded yet.</td></tr>"

    return f"""
    {flash_html}
    {warning_banner}
    <div class="card-panel">
      <div class="card-title-bar">
        <div>
          <h2 class="card-title" style="font-size:16px;">HIM Release of Information (ROI) &amp; Subpoena Engine (SQLite WAL)</h2>
          <span style="font-size:11.5px; color:var(--text-muted);">
            Minnesota Statute &sect; 144.292 30-day / 15-day statutory deadline countdown, Subd. 6 &amp; HIPAA $6.50 fee calculation, clinic flat-fee policy overrides, and immutable disclosure audit log
          </span>
        </div>
        <button type="button" class="btn btn-primary" onclick="toggleRaw('new-roi-form')">+ Log New ROI / Subpoena Request</button>
      </div>

      <div style="display:grid; grid-template-columns: repeat(4, 1fr); gap:12px; margin-bottom:14px;">
        <div style="background:#f8fbfe; border:1px solid var(--border-light); border-radius:4px; padding:10px 12px;">
          <div style="font-size:10.5px; text-transform:uppercase; color:var(--text-muted); font-weight:700;">Total ROI Requests</div>
          <div style="font-size:18px; font-weight:700; color:var(--athena-navy);">{total_count}</div>
          <div style="font-size:11px; color:var(--text-muted);">SQLite WAL Foreign-Key Store</div>
        </div>
        <div style="background:#f8fbfe; border:1px solid var(--border-light); border-radius:4px; padding:10px 12px;">
          <div style="font-size:10.5px; text-transform:uppercase; color:var(--text-muted); font-weight:700;">Overdue / Critical (&le;3d)</div>
          <div style="font-size:18px; font-weight:700; color:var(--color-critical);">{urgent_count}</div>
          <div style="font-size:11px; color:var(--text-muted);">MN &sect; 144.292 Statutory SLA</div>
        </div>
        <div style="background:#f8fbfe; border:1px solid var(--border-light); border-radius:4px; padding:10px 12px;">
          <div style="font-size:10.5px; text-transform:uppercase; color:var(--text-muted); font-weight:700;">$0.00 Statutory Waivers</div>
          <div style="font-size:18px; font-weight:700; color:var(--color-success);">{waived_count}</div>
          <div style="font-size:11px; color:var(--text-muted);">SSI Appeal &amp; Continuing Care</div>
        </div>
        <div style="background:#f8fbfe; border:1px solid var(--border-light); border-radius:4px; padding:10px 12px;">
          <div style="font-size:10.5px; text-transform:uppercase; color:var(--text-muted); font-weight:700;">HIPAA Audit Trail Entries</div>
          <div style="font-size:18px; font-weight:700; color:var(--athena-blue);">{len(audit_rows)}</div>
          <div style="font-size:11px; color:var(--text-muted);">Immutable <code>disclosures_audit_log</code></div>
        </div>
      </div>

      <div id="new-roi-form" style="display:none; background:#f5f9fc; border:1px solid #c9d8e5; border-radius:4px; padding:14px; margin-bottom:14px;">
        <h3 style="margin:0 0 10px 0; font-size:13.5px; color:var(--athena-navy);">New Release of Information / Subpoena Intake &amp; Statutory Fee Calculator</h3>
        <form method="post" action="/api/roi/requests">
          <div style="display:grid; grid-template-columns: repeat(3, 1fr); gap:10px;">
            <div class="form-group">
              <label>Patient (MRN)</label>
              <select name="patient_mrn">{patient_options}</select>
            </div>
            <div class="form-group">
              <label>Requestor Organization / Name</label>
              <input type="text" name="requestor_name" value="Lockridge Grindal Nauen PLLP" required>
            </div>
            <div class="form-group">
              <label>Requestor Type</label>
              <select name="requestor_type">
                <option value="attorney">Attorney / Legal</option>
                <option value="subpoena">Court Subpoena</option>
                <option value="patient">Patient Direct Access</option>
                <option value="insurance">Insurance / Payer</option>
                <option value="continuing_care">Continuing Care Provider ($0.00)</option>
                <option value="government">Government / Disability DDS</option>
              </select>
            </div>
          </div>
          <div style="display:grid; grid-template-columns: 2fr 1fr 1fr 1fr; gap:10px;">
            <div class="form-group">
              <label>Purpose of Disclosure</label>
              <input type="text" name="purpose_of_disclosure" value="Subpoena duces tecum — neurology clinical notes &amp; imaging" required>
            </div>
            <div class="form-group">
              <label>Delivery Method</label>
              <select name="delivery_method">
                <option value="Electronic / Portal">Electronic / Portal</option>
                <option value="Mail / Paper">Mail / Paper</option>
              </select>
            </div>
            <div class="form-group">
              <label>Page Count</label>
              <input type="number" name="page_count" value="40" min="0" required>
            </div>
            <div class="form-group">
              <label>Fee Schedule Profile</label>
              <select name="workplace_profile">
                <option value="STATUTORY">STATUTORY (MN § 144.292 Max)</option>
                <option value="ST_JUDE_CLINIC">St. Jude Clinic Flat-Fee Policy</option>
              </select>
            </div>
          </div>
          <div style="display:flex; flex-wrap:wrap; gap:16px; align-items:center; margin-bottom:10px; font-size:12px;">
            <label><input type="checkbox" name="is_expedited" value="1"> Expedited 15-Day SLA</label>
            <label><input type="checkbox" name="is_public_assistance_appeal" value="1"> Public Assistance / SSI Appeal ($0.00 Waiver)</label>
            <label><input type="checkbox" name="is_certified" value="1"> Certified Record Affidavit (+$20)</label>
            <label><input type="checkbox" name="no_records_found" value="1"> Certificate of No Records</label>
            <label><input type="checkbox" name="clamp_to_statutory_ceiling" value="1" checked> Enforce Statutory Ceiling Clamp</label>
          </div>
          <div style="display:flex; justify-content:flex-end; gap:8px;">
            <button type="button" class="btn btn-secondary" onclick="toggleRaw('new-roi-form')">Cancel</button>
            <button type="submit" class="btn btn-primary">Create Request &amp; Calculate Statutory Fee</button>
          </div>
        </form>
      </div>

      <div style="display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-bottom:12px;">
        <span style="font-size:11.5px; font-weight:700; color:var(--athena-navy);">Pipeline Stage Filter:</span>
        {filter_links}
      </div>

      <table class="clinical-table">
        <thead>
          <tr>
            <th>Request ID</th>
            <th>Patient</th>
            <th>Requestor &amp; Auth</th>
            <th>Scope &amp; Delivery</th>
            <th>MN &sect; 144.292 Deadline</th>
            <th>Calculated Fee</th>
            <th>Pipeline Stage</th>
            <th>Action</th>
          </tr>
        </thead>
        <tbody>
          {req_rows_html}
        </tbody>
      </table>
    </div>

    <div class="card-panel">
      <div class="card-title-bar">
        <div>
          <h3 class="card-title">HIPAA Disclosure Audit Ledger (<code>disclosures_audit_log</code>)</h3>
          <span style="font-size:11.5px; color:var(--text-muted);">Chronological immutable audit log of request creation, statutory fee calculation, status transitions, and releases</span>
        </div>
        <span class="badge badge-mllp">{len(audit_rows)} Events</span>
      </div>
      <table class="clinical-table">
        <thead>
          <tr>
            <th>Log ID</th>
            <th>Request</th>
            <th>MRN</th>
            <th>Action</th>
            <th>Actor</th>
            <th>Audit Details</th>
            <th>UTC Timestamp</th>
          </tr>
        </thead>
        <tbody>
          {audit_html}
        </tbody>
      </table>
    </div>
    """

"""AthenaPractice Clinic Scheduling & 2-Business-Day QIE Pre-Visit Sweeper Views.

Renders the multi-provider timeblock scheduling grid, 2-business-day new-consult
eligibility summary, 1-click QIE / PIX-PDQ C-CDA pre-visit sweep trigger, and
staged 'Outside records - pre-visit' drafts in medical-records-review.
"""

from __future__ import annotations

import html
from typing import Any, Dict, List, Optional

from app.scheduling_workflow import PROVIDERS


def render_scheduling_page(
    appointments: List[Dict[str, Any]],
    drafts: List[Dict[str, Any]],
    selected_date: str,
    selected_provider_npi: str = "ALL",
    target_sweep_date: str = "",
    available_dates: Optional[List[str]] = None,
    flash_msg: Optional[str] = None,
) -> str:
    """Render the clinic timeblock schedule grid and 2-business-day QIE pre-visit sweeper."""
    available_dates = available_dates or sorted({a["appointment_date"] for a in appointments})
    if selected_date and selected_date not in available_dates:
        available_dates = sorted(set(available_dates + [selected_date]))

    eligible_new = [
        a
        for a in appointments
        if a["appointment_date"] == target_sweep_date
        and a["appointment_type"] == "new"
        and a["status"] == "scheduled"
    ]
    day_appointments = [
        a
        for a in appointments
        if a["appointment_date"] == selected_date
        and (selected_provider_npi == "ALL" or a["provider_npi"] == selected_provider_npi)
    ]
    scheduled_new_day = sum(
        1 for a in day_appointments if a["appointment_type"] == "new" and a["status"] == "scheduled"
    )
    followup_day = sum(1 for a in day_appointments if a["appointment_type"] == "follow-up")
    cancelled_day = sum(1 for a in day_appointments if a["status"] == "cancelled")

    flash_html = ""
    if flash_msg:
        flash_html = f"""
        <div class="card-panel" style="background:#e8f5e9; border-color:#a5d6a7; color:#1b5e20; padding:10px 14px;">
          <strong>&#10004; QIE Pre-Visit Sweeper:</strong> {html.escape(flash_msg)}
        </div>
        """

    date_pills = "".join(
        f"<a class='btn {'btn-primary' if d == selected_date else 'btn-secondary'}' "
        f"style='padding:4px 10px; font-size:11.5px;' "
        f"href='/scheduling?appointment_date={html.escape(d)}&provider_npi={html.escape(selected_provider_npi)}'>"
        f"{html.escape(d)}{' &#9733; 2-Day Target' if d == target_sweep_date else ''}</a>"
        for d in available_dates
    )

    provider_tabs = [
        f"<a class='btn {'btn-primary' if selected_provider_npi == 'ALL' else 'btn-secondary'}' "
        f"style='padding:4px 10px; font-size:11.5px;' "
        f"href='/scheduling?appointment_date={html.escape(selected_date)}&provider_npi=ALL'>All Providers</a>"
    ]
    for npi, pinfo in PROVIDERS.items():
        active_cls = "btn-primary" if selected_provider_npi == npi else "btn-secondary"
        provider_tabs.append(
            f"<a class='btn {active_cls}' style='padding:4px 10px; font-size:11.5px;' "
            f"href='/scheduling?appointment_date={html.escape(selected_date)}&provider_npi={html.escape(npi)}'>"
            f"{html.escape(pinfo['name'])}</a>"
        )
    provider_tabs_html = "".join(provider_tabs)

    # Timeblock Schedule Rows
    if day_appointments:
        appt_rows_html = ""
        for appt in day_appointments:
            is_cancelled = appt["status"] == "cancelled"
            is_new = appt["appointment_type"] == "new" and not is_cancelled
            if is_cancelled:
                type_badge = "<span class='badge badge-panic'>CANCELLED</span>"
            elif is_new:
                type_badge = "<span class='badge badge-mllp'>NEW CONSULT (QIE Eligible)</span>"
            else:
                type_badge = "<span class='badge badge-warn'>FOLLOW-UP (Excluded)</span>"

            has_draft = any(d["appointment_id"] == appt["id"] for d in drafts)
            draft_badge = (
                "<span class='badge badge-normal'>Staged: Outside records - pre-visit</span>"
                if has_draft
                else ("<span style='color:var(--text-muted); font-size:11px;'>Pending QIE sweep</span>" if is_new else "<span style='color:var(--text-muted); font-size:11px;'>—</span>")
            )

            row_style = "opacity:0.65; background:#fafafa;" if is_cancelled else ""
            appt_rows_html += f"""
            <tr style="{row_style}">
              <td><strong>{html.escape(appt['time_label'])}</strong><br><span style="font-size:10.5px; color:var(--text-muted);">Slot #{appt['slot_index'] + 1}</span></td>
              <td>
                <a href="/chart?patient_id={html.escape(appt['patient_id'])}" style="color:var(--athena-blue); font-weight:700;">
                  {html.escape(appt['patient_name'])}
                </a><br>
                <span style="font-size:10.5px; color:var(--text-muted);">MRN: {html.escape(appt['patient_mrn'])}</span>
              </td>
              <td>{html.escape(appt['provider_name'])}<br><span style="font-size:10.5px; color:var(--text-muted);">NPI {html.escape(appt['provider_npi'])}</span></td>
              <td>{type_badge}</td>
              <td style="max-width:300px; font-size:11.5px;">{html.escape(appt['referral_reason'])}</td>
              <td style="font-size:11.5px;">{html.escape(appt['outside_facility'])}</td>
              <td>{draft_badge}</td>
              <td style="white-space:nowrap;">
                <a class="btn btn-secondary" style="padding:3px 8px; font-size:11px;" href="/chart/referrals?patient_id={html.escape(appt['patient_id'])}&provider_npi={html.escape(appt['provider_npi'])}">
                  C-CDA Brief &raquo;
                </a>
              </td>
            </tr>
            """
    else:
        appt_rows_html = "<tr><td colspan='8' style='text-align:center; padding:24px; color:var(--text-muted);'>No appointments for this date/provider filter.</td></tr>"

    # Staged Pre-Visit Drafts Queue (medical-records-review)
    if drafts:
        draft_rows_html = ""
        for d in drafts:
            parsed = d.get("parsed_content", {})
            comp = parsed.get("completeness", {})
            empi_id = parsed.get("empi_id", "EMPI")
            doc_cnt = parsed.get("ccda_doc_count", 0)
            labs_cnt = parsed.get("labs_count", 0)
            meds_cnt = parsed.get("meds_count", 0)
            comp_badges = (
                f"<span class='badge badge-normal'>{doc_cnt} C-CDAs</span> "
                f"<span class='badge {'badge-normal' if comp.get('labs') else 'badge-warn'}'>{labs_cnt} Labs</span> "
                f"<span class='badge {'badge-normal' if comp.get('medications') else 'badge-warn'}'>{meds_cnt} Meds</span>"
            )
            draft_rows_html += f"""
            <tr>
              <td><code>{html.escape(d['id'])}</code></td>
              <td><strong>{html.escape(d['label'])}</strong><br><span class="badge badge-mllp">{html.escape(d['routing'])}</span></td>
              <td>
                <a href="/chart/referrals?patient_id={html.escape(d['patient_id'])}&provider_npi={html.escape(d['provider_npi'])}" style="color:var(--athena-blue); font-weight:700;">
                  {html.escape(d['patient_name'])}
                </a><br>
                <span style="font-size:10.5px; color:var(--text-muted);">MRN: {html.escape(d['patient_mrn'])} &middot; {html.escape(str(empi_id))}</span>
              </td>
              <td>{html.escape(d['provider_name'])}</td>
              <td>{html.escape(d['appointment_date'])}</td>
              <td>{comp_badges}</td>
              <td>
                <a class="btn btn-primary" style="padding:3px 9px; font-size:11px;" href="/chart/referrals?patient_id={html.escape(d['patient_id'])}&provider_npi={html.escape(d['provider_npi'])}">
                  Review C-CDA Brief &amp; Reconcile &raquo;
                </a>
              </td>
            </tr>
            """
    else:
        draft_rows_html = "<tr><td colspan='7' style='text-align:center; padding:24px; color:var(--text-muted);'>No staged pre-visit drafts yet. Click <strong>Run 2-Business-Day QIE Pre-Visit Sweeper</strong> above to pull external C-CDAs for upcoming new consults.</td></tr>"

    return f"""
    <div style="display:flex; gap:8px; margin-bottom:12px; border-bottom:1px solid var(--border-light); padding-bottom:10px;">
      <a href="/scheduling" class="btn btn-primary" style="text-decoration:none; font-size:12px;">&#128197; Clinic Schedule Grid &amp; 2-Business-Day QIE Sweeper</a>
      <a href="/chart/referrals" class="btn btn-secondary" style="text-decoration:none; font-size:12px;">&#128450;&#65039; Patient QIE / C-CDA Referral Inspector &amp; Reconciler</a>
    </div>
    {flash_html}
    <div class="card-panel">
      <div class="card-title-bar">
        <div>
          <h2 class="card-title" style="font-size:16px;">Clinic Scheduling &amp; 2-Business-Day QIE / C-CDA Pre-Visit Sweeper</h2>
          <span style="font-size:11.5px; color:var(--text-muted);">
            Sweeps scheduled <strong>New Consults</strong> 2 business days ahead (<code>{html.escape(target_sweep_date)}</code>), excludes Follow-Ups &amp; Cancellations, runs PIX/PDQ C-CDA patient-walk, and stages idempotent drafts in <code>medical-records-review</code>
          </span>
        </div>
        <form method="post" action="/api/scheduling/run-previsit-prep" style="margin:0;">
          <input type="hidden" name="target_date" value="{html.escape(target_sweep_date)}">
          <input type="hidden" name="selected_date" value="{html.escape(selected_date)}">
          <input type="hidden" name="provider_npi" value="{html.escape(selected_provider_npi)}">
          <button type="submit" class="btn btn-primary">&#9889; Run 2-Business-Day QIE Pre-Visit Sweeper ({len(eligible_new)} Eligible)</button>
        </form>
      </div>

      <div style="display:grid; grid-template-columns: repeat(4, 1fr); gap:12px; margin-bottom:14px;">
        <div style="background:#f8fbfe; border:1px solid var(--border-light); border-radius:4px; padding:10px 12px;">
          <div style="font-size:10.5px; text-transform:uppercase; color:var(--text-muted); font-weight:700;">Selected Clinic Date</div>
          <div style="font-size:18px; font-weight:700; color:var(--athena-navy);">{html.escape(selected_date)}</div>
          <div style="font-size:11px; color:var(--text-muted);">{len(day_appointments)} total timeblocks shown</div>
        </div>
        <div style="background:#f8fbfe; border:1px solid var(--border-light); border-radius:4px; padding:10px 12px;">
          <div style="font-size:10.5px; text-transform:uppercase; color:var(--text-muted); font-weight:700;">2-Day Target New Consults</div>
          <div style="font-size:18px; font-weight:700; color:var(--athena-blue);">{len(eligible_new)}</div>
          <div style="font-size:11px; color:var(--text-muted);">Scheduled NEW on {html.escape(target_sweep_date)}</div>
        </div>
        <div style="background:#f8fbfe; border:1px solid var(--border-light); border-radius:4px; padding:10px 12px;">
          <div style="font-size:10.5px; text-transform:uppercase; color:var(--text-muted); font-weight:700;">Exclusions on View Date</div>
          <div style="font-size:18px; font-weight:700; color:var(--color-warn);">{followup_day + cancelled_day}</div>
          <div style="font-size:11px; color:var(--text-muted);">{followup_day} Follow-Up &middot; {cancelled_day} Cancelled &middot; {scheduled_new_day} New</div>
        </div>
        <div style="background:#f8fbfe; border:1px solid var(--border-light); border-radius:4px; padding:10px 12px;">
          <div style="font-size:10.5px; text-transform:uppercase; color:var(--text-muted); font-weight:700;">Staged Pre-Visit Drafts</div>
          <div style="font-size:18px; font-weight:700; color:var(--color-success);">{len(drafts)}</div>
          <div style="font-size:11px; color:var(--text-muted);">Queue: <code>medical-records-review</code></div>
        </div>
      </div>

      <div style="display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-bottom:10px;">
        <span style="font-size:11.5px; font-weight:700; color:var(--athena-navy);">Clinic Date:</span>
        {date_pills}
      </div>
      <div style="display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-bottom:14px;">
        <span style="font-size:11.5px; font-weight:700; color:var(--athena-navy);">Provider Schedule:</span>
        {provider_tabs_html}
      </div>

      <table class="clinical-table schedule-grid">
        <thead>
          <tr>
            <th>Timeblock</th>
            <th>Patient</th>
            <th>Provider</th>
            <th>Slot Classification</th>
            <th>Chief Complaint / Referral Rationale</th>
            <th>Origin Facility</th>
            <th>Pre-Visit Draft Status</th>
            <th>Action</th>
          </tr>
        </thead>
        <tbody>
          {appt_rows_html}
        </tbody>
      </table>
    </div>

    <div class="card-panel">
      <div class="card-title-bar">
        <div>
          <h3 class="card-title">Medical Records Review Queue (<code>Outside records - pre-visit</code>)</h3>
          <span style="font-size:11.5px; color:var(--text-muted);">
            Idempotent C-CDA pre-visit chart-prep drafts generated by QIE patient-walk &amp; local vector filter
          </span>
        </div>
        <span class="badge badge-normal">{len(drafts)} Staged</span>
      </div>
      <table class="clinical-table">
        <thead>
          <tr>
            <th>Draft ID</th>
            <th>Label &amp; Routing</th>
            <th>Patient &amp; EMPI</th>
            <th>Specialist</th>
            <th>Appt Date</th>
            <th>Extracted Completeness</th>
            <th>Review</th>
          </tr>
        </thead>
        <tbody>
          {draft_rows_html}
        </tbody>
      </table>
    </div>
    """

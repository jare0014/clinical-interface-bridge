"""AthenaPractice HIE Transmission Audit & Engineering Console Views.

Renders MLLP wire transmission ledgers, MLLP socket packet inspectors,
synchronous MSA|AA acknowledgment traces, and HAPI FHIR / Mirth Connect telemetry.
"""

import html
from typing import Any, Dict, List


def render_audit_page(audit_trail: List[Dict[str, Any]], sample_mrn: str = "MRN105955") -> str:
    """Renders the comprehensive HIE transmission and wire protocol audit page plus LIS raw MLLP workbench."""
    rows = ""
    if audit_trail:
        for idx, tx in enumerate(audit_trail):
            status_badge = f"<span class='badge badge-ack'>AA ACCEPT</span>" if tx.get("success") else f"<span class='badge badge-panic'>FAILED</span>"
            raw_id = f"tx-wire-{idx}"
            rows += f"""
            <tr>
              <td><code>{html.escape(str(tx['id']))}</code></td>
              <td>{html.escape(str(tx['timestamp']))}</td>
              <td><strong>{html.escape(str(tx['eventType']))}</strong></td>
              <td>{html.escape(str(tx['patientName']))}<br><span style="font-size:10.5px; color:var(--text-muted);">MRN: {html.escape(str(tx['mrn']))}</span></td>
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
                  <strong style="color:#64b5f6; font-size:12px;">HL7 v2.5.1 Inbound MLLP ER7 Wire Payload (Source: {html.escape(str(tx['sourceSystem']))}):</strong>
                  <pre class="wire-box">{html.escape(str(tx['rawEr7']).replace(chr(13), chr(10)))}</pre>
                  
                  <strong style="color:#81c784; font-size:12px; margin-top:8px; display:block;">Synchronous HL7 Delivery Acknowledgment (ACK):</strong>
                  <pre class="wire-box">{html.escape(str(tx['rawAck']).replace(chr(13), chr(10)))}</pre>

                  <div style="font-size:11px; color:#aaa; margin-top:6px;">
                    <strong>Security Verification:</strong> {html.escape(str(tx['security']))} &bull; <strong>Downstream Persistence:</strong> {html.escape(str(tx['storageTarget']))}
                  </div>
                </div>
              </td>
            </tr>
            """
    else:
        rows = "<tr><td colspan='8' style='text-align:center; padding:30px; color:var(--text-muted);'>No MLLP wire transmissions recorded yet. Place a CPOE Lab Order, admit a patient, or transmit a raw HL7 ER7 frame below.</td></tr>"

    default_raw_hl7 = (
        f"MSH|^~\\&|QUEST_LIS|REF_LAB|MIRTH_ROUTER|CLINICAL_CORE|20261119130000||ORU^R01^ORU_R01|CTL901122|P|2.5.1\n"
        f"PID|1||{sample_mrn}^^^HOSPITAL_EMR^MR||Vance^Arthur^^^||19840615|M\n"
        f"ORC|RE|ORD901122|ORD901122||CM|||20261119130000||||1234567890^Welch^Marcus^MD\n"
        f"OBR|1|ORD901122|ORD901122|24321-2^Basic Metabolic Panel^LN|STAT||20261119130000\n"
        f"OBX|1|NM|2823-3^Potassium [Moles/volume] in Serum or Plasma^LN|1|4.2|mmol/L|3.5-5.1|N|||F|||20261119130000\n"
        f"OBX|2|NM|2160-0^Creatinine [Mass/volume] in Serum or Plasma^LN|1|0.9|mg/dL|0.6-1.2|N|||F|||20261119130000\n"
        f"OBX|3|NM|2951-2^Sodium [Moles/volume] in Serum or Plasma^LN|1|140|mmol/L|135-145|N|||F|||20261119130000\n"
        f"OBX|4|NM|2345-7^Glucose [Mass/volume] in Serum or Plasma^LN|1|92|mg/dL|70-99|N|||F|||20261119130000"
    )

    return f"""
    <div class="card-panel">
      <div class="card-title-bar">
        <div>
          <h3 class="card-title">External HIE / Reference Lab (LIS) Raw MLLP Workbench</h3>
          <span style="font-size:11.5px; color:var(--text-muted);">Simulate inbound external LIS or ADT HL7 v2.5.1 ER7 feeds directly over MLLP (Ports 6661 / 6662)</span>
        </div>
        <button type="button" class="btn btn-secondary" onclick="toggleRaw('lis-raw-workbench')">Toggle Raw HL7 Injector</button>
      </div>
      <div id="lis-raw-workbench" style="display:block;">
        <form method="post" action="/api/hie/raw">
          <div style="display:grid; grid-template-columns: 280px 1fr; gap:12px; margin-bottom:10px; align-items:end;">
            <div class="form-group" style="margin-bottom:0;">
              <label>Target Mirth MLLP Channel Listener</label>
              <select name="mllp_port">
                <option value="6662">Port 6662 — ORU^R01 Lab Listener (FHIR Observation)</option>
                <option value="6661">Port 6661 — ADT^A01 Admission Listener (FHIR Patient)</option>
              </select>
            </div>
            <div style="display:flex; justify-content:flex-end;">
              <button type="submit" class="btn btn-primary">Transmit Raw ER7 Frame over MLLP</button>
            </div>
          </div>
          <div class="form-group" style="margin-bottom:0;">
            <label>Editable HL7 v2.5.1 ER7 Wire Payload (<code>\\r</code> segment delimiter applied automatically)</label>
            <textarea name="raw_er7" rows="8" style="font-family:Consolas, monospace; font-size:11.5px; background:#141b24; color:#e2e8f0; border:1px solid #334155;">{html.escape(default_raw_hl7)}</textarea>
          </div>
        </form>
      </div>
    </div>

    <div class="card-panel">
      <div class="card-title-bar">
        <div>
          <h2 class="card-title" style="font-size:16px;">Mock Health Information Exchange (HIE) Wire & Security Audit</h2>
          <span style="font-size:11.5px; color:var(--text-muted);">
            End-to-End Wire Audit Log of Authorized Clinical Transmissions, MLLP Socket Frames, and Synchronous Application Accept (AA) ACKs
          </span>
        </div>
        <div style="display:flex; gap:8px;">
          <button type="button" class="btn btn-secondary" onclick="openModal('modal-admit-patient')">+ Admit (ADT A01)</button>
          <button type="button" class="btn btn-primary" onclick="openModal('modal-transmit-lab')">+ Order Lab Panel (CPOE)</button>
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
            <div><strong>Default Login:</strong> <code>admin</code> / <code>admin</code> (REST API &amp; Desktop Launcher)</div>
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
            <div><strong>On-Prem Vector Store:</strong> <code>Zero Cloud Egress (localhost)</code></div>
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
uv run python tests/test_mllp_client.py

# Query live Patients from HAPI FHIR:
curl.exe -s "http://localhost:8082/fhir/Patient?_sort=-_lastUpdated&_count=5" | jq .

# Query live Potassium Observations from HAPI FHIR:
curl.exe -s "http://localhost:8082/fhir/Observation?code=2823-3" | jq .
        </pre>
      </div>
    </div>
    """

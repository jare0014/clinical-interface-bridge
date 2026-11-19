"""AthenaPractice HIE Transmission Audit & Engineering Console Views.

Renders MLLP wire transmission ledgers, MLLP socket packet inspectors,
synchronous MSA|AA acknowledgment traces, and HAPI FHIR / Mirth Connect telemetry.
"""

from typing import Any, Dict, List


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
            End-to-End Wire Audit Log of Authorized Clinical Transmissions, MLLP Socket Frames, and Synchronous Application Accept (AA) ACKs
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
uv run python tests/test_mllp_client.py

# Query live Patients from HAPI FHIR:
curl.exe -s "http://localhost:8082/fhir/Patient?_sort=-_lastUpdated&_count=5" | jq .

# Query live Potassium Observations from HAPI FHIR:
curl.exe -s "http://localhost:8082/fhir/Observation?code=2823-3" | jq .
        </pre>
      </div>
    </div>
    """

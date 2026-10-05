# 🏥 Clinical Interface Bridge (`clinical-interface-bridge`)

> **Local verification review (2026-10-04):** Feature documentation does not establish measured performance, production readiness or compliance. Marked claims require primary evidence before public reuse. This local review has not been published.

[![HL7 v2.5.1](https://img.shields.io/badge/HL7-v2.5.1-blue.svg)](https://www.hl7.org/)
[![FHIR R4](https://img.shields.io/badge/FHIR-R4-firebrick.svg)](https://hl7.org/fhir/R4/)
[![NextGen Connect](https://img.shields.io/badge/NextGen-Mirth_Connect_4.4-brightgreen.svg)](https://www.nextgen.com/)
[![HAPI FHIR](https://img.shields.io/badge/HAPI_FHIR-JPA_Server-orange.svg)](https://hapifhir.io/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> **UNVERIFIED PORTFOLIO CLAIM (2026-10-04):** A production-grade enterprise clinical integration pipeline connecting legacy hospital EHR feeds (Epic, Cerner, Lab Analyzers) to modern **HL7 FHIR R4** datastores. 

Built on **NextGen Connect (Mirth Connect)** and **HAPI FHIR JPA Server**, this system ingests raw HL7 v2.5.1 messages over TCP via **MLLP (Minimal Lower Layer Protocol)**, transforms clinical semantics into normalized FHIR JSON resources, handles synchronous `ACK`/`NACK` protocol handshakes, and detects real-time critical panic values with alert routing.

---

## 🏗️ Architecture & Message Flow

```mermaid
flowchart TD
    subgraph Senders ["EHR & Diagnostic Feed Sources"]
        EHR["Epic / Cerner EHR\n(ADT_A01 / ADT_A08)"]
        LAB["Automated Chemistry Analyzer\n(ORU_R01 Lab Results)"]
    end

    subgraph MirthEngine ["NextGen Connect (Mirth) Interface Engine"]
        direction TB
        subgraph Channel1 ["Channel 1: ADT Inbound (Port 6661)"]
            M1["MLLP TCP Listener\n(Port 6661)"]
            T1["Transformer:\nPID/PV1 ➔ FHIR Patient"]
            D1["HTTP Sender:\nPOST /fhir/Patient"]
            ACK1["Synchronous ACK\n(MSA|AA)"]
        end

        subgraph Channel2 ["Channel 2: ORU Lab Inbound (Port 6662)"]
            M2["MLLP TCP Listener\n(Port 6662)"]
            T2["Transformer:\nOBR/OBX ➔ FHIR Observation\n(LOINC Code Mapping)"]
            Filter["Panic Value Evaluator\n(OBX-8: 'HH' | 'LL')"]
            D2["HTTP Sender:\nPOST /fhir/Observation"]
            Alert["High-Priority Panic Hook\n(Slack / PagerDuty / Webhook)"]
            ACK2["Synchronous ACK\n(MSA|AA)"]
        end

        DLQ["Dead-Letter & Audit Queue\n(Catches Port Timeouts & NACKs)"]
    end

    subgraph Datastore ["Clinical Interoperability Layer"]
        HAPI["HAPI FHIR JPA Server\n(http://localhost:8082/fhir)"]
    end

    EHR -->|MLLP TCP Socket| M1
    M1 --> T1
    T1 --> D1
    D1 -->|FHIR JSON REST| HAPI
    M1 -.->|Immediate MSA AA| ACK1 -.-> EHR

    LAB -->|MLLP TCP Socket| M2
    M2 --> T2
    T2 --> Filter
    Filter -->|All Results| D2
    Filter -->|Critical High/Low| Alert
    D2 -->|FHIR JSON REST| HAPI
    M2 -.->|Immediate MSA AA| ACK2 -.-> LAB

    Channel1 -.->|On Error/NACK| DLQ
    Channel2 -.->|On Error/NACK| DLQ
```

---

## ⚡ Key Technical Features

1. **Protocol-Compliant MLLP Sockets**:
   - Implements strict framing using standard control bytes: `<VT>` (`0x0B`), `<FS>` (`0x1C`), and `<CR>` (`0x0D`).
   - Returns RFC-compliant synchronous HL7 acknowledgments (`MSA|AA` for Accept, `MSA|AE` for Application Error, `MSA|AR` for Reject).
2. **HL7 v2.5.1 Demographics Normalization (ADT → Patient)**:
   - Ingests `ADT^A01` (Admit) and `ADT^A08` (Update) feeds.
   - Extracts MRN (`PID-3`), legal names (`PID-5`), date of birth (`PID-7`), administrative sex (`PID-8`), address (`PID-11`), and phone (`PID-13`).
   - Normalizes into HL7 FHIR R4 `Patient` resource schemas.
3. **Clinical Lab Mapping & Critical Panic Alerting (ORU → Observation)**:
   - Parses multi-segment `OBR` and `OBX` lab batteries (e.g. Comprehensive Metabolic Panels).
   - Maps observation identifiers to standardized **LOINC** terminology (e.g., `2823-3` for Serum Potassium, `2345-7` for Glucose).
   - Translates units to Unified Code for Units of Measure (**UCUM**).
   - Detects abnormal flags (`OBX-8`) for panic critical values (`'HH'` or `'LL'`) and triggers outbound critical alert webhooks.
4. **Resilience, Retry & Dead-Letter Isolation**:
   - Decoupled retry queues prevent downstream FHIR API latency from blocking MLLP socket threads.
   - Malformed payloads or HTTP 5xx errors are routed to audit queues for manual replay without message loss.

---

## 🚀 Quickstart: Running Locally via Docker

### 1. Prerequisites
- [Docker & Docker Compose](https://docs.docker.com/get-docker/)
- Python 3.10+ (for synthetic feed generator and automated test client)

### 2. Start the Stack
Spin up the Mirth Connect interface engine and HAPI FHIR JPA server:

```bash
docker compose up -d
```

Verify services are healthy:
- **HAPI FHIR REST API**: [http://localhost:8082/fhir/metadata](http://localhost:8082/fhir/metadata)
- **Mirth Connect Web / Administrator**: [https://localhost:8443](https://localhost:8443) *(Default credentials: `admin` / `admin`)*

### 3. Deploy Mirth Channels
1. Open the Mirth Administrator console.
2. Navigate to **Channels** -> **Import Channel**.
3. Import the pre-configured channels from the `channels/` directory:
   - `channels/adt_inbound_channel.xml` (Port 6661)
   - `channels/oru_r01_lab_channel.xml` (Port 6662)
4. Click **Deploy Channel** to activate both MLLP listeners.

---

## 🧪 Automated Testing & Verification

### 1. Offline Unit & Mock Socket Test Suite
Execute the pure Python standard library test suite (validates MLLP framing, ACK parsing, synthetic HL7 v2.5.1 generation, and runs an in-memory TCP socket handshake without external dependencies):

```bash
python -m unittest tests/test_unit_and_mock.py -v
```

### 2. Live End-to-End Container Test Client
Stream synthetic HL7 v2.5.1 messages across MLLP to the running Mirth Connect container and verify both `MSA|AA` handshake and HAPI FHIR persistence:

```bash
python tests/test_mllp_client.py --host localhost --adt-port 6661 --oru-port 6662 --fhir-url http://localhost:8082/fhir
```

### Sample Output
```text
=================================================================
  CLINICAL INTERFACE BRIDGE - MLLP END-TO-END TEST SUITE
=================================================================

[1] Transmitting ADT_A01 Admit Message for MRN: MRN065412 -> MLLP localhost:6661
  📩 Received ACK: Status=[AA] ControlID=[CTL38491023]
  ✅ ADT ACK Confirmed: Application Accept (AA)
  🔍 Checking FHIR Patient datastore (http://localhost:8082/fhir)...
  🎉 FHIR Resource Verified: Patient/MRN065412 successfully committed to HAPI FHIR!

[2] Transmitting ORU_R01 Lab Message (Critical Potassium) -> MLLP localhost:6662
  📩 Received ACK: Status=[AA] ControlID=[CTL92817264]
  ✅ Lab ACK Confirmed: Application Accept (AA)
  🔍 Checking FHIR Observation datastore (http://localhost:8082/fhir)...
  🎉 FHIR Resource Verified: Observation 2823-3 (Potassium) found in HAPI FHIR!

=================================================================
  Test Run Completed.
=================================================================
```

---

## 📚 Documentation & Technical Specifications

- **[Technical Interview Walkthrough](Docs/Clinical%20Interface%20Bridge%20Technical%20Interview%20Walkthrough.md)**: In-depth engineering walkthrough covering MLLP socket framing, synchronous ACK/NACK protocol handshakes, FHIR R4 semantic mapping, LOINC/UCUM normalization, panic value alerting, and STAR interview scenarios.
- **[Epic API Process & Token Architecture](Docs/Epic%20API%20Process%20&%20Token%20Architecture.md)**: Architectural reference specification for EpicCare Link session models, SMART on FHIR OAuth 2.0 authorization code flows, Refresh Token Rotation (RTR), and RBAC scopes (`user/*.*`, `launch/patient`).

---

## 📁 Repository Structure

```text
clinical-interface-bridge/
├── channels/                       # Mirth Connect XML channel definitions
│   ├── adt_inbound_channel.xml     # Inbound ADT feed channel (Port 6661)
│   └── oru_r01_lab_channel.xml     # Inbound ORU lab feed channel (Port 6662)
├── Docs/                           # Architecture guides & interview resources
│   ├── Clinical Interface Bridge Technical Interview Walkthrough.md
│   └── Epic API Process & Token Architecture.md
├── scripts/
│   └── transformers/               # JavaScript transformation logic
│       ├── hl7_adt_to_fhir_patient.js
│       └── hl7_oru_to_fhir_observation.js
├── tests/                          # MLLP test harness & test suites
│   ├── generate_synthetic_hl7.py  # Generates realistic ADT & ORU test feeds
│   ├── test_mllp_client.py        # MLLP socket client & FHIR validator
│   ├── test_unit_and_mock.py      # Standalone unit & mock socket test suite
│   └── samples/                   # Sample raw HL7 v2.5.1 messages
├── docker-compose.yml              # Mirth Connect + HAPI FHIR local container stack
├── requirements.txt                # Python dependencies
└── README.md
```

---

## 💼 Resume & Interview Talking Points

- **Clinical Interoperability**: Built containerized MLLP socket interfaces transforming HL7 v2.5.1 ADT and ORU messages into standardized HL7 FHIR R4 JSON resources.
- **Terminology Normalization**: Bound disparate hospital laboratory observation codes to standardized LOINC concepts and UCUM units of measure.
- **Resilience & Alerting**: Designed synchronous ACK/NACK protocol workflows with decoupled error routing, isolating high-urgency critical panic values (`OBX-8`) for real-time alerting.
- **Security & Authorization**: Formalized enterprise EHR integration models covering SMART on FHIR, ephemeral JWT access tokens, and session-coupled refresh token rotation.

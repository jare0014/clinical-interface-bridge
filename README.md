# 🏥 Clinical Interface Bridge (`clinical-interface-bridge`)

[![HL7 v2.5.1](https://img.shields.io/badge/HL7-v2.5.1-blue.svg)](https://www.hl7.org/)
[![FHIR R4](https://img.shields.io/badge/FHIR-R4-firebrick.svg)](https://hl7.org/fhir/R4/)
[![NextGen Connect](https://img.shields.io/badge/NextGen-Mirth_Connect_4.5.2-brightgreen.svg)](https://www.nextgen.com/)
[![HAPI FHIR](https://img.shields.io/badge/HAPI_FHIR-JPA_Server-orange.svg)](https://hapifhir.io/)
[![SQLite WAL](https://img.shields.io/badge/SQLite-WAL_Foreign_Keys-003B57?logo=sqlite&logoColor=white)](scripts/roi_db.py)
[![Tests](https://img.shields.io/badge/Tests-84%2F84_Passing-2EA44F)](#%EF%B8%8F-automated-testing--verification)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A containerized clinical integration pipeline, specialty intake & pre-visit scheduling suite, and Health Information Management (HIM) Release of Information (ROI) platform built on **NextGen Connect (Mirth Connect 4.5.2)**, **HAPI FHIR JPA Server (R4)**, **Python 3 / FastAPI**, and **SQLite WAL**. It ingests synthetic HL7 v2.5.1 `ADT^A01`/`A08` and `ORU^R01` messages over **MLLP (Minimal Lower Layer Protocol)** TCP sockets, transforms clinical semantics into normalized HL7 FHIR R4 `Patient` and `Observation` resources with synchronous `MSA|AA` / `AE` / `AR` handshakes, reconciles external **C-CDA R2.1** documents via **PIX/PDQ MPI** crosswalks and a loopback-restricted SQLite vector store, executes 2-business-day QIE pre-visit sweeps, tracks statutory Minn. Stat. § 144.292 ROI/subpoena requests, and surfaces all workflows in a unified **St. Jude Clinical EHR & Mock HIE Portal (`:8086`)**.

> 🎥 **Live Walkthrough:** [Watch the Clinical Interface Bridge Demo Video (MP4)](Docs/assets/clinical_interface_bridge_demo.mp4) showcasing the St. Jude EHR clinical desktop, CPOE order fulfillment, HIE wire audit, and C-CDA reconciliation workflows.

---

## 🏗️ System Architecture & Message Flow

```mermaid
flowchart TD
    subgraph Senders ["Synthetic EHR, Lab & C-CDA Sources"]
        EHR["EHR / HIE Simulator\n(ADT_A01 / ADT_A08)"]
        LAB["Chemistry Analyzer Feed\n(ORU_R01 Lab Results)"]
        CCDA["Inbound C-CDA Referral XML\n(Neurology / MRI / Labs)"]
    end

    subgraph MirthEngine ["NextGen Connect (Mirth 4.5.2) Container"]
        direction TB
        subgraph Channel1 ["Channel 1: ADT Inbound (Port 6661)"]
            M1["MLLP TCP Listener (:6661)"]
            T1["JS Transformer + ER7Serializer Fallback\nPID/PV1 ➔ FHIR Patient"]
            D1["HTTP Sender (regenerateTemplate=true)\nPOST http://hapi-fhir:8080/fhir/Patient"]
            ACK1["Synchronous ACK (MSA|AA)"]
        end

        subgraph Channel2 ["Channel 2: ORU Lab Inbound (Port 6662)"]
            M2["MLLP TCP Listener (:6662)"]
            T2["JS Transformer (E4X XMLList + ER7 Fallback)\nOBR/OBX ➔ FHIR Observation (LOINC/UCUM)"]
            Filter["Panic Value Evaluator\n(OBX-8: 'HH' | 'LL' | 'HU')"]
            D2["HTTP Sender (regenerateTemplate=true)\nPOST http://hapi-fhir:8080/fhir/Observation"]
            ACK2["Synchronous ACK (MSA|AA)"]
        end
    end

    subgraph Datastore ["Clinical Persistence & Local RAG Layer"]
        HAPI["HAPI FHIR R4 JPA Server\n(Host :8082 / Container :8080)"]
        RAG["C-CDA Parser + LocalVectorIndexer\n(SQLite + Loopback-Only Ollama / TF-IDF)\n+ ProviderFilterEngine (MS / Headache / Epilepsy)"]
    end

    subgraph Portal ["Operator & Clinical Desktop (:8086)"]
        AP["FastAPI St. Jude Clinical EHR Portal\n• Patient Banner, Encounters, CPOE Orders & LOINC Flowsheet\n• PIX/PDQ Enterprise MPI & Side-by-Side C-CDA Reconciliation\n• 2-Day QIE Pre-Visit Sweeper (/scheduling)\n• MN Stat 144.292 HIM ROI & Subpoena Tracker (/roi)\n• 1-Click MLLP HIE Wire Simulator & Audit Ledger"]
    end

    subgraph Ops ["Outpatient API & HIM Compliance Modules"]
        ATHENA["athenaOne Preview REST Client\n(scripts/athena_ops/)\nOAuth 2.0 + Booked Referral Audit"]
        ROI["MN § 144.292 SQLite WAL ROI Engine\n(scripts/roi/ & scripts/roi_db.py)\n30d/15d Deadlines + Subd. 6 Fees"]
    end

    EHR -->|MLLP 0x0B..0x1C0D| M1 --> T1 --> D1 --> HAPI
    M1 -.->|Immediate MSA AA| ACK1 -.-> EHR
    LAB -->|MLLP 0x0B..0x1C0D| M2 --> T2 --> Filter --> D2 --> HAPI
    M2 -.->|Immediate MSA AA| ACK2 -.-> LAB
    CCDA --> RAG
    HAPI <--> AP
    AP -->|Trigger ADT / ORU| EHR
    ATHENA --> RAG
    ROI <--> AP
```

---

## ⚡ Key Engineering Capabilities

1. **Containerized MLLP-to-FHIR R4 Channels (`channels/`, `scripts/DeployBridgeChannels.java`)**:
   - Frames HL7 v2.5.1 messages with RFC-compliant MLLP control bytes (`<VT> 0x0B`, `<FS> 0x1C`, `<CR> 0x0D`) on TCP ports `6661` (ADT) and `6662` (ORU).
   - **Live Integration Hardening (`CIB-LIVE-20261014` & `CIB-PORTAL-20261015`)**:
     - Resolved Java RFC 2396 hostname underscore rejection in Docker bridge networking by routing Mirth HTTP dispatchers to `http://hapi-fhir:8080/fhir`.
     - Enabled Velocity variable interpolation (`regenerateTemplate=true`) on Mirth HTTP senders so `${fhirPatientJson}` and `${fhirObservationJson}` payloads serialize cleanly.
     - Added an in-engine `ER7Serializer` fallback inside [`hl7_adt_to_fhir_patient.js`](scripts/transformers/hl7_adt_to_fhir_patient.js) and [`hl7_oru_to_fhir_observation.js`](scripts/transformers/hl7_oru_to_fhir_observation.js) when Donkey evaluates `msg` as `<HL7Message><undefined/></HL7Message>`.
     - Fixed Rhino E4X `XMLList` iteration (`obxList.length()` vs `typeof obxList.length === 'function'` returning `'xml'`) so multi-segment `OBX` lab panels commit to HAPI FHIR JPA.
2. **Inbound C-CDA XML Parser, Loopback-Only Vector Store & Specialty Filter (`scripts/`)**:
   - [`ccda_parser.py`](scripts/ccda_parser.py): Pure-Python `xml.etree.ElementTree` parser extracting patient demographics, narrative sections, LOINC lab results, and RxNorm medications from C-CDA XML documents.
   - [`local_vector_indexer.py`](scripts/local_vector_indexer.py): SQLite-backed semantic chunker supporting local Ollama embeddings with a deterministic 128-dim TF-IDF cosine-similarity fallback when Ollama is offline. Enforces strict `urllib.parse.urlparse` scheme (`http`/`https`) and loopback hostname (`localhost`, `127.0.0.1`, `::1`) validation (`CIB-EGRESS-20261004`), rejecting lookalike domains such as `http://localhost.example.invalid:11434`.
   - [`provider_filter.py`](scripts/provider_filter.py) & [`provider_preferences.yaml`](config/provider_preferences.yaml): Deterministic pre-visit brief generator tailored to neurology subspecialties:
     - *Multiple Sclerosis (Dr. Marcus Welch)*: Extracts CSF Oligoclonal Bands (`18282-4`), IgG Index (`18283-2`), CSF WBC (`26477-0`), and Brain/Spine MRI modalities.
     - *Headache Medicine (Dr. Sarah Lin)*: Extracts CGRP mAb (`Aimovig`) and triptan history plus neuroimaging.
     - *Comprehensive Epilepsy (Dr. David Evans)*: Extracts Levetiracetam (`14830-4`) and Lamotrigine (`3742-4`) serum levels and Routine/Video EEG reports.
3. **St. Jude Clinical EHR Portal, CPOE Orders & Mock HIE Suite (`app/`, Host Port `8086`)**:
   - FastAPI clinical desktop ([`app/portal.py`](app/portal.py), [`app/fhir_client.py`](app/fhir_client.py), [`app/hie_simulator.py`](app/hie_simulator.py), [`app/clinical_seed_data.py`](app/clinical_seed_data.py)) featuring a 6-patient synthetic neurology catalog, 26 native clinic encounters, 26 external C-CDA R2.1 documents, a demographic banner, LOINC lab flowsheet with panic-value callouts (`HH`/`LL`/`HU`), and a 1-click MLLP HIE Wire Simulator logging raw MLLP frames and synchronous `MSA|AA` ACKs.
   - **Order-to-Result Workflow (`/chart/orders`)**: Supports `Patient -> Order -> Attached Result` tracking across neurology lab panels (`BMP`, `CMP`, `ASM`, `CSF MS & Oligoclonal Bands`), imaging (`3T Brain MRI`, `DaTscan SPECT`, `MRA Head & Neck`), neurodiagnostics (`Video-EEG`, `EMG/NCS`), and outside specialty consults—fulfilling either via MLLP `ORU^R01` (`:6662`) or QIE document attachment (`DOC-<order_id>`).
   - **Enterprise MPI (PIX/PDQ) & C-CDA Reconciliation (`/chart/referrals`, `/chart/encounters`)**: Discovers external partner C-CDAs via MPI crosswalk, supports side-by-side encounter filing, and performs append-only allergy/medication/problem reconciliation.
   - Resolves both HAPI FHIR logical references (`Patient/{id}`) and conditional enterprise MRN identifiers (`urn:oid:enterprise.hospital.mrn|{mrn}`) in `get_observations()`, and renders the flowsheet cleanly even when HAPI FHIR is offline (`CIB-FLOWSHEET-20261018`).
4. **2-Business-Day Clinic Scheduling & QIE C-CDA Pre-Visit Sweeper (`/scheduling`, [`app/scheduling_workflow.py`](app/scheduling_workflow.py), [`scripts/athena_ops/`](scripts/athena_ops/__init__.py))**:
   - Filters upcoming clinic schedules 2 business days ahead to scheduled `NEW CONSULT` appointments (excluding follow-ups and cancellations), runs the PIX/PDQ + QIE external C-CDA patient-walk through `CCDAParser` + `LocalVectorIndexer` + `ProviderFilterEngine`, and stages idempotent `Outside records - pre-visit` drafts into `medical-records-review`.
   - Includes the OAuth 2.0 Client Credentials adapter for athenahealth athenaOne Preview REST Sandbox (`195900`) and unindexed referral document tracking (`scripts/athena_ops/`).
5. **Minnesota Statute § 144.292 Release of Information (ROI) & Subpoena Engine (`/roi`, [`scripts/roi/`](scripts/roi/__init__.py), [`scripts/roi_db.py`](scripts/roi_db.py))**:
   - Concurrent **SQLite WAL** schema (`patients`, `requestors`, `roi_requests`, `disclosures_audit_log`) with foreign-key enforcement, 30-day / 15-day statutory deadline urgency tiers (`OVERDUE`, `CRITICAL`, `WARNING`, `NORMAL`), Minn. Stat. § 144.292 Subd. 6 & HIPAA $6.50 electronic fee engine, mandatory $0.00 public assistance / continuing-care waivers, clinic flat-fee policy overrides (`NORAN` profile) with statutory ceiling compliance guard, and full `/roi` portal pipeline management.

---

## 🚀 Quickstart: Running Locally

### 1. Environment Synchronization via uv
```bash
uv sync
```

### 2. Start the Docker Stack (Mirth Connect 4.5.2 + HAPI FHIR R4)
```bash
docker compose up -d
```
- **HAPI FHIR R4 Endpoint**: `http://localhost:8082/fhir/metadata`
- **Mirth Connect Web Admin**: `https://localhost:8443` (`admin` / `admin`)
- **St. Jude Clinical EHR Portal**: Run `uv run uvicorn app.portal:app --port 8086` and open `http://localhost:8086/chart`

---

## 🧪 Automated Testing & Verification

### 1. Offline Unit, Mock Socket, C-CDA, Vector Firewall, Templates, Portal, Scheduling & ROI Suite (84/84 Passing)
Runs entirely offline using synthetic fixtures (validates MLLP framing, ACK parsing, multi-threaded mock MLLP TCP socket exchange, C-CDA XML extraction, provider subspecialty staging briefs, `urllib.parse.urlparse` loopback firewall rejection, modular clinical EHR templates, FastAPI portal/orders/PIX-PDQ endpoints, 2-business-day QIE pre-visit sweeping, athenaOne sandbox OAuth/intake clients, and Minn. Stat. § 144.292 SQLite WAL ROI engine):

```bash
uv run pytest -v
```

```bash
# Direct ROI SQLite schema :memory: smoke check
uv run python scripts/roi_db.py
```

### 2. Live Container MLLP End-to-End Verification
With the Docker stack running on `:8082` (HAPI FHIR) and `:6661`/`:6662` (Mirth MLLP):

```bash
uv run python tests/test_mllp_client.py --host localhost --adt-port 6661 --oru-port 6662 --fhir-url http://localhost:8082/fhir
```

---

## 📚 Documentation & Specifications

- **[Technical Interview Walkthrough](Docs/Clinical%20Interface%20Bridge%20Technical%20Interview%20Walkthrough.md)**: Deep dive into MLLP byte framing, synchronous `ACK`/`NACK` handshakes, Mirth Rhino/E4X & `ER7Serializer` debugging, and LOINC/UCUM normalization.
- **[Search Engine Architecture: TF-IDF vs. AI vs. Hybrid](Docs/Search%20Engine%20-%20TF-IDF%20vs%20AI%20vs%20Hybrid.md)**: Comprehensive architectural analysis and benchmark tables comparing lexical search, dense AI embeddings, subword typo resilience, LASA drug hazards, and loopback egress security (`CIB-EGRESS-20261004`).
- **[Epic API Process & Token Architecture](Docs/Epic%20API%20Process%20&%20Token%20Architecture.md)**: Reference specification for EpicCare Link session models, SMART on FHIR OAuth 2.0 authorization code flows, Refresh Token Rotation (RTR), and RBAC scopes.
- **[athenaPractice v25 Workflow Automation Pipeline Architecture](Docs/athenaPractice%20v25%20Workflow%20Automation%20Pipeline%20Architecture.md)**: Tiered deterministic/local-AI orchestration spec for C-CDA ingress labeling, per-provider reconciliation, and append-only audit guardrails.

---

## 📁 Repository Structure

```text
clinical-interface-bridge/
├── app/                            # FastAPI St. Jude Clinical EHR Portal & Mock HIE (:8086)
│   ├── clinical_seed_data.py       # 6 neurology patients, 26 encounters & 26 C-CDA docs
│   ├── fhir_client.py              # HAPI FHIR Patient & Observation normalizer
│   ├── hie_simulator.py            # Authorized MLLP sender & wire audit ledger
│   ├── portal.py                   # FastAPI routes (/chart, /chart/orders, /scheduling, /roi, /hie/audit, /engineering)
│   ├── roi_service.py              # Thread-safe SQLite WAL ROI portal facade
│   ├── scheduling_workflow.py      # 2-business-day QIE C-CDA pre-visit sweeper
│   ├── templates.py                # Backward-compatible facade re-exporting template views
│   └── templates/                  # Modular clinical EHR UI templates
│       ├── __init__.py             # Package exports
│       ├── styles.py               # Clinical desktop CSS tokens & stylesheet
│       ├── layout.py               # Desktop shell & patient demographic banner
│       ├── flowsheet.py            # Clinical summary, flowsheet, orders, encounters & referrals
│       ├── scheduling.py           # Clinic schedule grid & medical-records-review queue
│       ├── roi.py                  # MN § 144.292 ROI & Subpoena dashboard & fee form
│       └── audit.py                # HIE wire transmission audit & engineering console
├── channels/                       # Mirth Connect XML channel definitions (Ports 6661 & 6662)
├── config/
│   ├── provider_preferences.yaml   # Neurology subspecialty LOINC/Med/Imaging rules
│   └── roi_fee_schedules.json      # Clinic flat-fee & statutory ROI fee schedule overrides
├── Docs/                           # Architecture, interview walkthroughs & demo assets
│   └── assets/                     # Demo walkthrough video (clinical_interface_bridge_demo.mp4)
├── scripts/
│   ├── athena_ops/                 # athenaOne Preview REST Sandbox (195900) OAuth & intake
│   ├── roi/                        # MN Stat § 144.292 ROI SQLite WAL, deadlines & Subd. 6 fees
│   ├── roi_db.py                   # Backward-compatible ROI facade & :memory: smoke CLI
│   ├── ccda_parser.py              # C-CDA XML structured & narrative parser
│   ├── local_vector_indexer.py     # SQLite vector store with strict loopback URL guard
│   ├── provider_filter.py          # Subspecialty pre-visit brief generator
│   ├── DeployBridgeChannels.java   # Programmatic Mirth 4.5.2 channel deployer
│   └── transformers/               # Mirth JavaScript transformers (ADT & ORU)
├── tests/                          # Unit, MLLP, C-CDA, vector, portal, scheduling & ROI tests (84)
├── docker-compose.yml              # Mirth Connect 4.5.2 + HAPI FHIR JPA container stack
├── LICENSE                         # MIT License
├── pyproject.toml                  # PEP 621 packaging standard & pytest configuration
├── uv.lock                         # Pinned, reproducible dependency lockfile
└── README.md
```

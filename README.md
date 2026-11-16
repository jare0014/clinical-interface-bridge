# 🏥 Clinical Interface Bridge (`clinical-interface-bridge`)

[![HL7 v2.5.1](https://img.shields.io/badge/HL7-v2.5.1-blue.svg)](https://www.hl7.org/)
[![FHIR R4](https://img.shields.io/badge/FHIR-R4-firebrick.svg)](https://hl7.org/fhir/R4/)
[![NextGen Connect](https://img.shields.io/badge/NextGen-Mirth_Connect_4.5.2-brightgreen.svg)](https://www.nextgen.com/)
[![HAPI FHIR](https://img.shields.io/badge/HAPI_FHIR-JPA_Server-orange.svg)](https://hapifhir.io/)
[![Tests](https://img.shields.io/badge/Tests-24%2F24_Offline_%7C_30%2F30_Live-2EA44F)](#%EF%B8%8F-automated-testing--verification)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A containerized clinical integration pipeline and specialty intake staging suite built on **NextGen Connect (Mirth Connect 4.5.2)**, **HAPI FHIR JPA Server (R4)**, and **Python 3 / FastAPI**. It ingests synthetic HL7 v2.5.1 `ADT^A01`/`A08` and `ORU^R01` messages over **MLLP (Minimal Lower Layer Protocol)** TCP sockets, transforms clinical semantics into normalized HL7 FHIR R4 `Patient` and `Observation` resources with synchronous `MSA|AA` / `AE` / `AR` handshakes, indexes inbound C-CDA XML referral narratives in a loopback-restricted SQLite vector store, and surfaces charts in a local **AthenaPractice Clinical Desktop & Mock HIE Portal (`:8086`)**.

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
        AP["FastAPI AthenaPractice Portal\n• Patient Banner & Chart Summary\n• Lab Flowsheet & Critical Panic Highlighting\n• 1-Click MLLP HIE Wire Simulator & Audit Ledger"]
    end

    EHR -->|MLLP 0x0B..0x1C0D| M1 --> T1 --> D1 --> HAPI
    M1 -.->|Immediate MSA AA| ACK1 -.-> EHR
    LAB -->|MLLP 0x0B..0x1C0D| M2 --> T2 --> Filter --> D2 --> HAPI
    M2 -.->|Immediate MSA AA| ACK2 -.-> LAB
    CCDA --> RAG
    HAPI <--> AP
    AP -->|Trigger ADT / ORU| EHR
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
3. **AthenaPractice Clinical Desktop Portal & Mock HIE Suite (`app/`, Host Port `8086`)**:
   - FastAPI clinical portal ([`app/portal.py`](app/portal.py), [`app/fhir_client.py`](app/fhir_client.py), [`app/hie_simulator.py`](app/hie_simulator.py)) modeling the AthenaPractice interface with a patient demographic banner, chart summary, LOINC lab flowsheet with panic-value callouts (`HH`/`LL`/`HU`), and a 1-click MLLP HIE Wire Simulator that logs raw MLLP frames and synchronous `MSA|AA` ACKs.
   - Resolves both HAPI FHIR logical references (`Patient/{id}`) and conditional enterprise MRN identifiers (`urn:oid:enterprise.hospital.mrn|{mrn}`) in `get_observations()`, and renders the flowsheet cleanly even when HAPI FHIR is offline (`CIB-FLOWSHEET-20261018`).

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
- **AthenaPractice Portal**: Run `uv run uvicorn app.portal:app --port 8086` and open `http://localhost:8086/chart`

---

## 🧪 Automated Testing & Verification

### 1. Offline Unit, Mock Socket, C-CDA, Vector Firewall & Portal Suite (30/30 Passing)
Runs entirely offline using synthetic fixtures (validates MLLP framing, ACK parsing, multi-threaded mock MLLP TCP socket exchange, C-CDA XML extraction, provider subspecialty staging briefs, `urllib.parse.urlparse` loopback firewall rejection, and FastAPI AthenaPractice portal endpoints):

```bash
uv run pytest tests/test_unit_and_mock.py tests/test_ccda_parser.py tests/test_vector_indexer.py tests/test_portal.py -v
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

---

## 📁 Repository Structure

```text
clinical-interface-bridge/
├── app/                            # FastAPI AthenaPractice Portal & HIE Simulator (:8086)
│   ├── fhir_client.py              # HAPI FHIR Patient & Observation normalizer
│   ├── hie_simulator.py            # Authorized MLLP sender & wire audit ledger
│   ├── portal.py                   # FastAPI routes (/chart, /hie/audit, /engineering)
│   ├── templates.py                # Backward-compatible facade re-exporting template views
│   └── templates/                  # Modular AthenaPractice UI templates
│       ├── __init__.py             # Package exports
│       ├── styles.py               # AthenaPractice CSS tokens & stylesheet
│       ├── layout.py               # Desktop shell & patient demographic banner
│       ├── flowsheet.py            # Clinical summary, flowsheet, and panic alert views
│       └── audit.py                # HIE wire transmission audit & engineering console
├── channels/                       # Mirth Connect XML channel definitions (Ports 6661 & 6662)
├── config/
│   └── provider_preferences.yaml   # Neurology subspecialty LOINC/Med/Imaging rules
├── Docs/                           # Architecture & interview walkthroughs
├── scripts/
│   ├── ccda_parser.py              # C-CDA XML structured & narrative parser
│   ├── local_vector_indexer.py     # SQLite vector store with strict loopback URL guard
│   ├── provider_filter.py          # Subspecialty pre-visit brief generator
│   ├── DeployBridgeChannels.java   # Programmatic Mirth 4.5.2 channel deployer
│   └── transformers/               # Mirth JavaScript transformers (ADT & ORU)
├── tests/                          # Unit, mock MLLP socket, C-CDA, vector, portal & template tests
├── docker-compose.yml              # Mirth Connect 4.5.2 + HAPI FHIR JPA container stack
├── pyproject.toml                  # PEP 621 packaging standard & pytest configuration
├── uv.lock                         # Pinned, reproducible dependency lockfile
└── README.md
```

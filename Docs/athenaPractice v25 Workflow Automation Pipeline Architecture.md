# athenaPractice v25 Workflow Automation Pipeline Architecture

## Core Strategy

Automate repetitive chart reconciliation and documentation workflows by converting manual "muscle memory" tasks into a hybrid deterministic + local AI orchestration pipeline, shifting risk from clinical oversight to explicit technical guardrails.

---

## 1. Three Automation Workflows

### Idea 1: Auto Summary Line Labeling (C-CDA Ingress)
- **Mechanic**: Qvera Interface Engine (QIE) parses incoming C-CDA XML via a JavaScript / Python pipeline.
- **Extraction**: Dynamically pulls authoring facility, document date, and clinical keywords.
- **Output**: Rewrites standard summary lines into scannable formats before database insertion.
- **Status**: Immediate workflow speedup with zero clinical overwrite risk.

### Idea 2: Per-Provider C-CDA Reconciliation & Imports
- **Mechanic**: Automated matching of incoming Allergies, Medications, and Problems based on provider-specific preference matrices (`config/provider_preferences.yaml`).
- **Data Flow**: Uses LOINC/RxNorm/SNOMED terminology mappings to align external codes to local chart identifiers.
- **Risk Shift**: Mitigates click fatigue while requiring strict audit-trail safety rails to protect legal/clinical records.

### Idea 3: Automated 2-Business-Day Pre-Visit Record Staging & Outbound Requesting
- **Mechanic**: Scheduled workflow sweeps upcoming appointments 2 business days ahead (`NEW CONSULT` appointments, excluding follow-ups and cancellations).
- **Action**: Queries external facilities via QIE / PIX-PDQ crosswalk for missing C-CDAs, stages pre-visit `Outside records - pre-visit` drafts for `medical-records-review`, or triggers statutory ROI record request tracking.

---

## 2. Hybrid Orchestration Layer (Idea 2 Formatting Mitigation)

To prevent payload drift, string ambiguity, and structural errors, process incoming unstructured data through a tiered deterministic/probabilistic framework:

1. **Layer 1: Regex Frontier (High Throughput)**
   - Catches clean, predictable text blocks (e.g., isolating standard dosages using `\b\d+\s*(mg|mcg|ml)\b`). Bypasses heavy compute if matched.
2. **Layer 2: Local Vector Database (Semantic Vocabulary)**
   - Embeds narrative text via a loopback-restricted local model or deterministic TF-IDF index (`scripts/local_vector_indexer.py`) and matches above a strict similarity threshold.
3. **Layer 3: Local LLM + Strict Schema Enforcement (Deterministic Guardrail)**
   - **Engine**: Runs a local model via loopback Ollama (`localhost` / `127.0.0.1` / `::1` only).
   - **Constraint**: Enforces strict Pydantic JSON schema validation before staging results.

---

## 3. Critical Technical Risk Mitigations

- **Audit Trail Protection**: Pass the provider's explicit `user_id` inside API payloads instead of a generic system account so electronic signatures and audit ledgers remain attributable.
- **Append-Only Logic**: Enforce a strict "Never Overwrite/Delete" rule. Automation stages new drafts and candidate reconciliations for review without modifying native clinician-authored chart entries.
- **Hallucination Hardening**: Validate every extracted terminology code against deterministic dictionaries; drop to manual review on validation failure.
- **"When in Doubt, Push to Manual" Handler**: If a string fails regex anchors, falls below similarity thresholds, or fails validation, abort automated import for that item and route to manual review.

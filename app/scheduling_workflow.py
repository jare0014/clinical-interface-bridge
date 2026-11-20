"""2-Business-Day Clinic Scheduling & QIE/C-CDA Pre-Visit Sweeper Service.

Unifies the outpatient scheduling grid, 2-business-day new-consult eligibility filter
(excluding follow-ups and cancellations), PIX/PDQ + QIE external C-CDA patient-walk,
and idempotent 'Outside records - pre-visit' draft staging in medical-records-review.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.clinical_seed_data import SEED_PATIENTS, get_patient_ccda_catalog
from scripts.ccda_parser import CCDADocument, CCDAParser
from scripts.local_vector_indexer import LocalVectorIndexer
from scripts.provider_filter import ProviderFilterEngine

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TODAY = date(2026, 11, 20)

PROVIDERS: Dict[str, Dict[str, str]] = {
    "1234567890": {
        "npi": "1234567890",
        "name": "Dr. Marcus Welch, MD",
        "specialty": "Multiple Sclerosis & Neuro-Immunology",
    },
    "1122334455": {
        "npi": "1122334455",
        "name": "Dr. David Evans, MD",
        "specialty": "Comprehensive Epilepsy",
    },
    "9876543210": {
        "npi": "9876543210",
        "name": "Dr. Sarah Lin, MD",
        "specialty": "Headache Medicine & Facial Pain",
    },
}

REFERRAL_REASONS_BY_MRN: Dict[str, str] = {
    "MRN298678": "Relapsing-remitting MS follow-up & optic neuritis review; outside CSF & Brain MRI C-CDA",
    "MRN589210": "Suspected NMOSD / transverse myelitis consult; request AQP4 & spine MRI records",
    "MRN105955": "Refractory temporal lobe epilepsy consult; review outside LTM EEG & ASM serum levels",
    "MRN673419": "New-onset generalized tonic-clonic seizures; outside ED CT & lamotrigine titration records",
    "MRN412088": "Refractory chronic migraine & CGRP prior auth; review prior triptan/topiramate trials",
    "MRN734901": "Facial pain / trigeminal neuralgia evaluation; rule out vascular loop on prior MRA",
}


def next_business_day(day: date) -> date:
    """Return the next Monday-Friday calendar date after `day`."""
    candidate = day + timedelta(days=1)
    while candidate.weekday() >= 5:
        candidate += timedelta(days=1)
    return candidate


def two_business_days_after(day: date) -> date:
    """Compute the pre-visit chart prep target date two business days ahead."""
    if day.weekday() >= 5:
        return next_business_day(next_business_day(next_business_day(day)))
    return next_business_day(next_business_day(day))


def slot_label(slot_index: int) -> str:
    """Format 30-minute timeblock slot index (0 = 8:00 AM) into display time."""
    hour = 8 + slot_index // 2
    meridiem = "AM" if hour < 12 else "PM"
    display_hour = hour if hour <= 12 else hour - 12
    display_min = "00" if slot_index % 2 == 0 else "30"
    return f"{display_hour}:{display_min} {meridiem}"


class SchedulingWorkflowService:
    """In-memory SQLite WAL-compatible scheduling & QIE pre-visit draft engine."""

    def __init__(self, today: date = DEFAULT_TODAY) -> None:
        self.today = today
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(":memory:", check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()
        self.reset()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS appointments (
                id TEXT PRIMARY KEY,
                patient_id TEXT NOT NULL,
                patient_mrn TEXT NOT NULL,
                patient_name TEXT NOT NULL,
                provider_npi TEXT NOT NULL,
                provider_name TEXT NOT NULL,
                appointment_date TEXT NOT NULL,
                slot_index INTEGER NOT NULL,
                time_label TEXT NOT NULL,
                appointment_type TEXT NOT NULL,
                status TEXT NOT NULL,
                outside_facility TEXT NOT NULL,
                referral_reason TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS drafts (
                id TEXT PRIMARY KEY,
                patient_id TEXT NOT NULL,
                patient_mrn TEXT NOT NULL,
                patient_name TEXT NOT NULL,
                provider_npi TEXT NOT NULL,
                provider_name TEXT NOT NULL,
                appointment_id TEXT NOT NULL,
                appointment_date TEXT NOT NULL,
                document_type TEXT NOT NULL,
                label TEXT NOT NULL,
                routing TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(patient_id, appointment_id, document_type)
            );
            """
        )
        self._conn.commit()

    def reset(self) -> None:
        """Reset and reseed the deterministic 5-day neurology clinic schedule."""
        with self._lock:
            self._conn.execute("DELETE FROM drafts")
            self._conn.execute("DELETE FROM appointments")

            patients_by_npi: Dict[str, List[Dict[str, Any]]] = {npi: [] for npi in PROVIDERS}
            for prof in SEED_PATIENTS.values():
                npi = prof["default_provider_npi"]
                if npi in patients_by_npi:
                    patients_by_npi[npi].append(prof)

            # Determine the Monday of the target week containing two_business_days_after(today)
            target = two_business_days_after(self.today)
            week_monday = target - timedelta(days=target.weekday())

            appt_num = 0
            for day_offset in range(5):
                day = week_monday + timedelta(days=day_offset)
                for p_idx, (npi, prov) in enumerate(PROVIDERS.items()):
                    roster = patients_by_npi[npi]
                    # 2 NEW CONSULT slots per provider per day (eligible for QIE sweeper)
                    for idx, prof in enumerate(roster):
                        appt_num += 1
                        slot = (p_idx * 2 + idx * 3 + day_offset) % 16
                        full_name = f"{prof['family']}, {prof['given']}"
                        mrn = prof["mrn"]
                        self._conn.execute(
                            "INSERT INTO appointments VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (
                                f"appt-{appt_num:03d}",
                                prof["id"],
                                mrn,
                                full_name,
                                npi,
                                prov["name"],
                                day.isoformat(),
                                slot,
                                slot_label(slot),
                                "new",
                                "scheduled",
                                prof.get("facility", "External HIE Partner"),
                                REFERRAL_REASONS_BY_MRN.get(mrn, "Specialty neurology consult"),
                            ),
                        )

                    # 1 Follow-Up slot (excluded from new-consult QIE sweeper)
                    appt_num += 1
                    fu_prof = roster[day_offset % len(roster)]
                    fu_slot = (slot + 2) % 18
                    self._conn.execute(
                        "INSERT INTO appointments VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (
                            f"appt-{appt_num:03d}",
                            fu_prof["id"],
                            fu_prof["mrn"],
                            f"{fu_prof['family']}, {fu_prof['given']}",
                            npi,
                            prov["name"],
                            day.isoformat(),
                            fu_slot,
                            slot_label(fu_slot),
                            "follow-up",
                            "scheduled",
                            fu_prof.get("facility", "External HIE Partner"),
                            "Routine follow-up medication check (no external C-CDA sweep required)",
                        ),
                    )

                    # 1 Cancelled new-consult slot (excluded from QIE sweeper)
                    appt_num += 1
                    cx_prof = roster[(day_offset + 1) % len(roster)]
                    cx_slot = (fu_slot + 2) % 18
                    self._conn.execute(
                        "INSERT INTO appointments VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (
                            f"appt-{appt_num:03d}",
                            cx_prof["id"],
                            cx_prof["mrn"],
                            f"{cx_prof['family']}, {cx_prof['given']}",
                            npi,
                            prov["name"],
                            day.isoformat(),
                            cx_slot,
                            slot_label(cx_slot),
                            "new",
                            "cancelled",
                            cx_prof.get("facility", "External HIE Partner"),
                            "Cancelled by patient prior to clinic prep window",
                        ),
                    )

            self._conn.commit()

    def list_appointments(
        self,
        appointment_date: Optional[str] = None,
        provider_npi: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """List scheduled and cancelled appointments filtered by date and/or provider NPI."""
        query = "SELECT * FROM appointments"
        clauses: List[str] = []
        params: List[Any] = []
        if appointment_date:
            clauses.append("appointment_date = ?")
            params.append(appointment_date)
        if provider_npi and provider_npi != "ALL":
            clauses.append("provider_npi = ?")
            params.append(provider_npi)
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY appointment_date ASC, slot_index ASC, id ASC"

        with self._lock:
            rows = self._conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]

    def list_drafts(self) -> List[Dict[str, Any]]:
        """Return staged pre-visit chart-prep drafts ordered newest first."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM drafts ORDER BY appointment_date ASC, id ASC"
            ).fetchall()
        results: List[Dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            try:
                item["parsed_content"] = json.loads(item["content"])
            except Exception:
                item["parsed_content"] = {}
            results.append(item)
        return results

    def run_two_day_previsit_sweep(
        self,
        target_date: Optional[str] = None,
        samples_dir: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """Sweep scheduled new consults 2 business days ahead and stage C-CDA pre-visit briefs."""
        resolved_target = target_date or two_business_days_after(self.today).isoformat()
        resolved_samples = samples_dir or (PROJECT_ROOT / "tests" / "samples")
        parser = CCDAParser()
        filter_engine = ProviderFilterEngine()

        with self._lock:
            eligible_rows = [
                dict(r)
                for r in self._conn.execute(
                    """
                    SELECT * FROM appointments
                    WHERE appointment_date = ?
                      AND appointment_type = 'new'
                      AND status = 'scheduled'
                    ORDER BY slot_index ASC, id ASC
                    """,
                    (resolved_target,),
                ).fetchall()
            ]

        created_ids: List[str] = []
        skipped_existing = 0
        matched_facilities: List[str] = []

        for row in eligible_rows:
            with self._lock:
                existing = self._conn.execute(
                    """
                    SELECT id FROM drafts
                    WHERE patient_id = ? AND appointment_id = ? AND document_type = 'chart-prep'
                    """,
                    (row["patient_id"], row["id"]),
                ).fetchone()
            if existing:
                skipped_existing += 1
                continue

            prof = SEED_PATIENTS.get(row["patient_mrn"], {
                "id": row["patient_id"],
                "mrn": row["patient_mrn"],
                "name": row["patient_name"],
                "default_provider_npi": row["provider_npi"],
            })
            pkg = get_patient_ccda_catalog(prof, resolved_samples)
            docs: List[CCDADocument] = []
            for doc_item in pkg["documents"]:
                docs.append(parser.parse_string(doc_item["xml_text"]))
                if doc_item.get("facility"):
                    matched_facilities.append(doc_item["facility"])

            combined_doc = docs[0] if docs else CCDADocument(document_id="EMPTY", title="No C-CDA")
            if len(docs) > 1:
                merged_sections = []
                for d in docs:
                    merged_sections.extend(d.sections)
                combined_doc = CCDADocument(
                    document_id=docs[0].document_id,
                    title=f"{docs[0].title} (+{len(docs) - 1} External C-CDA Docs)",
                    effective_time=docs[0].effective_time,
                    patient_id=docs[0].patient_id,
                    patient_name=docs[0].patient_name,
                    patient_dob=docs[0].patient_dob,
                    patient_gender=docs[0].patient_gender,
                    author_name=docs[0].author_name,
                    sections=merged_sections,
                )

            indexer = LocalVectorIndexer(db_path=":memory:")
            indexer.use_ollama = False
            for d in docs:
                indexer.index_document(d)

            bundle = filter_engine.stage_previsit_brief(
                provider_npi=row["provider_npi"],
                referral_reason=row["referral_reason"],
                document=combined_doc,
                indexer=indexer,
                top_k=3,
            )

            draft_id = f"draft-{row['id']}"
            cw = pkg["mpi_crosswalk"]
            content_payload = {
                "appointment": row,
                "empi_id": cw["empi_id"],
                "external_links": cw["external_links"],
                "ccda_doc_count": len(pkg["documents"]),
                "labs_count": len(bundle.deterministic_labs),
                "meds_count": len(bundle.deterministic_meds),
                "semantic_chunks_count": len(bundle.semantic_chunks),
                "completeness": {
                    "labs": bool(bundle.deterministic_labs),
                    "medications": bool(bundle.deterministic_meds),
                    "semantic_brief": bool(bundle.semantic_chunks),
                },
                "brief_markdown": bundle.to_markdown(),
            }

            with self._lock:
                self._conn.execute(
                    """
                    INSERT INTO drafts (
                        id, patient_id, patient_mrn, patient_name,
                        provider_npi, provider_name, appointment_id,
                        appointment_date, document_type, label, routing,
                        content, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'chart-prep', 'Outside records - pre-visit', 'medical-records-review', ?, datetime('now'))
                    """,
                    (
                        draft_id,
                        row["patient_id"],
                        row["patient_mrn"],
                        row["patient_name"],
                        row["provider_npi"],
                        row["provider_name"],
                        row["id"],
                        row["appointment_date"],
                        json.dumps(content_payload, sort_keys=True),
                    ),
                )
                self._conn.commit()
            created_ids.append(draft_id)

        return {
            "target_date": resolved_target,
            "eligible": len(eligible_rows),
            "created": len(created_ids),
            "skipped_existing": skipped_existing,
            "draft_ids": created_ids,
            "facilities_walked": sorted(set(matched_facilities)),
        }


scheduling_service = SchedulingWorkflowService()

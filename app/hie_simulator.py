"""Mock Health Information Exchange (HIE) Transmission Simulator.

Handles authorized clinical transmissions over MLLP to Mirth Connect:
- Port 6661: Inbound ADT A01 (Patient Admissions / Demographics)
- Port 6662: Inbound ORU R01 (Clinical Laboratory Observations & Multi-Analyte Panels)

Maintains an immutable audit ledger of every wire transmission,
MLLP framing details, and synchronous HL7 AA delivery acknowledgments.
"""

import datetime
import random
import re
import socket
import time
from typing import Any, Dict, List, Optional, Tuple

from tests.generate_synthetic_hl7 import (
    format_hl7_timestamp,
    generate_control_id,
)
from tests.test_mllp_client import wrap_mllp, unwrap_mllp, parse_hl7_ack


# Realistic LOINC multi-analyte orderable panels (and legacy single-analyte keys for compatibility)
PANEL_DEFINITIONS: Dict[str, Dict[str, Any]] = {
    "bmp_routine": {
        "panel_loinc": "24321-2",
        "panel_name": "Basic Metabolic Panel (BMP · 8 Analytes)",
        "analytes": [
            {"loinc": "2951-2", "name": "Sodium [Moles/volume] in Serum or Plasma", "value": "140", "units": "mmol/L", "ref": "135-145", "flag": "N"},
            {"loinc": "2823-3", "name": "Potassium [Moles/volume] in Serum or Plasma", "value": "4.2", "units": "mmol/L", "ref": "3.5-5.1", "flag": "N"},
            {"loinc": "2075-0", "name": "Chloride [Moles/volume] in Serum or Plasma", "value": "102", "units": "mmol/L", "ref": "98-107", "flag": "N"},
            {"loinc": "2028-9", "name": "Carbon Dioxide (HCO3) [Moles/volume] in Serum", "value": "24", "units": "mmol/L", "ref": "22-29", "flag": "N"},
            {"loinc": "3094-0", "name": "Urea Nitrogen (BUN) [Mass/volume] in Serum", "value": "14", "units": "mg/dL", "ref": "7-20", "flag": "N"},
            {"loinc": "2160-0", "name": "Creatinine [Mass/volume] in Serum or Plasma", "value": "0.9", "units": "mg/dL", "ref": "0.6-1.2", "flag": "N"},
            {"loinc": "2345-7", "name": "Glucose [Mass/volume] in Serum or Plasma", "value": "92", "units": "mg/dL", "ref": "70-99", "flag": "N"},
            {"loinc": "17861-6", "name": "Calcium [Mass/volume] in Serum or Plasma", "value": "9.4", "units": "mg/dL", "ref": "8.5-10.2", "flag": "N"},
        ],
    },
    "bmp_renal_hyperkalemia": {
        "panel_loinc": "24321-2",
        "panel_name": "Basic Metabolic Panel (BMP · Acute Renal / Critical K+)",
        "analytes": [
            {"loinc": "2823-3", "name": "Potassium [Moles/volume] in Serum or Plasma", "value": "6.9", "units": "mmol/L", "ref": "3.5-5.1", "flag": "HH"},
            {"loinc": "2160-0", "name": "Creatinine [Mass/volume] in Serum or Plasma", "value": "2.3", "units": "mg/dL", "ref": "0.6-1.2", "flag": "H"},
            {"loinc": "3094-0", "name": "Urea Nitrogen (BUN) [Mass/volume] in Serum", "value": "36", "units": "mg/dL", "ref": "7-20", "flag": "H"},
            {"loinc": "2028-9", "name": "Carbon Dioxide (HCO3) [Moles/volume] in Serum", "value": "18", "units": "mmol/L", "ref": "22-29", "flag": "L"},
            {"loinc": "2951-2", "name": "Sodium [Moles/volume] in Serum or Plasma", "value": "137", "units": "mmol/L", "ref": "135-145", "flag": "N"},
            {"loinc": "2075-0", "name": "Chloride [Moles/volume] in Serum or Plasma", "value": "104", "units": "mmol/L", "ref": "98-107", "flag": "N"},
            {"loinc": "2345-7", "name": "Glucose [Mass/volume] in Serum or Plasma", "value": "108", "units": "mg/dL", "ref": "70-99", "flag": "H"},
        ],
    },
    "cmp_metabolic": {
        "panel_loinc": "24323-8",
        "panel_name": "Comprehensive Metabolic Panel (CMP · Hyperglycemia Screen)",
        "analytes": [
            {"loinc": "2345-7", "name": "Glucose [Mass/volume] in Serum or Plasma", "value": "214", "units": "mg/dL", "ref": "70-99", "flag": "H"},
            {"loinc": "2823-3", "name": "Potassium [Moles/volume] in Serum or Plasma", "value": "4.4", "units": "mmol/L", "ref": "3.5-5.1", "flag": "N"},
            {"loinc": "2951-2", "name": "Sodium [Moles/volume] in Serum or Plasma", "value": "138", "units": "mmol/L", "ref": "135-145", "flag": "N"},
            {"loinc": "2160-0", "name": "Creatinine [Mass/volume] in Serum or Plasma", "value": "1.0", "units": "mg/dL", "ref": "0.6-1.2", "flag": "N"},
            {"loinc": "1751-7", "name": "Albumin [Mass/volume] in Serum or Plasma", "value": "4.1", "units": "g/dL", "ref": "3.5-5.0", "flag": "N"},
            {"loinc": "1742-6", "name": "Alanine Aminotransferase (ALT) in Serum", "value": "28", "units": "U/L", "ref": "7-56", "flag": "N"},
            {"loinc": "1920-8", "name": "Aspartate Aminotransferase (AST) in Serum", "value": "24", "units": "U/L", "ref": "8-33", "flag": "N"},
        ],
    },
    "neuro_asm_panel": {
        "panel_loinc": "24356-8",
        "panel_name": "Neurology ASM & Electrolyte Panel",
        "analytes": [
            {"loinc": "40466-5", "name": "Levetiracetam (Keppra) Trough in Serum", "value": "24.5", "units": "ug/mL", "ref": "12.0-46.0", "flag": "N"},
            {"loinc": "4086-5", "name": "Valproate (Depakote) Total in Serum", "value": "78", "units": "ug/mL", "ref": "50-100", "flag": "N"},
            {"loinc": "2823-3", "name": "Potassium [Moles/volume] in Serum or Plasma", "value": "4.1", "units": "mmol/L", "ref": "3.5-5.1", "flag": "N"},
            {"loinc": "2951-2", "name": "Sodium [Moles/volume] in Serum or Plasma", "value": "139", "units": "mmol/L", "ref": "135-145", "flag": "N"},
            {"loinc": "2160-0", "name": "Creatinine [Mass/volume] in Serum or Plasma", "value": "0.85", "units": "mg/dL", "ref": "0.6-1.2", "flag": "N"},
        ],
    },
    # Backward-compatible single-analyte keys
    "potassium_critical": {
        "panel_loinc": "24323-8",
        "panel_name": "Potassium [Moles/volume] in Serum or Plasma",
        "analytes": [
            {"loinc": "2823-3", "name": "Potassium [Moles/volume] in Serum or Plasma", "value": "6.9", "units": "mmol/L", "ref": "3.5-5.1", "flag": "HH"},
        ],
    },
    "potassium_normal": {
        "panel_loinc": "24323-8",
        "panel_name": "Potassium [Moles/volume] in Serum or Plasma",
        "analytes": [
            {"loinc": "2823-3", "name": "Potassium [Moles/volume] in Serum or Plasma", "value": "4.2", "units": "mmol/L", "ref": "3.5-5.1", "flag": "N"},
        ],
    },
    "glucose_high": {
        "panel_loinc": "24323-8",
        "panel_name": "Glucose [Mass/volume] in Serum or Plasma",
        "analytes": [
            {"loinc": "2345-7", "name": "Glucose [Mass/volume] in Serum or Plasma", "value": "185", "units": "mg/dL", "ref": "70-99", "flag": "H"},
        ],
    },
    "creatinine_normal": {
        "panel_loinc": "24323-8",
        "panel_name": "Creatinine [Mass/volume] in Serum or Plasma",
        "analytes": [
            {"loinc": "2160-0", "name": "Creatinine [Mass/volume] in Serum or Plasma", "value": "0.9", "units": "mg/dL", "ref": "0.5-1.1", "flag": "N"},
        ],
    },
    "mri_brain_3t_order": {
        "order_kind": "imaging",
        "panel_loinc": "24590-2",
        "panel_name": "3T Brain MRI w/ & w/o Gadolinium (IAC / Cranial Nerve Protocol)",
        "performing_facility": "Midwest 3T Neuro-Radiology",
        "performing_provider": "Dr. Alan Grant, MD (Neuroradiology)",
        "report_text": (
            "TECHNIQUE: 3T MRI Brain w/ and w/o IV Gadolinium, 0.5mm 3D FIESTA / CISS through posterior fossa.\n"
            "FINDINGS: Neurovascular contact at the root entry zone of the right trigeminal nerve (CN V) by a tortuous "
            "superior cerebellar artery (SCA) loop without mass lesion. No acute infarct, hemorrhage, or demyelinating plaques.\n"
            "IMPRESSION: Right CN V neurovascular compression by SCA loop; correlate with right V2/V3 trigeminal neuralgia."
        ),
        "analytes": [
            {
                "loinc": "24590-2",
                "name": "3T MRI Brain IAC / CN V Protocol",
                "value": "Right CN V neurovascular contact (SCA loop); no mass/infarct",
                "units": "",
                "ref": "Final Radiology Report",
                "flag": "A",
            }
        ],
    },
    "ambulatory_eeg_order": {
        "order_kind": "neurodiagnostics",
        "panel_loinc": "11524-6",
        "panel_name": "24-Hr Ambulatory Video-EEG Monitoring",
        "performing_facility": "Midwest Neurodiagnostics & EMU Center",
        "performing_provider": "Dr. Priya Nair, MD (Clinical Neurophysiology)",
        "report_text": (
            "RECORDING: 24-hour continuous 21-channel ambulatory EEG.\n"
            "FINDINGS: Normal 9.5 Hz posterior dominant rhythm. Rare left anterior temporal (F7/T3) sharp waves during N2 sleep; "
            "zero electrographic seizures captured during 24-hour window.\n"
            "IMPRESSION: Interictal left temporal epileptiform discharges without clinical or electrographic seizures."
        ),
        "analytes": [
            {
                "loinc": "11524-6",
                "name": "24-Hr Ambulatory EEG Impression",
                "value": "Rare left temporal (F7/T3) sharp waves; 0 seizures",
                "units": "",
                "ref": "Final EEG Report",
                "flag": "A",
            }
        ],
    },
    "ophtho_consult_order": {
        "order_kind": "consult",
        "panel_loinc": "11488-4",
        "panel_name": "Neuro-Ophthalmology Outside Consult & OCT/VEP",
        "performing_facility": "Illinois Eye & Ear Infirmary",
        "performing_provider": "Dr. Claire Vance-Sato, MD (Neuro-Ophthalmology)",
        "report_text": (
            "CONSULTATION NOTE: Evaluated for visual acuity and optic nerve integrity.\n"
            "EXAM / OCT / VEP: Visual acuity 20/25 OU, RNFL thickness symmetric (94 um OD, 96 um OS), "
            "Pattern-Reversal VEP P100 latency 104 ms OU (within normal limits).\n"
            "PLAN: Continue current neurology regimen; routine 6-month neuro-ophthalmology follow-up."
        ),
        "analytes": [
            {
                "loinc": "11488-4",
                "name": "Neuro-Ophthalmology Consult Summary",
                "value": "VA 20/25 OU; OCT RNFL & VEP P100 within normal limits",
                "units": "",
                "ref": "Consult Note",
                "flag": "N",
            }
        ],
    },
    "neurosurgery_consult_order": {
        "order_kind": "consult",
        "panel_loinc": "34764-1",
        "panel_name": "Neurosurgery MVD Evaluation Consult",
        "performing_facility": "Midwest Cranial Neurosurgery Associates",
        "performing_provider": "Dr. Kenneth Vance, MD (Neurosurgery)",
        "report_text": (
            "NEUROSURGERY CONSULTATION: Microvascular decompression (MVD) surgical candidacy evaluation.\n"
            "ASSESSMENT: Refractory right V2/V3 trigeminal neuralgia with 3T FIESTA MRI confirming SCA contact at CN V root entry zone.\n"
            "PLAN: Candidate for right retrosigmoid craniotomy for MVD if medical titration remains poorly tolerated; pre-op clearance discussed."
        ),
        "analytes": [
            {
                "loinc": "34764-1",
                "name": "Neurosurgery MVD Consult Summary",
                "value": "Candidate for right retrosigmoid MVD if refractory",
                "units": "",
                "ref": "Consult Note",
                "flag": "N",
            }
        ],
    },
    "csf_ms_oligoclonal_panel": {
        "order_kind": "lab",
        "panel_loinc": "11068-4",
        "panel_name": "CSF Multiple Sclerosis & Oligoclonal Bands Panel (4 Analytes)",
        "performing_facility": "Midwest Regional Reference Lab",
        "performing_provider": "Reference Lab Neuroimmunology",
        "analytes": [
            {"loinc": "11068-4", "name": "CSF Oligoclonal Bands (Isoelectric Focusing)", "value": "4 CSF-restricted bands (Positive)", "units": "", "ref": "0-1 bands", "flag": "A"},
            {"loinc": "14118-4", "name": "CSF IgG Index", "value": "0.94", "units": "ratio", "ref": "0.30-0.70", "flag": "H"},
            {"loinc": "2880-3", "name": "CSF Protein Total", "value": "54", "units": "mg/dL", "ref": "15-45", "flag": "H"},
            {"loinc": "2342-4", "name": "CSF Glucose", "value": "62", "units": "mg/dL", "ref": "40-70", "flag": "N"},
        ],
    },
    "datscan_spect_order": {
        "order_kind": "imaging",
        "panel_loinc": "79103-8",
        "panel_name": "Ioflupane I-123 Dopamine Transporter SPECT (DaTscan)",
        "performing_facility": "Midwest Nuclear Medicine & Molecular Neuroimaging",
        "performing_provider": "Dr. Alan Grant, MD (Nuclear Radiology)",
        "report_text": (
            "TECHNIQUE: Ioflupane I-123 (DaTscan) brain SPECT tomography acquired 4 hours post-IV injection.\n"
            "FINDINGS: Asymmetric reduced radiotracer uptake in the bilateral putamen (left worse than right) with comma-to-period transition; caudate nuclei uptake relatively preserved.\n"
            "IMPRESSION: Abnormal DaTscan consistent with nigrostriatal dopaminergic deficit (supports Parkinsonian syndrome over essential tremor)."
        ),
        "analytes": [
            {
                "loinc": "79103-8",
                "name": "DaTscan Striatal Ioflupane I-123 SPECT",
                "value": "Asymmetric reduced putaminal uptake (L < R); positive nigrostriatal deficit",
                "units": "",
                "ref": "Symmetric comma-shaped striatal uptake",
                "flag": "A",
            }
        ],
    },
    "mra_head_neck_order": {
        "order_kind": "imaging",
        "panel_loinc": "24556-3",
        "panel_name": "3D Time-of-Flight MRA Head & Neck",
        "performing_facility": "Midwest 3T Neuro-Radiology",
        "performing_provider": "Dr. Alan Grant, MD (Neuroradiology)",
        "report_text": (
            "TECHNIQUE: 3D Time-of-Flight MRA of the intracranial Circle of Willis and cervical carotids.\n"
            "FINDINGS: Patent internal carotid, basilar, and cerebral arteries without aneurysm, dissection, or hemodynamically significant stenosis.\n"
            "IMPRESSION: Normal MRA Head and Neck."
        ),
        "analytes": [
            {
                "loinc": "24556-3",
                "name": "MRA Head & Neck Impression",
                "value": "Patent Circle of Willis and cervical vessels; no aneurysm or stenosis",
                "units": "",
                "ref": "Normal MRA",
                "flag": "N",
            }
        ],
    },
    "emg_ncs_order": {
        "order_kind": "neurodiagnostics",
        "panel_loinc": "11525-3",
        "panel_name": "Electromyography & Nerve Conduction Study (EMG / NCS)",
        "performing_facility": "Midwest Neurodiagnostics & EMU Center",
        "performing_provider": "Dr. Priya Nair, MD (Clinical Neurophysiology)",
        "report_text": (
            "STUDY: Bilateral upper/lower extremity motor and sensory nerve conduction studies and concentric needle EMG.\n"
            "FINDINGS: Normal distal latencies, amplitudes, and conduction velocities; no active denervation or myopathic motor unit potentials.\n"
            "IMPRESSION: Electrodiagnostically normal EMG/NCS."
        ),
        "analytes": [
            {
                "loinc": "11525-3",
                "name": "EMG / Nerve Conduction Study Impression",
                "value": "Normal motor/sensory conduction and needle EMG",
                "units": "",
                "ref": "Normal EMG/NCS",
                "flag": "N",
            }
        ],
    },
}


# Reference range thresholds for evaluating custom LIS analyte overrides
_ANALYTE_LIMITS: Dict[str, Tuple[float, float, Optional[float], Optional[float]]] = {
    "2823-3": (3.5, 5.1, 2.8, 6.2),    # Potassium (panic <2.8 or >=6.2)
    "2160-0": (0.6, 1.2, None, 4.0),    # Creatinine
    "2951-2": (135.0, 145.0, 120.0, 160.0),  # Sodium
    "2345-7": (70.0, 99.0, 45.0, 400.0),     # Glucose
}


def _evaluate_abnormal_flag(loinc: str, val_str: str, default_flag: str = "N") -> str:
    try:
        num = float(val_str)
    except ValueError:
        return default_flag
    limits = _ANALYTE_LIMITS.get(loinc)
    if not limits:
        return default_flag
    low, high, panic_low, panic_high = limits
    if panic_high is not None and num >= panic_high:
        return "HH"
    if panic_low is not None and num <= panic_low:
        return "LL"
    if num > high:
        return "H"
    if num < low:
        return "L"
    return "N"


class HIESimulator:
    def __init__(self, host: str = "localhost", adt_port: int = 6661, oru_port: int = 6662):
        self.host = host
        self.adt_port = adt_port
        self.oru_port = oru_port
        self.audit_log: List[Dict[str, Any]] = []
        self.pending_orders: List[Dict[str, Any]] = []
        self.completed_orders: List[Dict[str, Any]] = []

    def create_pending_lab_order(
        self,
        patient_id: str,
        mrn: str,
        first_name: str = "Arthur",
        last_name: str = "Vance",
        test_type: str = "bmp_renal_hyperkalemia",
        custom_analytes: Optional[Dict[str, str]] = None,
        order_priority: str = "STAT",
        ordering_provider: str = "1234567890^Welch^Marcus^MD",
        icd10_reason: str = "I10^Essential Hypertension",
        delay_seconds: int = 8,
    ) -> Dict[str, Any]:
        """Places a CPOE ORM^O01 order into the Reference Lab LIS queue for delayed or manual ORU^R01 fulfillment."""
        panel = PANEL_DEFINITIONS.get(test_type, PANEL_DEFINITIONS["bmp_routine"])
        order_id = f"ORD{random.randint(100000, 999999)}"
        ctl_id = generate_control_id()
        ts = format_hl7_timestamp()
        panel_loinc = panel["panel_loinc"]
        panel_name = panel["panel_name"]
        analyte_count = len(panel["analytes"])

        orm_segments = [
            f"MSH|^~\\&|EHR_CPOE|ST_JUDE_HOSP|CHEM_LAB_LIS|REF_LAB|{ts}||ORM^O01^ORM_O01|{ctl_id}|P|2.5.1",
            f"PID|1||{mrn}^^^HOSPITAL_EMR^MR||{last_name}^{first_name}^^^",
            f"ORC|NW|{order_id}|{order_id}||IP|||{ts}||||{ordering_provider}|||||{icd10_reason}",
            f"OBR|1|{order_id}||{panel_loinc}^{panel_name}^LN|{order_priority}||{ts}|||||||||{ordering_provider}",
        ]
        orm_er7 = "\r".join(orm_segments) + "\r"

        short_panel = panel_name.split("[")[0].strip()
        self.audit_log.insert(
            0,
            {
                "id": f"TX-ORM-{ctl_id}",
                "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "eventType": f"ORM_O01 ({short_panel})",
                "mrn": mrn,
                "patientName": f"{last_name}, {first_name}",
                "sourceSystem": f"St. Jude EHR CPOE ({ordering_provider.split('^')[1] if '^' in ordering_provider else 'Provider'})",
                "targetRouter": "Reference Lab LIS Order Queue",
                "storageTarget": f"Pending Fulfillment ({analyte_count} analytes)",
                "mllpPort": self.oru_port,
                "success": True,
                "ackCode": "AA",
                "ackControlId": ctl_id,
                "ackDesc": "Order Queued at Reference Lab LIS",
                "latencyMs": 1.2,
                "security": "PLAIN_TCP_MLLP (Local Dev Bridge — No TLS)",
                "rawEr7": orm_er7,
                "rawAck": f"MSH|^~\\&|CHEM_LAB_LIS|REF_LAB|EHR_CPOE|ST_JUDE_HOSP|{ts}||ORR^O02|{ctl_id}|P|2.5.1\rMSA|AA|{ctl_id}|Order {order_id} queued\r",
            },
        )

        auto_fulfill_at = (time.time() + delay_seconds) if delay_seconds > 0 else None
        order_kind = panel.get("order_kind", "lab")
        performing_facility = panel.get("performing_facility", "Midwest Regional Reference Lab")
        performing_provider = panel.get("performing_provider", "Reference Lab Pathologist")
        order_record = {
            "order_id": order_id,
            "patient_id": patient_id,
            "mrn": mrn,
            "first_name": first_name,
            "last_name": last_name,
            "test_type": test_type,
            "order_kind": order_kind,
            "test_name": panel_name,
            "panel_name": panel_name,
            "panel_loinc": panel_loinc,
            "analyte_count": analyte_count,
            "custom_analytes": dict(custom_analytes or {}),
            "order_priority": order_priority,
            "ordering_provider": ordering_provider,
            "performing_facility": performing_facility,
            "performing_provider": performing_provider,
            "icd10_reason": icd10_reason,
            "status": "Pending Outside Result",
            "attached_doc_id": f"DOC-{order_id}",
            "created_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "delay_seconds": delay_seconds,
            "auto_fulfill_at": auto_fulfill_at,
        }
        self.pending_orders.insert(0, order_record)
        return order_record

    def fulfill_pending_order(
        self, order_id: str, route: str = "QIE Query -> HL7 ORU^R01"
    ) -> Optional[Dict[str, Any]]:
        """Queries QIE / Reference Lab for a pending CPOE order, attaches results, and logs the wire event."""
        idx = next((i for i, o in enumerate(self.pending_orders) if o["order_id"] == order_id), None)
        if idx is None:
            return None
        order = self.pending_orders.pop(idx)
        panel = PANEL_DEFINITIONS.get(order["test_type"], PANEL_DEFINITIONS["bmp_routine"])
        order_kind = order.get("order_kind") or panel.get("order_kind", "lab")

        if order_kind == "lab":
            tx = self.transmit_lab_result(
                mrn=order["mrn"],
                first_name=order["first_name"],
                last_name=order["last_name"],
                test_type=order["test_type"],
                custom_analytes=order["custom_analytes"] or None,
                order_priority=order["order_priority"],
                ordering_provider=order["ordering_provider"],
                icd10_reason=order["icd10_reason"],
                order_id_override=order_id,
            )
            analytes = tx.get("analytes") or panel.get("analytes", [])
            attached_results = [
                {
                    "loinc": a["loinc"],
                    "label": a["name"],
                    "value": a["value"],
                    "unit": a["units"],
                    "flag": a["flag"],
                    "reference_range": a["ref"],
                }
                for a in analytes
            ]
            report_text = (
                f"Reference Lab Report for Order #{order_id} ({order['panel_name']}).\n"
                + "\n".join(
                    f"- {r['label']}: {r['value']} {r['unit']} [{r['flag']}, Ref {r['reference_range']}]"
                    for r in attached_results
                )
            )
        else:
            ctl_id = generate_control_id()
            ts = format_hl7_timestamp()
            report_text = str(panel.get("report_text") or f"Outside {order_kind} report for {order['panel_name']}.")
            analytes = panel.get("analytes", [])
            attached_results = [
                {
                    "loinc": a["loinc"],
                    "label": a["name"],
                    "value": a["value"],
                    "unit": a["units"],
                    "flag": a["flag"],
                    "reference_range": a["ref"],
                }
                for a in analytes
            ]
            mdm_er7 = (
                f"MSH|^~\\&|QIE_EXCHANGE|{order['performing_facility']}|ST_JUDE_EHR|CLINICAL_CORE|{ts}||MDM^T02^MDM_T02|{ctl_id}|P|2.5.1\r"
                f"PID|1||{order['mrn']}^^^HOSPITAL_EMR^MR||{order['last_name']}^{order['first_name']}^^^\r"
                f"ORC|RE|{order_id}|{order_id}||CM|||{ts}||||{order['ordering_provider']}\r"
                f"OBR|1|{order_id}|{order_id}|{order['panel_loinc']}^{order['panel_name']}^LN|{order['order_priority']}||{ts}\r"
                f"TXA|1|CN|TX|{ts}||{ts}|||{order['performing_provider']}|||DOC-{order_id}||||F\r"
            )
            tx = {
                "id": f"TX-QIE-{ctl_id}",
                "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "eventType": f"QIE_RESULT ({order_kind.upper()} · {order['panel_name'][:32]})",
                "mrn": order["mrn"],
                "patientName": f"{order['last_name']}, {order['first_name']}",
                "sourceSystem": f"QIE -> {order['performing_facility']}",
                "targetRouter": "St. Jude Order & Document Inbox",
                "storageTarget": f"Order #{order_id} -> DOC-{order_id}",
                "mllpPort": self.oru_port,
                "success": True,
                "ackCode": "AA",
                "ackControlId": ctl_id,
                "ackDesc": f"Attached to Order {order_id}",
                "latencyMs": 2.4,
                "security": "QIE_HIE_EXCHANGE (Local Dev Bridge)",
                "rawEr7": mdm_er7,
                "rawAck": f"MSH|^~\\&|ST_JUDE_EHR|CLINICAL_CORE|QIE_EXCHANGE|HIE|{ts}||ACK^T02|{ctl_id}|P|2.5.1\rMSA|AA|{ctl_id}|Attached to {order_id}\r",
            }
            self.audit_log.insert(0, tx)

        completed_order = dict(order)
        completed_order["status"] = "Result Attached"
        completed_order["fulfillment_route"] = route
        completed_order["fulfilled_at"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        completed_order["attached_results"] = attached_results
        completed_order["attached_report"] = report_text
        completed_order["attached_doc_id"] = f"DOC-{order_id}"
        completed_order["tx_id"] = tx.get("id")
        self.completed_orders.insert(0, completed_order)
        tx["completed_order"] = completed_order
        return tx

    def check_and_fulfill_due_orders(
        self, patient_id: Optional[str] = None, mrn: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Auto-fulfills any due pending orders whose LIS turnaround timer has elapsed."""
        now = time.time()
        due_ids: List[str] = []
        for o in list(self.pending_orders):
            if patient_id and o.get("patient_id") != patient_id and (not mrn or o.get("mrn") != mrn):
                continue
            if mrn and not patient_id and o.get("mrn") != mrn:
                continue
            if o.get("auto_fulfill_at") is not None and now >= o["auto_fulfill_at"]:
                due_ids.append(o["order_id"])
        fulfilled: List[Dict[str, Any]] = []
        for oid in due_ids:
            tx = self.fulfill_pending_order(oid)
            if tx:
                fulfilled.append(tx)
        return fulfilled

    def get_pending_orders(
        self, patient_id: Optional[str] = None, mrn: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Returns active pending orders for the specified patient with live countdown remaining seconds."""
        now = time.time()
        results: List[Dict[str, Any]] = []
        for o in self.pending_orders:
            if patient_id and o.get("patient_id") != patient_id and (not mrn or o.get("mrn") != mrn):
                continue
            if mrn and not patient_id and o.get("mrn") != mrn:
                continue
            copy_o = dict(o)
            if o.get("auto_fulfill_at") is not None:
                copy_o["remaining_seconds"] = max(0, int(round(o["auto_fulfill_at"] - now)))
            else:
                copy_o["remaining_seconds"] = None
            results.append(copy_o)
        return results

    def get_completed_orders(
        self, patient_id: Optional[str] = None, mrn: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Returns fulfilled orders with attached results/documents for the specified patient."""
        results: List[Dict[str, Any]] = []
        for o in self.completed_orders:
            if patient_id and o.get("patient_id") != patient_id and (not mrn or o.get("mrn") != mrn):
                continue
            if mrn and not patient_id and o.get("mrn") != mrn:
                continue
            results.append(dict(o))
        return results

    def transmit_adt_admission(
        self,
        mrn: Optional[str] = None,
        first_name: str = "Arthur",
        last_name: str = "Vance",
        dob: str = "19840615",
        gender: str = "F",
        phone: str = "555-019-2834",
        address: str = "742 Evergreen Terrace^^Springfield^IL^62704^USA"
    ) -> Dict[str, Any]:
        """Transmits an ADT A01 Admission message to Mirth MLLP Port 6661."""
        if not mrn:
            mrn = f"MRN{random.randint(100000, 999999)}"

        ts = format_hl7_timestamp()
        ctl_id = generate_control_id()

        segments = [
            f"MSH|^~\\&|EPIC_EMR|ST_JUDE_HOSP|MIRTH_ROUTER|CLINICAL_CORE|{ts}||ADT^A01^ADT_A01|{ctl_id}|P|2.5.1",
            f"EVN|A01|{ts}",
            f"PID|1||{mrn}^^^HOSPITAL_EMR^MR||{last_name}^{first_name}^^^||{dob}|{gender}|||{address}||{phone}",
            f"PV1|1|I|MEDSURG^ROOM204^BED1|3|||1234567890^Welch^Marcus^MD^^^NPI||||||||||ADM|{ts}"
        ]
        raw_hl7 = "\r".join(segments) + "\r"

        start_time = time.time()
        success, ack_or_err = self._send_mllp(self.adt_port, raw_hl7)
        latency = round((time.time() - start_time) * 1000, 2)

        ack_code = "UNKNOWN"
        ack_ctl = ""
        ack_desc = ""
        if success:
            ack_code, ack_ctl, ack_desc = parse_hl7_ack(ack_or_err)

        tx_record = {
            "id": f"TX-ADT-{ctl_id}",
            "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "eventType": "ADT_A01 (Patient Admission)",
            "mrn": mrn,
            "patientName": f"{last_name}, {first_name}",
            "sourceSystem": "EPIC_EMR (St. Jude Medical)",
            "targetRouter": "Mirth Connect Router",
            "storageTarget": "HAPI FHIR JPA (Patient Resource)",
            "mllpPort": self.adt_port,
            "success": success and ack_code == "AA",
            "ackCode": ack_code,
            "ackControlId": ack_ctl or ctl_id,
            "ackDesc": ack_desc or ("Application Accept" if ack_code == "AA" else "Failed"),
            "latencyMs": latency,
            "security": "PLAIN_TCP_MLLP (Local Dev Bridge — No TLS)",
            "rawEr7": raw_hl7,
            "rawAck": ack_or_err if success else f"ERROR: {ack_or_err}",
        }

        self.audit_log.insert(0, tx_record)
        return tx_record

    def transmit_lab_result(
        self,
        mrn: str,
        first_name: str = "Arthur",
        last_name: str = "Vance",
        test_type: str = "bmp_routine",
        custom_analytes: Optional[Dict[str, str]] = None,
        order_priority: str = "STAT",
        ordering_provider: str = "1234567890^Welch^Marcus^MD",
        icd10_reason: str = "I10^Essential Hypertension",
        order_id_override: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Simulates CPOE ORM order fulfillment -> LIS ORU_R01 panel transmission over MLLP Port 6662."""
        ts = format_hl7_timestamp()
        ctl_id = generate_control_id()
        order_id = order_id_override or f"ORD{random.randint(100000, 999999)}"

        panel = PANEL_DEFINITIONS.get(test_type)
        if not panel:
            panel = {
                "panel_loinc": "24323-8",
                "panel_name": "Comprehensive Metabolic Panel",
                "analytes": [
                    {"loinc": "24323-8", "name": "Comprehensive Metabolic Panel", "value": "COMPLETE", "units": "", "ref": "", "flag": "N"}
                ],
            }

        analytes = [dict(a) for a in panel["analytes"]]
        custom_analytes = custom_analytes or {}
        for a in analytes:
            override = (custom_analytes.get(a["loinc"]) or "").strip()
            if override:
                a["value"] = override
                a["flag"] = _evaluate_abnormal_flag(a["loinc"], override, a["flag"])

        panel_loinc = panel["panel_loinc"]
        panel_name = panel["panel_name"]

        # Build the full multi-OBX clinical ORU^R01 wire payload for audit inspection
        wire_segments = [
            f"MSH|^~\\&|LAB_INSTRUMENT_DX|CHEM_LAB_LIS|MIRTH_ROUTER|CLINICAL_CORE|{ts}||ORU^R01^ORU_R01|{ctl_id}|P|2.5.1",
            f"PID|1||{mrn}^^^HOSPITAL_EMR^MR||{last_name}^{first_name}^^^||19840615|F",
            f"ORC|RE|{order_id}|{order_id}||CM|||{ts}||||{ordering_provider}|||||{icd10_reason}",
            f"OBR|1|{order_id}|{order_id}|{panel_loinc}^{panel_name}^LN|{order_priority}||{ts}|||||||||{ordering_provider}",
        ]
        for idx, a in enumerate(analytes, start=1):
            val_type = "NM" if re.match(r"^-?\d+(?:\.\d+)?$", str(a["value"])) else "ST"
            wire_segments.append(
                f"OBX|{idx}|{val_type}|{a['loinc']}^{a['name']}^LN|1|{a['value']}|{a['units']}|{a['ref']}|{a['flag']}|||F|||{ts}"
            )
        full_wire_er7 = "\r".join(wire_segments) + "\r"

        # Mirth Connect's HTTP destination posts observations[0] per message, so send each analyte individually
        # over MLLP 6662 so all panel observations persist cleanly into HAPI FHIR JPA.
        start_time = time.time()
        all_ok = True
        last_ack = ""
        ack_code = "UNKNOWN"
        ack_ctl = ""
        ack_desc = ""

        for idx, a in enumerate(analytes):
            per_ctl = ctl_id if idx == 0 else f"{ctl_id}-{idx + 1}"
            val_type = "NM" if re.match(r"^-?\d+(?:\.\d+)?$", str(a["value"])) else "ST"
            single_segments = [
                f"MSH|^~\\&|LAB_INSTRUMENT_DX|CHEM_LAB_LIS|MIRTH_ROUTER|CLINICAL_CORE|{ts}||ORU^R01^ORU_R01|{per_ctl}|P|2.5.1",
                f"PID|1||{mrn}^^^HOSPITAL_EMR^MR||{last_name}^{first_name}^^^||19840615|F",
                f"ORC|RE|{order_id}|{order_id}||CM|||{ts}||||{ordering_provider}",
                f"OBR|1|{order_id}|{order_id}|{panel_loinc}^{panel_name}^LN|{order_priority}||{ts}|||||||||{ordering_provider}",
                f"OBX|1|{val_type}|{a['loinc']}^{a['name']}^LN|1|{a['value']}|{a['units']}|{a['ref']}|{a['flag']}|||F|||{ts}",
            ]
            ok, ack_or_err = self._send_mllp(self.oru_port, "\r".join(single_segments) + "\r")
            if ok:
                code, a_ctl, desc = parse_hl7_ack(ack_or_err)
                if idx == 0:
                    last_ack = ack_or_err
                    ack_code, ack_ctl, ack_desc = code, a_ctl, desc
                if code != "AA":
                    all_ok = False
                    last_ack = ack_or_err
                    ack_code, ack_ctl, ack_desc = code, a_ctl, desc
            else:
                all_ok = False
                last_ack = f"ERROR: {ack_or_err}"
                ack_code = "ERR"
                ack_desc = str(ack_or_err)

        latency = round((time.time() - start_time) * 1000, 2)
        first = analytes[0]
        short_panel = panel_name.split("[")[0].strip()

        tx_record = {
            "id": f"TX-LAB-{ctl_id}",
            "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "eventType": f"ORU_R01 ({short_panel} · {len(analytes)} OBX)" if len(analytes) > 1 else f"ORU_R01 ({short_panel})",
            "mrn": mrn,
            "patientName": f"{last_name}, {first_name}",
            "sourceSystem": f"LAB_INSTRUMENT_DX -> CPOE Order {order_id} ({order_priority})",
            "targetRouter": "Mirth Connect Router",
            "storageTarget": f"HAPI FHIR JPA ({len(analytes)} Observation Resource(s))",
            "mllpPort": self.oru_port,
            "success": all_ok and ack_code == "AA",
            "ackCode": ack_code,
            "ackControlId": ack_ctl or ctl_id,
            "ackDesc": ack_desc or ("Application Accept" if ack_code == "AA" else "Failed"),
            "latencyMs": latency,
            "security": "PLAIN_TCP_MLLP (Local Dev Bridge — No TLS)",
            "rawEr7": full_wire_er7,
            "rawAck": last_ack,
            "testDetails": {
                "testName": panel_name,
                "loinc": panel_loinc,
                "value": first["value"],
                "units": first["units"],
                "flag": first["flag"],
                "refRange": first["ref"],
                "note": f"{len(analytes)} analyte(s) persisted",
            },
            "analytes": analytes,
        }

        self.audit_log.insert(0, tx_record)
        return tx_record

    def transmit_raw_hl7(
        self,
        port: int,
        raw_er7: str,
        event_label: str = "RAW_HL7_MLLP",
    ) -> Dict[str, Any]:
        """Transmits a user-supplied raw HL7 v2.5.1 ER7 message over MLLP to the specified port."""
        normalized = raw_er7.replace("\r\n", "\r").replace("\n", "\r").strip() + "\r"
        ctl_match = re.search(r"(?:^|\r)MSH\|[^|]*\|[^|]*\|[^|]*\|[^|]*\|[^|]*\|[^|]*\|[^|]*\|[^|]*\|([^|\r]+)", normalized)
        ctl_id = ctl_match.group(1) if ctl_match else generate_control_id()

        mrn_match = re.search(r"(?:^|\r)PID\|[^|]*\|[^|]*\|([^|^\r]+)", normalized)
        mrn = mrn_match.group(1) if mrn_match else "RAW-UNSPECIFIED"

        name_match = re.search(r"(?:^|\r)PID\|(?:[^|]*\|){4}([^|\r]+)", normalized)
        patient_name = name_match.group(1).replace("^", ", ").strip(", ") if name_match else "External HIE Payload"

        start_time = time.time()
        success, ack_or_err = self._send_mllp(port, normalized)
        latency = round((time.time() - start_time) * 1000, 2)

        ack_code = "UNKNOWN"
        ack_ctl = ""
        ack_desc = ""
        if success:
            ack_code, ack_ctl, ack_desc = parse_hl7_ack(ack_or_err)

        obx_count = len(re.findall(r"(?:^|\r)OBX\|", normalized))
        storage_note = f"HAPI FHIR JPA ({'Patient' if port == self.adt_port else f'{max(1, obx_count)} OBX frame'})"

        tx_record = {
            "id": f"TX-RAW-{ctl_id}",
            "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "eventType": f"{event_label} ({port})",
            "mrn": mrn,
            "patientName": patient_name,
            "sourceSystem": "External LIS / HIE Wire Workbench",
            "targetRouter": "Mirth Connect Router",
            "storageTarget": storage_note,
            "mllpPort": port,
            "success": success and ack_code == "AA",
            "ackCode": ack_code,
            "ackControlId": ack_ctl or ctl_id,
            "ackDesc": ack_desc or ("Application Accept" if ack_code == "AA" else "Failed"),
            "latencyMs": latency,
            "security": "PLAIN_TCP_MLLP (Local Dev Bridge — No TLS)",
            "rawEr7": normalized,
            "rawAck": ack_or_err if success else f"ERROR: {ack_or_err}",
        }
        self.audit_log.insert(0, tx_record)

        # Path B: If an inbound HL7 ORU^R01 on Port 6662 matches a pending order by ORC-2/OBR-2 or MRN, fulfill it
        if port == self.oru_port and success and ack_code == "AA":
            ord_match = re.search(r"(?:^|\r)(?:ORC|OBR)\|[^|]*\|([^|\r^]+)", normalized)
            incoming_order_id = ord_match.group(1).strip() if ord_match else ""
            match_idx = None
            if incoming_order_id:
                match_idx = next(
                    (i for i, o in enumerate(self.pending_orders) if o.get("order_id") == incoming_order_id),
                    None,
                )
            if match_idx is None and mrn and mrn != "RAW-UNSPECIFIED":
                match_idx = next(
                    (i for i, o in enumerate(self.pending_orders) if o.get("mrn") == mrn),
                    None,
                )
            if match_idx is not None:
                matched_order = self.pending_orders.pop(match_idx)
                parsed_results: List[Dict[str, str]] = []
                for line in normalized.split("\r"):
                    if line.startswith("OBX|"):
                        parts = line.split("|")
                        code_parts = (parts[3] if len(parts) > 3 else "").split("^")
                        loinc = code_parts[0] if code_parts else ""
                        label = code_parts[1] if len(code_parts) > 1 else (loinc or "HL7 Result")
                        parsed_results.append(
                            {
                                "loinc": loinc,
                                "label": label,
                                "value": parts[5] if len(parts) > 5 else "",
                                "unit": parts[6] if len(parts) > 6 else "",
                                "reference_range": parts[7] if len(parts) > 7 else "",
                                "flag": parts[8] if len(parts) > 8 and parts[8] else "N",
                            }
                        )
                matched_order["status"] = "Result Attached"
                matched_order["fulfillment_route"] = f"Inbound HL7 ORU^R01 (Port {port})"
                matched_order["fulfilled_at"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                matched_order["attached_results"] = parsed_results
                matched_order["attached_doc_id"] = f"DOC-{matched_order['order_id']}"
                matched_order["attached_report"] = (
                    f"Inbound HL7 ORU^R01 on Port {port} matched to Order #{matched_order['order_id']}.\n"
                    + "\n".join(
                        f"- {r['label']}: {r['value']} {r['unit']} [{r['flag']}]"
                        for r in parsed_results
                    )
                )
                matched_order["tx_id"] = tx_record["id"]
                self.completed_orders.insert(0, matched_order)
                tx_record["fulfilled_order"] = matched_order

        return tx_record

    def _send_mllp(self, port: int, hl7_payload: str) -> Tuple[bool, str]:
        """Low-level MLLP socket transmission with framing."""
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.settimeout(5.0)
                sock.connect((self.host, port))
                framed_msg = wrap_mllp(hl7_payload)
                sock.sendall(framed_msg)

                response_buffer = bytearray()
                while True:
                    chunk = sock.recv(4096)
                    if not chunk:
                        break
                    response_buffer.extend(chunk)
                    if b"\x1c\x0d" in response_buffer or b"\x1c" in response_buffer:
                        break

                raw_ack = unwrap_mllp(bytes(response_buffer))
                return True, raw_ack
        except Exception as e:
            return False, str(e)

    def get_audit_trail(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Returns the in-memory HIE transmission audit log."""
        return self.audit_log[:limit]

    def get_transaction_by_id(self, tx_id: str) -> Optional[Dict[str, Any]]:
        """Finds a specific transmission by transaction ID."""
        for tx in self.audit_log:
            if tx.get("id") == tx_id:
                return tx
        return None


# Global singleton instance
simulator = HIESimulator()

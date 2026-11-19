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
                "sourceSystem": f"AthenaPractice CPOE ({ordering_provider.split('^')[1] if '^' in ordering_provider else 'Provider'})",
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
        order_record = {
            "order_id": order_id,
            "patient_id": patient_id,
            "mrn": mrn,
            "first_name": first_name,
            "last_name": last_name,
            "test_type": test_type,
            "panel_name": panel_name,
            "panel_loinc": panel_loinc,
            "analyte_count": analyte_count,
            "custom_analytes": dict(custom_analytes or {}),
            "order_priority": order_priority,
            "ordering_provider": ordering_provider,
            "icd10_reason": icd10_reason,
            "created_at": datetime.datetime.now().strftime("%H:%M:%S"),
            "delay_seconds": delay_seconds,
            "auto_fulfill_at": auto_fulfill_at,
        }
        self.pending_orders.insert(0, order_record)
        return order_record

    def fulfill_pending_order(self, order_id: str) -> Optional[Dict[str, Any]]:
        """Generates LIS ORU^R01 results for a queued CPOE order and transmits over MLLP Port 6662."""
        idx = next((i for i, o in enumerate(self.pending_orders) if o["order_id"] == order_id), None)
        if idx is None:
            return None
        order = self.pending_orders.pop(idx)
        return self.transmit_lab_result(
            mrn=order["mrn"],
            first_name=order["first_name"],
            last_name=order["last_name"],
            test_type=order["test_type"],
            custom_analytes=order["custom_analytes"] or None,
            order_priority=order["order_priority"],
            ordering_provider=order["ordering_provider"],
            icd10_reason=order["icd10_reason"],
        )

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
            "targetRouter": "NextGen Mirth Connect Router",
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
    ) -> Dict[str, Any]:
        """Simulates CPOE ORM order fulfillment -> LIS ORU_R01 panel transmission over MLLP Port 6662."""
        ts = format_hl7_timestamp()
        ctl_id = generate_control_id()
        order_id = f"ORD{random.randint(100000, 999999)}"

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
            "targetRouter": "NextGen Mirth Connect Router",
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
            "targetRouter": "NextGen Mirth Connect Router",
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

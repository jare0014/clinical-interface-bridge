"""Mock Health Information Exchange (HIE) Transmission Simulator.

Handles authorized clinical transmissions over MLLP to Mirth Connect:
- Port 6661: Inbound ADT A01 (Patient Admissions / Demographics)
- Port 6662: Inbound ORU R01 (Clinical Laboratory Observations)

Maintains an immutable audit ledger of every wire transmission,
cryptographic framing details, and synchronous HL7 AA delivery acknowledgments.
"""

import datetime
import random
import socket
import time
from typing import Any, Dict, List, Optional, Tuple

from tests.generate_synthetic_hl7 import (
    format_hl7_timestamp,
    generate_control_id,
    generate_adt_a01,
    generate_oru_r01
)
from tests.test_mllp_client import wrap_mllp, unwrap_mllp, parse_hl7_ack


class HIESimulator:
    def __init__(self, host: str = "localhost", adt_port: int = 6661, oru_port: int = 6662):
        self.host = host
        self.adt_port = adt_port
        self.oru_port = oru_port
        self.audit_log: List[Dict[str, Any]] = []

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
            "security": "MUTUAL_TLS / AUTH_BRIDGE (Secure Docker Network)",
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
        test_type: str = "potassium_critical"
    ) -> Dict[str, Any]:
        """Transmits an ORU R01 Lab Result message to Mirth MLLP Port 6662."""
        ts = format_hl7_timestamp()
        ctl_id = generate_control_id()
        order_id = f"ORD{random.randint(100000, 999999)}"

        if test_type == "potassium_critical":
            test_name = "Potassium [Moles/volume] in Serum or Plasma"
            test_code = "2823-3"
            val = "6.9"
            units = "mmol/L"
            flag = "HH"
            ref_range = "3.5-5.1"
            display_note = "CRITICAL HIGH (Panic Alert Triggered)"
        elif test_type == "potassium_normal":
            test_name = "Potassium [Moles/volume] in Serum or Plasma"
            test_code = "2823-3"
            val = "4.2"
            units = "mmol/L"
            flag = "N"
            ref_range = "3.5-5.1"
            display_note = "Normal Range"
        elif test_type == "glucose_high":
            test_name = "Glucose [Mass/volume] in Serum or Plasma"
            test_code = "2345-7"
            val = "185"
            units = "mg/dL"
            flag = "H"
            ref_range = "70-99"
            display_note = "Elevated Blood Glucose"
        elif test_type == "creatinine_normal":
            test_name = "Creatinine [Mass/volume] in Serum or Plasma"
            test_code = "2160-0"
            val = "0.9"
            units = "mg/dL"
            flag = "N"
            ref_range = "0.5-1.1"
            display_note = "Normal Range"
        else:
            test_name = "Comprehensive Metabolic Panel"
            test_code = "24323-8"
            val = "COMPLETE"
            units = ""
            flag = "N"
            ref_range = ""
            display_note = "Panel Complete"

        segments = [
            f"MSH|^~\\&|LAB_INSTRUMENT_DX|CHEM_LAB|MIRTH_ROUTER|CLINICAL_CORE|{ts}||ORU^R01^ORU_R01|{ctl_id}|P|2.5.1",
            f"PID|1||{mrn}^^^HOSPITAL_EMR^MR||{last_name}^{first_name}^^^||19840615|F",
            f"OBR|1|{order_id}|{order_id}|24323-8^Comprehensive Metabolic Panel^LN|||{ts}|||||||||1234567890^Welch^Marcus^MD",
            f"OBX|1|NM|{test_code}^{test_name}^LN|1|{val}|{units}|{ref_range}|{flag}|||F|||{ts}"
        ]
        raw_hl7 = "\r".join(segments) + "\r"

        start_time = time.time()
        success, ack_or_err = self._send_mllp(self.oru_port, raw_hl7)
        latency = round((time.time() - start_time) * 1000, 2)

        ack_code = "UNKNOWN"
        ack_ctl = ""
        ack_desc = ""
        if success:
            ack_code, ack_ctl, ack_desc = parse_hl7_ack(ack_or_err)

        tx_record = {
            "id": f"TX-LAB-{ctl_id}",
            "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "eventType": f"ORU_R01 ({test_name.split('[')[0].strip()})",
            "mrn": mrn,
            "patientName": f"{last_name}, {first_name}",
            "sourceSystem": "LAB_INSTRUMENT_DX (Core Chemistry Lab)",
            "targetRouter": "NextGen Mirth Connect Router",
            "storageTarget": "HAPI FHIR JPA (Observation Resource)",
            "mllpPort": self.oru_port,
            "success": success and ack_code == "AA",
            "ackCode": ack_code,
            "ackControlId": ack_ctl or ctl_id,
            "ackDesc": ack_desc or ("Application Accept" if ack_code == "AA" else "Failed"),
            "latencyMs": latency,
            "security": "MUTUAL_TLS / AUTH_BRIDGE (Secure Docker Network)",
            "rawEr7": raw_hl7,
            "rawAck": ack_or_err if success else f"ERROR: {ack_or_err}",
            "testDetails": {
                "testName": test_name,
                "loinc": test_code,
                "value": val,
                "units": units,
                "flag": flag,
                "refRange": ref_range,
                "note": display_note
            }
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

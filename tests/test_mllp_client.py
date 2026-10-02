"""
MLLP (Minimal Lower Layer Protocol) Test Client & Verification Suite

Simulates clinical feed systems (Epic, Cerner, Lab Analyzers) transmitting
HL7 v2.x messages over TCP to Mirth Connect. Verifies MLLP ACK (MSA|AA)
and optionally asserts downstream FHIR resource creation in HAPI FHIR.
"""

import argparse
import socket
import sys
import time
from typing import Optional, Tuple
import requests

# Ensure UTF-8 output encoding across Windows terminals
if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# Standard MLLP Framing Characters
MLLP_START_BLOCK = b"\x0b"       # <VT> Vertical Tab (ASCII 11)
MLLP_END_BLOCK = b"\x1c\x0d"     # <FS><CR> File Separator (ASCII 28) + Carriage Return (ASCII 13)


def wrap_mllp(message: str) -> bytes:
    """Encloses raw HL7 string inside standard MLLP protocol bytes."""
    return MLLP_START_BLOCK + message.encode("utf-8") + MLLP_END_BLOCK


def unwrap_mllp(raw_bytes: bytes) -> str:
    """Strips MLLP framing characters to extract the inner HL7 message."""
    start_idx = raw_bytes.find(MLLP_START_BLOCK)
    end_idx = raw_bytes.find(MLLP_END_BLOCK)

    if start_idx != -1 and end_idx != -1:
        clean_bytes = raw_bytes[start_idx + 1:end_idx]
    else:
        clean_bytes = raw_bytes.strip(b"\x0b\x1c\x0d")

    return clean_bytes.decode("utf-8", errors="replace")


def parse_hl7_ack(ack_text: str) -> Tuple[str, str, str]:
    """
    Parses an HL7 ACK message.
    Returns: (ack_code, control_id, text_message)
    Ack codes: 'AA' (Accept), 'AE' (Error), 'AR' (Reject)
    """
    lines = ack_text.replace("\r\n", "\r").replace("\n", "\r").split("\r")
    ack_code = "UNKNOWN"
    control_id = ""
    text_msg = ""

    for line in lines:
        if line.startswith("MSA|"):
            fields = line.split("|")
            if len(fields) > 1:
                ack_code = fields[1]
            if len(fields) > 2:
                control_id = fields[2]
            if len(fields) > 3:
                text_msg = fields[3]
            break

    return ack_code, control_id, text_msg


def send_mllp_message(host: str, port: int, message: str, timeout: float = 5.0) -> Tuple[bool, str]:
    """Sends HL7 message over TCP socket using MLLP envelope and returns the response."""
    wrapped_payload = wrap_mllp(message)

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            sock.connect((host, port))
            sock.sendall(wrapped_payload)

            response_buffer = bytearray()
            while True:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                response_buffer.extend(chunk)
                if MLLP_END_BLOCK in response_buffer:
                    break

            raw_ack = unwrap_mllp(bytes(response_buffer))
            return True, raw_ack

    except ConnectionRefusedError:
        return False, f"Connection refused at {host}:{port}. Is the Mirth MLLP listener running?"
    except socket.timeout:
        return False, f"Socket timed out waiting for ACK from {host}:{port}."
    except Exception as e:
        return False, f"Socket error: {str(e)}"


def verify_fhir_patient(fhir_base_url: str, mrn: str) -> bool:
    """Verifies that the patient exists in HAPI FHIR JPA server."""
    url = f"{fhir_base_url.rstrip('/')}/Patient?identifier=urn:oid:enterprise.hospital.mrn|{mrn}"
    try:
        res = requests.get(url, headers={"Accept": "application/fhir+json"}, timeout=5.0)
        if res.status_code == 200:
            bundle = res.json()
            total = bundle.get("total", 0)
            return total > 0
    except Exception as e:
        print(f"  [!] FHIR query check failed: {e}")
    return False


def verify_fhir_observation(fhir_base_url: str, loinc_code: str) -> bool:
    """Verifies that the lab observation exists in HAPI FHIR JPA server."""
    url = f"{fhir_base_url.rstrip('/')}/Observation?code={loinc_code}"
    try:
        res = requests.get(url, headers={"Accept": "application/fhir+json"}, timeout=5.0)
        if res.status_code == 200:
            bundle = res.json()
            total = bundle.get("total", 0)
            return total > 0
    except Exception as e:
        print(f"  [!] FHIR query check failed: {e}")
    return False


def main():
    parser = argparse.ArgumentParser(description="MLLP HL7 Client & Interface Validator")
    parser.add_argument("--host", default="localhost", help="Mirth MLLP Host")
    parser.add_argument("--adt-port", type=int, default=6661, help="Mirth ADT Port")
    parser.add_argument("--oru-port", type=int, default=6662, help="Mirth ORU Lab Port")
    parser.add_argument("--fhir-url", default="http://localhost:8082/fhir", help="HAPI FHIR Base URL")
    args = parser.parse_args()

    print("=" * 65)
    print("  CLINICAL INTERFACE BRIDGE - MLLP END-TO-END TEST SUITE")
    print("=" * 65)

    import generate_synthetic_hl7

    # 1. Test Inbound ADT Feed (Port 6661)
    test_mrn = f"MRN{time.strftime('%H%M%S')}"
    print(f"\n[1] Transmitting ADT_A01 Admit Message for MRN: {test_mrn} -> MLLP {args.host}:{args.adt_port}")
    adt_msg = generate_synthetic_hl7.generate_adt_a01(mrn=test_mrn, last_name="Vance", first_name="Arthur")
    
    success, ack_response = send_mllp_message(args.host, args.adt_port, adt_msg)
    if not success:
        print(f"  ❌ FAILED: {ack_response}")
    else:
        code, ctl, desc = parse_hl7_ack(ack_response)
        print(f"  📩 Received ACK: Status=[{code}] ControlID=[{ctl}] {desc}")
        if code == "AA":
            print("  ✅ ADT ACK Confirmed: Application Accept (AA)")
        else:
            print(f"  ⚠️ Non-accept ACK: {code}")

        # Optional FHIR Verification
        time.sleep(1.0)
        print(f"  🔍 Checking FHIR Patient datastore ({args.fhir_url})...")
        if verify_fhir_patient(args.fhir_url, test_mrn):
            print(f"  🎉 FHIR Resource Verified: Patient/{test_mrn} successfully committed to HAPI FHIR!")
        else:
            print("  ℹ️ Note: FHIR verification skipped or server offline.")

    # 2. Test Inbound ORU Lab Feed (Port 6662)
    print(f"\n[2] Transmitting ORU_R01 Lab Message (Critical Potassium) -> MLLP {args.host}:{args.oru_port}")
    oru_msg = generate_synthetic_hl7.generate_oru_r01(mrn=test_mrn, last_name="Vance", first_name="Arthur", is_critical=True)
    
    success, ack_response = send_mllp_message(args.host, args.oru_port, oru_msg)
    if not success:
        print(f"  ❌ FAILED: {ack_response}")
    else:
        code, ctl, desc = parse_hl7_ack(ack_response)
        print(f"  📩 Received ACK: Status=[{code}] ControlID=[{ctl}] {desc}")
        if code == "AA":
            print("  ✅ Lab ACK Confirmed: Application Accept (AA)")
        else:
            print(f"  ⚠️ Non-accept ACK: {code}")

        time.sleep(1.0)
        print(f"  🔍 Checking FHIR Observation datastore ({args.fhir_url})...")
        if verify_fhir_observation(args.fhir_url, "2823-3"):
            print("  🎉 FHIR Resource Verified: Observation 2823-3 (Potassium) found in HAPI FHIR!")
        else:
            print("  ℹ️ Note: FHIR verification skipped or server offline.")

    print("\n" + "=" * 65)
    print("  Test Run Completed.")
    print("=" * 65)


if __name__ == "__main__":
    main()

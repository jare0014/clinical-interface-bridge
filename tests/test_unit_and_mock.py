"""
Unit and Mock Integration Test Suite for Clinical Interface Bridge

Tests MLLP protocol framing, ACK parsing, synthetic HL7 generation,
and verifies socket communication against an in-process mock MLLP listener.
Pure Python standard library implementation (no external dependencies required).
"""

import socket
import threading
import time
import unittest

from tests.generate_synthetic_hl7 import (
    generate_adt_a01,
    generate_adt_a08,
    generate_oru_r01,
)
from tests.test_mllp_client import (
    wrap_mllp,
    unwrap_mllp,
    parse_hl7_ack,
    send_mllp_message,
    MLLP_START_BLOCK,
    MLLP_END_BLOCK,
)


class TestMLLPFraming(unittest.TestCase):
    """Verifies compliance with standard HL7 Minimal Lower Layer Protocol (MLLP)."""

    def test_wrap_mllp(self):
        message = "MSH|^~\\&|TEST"
        wrapped = wrap_mllp(message)
        self.assertTrue(wrapped.startswith(MLLP_START_BLOCK))
        self.assertTrue(wrapped.endswith(MLLP_END_BLOCK))
        self.assertEqual(MLLP_START_BLOCK + message.encode("utf-8") + MLLP_END_BLOCK, wrapped)

    def test_unwrap_mllp(self):
        message = "MSH|^~\\&|TEST"
        wrapped = wrap_mllp(message)
        unwrapped = unwrap_mllp(wrapped)
        self.assertEqual(unwrapped, message)

    def test_unwrap_mllp_with_leading_trailing_bytes(self):
        message = "MSH|^~\\&|TEST"
        raw = b"\x00" + MLLP_START_BLOCK + message.encode("utf-8") + MLLP_END_BLOCK + b"\x00"
        self.assertEqual(unwrap_mllp(raw), message)


class TestHL7AckParsing(unittest.TestCase):
    """Verifies HL7 ACK message parsing for Application Accept, Error, and Reject."""

    def test_parse_hl7_ack_accept(self):
        ack = (
            "MSH|^~\\&|MIRTH|CLINICAL|EPIC|ST_JUDE|20260930120000||ACK|CTL123|P|2.5.1\r"
            "MSA|AA|CTL38491023|Success\r"
        )
        code, ctl, desc = parse_hl7_ack(ack)
        self.assertEqual(code, "AA")
        self.assertEqual(ctl, "CTL38491023")
        self.assertEqual(desc, "Success")

    def test_parse_hl7_ack_error(self):
        ack = (
            "MSH|^~\\&|MIRTH|CLINICAL|EPIC|ST_JUDE|20260930120000||ACK|CTL124|P|2.5.1\r"
            "MSA|AE|CTL38491024|Invalid MRN structure\r"
        )
        code, ctl, desc = parse_hl7_ack(ack)
        self.assertEqual(code, "AE")
        self.assertEqual(ctl, "CTL38491024")
        self.assertEqual(desc, "Invalid MRN structure")

    def test_parse_hl7_ack_reject(self):
        ack = (
            "MSH|^~\\&|MIRTH|CLINICAL|EPIC|ST_JUDE|20260930120000||ACK|CTL125|P|2.5.1\r"
            "MSA|AR|CTL38491025|Unsupported Message Type\r"
        )
        code, ctl, desc = parse_hl7_ack(ack)
        self.assertEqual(code, "AR")
        self.assertEqual(ctl, "CTL38491025")
        self.assertEqual(desc, "Unsupported Message Type")


class TestSyntheticHL7Generation(unittest.TestCase):
    """Verifies synthetic HL7 generator outputs conform to v2.5.1 specifications."""

    def test_generate_adt_a01(self):
        msg = generate_adt_a01(mrn="MRN001", last_name="Smith", first_name="John")
        self.assertIn("MSH|^~\\&|", msg)
        self.assertIn("ADT^A01^ADT_A01", msg)
        self.assertIn("PID|1||MRN001^^^HOSPITAL_EMR^MR||Smith^John^^^", msg)
        self.assertIn("PV1|1|I|", msg)

    def test_generate_adt_a08(self):
        msg = generate_adt_a08(mrn="MRN002", last_name="Doe", first_name="Jane", new_phone="555-444-3322")
        self.assertIn("MSH|^~\\&|", msg)
        self.assertIn("ADT^A08^ADT_A08", msg)
        self.assertIn("PID|1||MRN002^^^HOSPITAL_EMR^MR||Doe^Jane^^^", msg)
        self.assertIn("555-444-3322", msg)

    def test_generate_oru_r01_normal(self):
        msg = generate_oru_r01(mrn="MRN003", is_critical=False)
        self.assertIn("ORU^R01^ORU_R01", msg)
        self.assertIn("2823-3^Potassium [Moles/volume] in Serum or Plasma^LN", msg)
        self.assertIn("4.2|mmol/L|3.5-5.1|N|", msg)

    def test_generate_oru_r01_critical(self):
        msg = generate_oru_r01(mrn="MRN004", is_critical=True)
        self.assertIn("ORU^R01^ORU_R01", msg)
        self.assertIn("2823-3^Potassium [Moles/volume] in Serum or Plasma^LN", msg)
        self.assertIn("6.9|mmol/L|3.5-5.1|HH|", msg)


class MockMLLPServer:
    """In-memory TCP socket listener mimicking Mirth Connect MLLP acknowledgment behavior."""

    def __init__(self, host: str = "127.0.0.1", port: int = 0):
        self.host = host
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.bind((host, port))
        self.port = self.sock.getsockname()[1]
        self.sock.listen(5)
        self.running = True
        self.received_messages = []
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        while self.running:
            try:
                self.sock.settimeout(0.5)
                client_sock, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break

            with client_sock:
                buffer = bytearray()
                while self.running:
                    chunk = client_sock.recv(4096)
                    if not chunk:
                        break
                    buffer.extend(chunk)
                    if MLLP_END_BLOCK in buffer:
                        break

                raw_msg = unwrap_mllp(bytes(buffer))
                self.received_messages.append(raw_msg)

                # Extract Control ID from MSH-10
                ctl_id = "UNKNOWN"
                for line in raw_msg.split("\r"):
                    if line.startswith("MSH|"):
                        parts = line.split("|")
                        if len(parts) > 9:
                            ctl_id = parts[9]
                        break

                # Send back synchronous MSA|AA acknowledgment
                ack_hl7 = (
                    f"MSH|^~\\&|MOCK_MIRTH|CLINICAL|EPIC|HOSPITAL|{time.strftime('%Y%m%d%H%M%S')}||ACK|{ctl_id}|P|2.5.1\r"
                    f"MSA|AA|{ctl_id}|Application Accept\r"
                )
                client_sock.sendall(wrap_mllp(ack_hl7))

    def close(self):
        self.running = False
        self.sock.close()
        self.thread.join(timeout=1.0)


class TestMockMLLPIntegration(unittest.TestCase):
    """Verifies end-to-end socket transport and ACK handshake against a live local socket."""

    def test_mock_mllp_adt_handshake(self):
        server = MockMLLPServer()
        try:
            adt_msg = generate_adt_a01(mrn="MRN998877", last_name="Johnson", first_name="Chris")
            success, raw_ack = send_mllp_message(server.host, server.port, adt_msg, timeout=2.0)

            self.assertTrue(success)
            self.assertIn("MSA|AA", raw_ack)
            code, ctl, desc = parse_hl7_ack(raw_ack)
            self.assertEqual(code, "AA")
            self.assertIn("Application Accept", desc)
            self.assertEqual(len(server.received_messages), 1)
            self.assertIn("MRN998877", server.received_messages[0])
        finally:
            server.close()

    def test_mock_mllp_oru_handshake(self):
        server = MockMLLPServer()
        try:
            oru_msg = generate_oru_r01(mrn="MRN998877", is_critical=True)
            success, raw_ack = send_mllp_message(server.host, server.port, oru_msg, timeout=2.0)

            self.assertTrue(success)
            self.assertIn("MSA|AA", raw_ack)
            code, ctl, desc = parse_hl7_ack(raw_ack)
            self.assertEqual(code, "AA")
            self.assertEqual(len(server.received_messages), 1)
            self.assertIn("6.9|mmol/L|3.5-5.1|HH|", server.received_messages[0])
        finally:
            server.close()


if __name__ == "__main__":
    unittest.main()

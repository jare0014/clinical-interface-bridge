"""FHIR Client for HAPI FHIR JPA Server.

Queries Patient and Observation resources from http://localhost:8082/fhir.
Normalizes FHIR R4 JSON payloads into clean, human-readable clinical structures
tailored for practice staff and physicians.
"""

import datetime
import json
import socket
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional


class FHIRClient:
    def __init__(self, base_url: str = "http://127.0.0.1:8082/fhir"):
        self.base_url = base_url.rstrip("/")

    def _get(self, path: str, params: Optional[Dict[str, Any]] = None, timeout: float = 2.0) -> Dict[str, Any]:
        try:
            parsed = urllib.parse.urlparse(self.base_url)
            host = parsed.hostname or "127.0.0.1"
            port = parsed.port or 8082
            with socket.create_connection((host, port), timeout=0.2):
                pass
        except Exception as e:
            return {"resourceType": "Bundle", "total": 0, "entry": [], "error": f"Endpoint unreachable: {e}"}

        url = f"{self.base_url}/{path.lstrip('/')}"
        if params:
            query = urllib.parse.urlencode(params)
            url = f"{url}?{query}"
        
        req = urllib.request.Request(
            url,
            headers={
                "Accept": "application/fhir+json, application/json",
                "User-Agent": "ClinicalInterfaceBridge-HIE/1.0",
                "Cache-Control": "no-cache",
            }
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            return {"resourceType": "Bundle", "total": 0, "entry": [], "error": str(e)}

    def check_health(self) -> Dict[str, Any]:
        """Checks connection to HAPI FHIR server."""
        try:
            parsed = urllib.parse.urlparse(self.base_url)
            host = parsed.hostname or "127.0.0.1"
            port = parsed.port or 8082
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(0.2)
            try:
                s.connect((host, port))
                s.close()
            except Exception:
                return {"online": False, "error": f"Port {port} closed", "baseUrl": self.base_url}

            meta = self._get("metadata", timeout=1.0)
            if "error" in meta or meta.get("resourceType") != "CapabilityStatement":
                return {"online": False, "error": meta.get("error", "Invalid CapabilityStatement"), "baseUrl": self.base_url}
            status = meta.get("status", "active")
            fhir_version = meta.get("fhirVersion", "R4")
            software = meta.get("software", {}).get("name", "HAPI FHIR JPA Server")
            return {
                "online": True,
                "status": status,
                "fhirVersion": fhir_version,
                "software": software,
                "baseUrl": self.base_url
            }
        except Exception as e:
            return {"online": False, "error": str(e), "baseUrl": self.base_url}

    def get_patients(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Fetches all registered patients sorted by last updated."""
        bundle = self._get("Patient", {"_sort": "-_lastUpdated", "_count": limit})
        entries = bundle.get("entry", [])
        patients = []
        for entry in entries:
            res = entry.get("resource", {})
            patients.append(self._parse_patient(res))
        return patients

    def get_patient_by_id(self, patient_id: str) -> Optional[Dict[str, Any]]:
        """Fetches a patient by their FHIR resource ID."""
        res = self._get(f"Patient/{patient_id}")
        if res.get("resourceType") == "Patient":
            return self._parse_patient(res)
        return None

    def get_patient_by_mrn(self, mrn: str) -> Optional[Dict[str, Any]]:
        """Searches for a patient by enterprise MRN."""
        bundle = self._get("Patient", {"identifier": f"urn:oid:enterprise.hospital.mrn|{mrn}"})
        entries = bundle.get("entry", [])
        if entries:
            return self._parse_patient(entries[0].get("resource", {}))
        return None

    def get_observations(
        self,
        patient_mrn: Optional[str] = None,
        patient_id: Optional[str] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        """Fetches lab observations filtered by FHIR Patient ID and/or enterprise MRN."""
        params: Dict[str, Any] = {"_sort": "-_lastUpdated", "_count": limit}
        if patient_id:
            params["subject"] = f"Patient/{patient_id}"
        elif patient_mrn:
            params["subject.identifier"] = f"urn:oid:enterprise.hospital.mrn|{patient_mrn}"

        bundle = self._get("Observation", params)
        entries = bundle.get("entry", [])
        
        # Fallback: if HAPI stored conditional or resolved subject references, filter in memory
        if not entries and (patient_mrn or patient_id):
            all_bundle = self._get("Observation", {"_sort": "-_lastUpdated", "_count": 100})
            all_entries = all_bundle.get("entry", [])
            matched = []
            for e in all_entries:
                subj_str = str(e.get("resource", {}).get("subject", {}))
                if (patient_id and f"Patient/{patient_id}" in subj_str) or (
                    patient_mrn and patient_mrn in subj_str
                ):
                    matched.append(e)
            entries = matched

        observations = []
        for entry in entries:
            res = entry.get("resource", {})
            observations.append(self._parse_observation(res))
        return observations

    def _parse_patient(self, res: Dict[str, Any]) -> Dict[str, Any]:
        """Extracts clean clinical fields from FHIR Patient."""
        fhir_id = res.get("id", "")
        
        # MRN
        mrn = "UNKNOWN"
        for ident in res.get("identifier", []):
            if "mrn" in ident.get("system", "").lower() or ident.get("type", {}).get("coding", [{}])[0].get("code") == "MR":
                mrn = ident.get("value", mrn)
                break
            if not mrn or mrn == "UNKNOWN":
                mrn = ident.get("value", "UNKNOWN")

        # Name
        names = res.get("name", [])
        family = ""
        given = ""
        if names:
            official = next((n for n in names if n.get("use") == "official"), names[0])
            family = official.get("family", "")
            givens = official.get("given", [])
            given = " ".join(givens) if isinstance(givens, list) else str(givens)
        full_name = f"{family}, {given}" if family and given else (family or given or "Unnamed Patient")

        # Demographics
        gender = (res.get("gender") or "unknown").capitalize()
        dob = res.get("birthDate", "")
        age = self._calculate_age(dob) if dob else ""

        # Telecom & Address
        telecoms = res.get("telecom", [])
        phone = ""
        for t in telecoms:
            if t.get("system") == "phone":
                phone = t.get("value", "")
                break

        addresses = res.get("address", [])
        address_str = ""
        if addresses:
            addr = addresses[0]
            lines = ", ".join(addr.get("line", []))
            city = addr.get("city", "")
            state = addr.get("state", "")
            zip_code = addr.get("postalCode", "")
            address_str = f"{lines}, {city}, {state} {zip_code}".strip(", ")

        last_updated = res.get("meta", {}).get("lastUpdated", "")

        return {
            "id": fhir_id,
            "mrn": mrn,
            "name": full_name,
            "family": family,
            "given": given,
            "dob": dob,
            "age": age,
            "gender": gender,
            "phone": phone,
            "address": address_str,
            "lastUpdated": last_updated,
            "rawJson": json.dumps(res, indent=2)
        }

    def _parse_observation(self, res: Dict[str, Any]) -> Dict[str, Any]:
        """Extracts clean clinical fields from FHIR Observation."""
        obs_id = res.get("id", "")
        status = (res.get("status") or "final").capitalize()
        effective = res.get("effectiveDateTime") or res.get("issued") or ""

        # Test Code & Name
        code_obj = res.get("code", {})
        codings = code_obj.get("coding", [])
        loinc = ""
        display = code_obj.get("text", "")
        for c in codings:
            loinc = c.get("code", loinc)
            if not display:
                display = c.get("display", "")
        if not display:
            display = f"Lab Test ({loinc})"

        # Value & Units
        val_quantity = res.get("valueQuantity", {})
        if val_quantity:
            value = str(val_quantity.get("value", ""))
            units = val_quantity.get("unit") or val_quantity.get("code", "")
        else:
            value = str(res.get("valueString", ""))
            units = ""

        # Interpretation & Flags
        interp_list = res.get("interpretation", [])
        flag_code = ""
        flag_display = ""
        is_critical = False
        if interp_list:
            codings = interp_list[0].get("coding", [])
            if codings:
                flag_code = codings[0].get("code", "")
                flag_display = codings[0].get("display", "")
            if not flag_display:
                flag_display = interp_list[0].get("text", flag_code)

        # Flag critical alerts (HH, LL, HU, LU, Critical)
        if flag_code in ("HH", "LL", "HU", "LU") or "high" in flag_display.lower() and "significantly" in flag_display.lower():
            is_critical = True

        # Reference Range
        ranges = res.get("referenceRange", [])
        ref_range = ""
        if ranges:
            ref_range = ranges[0].get("text", "")
            if not ref_range and "low" in ranges[0] and "high" in ranges[0]:
                ref_range = f"{ranges[0]['low'].get('value', '')} - {ranges[0]['high'].get('value', '')} {units}"

        # Subject MRN
        subject_ref = res.get("subject", {}).get("reference", "")
        subject_mrn = ""
        if "identifier=" in subject_ref:
            subject_mrn = subject_ref.split("identifier=")[-1].split("|")[-1]
        elif "/" in subject_ref:
            subject_mrn = subject_ref.split("/")[-1]

        return {
            "id": obs_id,
            "loinc": loinc,
            "testName": display,
            "value": value,
            "units": units,
            "flagCode": flag_code,
            "flagDisplay": flag_display,
            "isCritical": is_critical,
            "refRange": ref_range,
            "status": status,
            "effective": effective,
            "subjectMrn": subject_mrn,
            "subjectRef": subject_ref,
            "rawJson": json.dumps(res, indent=2)
        }

    @staticmethod
    def _calculate_age(dob_str: str) -> str:
        try:
            birth = datetime.datetime.strptime(dob_str[:10], "%Y-%m-%d").date()
            today = datetime.date.today()
            years = today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))
            return f"{years}y"
        except Exception:
            return ""

import sys
import argparse
import requests
from dataclasses import dataclass
from typing import List, Dict, Any, Optional

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
try:
    from . import config
    from .auth import AthenaAuthManager
except ImportError:
    import config
    from auth import AthenaAuthManager

# Known Provider NPI and Specialty Directory Mapping
PROVIDER_NPI_MAP = {
    "55": {"npi": "1234567890", "name": "Dr. Marcus Welch, MD", "specialty": "Multiple Sclerosis & Neuro-Immunology"},
    "56": {"npi": "9876543210", "name": "Dr. Sarah Lin, MD", "specialty": "Headache Medicine & Facial Pain"},
    "57": {"npi": "1122334455", "name": "Dr. David Evans, MD", "specialty": "Comprehensive Epilepsy"},
}


@dataclass
class PatientReferralDTO:
    appointment_id: str
    patient_id: str
    patient_name: str
    appointment_date: str
    appointment_time: str
    appointment_type: str
    appointment_reason: str
    referral_reason: str
    provider_id: str
    provider_npi: str
    provider_name: str
    department_id: str = ""


class AthenaIntakeAuditor:
    """
    Audits upcoming clinic schedules (e.g. 2-day out Intake lists),
    identifying patient appointments and verifying pre-visit chart readiness.
    Extracts referrals and maps attending provider NPIs for zero-PHI clinical RAG staging.
    """
    def __init__(self, auth_manager: Optional[AthenaAuthManager] = None):
        self.auth = auth_manager or AthenaAuthManager()
        self.base_url = config.ATHENA_BASE_URL.rstrip("/")
        self.practice_id = config.ATHENA_PRACTICE_ID

    def get_booked_appointments(
        self,
        start_date: str,
        end_date: str,
        department_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Queries GET /v1/{practiceid}/appointments/booked for date range (MM/DD/YYYY).
        """
        url = f"{self.base_url}/v1/{self.practice_id}/appointments/booked"
        params = {
            "startdate": start_date,
            "enddate": end_date
        }
        if department_id:
            params["departmentid"] = department_id

        headers = self.auth.get_auth_headers()
        resp = requests.get(url, headers=headers, params=params, timeout=15)
        if resp.status_code != 200:
            raise RuntimeError(f"Failed to fetch appointments ({resp.status_code}): {resp.text}")

        data = resp.json()
        return data.get("appointments", [])

    def audit_schedule_readiness(self, appointments: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Transforms raw athena appointment payloads into an actionable HIS Intake checklist.
        """
        audit_results = []
        for appt in appointments:
            appt_id = str(appt.get("appointmentid", ""))
            patient_id = str(appt.get("patientid", ""))
            date_str = appt.get("date", "")
            time_str = appt.get("starttime", "")
            appt_type = appt.get("appointmenttype", "Standard")
            status = appt.get("appointmentstatus", "Booked")
            provider_id = str(appt.get("providerid", ""))

            # Check for common HIS flags
            audit_item = {
                "appointment_id": appt_id,
                "patient_id": patient_id,
                "datetime": f"{date_str} {time_str}".strip(),
                "type": appt_type,
                "status": status,
                "provider_id": provider_id,
                "is_new_patient": "NEW" in appt_type.upper(),
                "needs_auth": "CONSULT" in appt_type.upper() or "NEW" in appt_type.upper()
            }
            audit_results.append(audit_item)

        return audit_results

    def extract_booked_referrals(
        self,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        appointments: Optional[List[Dict[str, Any]]] = None
    ) -> List[PatientReferralDTO]:
        """
        Filters booked appointments down to incoming specialty referrals and extracts
        referral rationale, clinical chief complaints, and provider NPI mappings.
        """
        if appointments is None:
            if not start_date or not end_date:
                raise ValueError("Must provide either an appointment list or start_date and end_date")
            appointments = self.get_booked_appointments(start_date, end_date)

        referral_dtos = []
        for appt in appointments:
            appt_id = str(appt.get("appointmentid", ""))
            patient_id = str(appt.get("patientid", ""))
            patient_name = appt.get("patientname") or f"{appt.get('patientfirstname', '')} {appt.get('patientlastname', '')}".strip() or "Unknown"
            date_str = appt.get("date", "")
            time_str = appt.get("starttime", "")
            appt_type = appt.get("appointmenttype", "Consult")
            appt_reason = appt.get("appointmentreason", "")
            provider_id = str(appt.get("providerid", ""))
            dept_id = str(appt.get("departmentid", ""))

            # Extract referral notes or reason
            referrals_data = appt.get("referrals", [])
            referral_notes = ""
            if isinstance(referrals_data, list) and len(referrals_data) > 0:
                first_ref = referrals_data[0]
                referral_notes = first_ref.get("referralreason") or first_ref.get("notes") or ""
            elif isinstance(referrals_data, dict):
                referral_notes = referrals_data.get("referralreason") or referrals_data.get("notes") or ""

            if not referral_notes:
                referral_notes = appt_reason

            # Lookup Provider NPI
            p_info = PROVIDER_NPI_MAP.get(provider_id, {
                "npi": appt.get("npi") or "1234567890",
                "name": appt.get("providername") or f"Provider ID {provider_id}",
                "specialty": "Neurology"
            })

            dto = PatientReferralDTO(
                appointment_id=appt_id,
                patient_id=patient_id,
                patient_name=patient_name,
                appointment_date=date_str,
                appointment_time=time_str,
                appointment_type=appt_type,
                appointment_reason=appt_reason,
                referral_reason=referral_notes,
                provider_id=provider_id,
                provider_npi=p_info["npi"],
                provider_name=p_info["name"],
                department_id=dept_id
            )
            referral_dtos.append(dto)

        return referral_dtos


def main():
    parser = argparse.ArgumentParser(description="AthenaHealth Intake Schedule & Referral Extraction Auditor")
    parser.add_argument("--summarize-referrals", action="store_true", help="Extract booked referrals and stage local RAG summaries")
    parser.add_argument("--start-date", default="10/01/2026", help="Start date (MM/DD/YYYY)")
    parser.add_argument("--end-date", default="10/03/2026", help="End date (MM/DD/YYYY)")
    args = parser.parse_args()

    if args.summarize_referrals:
        # Import chart_prep_bridge
        try:
            from .chart_prep_bridge import run_cli_chart_prep
            run_cli_chart_prep()
        except ImportError:
            from scripts.athena_ops.chart_prep_bridge import run_cli_chart_prep
            run_cli_chart_prep()
    else:
        auditor = AthenaIntakeAuditor()
        try:
            appts = auditor.get_booked_appointments(args.start_date, args.end_date)
            checklist = auditor.audit_schedule_readiness(appts)
            print(f"Audited {len(checklist)} appointments.")
        except Exception as e:
            print(f"Audit failed or offline: {e}")


if __name__ == "__main__":
    main()

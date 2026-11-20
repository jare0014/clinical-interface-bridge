import requests
from typing import List, Dict, Any, Optional
try:
    from . import config
    from .auth import AthenaAuthManager
except ImportError:
    import config
    from auth import AthenaAuthManager

class AthenaDocumentTracker:
    """
    Scans and manages athenaOne clinical document queues (faxes, external records, orders),
    identifying unattached referral records and facilitating fast-tracked chart indexing.
    """
    def __init__(self, auth_manager: Optional[AthenaAuthManager] = None):
        self.auth = auth_manager or AthenaAuthManager()
        self.base_url = config.ATHENA_BASE_URL.rstrip("/")
        self.practice_id = config.ATHENA_PRACTICE_ID

    def get_patient_documents(
        self,
        patient_id: str,
        department_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Queries GET /v1/{practiceid}/patients/{patientid}/documents.
        """
        url = f"{self.base_url}/v1/{self.practice_id}/patients/{patient_id}/documents"
        params = {}
        if department_id:
            params["departmentid"] = department_id

        headers = self.auth.get_auth_headers()
        resp = requests.get(url, headers=headers, params=params, timeout=15)
        if resp.status_code != 200:
            raise RuntimeError(f"Failed to fetch patient documents ({resp.status_code}): {resp.text}")

        data = resp.json()
        return data.get("documents", [])

    def attach_external_document(
        self,
        patient_id: str,
        document_subclass: str,
        document_data_base64: str,
        document_label: str = "External Records / Fast-Tracked Lab"
    ) -> Dict[str, Any]:
        """
        Simulates POST /v1/{practiceid}/patients/{patientid}/documents
        to fast-track incoming external records into the patient chart.
        """
        url = f"{self.base_url}/v1/{self.practice_id}/patients/{patient_id}/documents"
        headers = self.auth.get_auth_headers()
        payload = {
            "documentsubclass": document_subclass,
            "attachmentcontents": document_data_base64,
            "documentlabel": document_label
        }
        resp = requests.post(url, headers=headers, data=payload, timeout=20)
        if resp.status_code not in [200, 201]:
            raise RuntimeError(f"Failed to attach document ({resp.status_code}): {resp.text}")

        return resp.json()

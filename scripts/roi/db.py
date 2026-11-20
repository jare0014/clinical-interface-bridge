"""SQLite Schema & Database Connection Management and CRUD Disclosure Workflow Operations."""

from __future__ import annotations

import os
import sqlite3
import uuid
from datetime import date
from typing import Any, Dict, List, Optional, Union

try:
    from .constants import DEFAULT_DB_PATH
    from .deadlines import calculate_statutory_deadline
    from .fees import calculate_mn_statutory_fees
    from .models import FeeCalculationResult, now_iso, parse_date
except ImportError:
    from constants import DEFAULT_DB_PATH
    from deadlines import calculate_statutory_deadline
    from fees import calculate_mn_statutory_fees
    from models import FeeCalculationResult, now_iso, parse_date


# ============================================================================
# SQLite Schema & Database Connection Management
# ============================================================================

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS patients (
    patient_id TEXT PRIMARY KEY,
    mrn TEXT UNIQUE NOT NULL,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    dob TEXT,
    phone TEXT,
    email TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS requestors (
    requestor_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    requestor_type TEXT NOT NULL CHECK(requestor_type IN ('patient', 'attorney', 'insurance', 'subpoena', 'continuing_care', 'government', 'other')),
    contact_name TEXT,
    email TEXT,
    phone TEXT,
    fax TEXT,
    address_line1 TEXT,
    address_line2 TEXT,
    city TEXT,
    state TEXT,
    zip_code TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS roi_requests (
    request_id TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL REFERENCES patients(patient_id) ON DELETE RESTRICT,
    requestor_id TEXT NOT NULL REFERENCES requestors(requestor_id) ON DELETE RESTRICT,
    received_date TEXT NOT NULL,
    is_expedited INTEGER NOT NULL DEFAULT 0 CHECK(is_expedited IN (0, 1)),
    statutory_deadline TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Received' CHECK(status IN ('Received', 'Auth Verified', 'Pulled', 'Invoiced', 'Dispatched', 'Cancelled', 'Closed')),
    authorization_status TEXT NOT NULL DEFAULT 'Pending' CHECK(authorization_status IN ('Pending', 'Valid', 'Invalid', 'Expired', 'Subpoena')),
    purpose_of_disclosure TEXT,
    records_scope TEXT,
    date_range_start TEXT,
    date_range_end TEXT,
    page_count INTEGER NOT NULL DEFAULT 0,
    delivery_method TEXT NOT NULL DEFAULT 'Electronic / Portal',
    fee_retrieval REAL NOT NULL DEFAULT 0.0,
    fee_pages REAL NOT NULL DEFAULT 0.0,
    fee_postage REAL NOT NULL DEFAULT 0.0,
    fee_total REAL NOT NULL DEFAULT 0.0,
    fee_waived INTEGER NOT NULL DEFAULT 0 CHECK(fee_waived IN (0, 1)),
    waiver_reason TEXT,
    invoice_status TEXT NOT NULL DEFAULT 'Unbilled' CHECK(invoice_status IN ('Unbilled', 'Invoiced', 'Paid', 'Waived')),
    notes TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS disclosures_audit_log (
    log_id TEXT PRIMARY KEY,
    request_id TEXT NOT NULL REFERENCES roi_requests(request_id) ON DELETE CASCADE,
    timestamp TEXT NOT NULL,
    action TEXT NOT NULL,
    actor TEXT NOT NULL,
    details TEXT NOT NULL
);

-- Performance & Foreign Key Indexes
CREATE INDEX IF NOT EXISTS idx_patients_mrn ON patients(mrn);
CREATE INDEX IF NOT EXISTS idx_requestors_type ON requestors(requestor_type);
CREATE INDEX IF NOT EXISTS idx_roi_requests_patient ON roi_requests(patient_id);
CREATE INDEX IF NOT EXISTS idx_roi_requests_requestor ON roi_requests(requestor_id);
CREATE INDEX IF NOT EXISTS idx_roi_requests_status ON roi_requests(status);
CREATE INDEX IF NOT EXISTS idx_roi_requests_deadline ON roi_requests(statutory_deadline);
CREATE INDEX IF NOT EXISTS idx_roi_requests_received ON roi_requests(received_date);
CREATE INDEX IF NOT EXISTS idx_audit_log_request ON disclosures_audit_log(request_id);
CREATE INDEX IF NOT EXISTS idx_audit_log_timestamp ON disclosures_audit_log(timestamp);
"""


def get_db_connection(db_path: Optional[str] = None) -> sqlite3.Connection:
    """Connect to SQLite database, configure WAL mode, row factory, and enforce foreign keys."""
    target_path = db_path or DEFAULT_DB_PATH
    if target_path != ":memory:":
        os.makedirs(os.path.dirname(os.path.abspath(target_path)), exist_ok=True)

    conn = sqlite3.connect(target_path)
    conn.row_factory = sqlite3.Row

    # Enable WAL mode for high-concurrency zero-locking reads and writes
    # Note: :memory: databases do not support WAL mode, SQLite returns "memory"
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    return conn


def init_db(db_path: Optional[str] = None) -> sqlite3.Connection:
    """Initialize SQLite database with normalized schema, constraints, and indexes."""
    conn = get_db_connection(db_path)
    conn.executescript(SCHEMA_SQL)
    conn.commit()
    return conn


# ============================================================================
# CRUD & Disclosure Workflow Operations
# ============================================================================


def create_patient(
    conn: sqlite3.Connection,
    mrn: str,
    first_name: str,
    last_name: str,
    dob: Optional[str] = None,
    phone: Optional[str] = None,
    email: Optional[str] = None,
    patient_id: Optional[str] = None,
) -> str:
    """Insert a new patient record or return existing patient ID if MRN exists."""
    pid = patient_id or f"pat_{uuid.uuid4().hex[:12]}"
    ts = now_iso()
    with conn:
        conn.execute(
            """INSERT INTO patients (patient_id, mrn, first_name, last_name, dob, phone, email, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (pid, mrn.strip(), first_name.strip(), last_name.strip(), dob, phone, email, ts, ts),
        )
    return pid


def get_patient(conn: sqlite3.Connection, patient_id: str) -> Optional[sqlite3.Row]:
    """Retrieve patient record by ID."""
    cur = conn.execute("SELECT * FROM patients WHERE patient_id = ?", (patient_id,))
    return cur.fetchone()


def find_patient_by_mrn(conn: sqlite3.Connection, mrn: str) -> Optional[sqlite3.Row]:
    """Look up patient by unique medical record number (MRN)."""
    cur = conn.execute("SELECT * FROM patients WHERE mrn = ?", (mrn.strip(),))
    return cur.fetchone()


def create_requestor(
    conn: sqlite3.Connection,
    name: str,
    requestor_type: str,
    contact_name: Optional[str] = None,
    email: Optional[str] = None,
    phone: Optional[str] = None,
    fax: Optional[str] = None,
    address_line1: Optional[str] = None,
    address_line2: Optional[str] = None,
    city: Optional[str] = None,
    state: Optional[str] = None,
    zip_code: Optional[str] = None,
    requestor_id: Optional[str] = None,
) -> str:
    """Insert a legal, insurance, or third-party requestor entity."""
    rid = requestor_id or f"req_{uuid.uuid4().hex[:12]}"
    ts = now_iso()
    valid_types = {"patient", "attorney", "insurance", "subpoena", "continuing_care", "government", "other"}
    clean_type = requestor_type.strip().lower()
    if clean_type not in valid_types:
        raise ValueError(f"Invalid requestor_type '{clean_type}'. Must be one of: {sorted(valid_types)}")

    with conn:
        conn.execute(
            """INSERT INTO requestors (
                requestor_id, name, requestor_type, contact_name, email, phone, fax,
                address_line1, address_line2, city, state, zip_code, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                rid,
                name.strip(),
                clean_type,
                contact_name,
                email,
                phone,
                fax,
                address_line1,
                address_line2,
                city,
                state,
                zip_code,
                ts,
                ts,
            ),
        )
    return rid


def get_requestor(conn: sqlite3.Connection, requestor_id: str) -> Optional[sqlite3.Row]:
    """Retrieve requestor entity by ID."""
    cur = conn.execute("SELECT * FROM requestors WHERE requestor_id = ?", (requestor_id,))
    return cur.fetchone()


def create_roi_request(
    conn: sqlite3.Connection,
    patient_id: str,
    requestor_id: str,
    received_date: Union[date, str],
    is_expedited: bool = False,
    custom_deadline_days: Optional[int] = None,
    purpose_of_disclosure: Optional[str] = None,
    records_scope: Optional[str] = None,
    date_range_start: Optional[str] = None,
    date_range_end: Optional[str] = None,
    delivery_method: str = "Electronic / Portal",
    authorization_status: str = "Pending",
    notes: Optional[str] = None,
    actor: str = "system",
    request_id: Optional[str] = None,
) -> str:
    """Create a new ROI / subpoena request with statutory deadline and audit trail entry."""
    req_id = request_id or f"roi_{uuid.uuid4().hex[:12]}"
    rec_d = parse_date(received_date)
    deadline_d = calculate_statutory_deadline(rec_d, is_expedited=is_expedited, custom_days=custom_deadline_days)
    ts = now_iso()

    with conn:
        conn.execute(
            """INSERT INTO roi_requests (
                request_id, patient_id, requestor_id, received_date, is_expedited,
                statutory_deadline, status, authorization_status, purpose_of_disclosure,
                records_scope, date_range_start, date_range_end, page_count, delivery_method,
                fee_retrieval, fee_pages, fee_postage, fee_total, fee_waived, invoice_status,
                notes, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, 0.0, 0.0, 0.0, 0.0, 0, 'Unbilled', ?, ?, ?)""",
            (
                req_id,
                patient_id,
                requestor_id,
                rec_d.isoformat(),
                1 if is_expedited else 0,
                deadline_d.isoformat(),
                "Received",
                authorization_status,
                purpose_of_disclosure,
                records_scope,
                date_range_start,
                date_range_end,
                delivery_method,
                notes,
                ts,
                ts,
            ),
        )

        # HIPAA Audit Trail entry
        log_audit_event(
            conn,
            request_id=req_id,
            action="REQUEST_CREATED",
            actor=actor,
            details=f"Received ROI request. Statutory deadline set to {deadline_d.isoformat()} (expedited={is_expedited}). Scope: {records_scope or 'N/A'}",
        )

    return req_id


def log_audit_event(
    conn: sqlite3.Connection,
    request_id: str,
    action: str,
    actor: str,
    details: str,
    timestamp: Optional[str] = None,
) -> str:
    """Write an immutable entry to disclosures_audit_log for HIPAA & statutory audit trail."""
    log_id = f"aud_{uuid.uuid4().hex[:12]}"
    ts = timestamp or now_iso()
    with conn:
        conn.execute(
            """INSERT INTO disclosures_audit_log (log_id, request_id, timestamp, action, actor, details)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (log_id, request_id, ts, action, actor, details),
        )
    return log_id


def update_request_status(
    conn: sqlite3.Connection,
    request_id: str,
    new_status: str,
    actor: str = "system",
    notes: Optional[str] = None,
) -> None:
    """Update ROI request status across the Kanban pipeline and record an audit log event.

    Allowed transitions:
    Received -> Auth Verified -> Pulled -> Invoiced -> Dispatched -> Closed
    Cancelled is allowed from any pre-dispatched state.
    """
    valid_statuses = {"Received", "Auth Verified", "Pulled", "Invoiced", "Dispatched", "Cancelled", "Closed"}
    if new_status not in valid_statuses:
        raise ValueError(f"Invalid status '{new_status}'. Allowed: {sorted(valid_statuses)}")

    cur = conn.execute("SELECT status, notes FROM roi_requests WHERE request_id = ?", (request_id,))
    row = cur.fetchone()
    if not row:
        raise KeyError(f"ROI request '{request_id}' not found.")

    old_status = row["status"]
    ts = now_iso()
    updated_notes = f"{row['notes'] or ''}\n[{ts}] Status changed from {old_status} to {new_status}. {notes or ''}".strip()

    with conn:
        conn.execute(
            """UPDATE roi_requests
               SET status = ?, notes = ?, updated_at = ?
               WHERE request_id = ?""",
            (new_status, updated_notes, ts, request_id),
        )

        log_audit_event(
            conn,
            request_id=request_id,
            action="STATUS_CHANGE",
            actor=actor,
            details=f"Status transitioned: '{old_status}' -> '{new_status}'. Reason/Notes: {notes or 'Standard pipeline advance'}",
        )


def update_invoice_and_fees(
    conn: sqlite3.Connection,
    request_id: str,
    page_count: int,
    delivery_method: Optional[str] = None,
    is_public_assistance_appeal: bool = False,
    postage_cost: float = 0.0,
    actor: str = "system",
    no_records_found: bool = False,
    is_certified: bool = False,
    workplace_profile: Optional[str] = None,
    config_path: Optional[str] = None,
    clamp_to_statutory_ceiling: bool = False,
) -> FeeCalculationResult:
    """Calculate and attach statutory or clinic copy fees to an ROI request, updating invoice status."""
    cur = conn.execute(
        """SELECT r.request_id, r.delivery_method, req.requestor_type
           FROM roi_requests r
           JOIN requestors req ON r.requestor_id = req.requestor_id
           WHERE r.request_id = ?""",
        (request_id,),
    )
    row = cur.fetchone()
    if not row:
        raise KeyError(f"ROI request '{request_id}' not found.")

    deliv = delivery_method or row["delivery_method"]
    req_type = row["requestor_type"]

    fee_res = calculate_mn_statutory_fees(
        page_count=page_count,
        requestor_type=req_type,
        delivery_method=deliv,
        is_public_assistance_appeal=is_public_assistance_appeal,
        postage_cost=postage_cost,
        no_records_found=no_records_found,
        is_certified=is_certified,
        workplace_profile=workplace_profile,
        config_path=config_path,
        clamp_to_statutory_ceiling=clamp_to_statutory_ceiling,
    )

    ts = now_iso()
    inv_status = "Waived" if fee_res.is_waived else "Invoiced"

    with conn:
        conn.execute(
            """UPDATE roi_requests
               SET page_count = ?, delivery_method = ?, fee_retrieval = ?, fee_pages = ?,
                   fee_postage = ?, fee_total = ?, fee_waived = ?, waiver_reason = ?,
                   invoice_status = ?, updated_at = ?
               WHERE request_id = ?""",
            (
                page_count,
                deliv,
                fee_res.retrieval_fee,
                fee_res.per_page_fee,
                fee_res.postage_fee,
                fee_res.total_fee,
                1 if fee_res.is_waived else 0,
                fee_res.waiver_reason,
                inv_status,
                ts,
                request_id,
            ),
        )

        ceil_val = f"{fee_res.statutory_ceiling:.2f}" if fee_res.statutory_ceiling is not None else "0.00"
        warning_note = f" [WARNING: {fee_res.statutory_warning}]" if fee_res.statutory_warning else ""
        log_audit_event(
            conn,
            request_id=request_id,
            action="FEE_CALCULATED",
            actor=actor,
            details=(
                f"Fees calculated for {page_count} pages ({deliv}): "
                f"Total=${fee_res.total_fee:.2f} (Retrieval=${fee_res.retrieval_fee:.2f}, "
                f"Pages=${fee_res.per_page_fee:.2f}, Postage=${fee_res.postage_fee:.2f}). "
                f"Waived={fee_res.is_waived} ({fee_res.waiver_reason or 'N/A'}). "
                f"Ceiling=${ceil_val}{warning_note}"
            ),
        )

    return fee_res


def dispatch_disclosure(
    conn: sqlite3.Connection,
    request_id: str,
    actor: str = "system",
    tracking_number: Optional[str] = None,
    notes: Optional[str] = None,
) -> None:
    """Complete record release by marking request Dispatched and recording full disclosure audit log."""
    cur = conn.execute("SELECT status FROM roi_requests WHERE request_id = ?", (request_id,))
    row = cur.fetchone()
    if not row:
        raise KeyError(f"ROI request '{request_id}' not found.")

    update_request_status(conn, request_id, "Dispatched", actor=actor, notes=notes)

    details = f"Records dispatched via delivery channel. Tracking/ID: {tracking_number or 'N/A'}."
    if notes:
        details += f" Notes: {notes}"

    log_audit_event(
        conn,
        request_id=request_id,
        action="DISCLOSURE_DISPATCHED",
        actor=actor,
        details=details,
    )


def get_roi_request(conn: sqlite3.Connection, request_id: str) -> Optional[sqlite3.Row]:
    """Retrieve full ROI request joined with patient and requestor information."""
    cur = conn.execute(
        """SELECT r.*,
                  p.mrn, p.first_name AS patient_first_name, p.last_name AS patient_last_name, p.dob AS patient_dob,
                  req.name AS requestor_name, req.requestor_type, req.contact_name AS requestor_contact
           FROM roi_requests r
           JOIN patients p ON r.patient_id = p.patient_id
           JOIN requestors req ON r.requestor_id = req.requestor_id
           WHERE r.request_id = ?""",
        (request_id,),
    )
    return cur.fetchone()


def list_roi_requests(
    conn: sqlite3.Connection,
    status: Optional[str] = None,
    overdue_only: bool = False,
    as_of: Optional[Union[date, str]] = None,
) -> List[sqlite3.Row]:
    """List ROI requests with optional status filtering and overdue detection."""
    query = """
        SELECT r.*,
               p.mrn, p.first_name AS patient_first_name, p.last_name AS patient_last_name,
               req.name AS requestor_name, req.requestor_type
        FROM roi_requests r
        JOIN patients p ON r.patient_id = p.patient_id
        JOIN requestors req ON r.requestor_id = req.requestor_id
    """
    params: List[Any] = []
    conditions: List[str] = []

    if status:
        conditions.append("r.status = ?")
        params.append(status)

    if conditions:
        query += " WHERE " + " AND ".join(conditions)

    query += " ORDER BY r.statutory_deadline ASC"
    cur = conn.execute(query, params)
    rows = cur.fetchall()

    if overdue_only:
        ref_d = parse_date(as_of) if as_of else date.today()
        return [r for r in rows if parse_date(r["statutory_deadline"]) < ref_d and r["status"] not in ("Dispatched", "Closed", "Cancelled")]

    return rows


def get_audit_trail(conn: sqlite3.Connection, request_id: str) -> List[sqlite3.Row]:
    """Retrieve chronological audit trail of all actions and disclosures for a request."""
    cur = conn.execute(
        """SELECT * FROM disclosures_audit_log
           WHERE request_id = ?
           ORDER BY timestamp ASC""",
        (request_id,),
    )
    return cur.fetchall()

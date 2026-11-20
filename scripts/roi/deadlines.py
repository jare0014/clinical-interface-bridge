"""Minnesota Statute § 144.292 Statutory Response Deadline Engine."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Optional, Union

try:
    from .constants import MN_STATUTORY_EXPEDITED_DAYS, MN_STATUTORY_STANDARD_DAYS
    from .models import parse_date
except ImportError:
    from constants import MN_STATUTORY_EXPEDITED_DAYS, MN_STATUTORY_STANDARD_DAYS
    from models import parse_date


def calculate_statutory_deadline(
    received_date: Union[date, str],
    is_expedited: bool = False,
    custom_days: Optional[int] = None,
) -> date:
    """Calculate the statutory response deadline under Minn. Stat. § 144.292.

    - Standard request: 30 calendar days from receipt.
    - Expedited request: 15 calendar days from receipt.
    - Custom override: allowed for court subpoena orders with specific return dates.
    """
    rec_date = parse_date(received_date)
    if custom_days is not None:
        days = max(1, custom_days)
    else:
        days = MN_STATUTORY_EXPEDITED_DAYS if is_expedited else MN_STATUTORY_STANDARD_DAYS
    return rec_date + timedelta(days=days)


def days_until_deadline(
    deadline: Union[date, str],
    as_of: Optional[Union[date, str]] = None,
) -> int:
    """Return signed days remaining until deadline (negative if overdue)."""
    dead_date = parse_date(deadline)
    ref_date = parse_date(as_of) if as_of else date.today()
    return (dead_date - ref_date).days


def is_deadline_overdue(
    deadline: Union[date, str],
    as_of: Optional[Union[date, str]] = None,
) -> bool:
    """Check if the deadline has lapsed relative to the reference date."""
    return days_until_deadline(deadline, as_of) < 0


def get_urgency_tier(
    deadline: Union[date, str],
    as_of: Optional[Union[date, str]] = None,
) -> str:
    """Categorize urgency tier for dashboard visualization and prioritization.

    - OVERDUE: < 0 days
    - CRITICAL: 0 to 3 days
    - WARNING: 4 to 7 days
    - NORMAL: > 7 days
    """
    remaining = days_until_deadline(deadline, as_of)
    if remaining < 0:
        return "OVERDUE"
    if remaining <= 3:
        return "CRITICAL"
    if remaining <= 7:
        return "WARNING"
    return "NORMAL"

"""Data models and datetime utilities for ROI and Subpoena Tracking Engine."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any, Dict, Optional, Union


@dataclass
class FeeCalculationResult:
    """Itemized breakdown of statutory record duplication and disclosure charges."""

    retrieval_fee: float
    per_page_fee: float
    postage_fee: float
    total_fee: float
    is_waived: bool
    waiver_reason: Optional[str]
    itemized_breakdown: Dict[str, Any]
    statutory_warning: Optional[str] = None
    statutory_ceiling: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        d = {
            "retrieval_fee": round(self.retrieval_fee, 2),
            "per_page_fee": round(self.per_page_fee, 2),
            "postage_fee": round(self.postage_fee, 2),
            "total_fee": round(self.total_fee, 2),
            "is_waived": self.is_waived,
            "waiver_reason": self.waiver_reason,
            "breakdown": self.itemized_breakdown,
        }
        if self.statutory_warning:
            d["statutory_warning"] = self.statutory_warning
        if self.statutory_ceiling is not None:
            d["statutory_ceiling"] = round(self.statutory_ceiling, 2)
        return d


def parse_date(d: Union[date, datetime, str]) -> date:
    """Safely parse date objects or ISO format strings into datetime.date."""
    if isinstance(d, datetime):
        return d.date()
    if isinstance(d, date):
        return d
    if isinstance(d, str):
        # Handle 'YYYY-MM-DD' or ISO timestamps
        return date.fromisoformat(d.split("T")[0])
    raise ValueError(f"Unsupported date format: {d}")


def now_iso() -> str:
    """Return current ISO 8601 UTC timestamp."""
    return datetime.now(timezone.utc).isoformat()

"""Verification tests for modular scripts.roi subpackage and scripts.roi_db facade parity."""

import unittest
from datetime import date

import scripts.roi as roi_pkg
import scripts.roi_db as roi_facade
from scripts.roi.constants import (
    DEFAULT_WORKPLACE_PROFILES,
    MN_STATUTORY_EXPEDITED_DAYS,
    MN_STATUTORY_STANDARD_DAYS,
)
from scripts.roi.db import get_db_connection, init_db
from scripts.roi.deadlines import (
    calculate_statutory_deadline,
    days_until_deadline,
    get_urgency_tier,
    is_deadline_overdue,
)
from scripts.roi.fees import (
    calculate_mn_statutory_fees,
    load_workplace_profiles,
    validate_workplace_profiles,
)
from scripts.roi.models import FeeCalculationResult, now_iso, parse_date


class TestModularROIArchitecture(unittest.TestCase):
    """Test direct usage of decomposed modules under scripts.roi and verify facade parity."""

    def test_facade_symbol_parity(self):
        """Verify that scripts.roi_db exports all symbols provided by scripts.roi."""
        for symbol in roi_pkg.__all__:
            self.assertTrue(
                hasattr(roi_facade, symbol),
                f"Facade scripts.roi_db missing symbol '{symbol}' from scripts.roi",
            )
            # Check identity/equality of objects
            self.assertEqual(
                getattr(roi_facade, symbol),
                getattr(roi_pkg, symbol),
                f"Mismatch for symbol '{symbol}' between facade and package",
            )

    def test_direct_modular_deadlines(self):
        """Test deadlines module directly."""
        received = date(2026, 11, 1)
        standard = calculate_statutory_deadline(received, is_expedited=False)
        self.assertEqual(standard, date(2026, 12, 1))

        expedited = calculate_statutory_deadline(received, is_expedited=True)
        self.assertEqual(expedited, date(2026, 11, 16))

        tier = get_urgency_tier(standard, as_of=date(2026, 11, 1))
        self.assertEqual(tier, "NORMAL")

    def test_direct_modular_fees(self):
        """Test fees module directly."""
        res = calculate_mn_statutory_fees(
            page_count=10,
            requestor_type="patient",
            delivery_method="Electronic / Portal",
            workplace_profile="STATUTORY",
        )
        self.assertIsInstance(res, FeeCalculationResult)
        self.assertEqual(res.total_fee, 6.50)

    def test_direct_modular_db_init(self):
        """Test db module directly with :memory: database."""
        conn = init_db(":memory:")
        self.assertIsNotNone(conn)
        cur = conn.execute("SELECT name FROM sqlite_master WHERE type='table';")
        tables = {row[0] for row in cur.fetchall()}
        self.assertIn("patients", tables)
        self.assertIn("roi_requests", tables)
        conn.close()


if __name__ == "__main__":
    unittest.main()

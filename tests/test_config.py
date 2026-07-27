from __future__ import annotations

import unittest
from datetime import date

from pydantic import ValidationError

from ees_stay_verification.config import AppConfig


class AppConfigTests(unittest.TestCase):
    def test_exit_date_must_not_be_before_entry_date(self) -> None:
        with self.assertRaises(ValidationError):
            AppConfig(
                document_type="P",
                passport_number="123456789",
                issuing_country="RUS",
                member_state="ITA",
                entry_date=date(2026, 8, 10),
                exit_date=date(2026, 8, 9),
            )


if __name__ == "__main__":
    unittest.main()

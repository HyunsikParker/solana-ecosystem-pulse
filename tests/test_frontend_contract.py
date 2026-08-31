from __future__ import annotations

import unittest
from pathlib import Path


class FrontendContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.template = (Path(__file__).parents[1] / "solana_pulse" / "templates" / "dashboard.html").read_text(encoding="utf-8")

    def test_accessibility_contract(self) -> None:
        for required in (
            'href="#main"',
            ':focus-visible',
            'prefers-reduced-motion',
            'role="img"',
            'aria-live="polite"',
            'View accessible performance data',
        ):
            self.assertIn(required, self.template)

    def test_portable_and_dependency_free(self) -> None:
        self.assertNotIn("<script src=", self.template)
        self.assertNotIn("@import", self.template)
        self.assertNotIn("https://fonts", self.template)
        self.assertIn("__SNAPSHOT_JSON__", self.template)

    def test_responsive_breakpoints_are_present(self) -> None:
        for width in ("1120px", "760px", "430px"):
            self.assertIn(width, self.template)


if __name__ == "__main__":
    unittest.main()

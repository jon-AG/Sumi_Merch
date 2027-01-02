"""AmiAmi probe tests based on two user-supplied cards and synthetic tag variants."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from src.scrapers.amiami import SEARCH_URL, parse_page, verify_search_location
from src.tracker import ScanError

FIXTURE = Path(__file__).parent / "fixtures" / "amiami_cards.html"
HTML = FIXTURE.read_text(encoding="utf-8")
FIRST = HTML.split('\n')[2]


class AmiAmiTests(unittest.TestCase):
    def test_regular_card(self):
        normal, _ = parse_page(HTML)
        self.assertEqual(normal["id"], "GOODS-04532313")
        self.assertEqual(normal["name"], '"Rent-A-Girlfriend" Life-size Wall Scroll Sumi Sakurasawa')
        self.assertEqual(normal["brand"], "coly")
        self.assertEqual(normal["price"], "11000")
        self.assertEqual(normal["currency"], "JPY")
        self.assertIsNone(normal["original_price"])
        self.assertFalse(normal["sale"])
        self.assertFalse(normal["limited"])
        self.assertEqual(normal["status"], "in_stock")
        self.assertEqual(normal["condition"], "New")
        self.assertEqual(normal["visible_tags"], [])
        self.assertTrue(normal["image"].startswith("https://img.amiami.com/"))
        self.assertEqual(normal["url"], "https://www.amiami.com/eng/detail/?gcode=GOODS-04532313")

    def test_sale_keeps_current_and_original_price_separate(self):
        _, sale = parse_page(HTML)
        self.assertEqual(sale["id"], "GOODS-04796696")
        self.assertEqual(sale["price"], "10010")
        self.assertEqual(sale["original_price"], "14300")
        self.assertTrue(sale["sale"])
        self.assertEqual(sale["visible_tags"], ["Sale"])

    def test_available_status_tags(self):
        for label, state in [("Pre-order", "preorder"), ("Back-order", "backorder"),
                             ("Order Closed", "out_of_stock")]:
            with self.subTest(label=label):
                card = FIRST.replace(f' style="display: none;">{label}', f'>{label}')
                self.assertEqual(parse_page(card)[0]["status"], state)

    def test_preowned_and_limited_are_independent(self):
        card = FIRST.replace(' style="display: none;">Pre-owned', '>Pre-owned')
        card = card.replace(' style="display: none;">Limited', '>Limited')
        p = parse_page(card)[0]
        self.assertEqual(p["condition"], "Used")
        self.assertTrue(p["limited"])
        self.assertEqual(p["status"], "in_stock")

    def test_conflicting_status_fails(self):
        card = FIRST.replace(' style="display: none;">Pre-order', '>Pre-order')
        card = card.replace(' style="display: none;">Order Closed', '>Order Closed')
        with self.assertRaises(ScanError):
            parse_page(card)

    def test_duplicate_and_missing_cards_fail(self):
        for html in [FIRST + FIRST, "<html><body>No results markup</body></html>"]:
            with self.subTest(html=html[:30]), self.assertRaises(ScanError):
                parse_page(html)

    def test_search_url_validates_required_filters(self):
        verify_search_location(SEARCH_URL)
        with self.assertRaises(ScanError):
            verify_search_location(SEARCH_URL.replace("s_st_list_newitem_available=1",
                                                       "s_st_list_newitem_available=0"))
        with self.assertRaises(ScanError):
            verify_search_location("https://www.amiami.com/eng/")

    def test_offline_cli_creates_diagnostic_preview(self):
        with tempfile.TemporaryDirectory() as directory:
            run = subprocess.run(
                [sys.executable, "-m", "src.scrapers.amiami", "--html-file", str(FIXTURE),
                 "--output-dir", directory], capture_output=True, text=True,
                cwd=Path(__file__).resolve().parents[1]
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            results = list(Path(directory).glob("*/amiami_preview.json"))
            self.assertEqual(len(results), 1)
            preview = json.loads(results[0].read_text(encoding="utf-8"))
            self.assertIs(preview["complete_scan"], False)
            self.assertIsNone(preview["page"])
            self.assertEqual(preview["count"], 2)
            self.assertTrue((results[0].parent / "search_page.html").exists())


if __name__ == "__main__":
    unittest.main()

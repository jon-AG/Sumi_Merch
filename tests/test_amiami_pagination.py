"""Validate AmiAmi page ranges, counts, and confirmed pagecnt URLs."""
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from src.scrapers.amiami import (FILTERS, QUERY, parse_search_page, scan_pages,
                                 search_url, verify_search_location)
from src.tracker import ScanError

CARDS = (Path(__file__).parent / "fixtures" / "amiami_cards.html").read_text(
    encoding="utf-8").splitlines()[2:4]


def page_html(number, first, last, total, cards, query=QUERY):
    anchors = "".join(f'<a class="nolink active" data-value="{key}"></a>'
                      for key in FILTERS)
    return f"""
    <span class="search-result__title_phrase">{query}</span>
    <p class="search-result__text">{first}-{last} of {total} results</p>
    <ul class="pager-list">
    <li class="pager-list__item pager-list__item_num pager-list__item_current">{number}</li>
    </ul>
    <ul class="new-items__inner">{''.join(cards)}</ul>
    {anchors}
    """


class AmiAmiPaginationTests(unittest.TestCase):
    def test_page_urls_and_query_encoding(self):
        self.assertNotIn("pagecnt", parse_qs(urlparse(search_url(1)).query))
        for num in [2, 3, 15]:
            url = search_url(num, "rent a girlfriend")
            self.assertEqual(parse_qs(urlparse(url).query)["pagecnt"], [str(num)])
            verify_search_location(url.replace("+", "%20"), num, "rent a girlfriend")
        with self.assertRaises(ScanError):
            verify_search_location(search_url(1), 2)
        with self.assertRaises(ScanError):
            verify_search_location(search_url(2), 1)

    def test_one_page(self):
        html = page_html(1, 1, 2, 2, CARDS)
        rows, pages, total = scan_pages(lambda p: html)
        self.assertEqual((len(rows), pages, total), (2, 1, 2))

    def test_multiple_pages(self):
        pages = [page_html(1, 1, 1, 2, CARDS[:1]),
                 page_html(2, 2, 2, 2, CARDS[1:])]
        rows, count, total = scan_pages(lambda p: pages[p-1])
        self.assertEqual((len(rows), count, total), (2, 2, 2))
        self.assertNotEqual(rows[0]["id"], rows[1]["id"])

    def test_count_mismatch_fails(self):
        with self.assertRaises(ScanError):
            parse_search_page(page_html(1, 1, 2, 2, CARDS[:1]))

    def test_wrong_page_or_query_fails(self):
        with self.assertRaises(ScanError):
            parse_search_page(page_html(2, 1, 2, 2, CARDS), 1)
        with self.assertRaises(ScanError):
            parse_search_page(page_html(1, 1, 2, 2, CARDS, "rent a girlfriend"))

    def test_missing_filter_fails(self):
        html = page_html(1, 1, 2, 2, CARDS).replace(
            'class="nolink active" data-value="s_st_condition_flg"',
            'class="nolink" data-value="s_st_condition_flg"')
        with self.assertRaises(ScanError):
            parse_search_page(html)

    def test_duplicate_across_pages_fails(self):
        pages = [page_html(1, 1, 1, 2, CARDS[:1]),
                 page_html(2, 2, 2, 2, CARDS[:1])]
        with self.assertRaises(ScanError):
            scan_pages(lambda p: pages[p-1])

    def test_gap_and_changing_count_fail(self):
        for second in [page_html(2, 3, 3, 3, CARDS[1:]),
                       page_html(2, 2, 2, 2, CARDS[1:])]:
            pages = [page_html(1, 1, 1, 3, CARDS[:1]), second]
            with self.assertRaises(ScanError):
                scan_pages(lambda p: pages[p-1])

    def test_unrecognized_empty_layout_fails_safely(self):
        html = page_html(1, 1, 2, 2, CARDS).replace("1-2 of 2 results", "0 results")
        with self.assertRaises(ScanError):
            parse_search_page(html)


if __name__ == "__main__":
    unittest.main()

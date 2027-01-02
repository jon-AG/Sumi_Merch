"""Standalone validated AmiAmi search scan (does not update the main inventory)."""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urljoin, urlparse

# Reuse the current HTML parser until shared scraping utilities are extracted.
from ..tracker import DOM, ScanError

BASE = "https://www.amiami.com"
QUERY = "sumi sakurasawa"
SEARCH_PATH = "/eng/search/list/"
FILTERS = {
    "s_st_list_preorder_available": "1",
    "s_st_list_backorder_available": "1",
    "s_st_list_newitem_available": "1",
    "s_st_condition_flg": "1",
}
MAX_PAGES = 1000


def search_url(page=1, query=QUERY):
    params = {"s_keywords": query, **FILTERS}
    if page > 1:
        params["pagecnt"] = str(page)
    return BASE + SEARCH_PATH + "?" + urlencode(params)


SEARCH_URL = search_url()
ROOT = Path(__file__).resolve().parents[2]
CARD = "newly-added-items__item"
PREFIX = CARD + "__"
DETAIL_SELECTOR = "li.newly-added-items__item a[href*='/eng/detail/?gcode=']"


def field(node, name):
    return node.find(lambda n: n.has_class(PREFIX + name))


def visible(node):
    """AmiAmi renders inactive tags with inline display: none."""
    style = node.attrs.get("style") or ""
    return ("hidden" not in node.attrs
            and not re.search(r"(?:^|;)\s*display\s*:\s*none\b", style, re.I)
            and not re.search(r"(?:^|;)\s*visibility\s*:\s*hidden\b", style, re.I))


def yen(value):
    value = value.strip()
    if not re.fullmatch(r"(?:\d+|\d{1,3}(?:,\d{3})+)", value):
        raise ScanError(f"Unrecognized JPY amount: {value!r}")
    return str(int(value.replace(",", "")))


def safe_url(value, hosts):
    if not value:
        return ""
    try:
        parsed = urlparse(urljoin(BASE + "/", value.strip()))
        if (parsed.scheme == "https" and parsed.hostname in hosts
                and not parsed.username and not parsed.password
                and parsed.port in (None, 443)):
            return parsed.geturl()
    except ValueError:
        pass
    return ""


def parse_card(card):
    anchor = card.find(lambda n: n.tag == "a" and
                       bool(n.attrs.get("href")))
    url = safe_url(anchor.attrs.get("href") if anchor else "", {"www.amiami.com"})
    parts = urlparse(url)
    codes = parse_qs(parts.query).get("gcode", [])
    if (parts.path != "/eng/detail/" or len(codes) != 1
            or not re.fullmatch(r"[A-Za-z0-9-]+", codes[0])):
        raise ScanError("AmiAmi card has no valid product detail link/gcode.")
    code = codes[0]

    title = field(card, "name")
    brand = field(card, "brand")
    image_container = field(card, "image")
    image = image_container.find(lambda n: n.tag == "img") if image_container else None
    name = title.text() if title else ""
    image_url = safe_url(image.attrs.get("src") if image else "", {"img.amiami.com"})
    if not name or not image_url:
        raise ScanError(f"Missing name or valid image on {code}.")

    tags_node = field(card, "tag-list")
    if tags_node is None:
        raise ScanError(f"Missing availability tag list on {code}.")
    tags = [n.text() for n in tags_node.find_all(lambda n: n.tag == "li") if visible(n)]
    tag_names = {tag.casefold() for tag in tags}
    statuses = {
        "pre-order": "preorder",
        "back-order": "backorder",
        "order closed": "out_of_stock",
    }
    states = {statuses[tag] for tag in tag_names if tag in statuses}
    if len(states) > 1:
        raise ScanError(f"Conflicting availability tags on {code}: {tags!r}")
    # The live filtered search confirmed that normal stock has all
    # order-status tags hidden.
    status = next(iter(states), "in_stock")
    condition = "Used" if "pre-owned" in tag_names else "New"
    sale = "sale" in tag_names
    limited = "limited" in tag_names

    price_node = field(card, "price")
    if price_node is None:
        raise ScanError(f"Missing price container on {code}.")
    currency_node = field(price_node, "price_state_currency")
    if currency_node is None or currency_node.text() != "JPY":
        raise ScanError(f"Missing or unexpected currency on {code}.")
    # The current selling price is the direct text in the <p>. The discounted
    # item's original price is a separate span, NOT part of the selling price.
    price = yen("".join(child for child in price_node.children if isinstance(child, str)))
    original_node = field(price_node, "price_state_discount")
    original_price = yen(original_node.text()) if original_node and visible(original_node) else None

    return {
        "id": code, "source": "amiami", "name": name, "brand": brand.text() if brand else "",
        "url": url, "image": image_url, "price": price, "currency": "JPY",
        "original_price": original_price, "sale": sale, "limited": limited,
        "condition": condition, "status": status, "visible_tags": tags,
    }


def html_root(html):
    parser = DOM()
    parser.feed(html)
    parser.close()
    return parser.root


def parse_cards(root):
    cards = list(root.find_all(lambda n: n.tag == "li" and n.has_class(CARD)))
    if not cards:
        raise ScanError("No AmiAmi product cards found; inspect the saved HTML.")
    records = [parse_card(card) for card in cards]
    if len({r["id"] for r in records}) != len(records):
        raise ScanError("Duplicate AmiAmi product codes found; inspect the saved HTML.")
    return records


def parse_page(html):
    """Inspect arbitrary card fragments without claiming search completeness."""
    return parse_cards(html_root(html))


def normalized(value):
    return " ".join(value.split()).casefold()


def parse_search_page(html, expected_page=1, query=QUERY):
    """Validate search identity, filters, pagination, and exact result count."""
    root = html_root(html)
    phrases = {normalized(n.text()) for n in root.find_all(
        lambda n: n.has_class("search-result__title_phrase"))}
    if phrases != {normalized(query)}:
        raise ScanError("Could not verify the AmiAmi search phrase.")
    active_filters = {n.attrs.get("data-value") for n in root.find_all(
        lambda n: n.tag == "a" and n.has_class("active") and n.attrs.get("data-value"))}
    if not set(FILTERS).issubset(active_filters):
        raise ScanError("Could not verify all four AmiAmi availability filters.")

    result_text = {n.text() for n in root.find_all(
        lambda n: n.has_class("search-result__text"))}
    if len(result_text) != 1:
        raise ScanError("Could not verify a single AmiAmi result range.")
    match = re.fullmatch(r"([\d,]+)\s*[-–]\s*([\d,]+)\s+of\s+([\d,]+)\s+results?",
                         next(iter(result_text)), re.I)
    if not match:
        # A zero-result layout has not been observed; fail safely instead
        # of treating a blocked or changed page as an empty inventory.
        raise ScanError("Unrecognized AmiAmi result range; inspect the saved HTML.")
    first, last, total = (int(value.replace(",", "")) for value in match.groups())
    if not 1 <= first <= last <= total:
        raise ScanError(f"Invalid AmiAmi result range {first}-{last} of {total}.")

    pagers = {n.text() for n in root.find_all(
        lambda n: n.has_class("pager-list__item_current"))}
    if pagers != {str(expected_page)}:
        raise ScanError(f"Expected AmiAmi page {expected_page}, found {pagers!r}.")

    containers = list(root.find_all(lambda n: n.has_class("new-items__inner")))
    if len(containers) != 1:
        raise ScanError("Could not identify one AmiAmi search results container.")
    records = parse_cards(containers[0])
    if len(records) != last - first + 1:
        raise ScanError(f"AmiAmi page {expected_page} reports {last-first+1} results "
                        f"but contains {len(records)} cards.")
    return {"page": expected_page, "first": first, "last": last,
            "total": total, "records": records}


def scan_pages(get_html, query=QUERY, delay=0):
    """Walk validated contiguous result ranges until the reported total is reached."""
    records = {}
    total = None
    next_first = 1
    for page in range(1, MAX_PAGES + 1):
        observed = parse_search_page(get_html(page), page, query)
        if total is None:
            total = observed["total"]
        elif observed["total"] != total:
            raise ScanError("AmiAmi result count changed during pagination.")
        if observed["first"] != next_first:
            raise ScanError(f"AmiAmi page {page} starts at {observed['first']}, expected {next_first}.")
        for row in observed["records"]:
            code = row["id"]
            if code in records:
                raise ScanError(f"Duplicate product {code} across AmiAmi pages.")
            records[code] = row
        next_first = observed["last"] + 1
        print(f"AmiAmi page {page}: {observed['first']}-{observed['last']} "
              f"of {total} ({len(records)} unique products)", flush=True)
        if observed["last"] == total:
            if len(records) != total:
                raise ScanError(f"Expected {total} unique AmiAmi listings, got {len(records)}.")
            return list(records.values()), page, total
        if delay:
            time.sleep(delay)
    raise ScanError(f"AmiAmi exceeded the {MAX_PAGES}-page safety limit.")


def verify_search_location(url, page=1, query=QUERY):
    actual = urlparse(url)
    expected = urlparse(search_url(page, query))
    params, wanted = parse_qs(actual.query), parse_qs(expected.query)
    actual_page = params.get("pagecnt")
    page_matches = (actual_page in (None, ["1"]) if page == 1
                    else actual_page == [str(page)])
    if (actual.scheme != "https" or actual.hostname != "www.amiami.com"
            or actual.path != expected.path
            or not page_matches
            or any(params.get(k) != v for k, v in wanted.items())):
        raise ScanError(f"Unexpected AmiAmi search location: {url}")


def snapshot_path(folder, page):
    return folder / ("search_page.html" if page == 1 else f"search_page_{page:03d}.html")


def scan_browser(folder, browser, headless=False, query=QUERY, delay=3.0):
    """Scan using a single fresh installed Chromium browser and saved DOM snapshots."""
    try:
        from playwright.sync_api import sync_playwright, Error as PlaywrightError
    except ImportError as exc:
        raise ScanError("Browser support is not installed. Run Setup.bat first.") from exc

    channel = {"chrome": "chrome", "edge": "msedge"}[browser]
    try:
        with sync_playwright() as playwright, tempfile.TemporaryDirectory(prefix="SumiAmiAmi_") as profile:
            context = playwright.chromium.launch_persistent_context(
                user_data_dir=profile, channel=channel, headless=headless,
                **({"viewport": {"width": 1280, "height": 900}} if headless else {"no_viewport": True})
            )
            try:
                tab = context.pages[0] if context.pages else context.new_page()

                def get_html(page):
                    snapshot = snapshot_path(folder, page)
                    url = search_url(page, query)
                    if not headless:
                        tab.bring_to_front()
                    print(f"Opening AmiAmi page {page}: {url}", flush=True)
                    try:
                        response = tab.goto(url, wait_until="domcontentloaded", timeout=45000)
                        if response is None or response.status >= 400:
                            status = response.status if response is not None else "no response"
                            raise ScanError(f"AmiAmi navigation failed ({status}); no retry attempted.")
                        verify_search_location(tab.url, page, query)
                        tab.locator(".search-result__text").first.wait_for(state="visible", timeout=45000)
                        tab.locator(DETAIL_SELECTOR).first.wait_for(state="visible", timeout=45000)
                        tab.locator("." + PREFIX + "price").first.wait_for(state="visible", timeout=15000)
                        # Wait for the SPA to render exactly the announced page range.
                        # Validation is repeated on the saved HTML after this wait.
                        tab.wait_for_function(
                            r"""page => {
                                const result = document.querySelector('.search-result__text');
                                const current = [...document.querySelectorAll('.pager-list__item_current')];
                                const cards = document.querySelectorAll('.new-items__inner li.newly-added-items__item');
                                const match = result?.textContent.trim().match(/^([\d,]+)\s*[-–]\s*([\d,]+)\s+of\s+([\d,]+)\s+results?$/i);
                                if (!match || !current.length) return false;
                                const first = Number(match[1].replaceAll(',', ''));
                                const last = Number(match[2].replaceAll(',', ''));
                                return current.every(n => n.textContent.trim() === String(page))
                                     && last >= first && cards.length === last-first+1;
                            }""", arg=page, timeout=30000)
                        verify_search_location(tab.url, page, query)
                    finally:
                        # Preserve diagnostic HTML even on failure. No challenge bypass.
                        try:
                            snapshot.write_text(tab.content(), encoding="utf-8")
                            print(f"Saved rendered HTML: {snapshot}", flush=True)
                        except (OSError, PlaywrightError) as exc:
                            print(f"Could not save diagnostic HTML: {exc}", file=sys.stderr)
                    return snapshot.read_text(encoding="utf-8")

                return scan_pages(get_html, query, delay)
            finally:
                context.close()
    except PlaywrightError as exc:
        raise ScanError(f"AmiAmi browser capture stopped: {exc}") from exc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chrome", "edge"], default="chrome")
    parser.add_argument("--headless", action="store_true", help="Use a headless browser (visible by default).")
    parser.add_argument("--query", default=QUERY, help="Diagnostic search phrase (default: sumi sakurasawa).")
    parser.add_argument("--delay", type=float, default=3.0, help="Delay between pages (minimum 2 seconds).")
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--html-file", type=Path, help="Inspect one saved HTML page or card fragment (partial).")
    inputs.add_argument("--html-files", type=Path, nargs="+", help="Validate all saved search pages in page order.")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "diagnostics" / "amiami",
                        help="Parent directory for timestamped diagnostic outputs.")
    args = parser.parse_args()
    query = args.query.strip()
    if not query:
        parser.error("--query cannot be empty")
    stamp = datetime.now(timezone.utc)
    folder = args.output_dir.resolve() / stamp.strftime("%Y%m%d-%H%M%S-%fZ")
    try:
        folder.mkdir(parents=True, exist_ok=False)
        if args.html_file:
            html = args.html_file.read_text(encoding="utf-8-sig")
            snapshot_path(folder, 1).write_text(html, encoding="utf-8")
            products = parse_page(html)
            pages, total, complete = None, None, False
        elif args.html_files:
            def local_html(page):
                if page > len(args.html_files):
                    raise ScanError("Missing saved AmiAmi result page.")
                html = args.html_files[page-1].read_text(encoding="utf-8-sig")
                snapshot_path(folder, page).write_text(html, encoding="utf-8")
                return html
            products, pages, total = scan_pages(local_html, query)
            if pages != len(args.html_files):
                raise ScanError("More saved pages than expected from the AmiAmi result count.")
            complete = True
        else:
            products, pages, total = scan_browser(folder, args.browser, args.headless, query,
                                                  max(2.0, args.delay))
            complete = True
        preview = {
            "source": "amiami", "search_url": search_url(1, query), "captured_at": stamp.isoformat(),
            "complete_scan": complete, "page": 1 if pages == 1 else None,
            "pages": pages, "expected_total": total, "count": len(products), "products": products,
        }
        result = folder / "amiami_preview.json"
        result.write_text(json.dumps(preview, indent=2, ensure_ascii=False), encoding="utf-8")
        summary = f"Validated {len(products)} of {total} cards across {pages} page(s)" if complete else f"Extracted {len(products)} cards (partial)"
        print(f"{summary}.")
        print(f"HTML directory: {folder}\nPreview: {result}")
        print("GoodsRepublic inventory and dashboard were not modified.")
        return 0
    except (ScanError, OSError, KeyboardInterrupt) as exc:
        print(f"AmiAmi scan stopped: {exc or 'Canceled'}", file=sys.stderr)
        print(f"Diagnostic directory: {folder}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

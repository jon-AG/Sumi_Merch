"""Standalone AmiAmi first-page capture and extraction probe (not an inventory update)."""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlparse

# Reuse the current HTML parser until shared scraping utilities are extracted.
from ..tracker import DOM, ScanError

BASE = "https://www.amiami.com"
SEARCH_URL = (
    BASE + "/eng/search/list/?s_keywords=sumi+sakurasawa"
    "&s_st_list_preorder_available=1&s_st_list_backorder_available=1"
    "&s_st_list_newitem_available=1&s_st_condition_flg=1"
)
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
    # In the observed filtered search, normal stock has all status tags hidden.
    # Confirm this assumption against the first complete live-page capture.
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


def parse_page(html):
    """Extract observed cards only. Pagination and completeness are not certified."""
    parser = DOM()
    parser.feed(html)
    parser.close()
    cards = list(parser.root.find_all(lambda n: n.tag == "li" and n.has_class(CARD)))
    if not cards:
        raise ScanError("No AmiAmi product cards found; inspect the saved HTML.")
    records = [parse_card(card) for card in cards]
    if len({r["id"] for r in records}) != len(records):
        raise ScanError("Duplicate AmiAmi product codes found; inspect the saved HTML.")
    return records


def verify_search_location(url):
    actual, expected = urlparse(url), urlparse(SEARCH_URL)
    params, wanted = parse_qs(actual.query), parse_qs(expected.query)
    if (actual.scheme != "https" or actual.hostname != "www.amiami.com"
            or actual.path != expected.path
            or any(params.get(k) != v for k, v in wanted.items())):
        raise ScanError(f"Unexpected AmiAmi search location: {url}")


def capture_search(snapshot, browser, headless=False):
    """Capture a public search page from a fresh installed Chromium browser."""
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
                if not headless:
                    tab.bring_to_front()
                print(f"Opening AmiAmi: {SEARCH_URL}", flush=True)
                try:
                    response = tab.goto(SEARCH_URL, wait_until="domcontentloaded", timeout=45000)
                    if response is None or response.status >= 400:
                        status = response.status if response is not None else "no response"
                        raise ScanError(f"AmiAmi navigation failed ({status}); no retry attempted.")
                    verify_search_location(tab.url)
                    tab.locator(DETAIL_SELECTOR).first.wait_for(state="visible", timeout=45000)
                    tab.locator("." + PREFIX + "price").first.wait_for(state="visible", timeout=15000)
                    # This is a diagnostic first-page capture, not a claim of
                    # completed pagination. Allow the rendered list to settle.
                    tab.wait_for_timeout(2000)
                    verify_search_location(tab.url)
                finally:
                    # Preserve the HTML even if a layout change or access restriction
                    # prevents extraction; never attempt to solve or bypass a challenge.
                    try:
                        snapshot.write_text(tab.content(), encoding="utf-8")
                        print(f"Saved rendered HTML: {snapshot}", flush=True)
                    except (OSError, PlaywrightError) as exc:
                        print(f"Could not save diagnostic HTML: {exc}", file=sys.stderr)
                return snapshot.read_text(encoding="utf-8")
            finally:
                context.close()
    except PlaywrightError as exc:
        raise ScanError(f"AmiAmi browser capture stopped: {exc}") from exc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chrome", "edge"], default="chrome")
    parser.add_argument("--headless", action="store_true", help="Use a headless browser (visible by default).")
    parser.add_argument("--html-file", type=Path, help="Inspect a previously saved HTML page without networking.")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "diagnostics" / "amiami",
                        help="Parent directory for timestamped diagnostic outputs.")
    args = parser.parse_args()
    stamp = datetime.now(timezone.utc)
    folder = args.output_dir.resolve() / stamp.strftime("%Y%m%d-%H%M%S-%fZ")
    try:
        folder.mkdir(parents=True, exist_ok=False)
        snapshot = folder / "search_page.html"
        if args.html_file:
            html = args.html_file.read_text(encoding="utf-8-sig")
            snapshot.write_text(html, encoding="utf-8")
        else:
            html = capture_search(snapshot, args.browser, headless=args.headless)
        products = parse_page(html)
        preview = {
            "source": "amiami", "search_url": SEARCH_URL, "captured_at": stamp.isoformat(),
            "complete_scan": False, "page": 1 if not args.html_file else None,
            "count": len(products), "products": products,
        }
        result = folder / "amiami_preview.json"
        result.write_text(json.dumps(preview, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Extracted {len(products)} cards (diagnostic only).")
        print(f"HTML: {snapshot}\nPreview: {result}")
        print("GoodsRepublic inventory and dashboard were not modified.")
        return 0
    except (ScanError, OSError, KeyboardInterrupt) as exc:
        print(f"AmiAmi probe stopped: {exc or 'Canceled'}", file=sys.stderr)
        print(f"Diagnostic directory: {folder}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

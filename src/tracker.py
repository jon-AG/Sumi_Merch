"""GoodsRepublic Sumi merchandise tracker. Python 3.10+; headless browser for online scans."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urljoin, urlparse

BASE = "https://goodsrepublic.com"
SEARCH_URL = BASE + "/product/text_search.html"
QUERY = "Sakurasawa Sumi"
ROOT = Path(__file__).resolve().parent.parent
VOID = set("area base br col embed hr img input link meta param source track wbr".split())


class ScanError(Exception):
    """An incomplete or untrustworthy scan; do not modify saved inventory."""


@dataclass
class Node:
    tag: str
    attrs: dict = field(default_factory=dict)
    children: list = field(default_factory=list)

    def has_class(self, name):
        return name in (self.attrs.get("class") or "").split()

    def find_all(self, predicate):
        for child in self.children:
            if isinstance(child, Node):
                if predicate(child):
                    yield child
                yield from child.find_all(predicate)

    def find(self, predicate):
        return next(self.find_all(predicate), None)

    def text(self):
        return "".join(child.text() if isinstance(child, Node) else child
                       for child in self.children).strip()


class DOM(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("document")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, dict(attrs))
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1].children.append(Node(tag, dict(attrs)))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def safe_url(value, *, image=False):
    if not value or not value.strip():
        return ""
    try:
        url = urljoin(BASE + "/", value.strip())
        parts = urlparse(url)
        host = parts.hostname or ""
    except ValueError:
        return ""
    if (parts.scheme == "https" and not parts.username and not parts.password
            and (host == "goodsrepublic.com" or (image and host.endswith(".goodsrepublic.com")))):
        return url
    return ""



def thumbnail_url(img):
    if not img:
        return ""
    # Some cards contain a lazy-load placeholder in src and the real image
    # in a separate attribute. Test each candidate independently.
    values = [img.attrs.get(k) for k in
              ("data-src", "data-original", "data-lazy-src", "data-image", "src")]
    for key in ("data-srcset", "srcset"):
        srcset = img.attrs.get(key) or ""
        if srcset and not srcset.lstrip().startswith("data:"):
            values += [part.strip().split()[0] for part in srcset.split(",") if part.strip()]
    for value in values:
        url = safe_url(value, image=True)
        if url and not re.search(r"(?:placeholder|loading|transparent|no[_-]?image|spacer)[._/-]", urlparse(url).path, re.I):
            return url
    return ""


def product_link(card, primary, pid):
    url = safe_url(primary.attrs.get("href")) if primary else ""
    if url:
        return url
    # Alternative link markup is accepted only if the actual product ID
    # appears in an observed, same-site product URL; never guess a URL.
    for anchor in card.find_all(lambda n: n.tag == "a"):
        value = safe_url(anchor.attrs.get("href"))
        if value and "/product/" in urlparse(value).path and re.search(
                rf"(?<!\d){re.escape(pid)}(?!\d)", value):
            return value
    return ""


def product_name(title, img, link):
    values = [title.attrs.get("data-title-default") if title else None,
              title.text() if title else None,
              img.attrs.get("alt") if img else None,
              link.attrs.get("title") if link else None]
    return next((v.strip() for v in values if v and v.strip()), "")


def parse_price(value):
    value = value.strip().replace(",", "").replace("$", "").strip()
    if not re.fullmatch(r"\d+(?:\.\d{1,2})?", value):
        raise ScanError(f"Unrecognized price: {value!r}")
    try:
        return str(Decimal(value).quantize(Decimal("0.01")))
    except InvalidOperation as exc:
        raise ScanError(f"Invalid price: {value!r}") from exc


def parse_page(html, expected_page=None):
    parser = DOM()
    parser.feed(html)
    parser.close()
    root = parser.root

    filter_node = root.find(lambda n: n.tag == "input" and n.attrs.get("id") == "inventory_none_fine")
    if filter_node is None or "checked" not in filter_node.attrs:
        raise ScanError("Could not confirm the site's in-stock search filter.")

    totals = list(root.find_all(lambda n: n.has_class("paginator_items_total_count")))
    values = {int(n.text().replace(",", "")) for n in totals
              if n.text().replace(",", "").isdigit()}
    if len(values) != 1:
        raise ScanError("Could not confirm a consistent result count.")
    total = values.pop()

    pages = []
    current_pages = set()
    for paginator in root.find_all(lambda n: n.has_class("paginator_indexes")):
        for n in paginator.find_all(lambda n: n.has_class("here")):
            if n.text().isdigit():
                current_pages.add(int(n.text()))
        for link in paginator.find_all(lambda n: n.tag == "a"):
            num = link.attrs.get("page_no") or ""
            if num.isdigit():
                pages.append(int(num))
    pages.extend(current_pages)
    declared = re.search(r"paginator\.total_pages\s*=\s*(\d+)\s*;", html)
    if declared:
        pages.append(int(declared.group(1)))

    if not pages:
        # A single-page result can legitimately have no pagination.
        current = 1
        last = 1
    else:
        if len(current_pages) == 1:
            current = next(iter(current_pages))
        elif not current_pages:
            match = re.search(r"paginator\.this_page\s*=\s*(\d+)\s*;", html)
            if not match:
                raise ScanError("Could not identify the current page.")
            current = int(match.group(1))
        else:
            raise ScanError("Conflicting current page numbers.")
        last = max(pages)
    if expected_page is not None and current != expected_page:
        raise ScanError(f"Requested page {expected_page}, but received page {current}.")

    container = root.find(lambda n: n.attrs.get("id") == "product_result_container")
    if container is None:
        raise ScanError("Search results container missing; no inventory changes saved.")
    records = []
    for card in container.find_all(lambda n: n.tag == "li" and bool(n.attrs.get("data-product-id"))):
        pid = card.attrs["data-product-id"]
        link = card.find(lambda n: n.has_class("product_preview_link"))
        img = card.find(lambda n: n.has_class("thumbnail_img"))
        title = card.find(lambda n: n.has_class("thumbnail_info_product_title"))
        price = card.find(lambda n: n.has_class("price_with_unit_offscreen"))
        sold = card.find(lambda n: n.has_class("product_thumbnail_sold_out")) is not None
        used = card.find(lambda n: n.has_class("product_thumbnail_used")) is not None
        restocked = card.find(lambda n: n.has_class("product_thumbnail_restocked")) is not None
        exclusive = card.find(lambda n: n.has_class("thumbnail_exclusive_info")
                              and n.has_class("ribbon_exclusive_item")) is not None
        if not pid.isdigit():
            raise ScanError(f"Invalid product ID: {pid!r}.")
        name = product_name(title, img, link)
        item_url = product_link(card, link, pid)
        image_url = thumbnail_url(img)
        missing = [label for label, value in
                   (("name", name), ("product link", item_url), ("thumbnail", image_url)) if not value]
        if missing:
            print(f"Warning: product {pid} has missing metadata ({', '.join(missing)}); "
                  "tracking its ID and retaining known details.", flush=True)
        # A sold-out item can have no price; retain its previous price if known.
        amount = parse_price(price.text()) if price and price.text() else None
        if amount is None and not sold:
            raise ScanError(f"Price missing for available product {pid}.")
        records.append({
            "id": pid, "name": name, "image": image_url,
            "url": item_url, "price": amount, "condition": "Used" if used else "",
            "sold_out": sold, "site_restocked": restocked, "missing_metadata": missing,
            "exclusive": exclusive,
        })
    if not records and total > 0:
        raise ScanError("Unexpected empty results page.")
    if records and all(not r["name"] and not r["url"] and not r["image"] for r in records):
        raise ScanError("All product details are missing; the website markup may have changed.")
    if len({r["id"] for r in records}) != len(records):
        raise ScanError("Duplicate product IDs on the same page.")
    return {"current": current, "last": last, "total": total, "records": records}


def search_url(page):
    return SEARCH_URL + "?" + urlencode({"q": QUERY, "p": page, "inventory_none": ""})


def verify_search_location(tab, page):
    location = urlparse(tab.url)
    query = parse_qs(location.query, keep_blank_values=True)
    if (location.scheme != "https" or location.hostname != "goodsrepublic.com"
            or location.path != urlparse(SEARCH_URL).path
            or query.get("q") != [QUERY]):
        raise ScanError(f"Unexpected search URL on page {page}; inventory unchanged.")


def browser_page_html(tab, page, folder, timeout_ms=45000, *, visible=False):
    """Navigate the browser tab, save a temporary DOM snapshot, and read it."""
    url = search_url(page)
    print(f"Opening page {page} in browser: {url}", flush=True)
    if visible:
        tab.bring_to_front()
    response = tab.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
    if response is None:
        raise ScanError(f"No navigation response for page {page}.")
    if response.status >= 400:
        raise ScanError(
            f"GoodsRepublic returned HTTP {response.status} on page {page}. "
            "Stopped without retrying or changing inventory."
        )
    verify_search_location(tab, page)
    if visible:
        tab.bring_to_front()
    # Do not automate sign-in, CAPTCHA, or access-denial pages. Only proceed
    # once the site's known result elements are present.
    try:
        tab.locator("#product_result_container").wait_for(state="attached", timeout=15000)
        tab.locator(".paginator_items_total_count").first.wait_for(state="attached", timeout=15000)
    except Exception as exc:
        raise ScanError(
            f"Search results did not appear on page {page}. "
            "The site may have changed or denied access. Inventory unchanged."
        ) from exc
    verify_search_location(tab, page)
    snapshot = folder / f"page_{page:04d}.html"
    snapshot.write_text(tab.content(), encoding="utf-8")
    print(f"Saved temporary HTML: {snapshot.name}", flush=True)
    return snapshot.read_text(encoding="utf-8")


def scan_browser(browser_choice, delay, debug_dir=None, *, visible=False):
    """Use a temporary browser profile; run headlessly unless requested otherwise."""
    try:
        from playwright.sync_api import sync_playwright, Error as PlaywrightError
    except ImportError as exc:
        raise ScanError("Browser support is not installed. Run Setup.bat first.") from exc

    channels = {"auto": ["chrome", "msedge"], "chrome": ["chrome"], "edge": ["msedge"]}
    labels = {"chrome": "Google Chrome", "msedge": "Microsoft Edge"}
    try:
        with sync_playwright() as playwright, tempfile.TemporaryDirectory(prefix="SumiMerchTracker_") as tmp:
            folder = Path(tmp)
            context = None
            failures = []
            for channel in channels[browser_choice]:
                try:
                    display_options = {"no_viewport": True} if visible else {
                        "viewport": {"width": 1280, "height": 900}}
                    context = playwright.chromium.launch_persistent_context(
                        user_data_dir=str(folder / ("profile_" + channel)),
                        channel=channel, headless=not visible, **display_options)
                except PlaywrightError as exc:
                    failures.append(f"{labels[channel]}: {str(exc).splitlines()[0]}")
                    continue
                mode = "a separate browser window" if visible else "headless mode (no browser window)"
                print(f"Opened {labels[channel]} in {mode}.", flush=True)
                break
            if context is None:
                raise ScanError(
                    "Could not launch an installed browser. Install Chrome or Edge "
                    "and run Setup.bat. " + " | ".join(failures)
                )
            try:
                # Navigate the visible startup tab instead of creating an unrelated
                # second browser context that may stay behind the home page.
                tab = context.pages[0] if context.pages else context.new_page()
                if visible:
                    tab.bring_to_front()
                return scan(lambda page: browser_page_html(tab, page, folder, visible=visible),
                            delay, debug_dir=debug_dir)
            finally:
                context.close()
    except PlaywrightError as exc:
        raise ScanError(f"Browser scan stopped: {exc}") from exc


def scan(get_html, delay=2.0, debug_dir=None):
    all_rows = {}
    page = 1
    first = None
    while True:
        html = get_html(page)
        try:
            result = parse_page(html, expected_page=page)
        except ScanError:
            if debug_dir is not None:
                diagnostic = debug_dir / "last_failed_page.html"
                try:
                    diagnostic.write_text(html, encoding="utf-8")
                    print(f"Saved failed search page for diagnosis: {diagnostic}", flush=True)
                except OSError as exc:
                    print(f"Could not save diagnostic HTML: {exc}", flush=True)
            raise
        if first is None:
            first = result
            if first["last"] > 1000:
                raise ScanError("Unexpectedly large page count (more than 1000).")
        elif result["total"] != first["total"] or result["last"] != first["last"]:
            raise ScanError("Results changed while scanning; the previous inventory was preserved.")
        for row in result["records"]:
            if row["id"] in all_rows:
                raise ScanError("Duplicate product across pages; results may have shifted.")
            all_rows[row["id"]] = row
        print(f"Page {page}/{first['last']}: {len(result['records'])} listings ({len(all_rows)}/{first['total']} collected)", flush=True)
        if page >= first["last"]:
            break
        page += 1
        if delay:
            time.sleep(delay)
    if len(all_rows) != first["total"]:
        raise ScanError(f"Expected {first['total']} unique listings, but collected {len(all_rows)}. Inventory unchanged.")
    return all_rows, first["last"]


def empty_db():
    return {"version": 1, "query": QUERY, "last_scan": None, "pages": 0, "products": {}}


def load_db(path):
    if not path.exists():
        return empty_db()
    try:
        db = json.loads(path.read_text(encoding="utf-8"))
        if db.get("version") != 1 or db.get("query") != QUERY or not isinstance(db.get("products"), dict):
            raise ValueError("Unrecognized database or query.")
        return db
    except (ValueError, TypeError, OSError) as exc:
        raise ScanError(f"Cannot read existing products.json; it will not be overwritten: {exc}") from exc


def existing_price_history(item):
    """Copy prior history, or seed an honest baseline from pre-upgrade data."""
    history = item.get("price_history")
    if isinstance(history, list) and history:
        return [dict(point) for point in history]
    previous = item.get("price")
    if previous is None or previous == "":
        return []
    # For older records, last_seen is a verified price observation only if
    # the item was in stock. An older retained sold-out price may be undated.
    date = item.get("last_seen") if item.get("status") == "in_stock" else None
    return [{"price": parse_price(str(previous)), "observed_at": date, "source": "legacy"}]


def record_price(item, amount, stamp):
    """Record the first observed price and each change, never repeats."""
    history = item["price_history"]
    if amount is None:
        return
    value = parse_price(str(amount))
    if not history or parse_price(str(history[-1]["price"])) != value:
        history.append({"price": value, "observed_at": stamp})
    item["price"] = value


def merge_db(db, rows, pages, stamp):
    # Only call after a complete, validated scan.
    products = {pid: dict(item, price_history=existing_price_history(item))
                for pid, item in db["products"].items()}
    for rank, (pid, row) in enumerate(rows.items()):
        old = products.get(pid)
        if row["sold_out"] and not old:
            continue  # Never add a product that has never been available.
        status = "out_of_stock" if row["sold_out"] else "in_stock"
        prior_status = old.get("status") if old else None
        if old is None:
            old = {"id": pid, "first_seen": stamp, "last_restocked": None, "price_history": []}
        item = dict(old)
        item.update({
            "id": pid, "name": row["name"] or old.get("name") or f"Product #{pid}",
            "image": row["image"] or old.get("image") or "",
            "url": row["url"] or old.get("url") or "",
            "missing_metadata": row.get("missing_metadata", []),
            "condition": row["condition"], "status": status,
            "exclusive": row["exclusive"],
            "last_checked": stamp, "rank": rank,
            "stock_reason": "Sold out label" if row["sold_out"] else "Available in search",
        })
        record_price(item, row["price"], stamp)
        if status == "in_stock":
            item["last_seen"] = stamp
            if prior_status == "out_of_stock":
                item["last_restocked"] = stamp
        if status != prior_status:
            item["status_changed"] = stamp
        products[pid] = item

    for pid, item in products.items():
        if pid not in rows:
            if item["status"] != "out_of_stock":
                item["status_changed"] = stamp
            item["status"] = "out_of_stock"
            item["stock_reason"] = "Missing from complete search"
            item["last_checked"] = stamp

    return {"version": 1, "query": QUERY, "last_scan": stamp, "pages": pages, "products": products}


def atomic_write(path, content):
    part = path.with_name(path.name + ".tmp")
    try:
        part.write_text(content, encoding="utf-8")
        os.replace(part, path)
    finally:
        if part.exists():
            part.unlink()


def render(db):
    # Escape closing script tags and HTML delimiters in the embedded data.
    data = json.dumps(db, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    template = (ROOT / "templates" / "dashboard_template.html").read_text(encoding="utf-8")
    return template.replace("__PRODUCT_DATABASE__", data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT,
                        help="Output directory (default: project root, with database in data/).")
    parser.add_argument("--delay", type=float, default=3.0, help="Delay between browser navigations (minimum 2 seconds).")
    parser.add_argument("--browser", choices=["auto", "chrome", "edge"], default="auto",
                        help="Browser for online scans; auto tries installed Chrome then Edge.")
    parser.add_argument("--visible", action="store_true",
                        help="Open a visible browser window instead of the default headless mode.")
    parser.add_argument("--render-only", action="store_true", help="Regenerate HTML from saved data without networking.")
    parser.add_argument("--inspect-html", type=Path, help="Test one saved search page without updating inventory.")
    parser.add_argument("--html-files", type=Path, nargs="+", help="Import a complete set of saved pages, in page order.")
    args = parser.parse_args()
    if args.inspect_html:
        try:
            p = parse_page(args.inspect_html.read_text(encoding="utf-8-sig"))
            print(f"Page {p['current']}/{p['last']}; total {p['total']}; {len(p['records'])} listings; {sum(r['sold_out'] for r in p['records'])} sold out.")
            if p["records"]:
                print(json.dumps(p["records"][0], indent=2, ensure_ascii=False))
            return 0
        except (ScanError, OSError) as exc:
            print(f"Inspection failed: {exc}", file=sys.stderr)
            return 1

    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    # Keep the published dashboard at the repository root. Preserve the flat
    # output layout when using an external --output-dir for isolated scans.
    db_path = output / "data" / "products.json" if output == ROOT else output / "products.json"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    html_path = output / "index.html"
    lock = output / ".update.lock"
    try:
        lock_handle = lock.open("x", encoding="utf-8")
    except FileExistsError:
        print("Another update is running. If none is running, remove .update.lock and retry.", file=sys.stderr)
        return 1
    try:
        lock_handle.write(str(os.getpid()))
        lock_handle.close()
        db = load_db(db_path)
        if args.render_only:
            if not db_path.exists():
                atomic_write(db_path, json.dumps(db, indent=2, ensure_ascii=False))
            atomic_write(html_path, render(db))
            print(f"Dashboard generated: {html_path}")
            return 0
        if args.html_files:
            def local_page(p):
                if p > len(args.html_files):
                    raise ScanError("Not enough saved HTML pages for a complete import.")
                return args.html_files[p - 1].read_text(encoding="utf-8-sig")
            rows, pages = scan(local_page, 0)
            if pages != len(args.html_files):
                raise ScanError("Number of saved HTML files does not match pagination.")
        else:
            print(f"Searching GoodsRepublic: {QUERY}", flush=True)
            rows, pages = scan_browser(args.browser, max(2.0, args.delay), debug_dir=output,
                                       visible=args.visible)
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        updated = merge_db(db, rows, pages, stamp)
        # Generate both output strings before replacing either file.
        html = render(updated)
        atomic_write(db_path, json.dumps(updated, indent=2, ensure_ascii=False))
        atomic_write(html_path, html)
        live = sum(p["status"] == "in_stock" for p in updated["products"].values())
        print(f"Done: {live} in stock, {len(updated['products']) - live} out of stock, {len(updated['products'])} tracked.")
        print(f"Dashboard: {html_path}")
        return 0
    except (ScanError, OSError, KeyboardInterrupt) as exc:
        print(f"Update stopped: {exc or 'Canceled'}", file=sys.stderr)
        return 1
    finally:
        try:
            lock.unlink()
        except OSError:
            pass


if __name__ == "__main__":
    sys.exit(main())

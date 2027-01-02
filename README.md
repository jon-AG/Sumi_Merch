![Sumi](assets/sumi.gif)

<a href="https://jon-ag.github.io/Sumi_Merch/">
  <img src="https://img.shields.io/badge/Click%20Here%20To%20Go%20Shopping!-EBA4BF?style=flat" width="280" alt="Click Here To Go Shopping!">
</a>

# Sumi Merch Tracker

Hello! Welcome to my little merchandise tracker!

An automated merchandise tracker for Sakurasawa Sumi that monitors
for new listings, price changes, restocks, and availability.

## Live Dashboard
Automatically updated every day at 12:00 PM JST
(7:00 PM PST / 8:00 PM PDT on the previous day).

## Features

- Automatic merchandise discovery
- Dynamic pagination
- In-stock and out-of-stock tracking
- Exclusive merchandise labels in gallery, table, and CSV export
- Price change history
- Price drop and increase indicators
- Interactive HTML dashboard
- Gallery and table views
- Search, sorting, and filtering
- CSV export
- Headless and visible browser modes
- Persistent inventory history
- Automated daily scans through GitHub Actions
- Automatic website deployment through GitHub Pages

## GitHub Actions & Pages

Sumi Bot checks for merchandise automatically, so you don't need to
leave your computer running!

The workflow is triggered:

- Every day at 12:00 PM JST
- When changes are pushed to the main branch
- Manually through the GitHub Actions tab

The workflow contains two jobs:

### Build

1. Initialize a Windows runner.
2. Install Python, Playwright, and timezone dependencies.
3. Scan GoodsRepublic for merchandise.
4. Update inventory and price history.
5. Generate the HTML dashboard.
6. Commit and push the updated files.
7. Prepare and upload the website artifact.

### Deploy

1. Wait for the build job to complete successfully.
2. Configure GitHub Pages.
3. Deploy the uploaded website artifact.

Concurrent workflow execution is restricted to prevent overlapping
inventory updates and deployments.

Automated commits display their timestamps in Pacific Time (PST/PDT).

## Local Requirements

Running the tracker locally is optional.

- Python 3.10 or newer
- Google Chrome or Microsoft Edge
- Internet connection
- Playwright (installed automatically by Setup.bat)

## Quick Start — Windows

1. Clone or download this repository.
2. Install [Python](https://www.python.org/downloads/) if needed.
3. Run `Setup.bat` to install dependencies and prepare the dashboard.
4. Run `Update.bat` to scan for merchandise.
5. Open `index.html` to view the dashboard.

The dashboard automatically opens after a successful scan.

If you'd like to watch the browser during a scan, run
`Update-Visible.bat` instead.

## Project Structure

| File | Description |
| --- | --- |
| `src/tracker.py` | Browser automation, HTML parsing, and inventory management |
| `src/__init__.py` | Python package marker |
| `templates/dashboard_template.html` | Dashboard layout and functionality |
| `data/products.json` | Persistent merchandise database |
| `index.html` | Generated interactive dashboard |
| `.github/workflows/main.yml` | Automated scans and website deployment |
| `assets/` | Project images and GIFs |
| `Setup.bat` | Dependency installation and initial setup |
| `Update.bat` | Headless merchandise scan |
| `Update-Visible.bat` | Merchandise scan with a visible browser |

## How It Works

The tracker uses Playwright to navigate GoodsRepublic through Chrome or
Edge.

1. Load the previously saved merchandise database.
2. Open a temporary browser session.
3. Retrieve and parse the first search results page.
4. Dynamically determine the total number of results and pages.
5. Navigate through all remaining pages.
6. Validate the collected inventory.
7. Compare new results against the saved database.
8. Update merchandise availability and price history.
9. Generate the updated HTML dashboard.

Temporary browser profiles and HTML snapshots are cleaned up
automatically after a normal scan.

## Merchandise Tracking

Each product is tracked using its unique GoodsRepublic product ID.

The database records:

- Product ID
- Product name
- Thumbnail URL
- Product link
- Latest known USD price
- Condition
- Exclusive label (when observed in a scan)
- First-seen date
- Last in-stock date
- Restock date
- Availability status
- Price history

The **Exclusive only** checkbox can be combined with stock, price, text search,
and sorting filters. Only products with a confirmed Exclusive label match it.

Exclusive is independent of stock status. Existing products receive their
exclusive status when next observed; missing items retain their last observed label.

First seen refers to when the tracker first discovered an item,
not when GoodsRepublic originally listed it.

## Price History

I keep track of previous prices too, so we can see if something goes
on sale!

- A red downward arrow indicates the most recent price drop.
- A blue upward arrow indicates the most recent price increase.
- Unchanged prices do not create duplicate history entries.
- Price history dropdowns appear only when multiple prices are recorded.
- Previous prices are preserved when prices increase or decrease again.

Users can filter the dashboard by:

- Last price change: drop (includes earlier scans)
- Last price change: increase (includes earlier scans)

The last-price-change filters use the same most recent recorded change as
the red and blue price indicators. Items with no recorded change are excluded.
These price filters include any stock status.

Price changes that occurred before tracking began cannot be recovered.

## Inventory Safety

Inventory updates are only applied after a complete and validated scan.

The tracker checks for:

- Missing or incomplete pages
- Duplicate product IDs
- Unexpected pagination changes
- Incorrect result counts
- Invalid product data
- HTTP errors and access restrictions

If a scan fails, the previous inventory is preserved.

Previously tracked products that disappear from the complete search
results are marked as presumed out of stock rather than deleted.

Restocked products retain their original first-seen dates and
price history.

## Browser Behavior

Headless mode is enabled by default.

The tracker runs Chrome or Edge using a separate temporary browser
session without accessing existing browser profiles, cookies, or open tabs.

The default delay between page navigations is three seconds, with a
minimum of two seconds.

If GoodsRepublic denies access or returns an error, the tracker stops
without attempting to bypass access restrictions.

If HTML parsing fails, `last_failed_page.html` is retained for
troubleshooting.

## Optional Commands

Run these commands from the project directory.

### Standard headless scan

```bash
python -m src.tracker
```

### Visible browser scan

```bash
python -m src.tracker --visible
```

### Select Chrome

```bash
python -m src.tracker --browser chrome
```

### Select Edge

```bash
python -m src.tracker --browser edge
```

### Increase navigation delay

```bash
python -m src.tracker --delay 5
```

### Regenerate dashboard without scanning

```bash
python -m src.tracker --render-only
```

### Inspect a saved HTML page

```bash
python -m src.tracker --inspect-html "page1.html"
```

### Import previously saved HTML pages

```bash
python -m src.tracker --html-files "page1.html" "page2.html"
```

### Use an isolated output directory

```bash
python -m src.tracker --output-dir "test-output" --render-only
```

The normal database lives at `data/products.json`. An external output directory
keeps its own `products.json` and `index.html` directly inside that directory.

## 📖 Data Persistence — No Forgetting!

`data/products.json` stores the merchandise database and tracking history.

GitHub Actions automatically commits the updated database and dashboard
after successful scans, allowing future scans to retain previous data.

Please don't delete `data/products.json` unless you intend to reset all
tracking data.

Backing up this file is recommended before upgrading or modifying the
tracker.

## Testing and Limitations

- Pagination, inventory validation, price history, and temporary file
  cleanup have been tested using simulated browser pages.
- GitHub Actions inventory updates and GitHub Pages deployment have
  been successfully tested.
- Live website changes or access restrictions may affect scanning.
- Scheduled runs may be delayed depending on GitHub Actions availability.
- Product images are loaded from GoodsRepublic and may become unavailable
  if the original images are removed.

## AmiAmi Diagnostic Scan (Development)

AmiAmi is being tested separately from the live GoodsRepublic tracker. From
the project directory, run:

```bash
python -m src.scrapers.amiami
```

The scanner opens the Sumi search in installed Chrome (visible by default),
using a temporary profile, and follows AmiAmi's `pagecnt` parameter for each
additional page. It verifies the search phrase, selected availability filters,
current page number, contiguous result ranges, consistent totals, and unique
product codes. It saves the rendered pages and a JSON preview under a new
timestamped folder in `diagnostics/amiami/`. Only a fully validated search is
marked `complete_scan: true`. An unrecognized empty-result layout stops safely.

For a broader diagnostic test only:

```bash
python -m src.scrapers.amiami --query "rent a girlfriend"
```

To inspect one saved HTML page or validate multiple saved pages in order:

```bash
python -m src.scrapers.amiami --html-file "path/to/search_page.html"
python -m src.scrapers.amiami --html-files "page1.html" "page2.html"
```

Use `--headless` for headless mode or `--browser edge` for installed Edge.
The diagnostic never updates the main merchandise database or dashboard.
Live multi-page navigation requires testing.

## Future Development

- Additional merchandise websites
- Combined multi-store dashboard
- Filtering by source website
- Cross-store price comparisons

---

Thank you for visiting!
— Sumi ♡

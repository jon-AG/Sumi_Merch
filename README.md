![Sumi](assets/sumi.gif)
# Sumi Merch Tracker

An automated merchandise tracker for Sakurasawa Sumi that monitors
GoodsRepublic for new listings, price changes, restocks, and availability.

## Features

- Automatic merchandise discovery
- Dynamic pagination
- In-stock and out-of-stock tracking
- Price change history
- Price drop and increase indicators
- Interactive HTML dashboard
- Gallery and table views
- Search, sorting, and filtering
- CSV export
- Headless and visible browser modes
- Persistent inventory history

## Requirements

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

To watch the browser during a scan, run `Update-Visible.bat` instead.

## Project Structure

| File | Description |
| --- | --- |
| `tracker.py` | Browser automation, HTML parsing, and inventory management |
| `dashboard_template.html` | Dashboard layout and functionality |
| `products.json` | Persistent merchandise database |
| `index.html` | Generated interactive dashboard |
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

Temporary browser profiles and HTML snapshots are cleaned up automatically
after a normal scan.

## Merchandise Tracking

Each product is tracked using its unique GoodsRepublic product ID.

The database records:

- Product ID
- Product name
- Thumbnail URL
- Product link
- Latest known USD price
- Condition
- First-seen date
- Last in-stock date
- Restock date
- Availability status
- Price history

First seen refers to when the tracker first discovered an item, not when
GoodsRepublic originally listed it.

## Price History

The tracker records the initial observed price and every subsequent price
change detected during a successful scan.

- A red downward arrow indicates the most recent price drop.
- A blue upward arrow indicates the most recent price increase.
- Unchanged prices do not create duplicate history entries.
- Price history dropdowns appear only when multiple prices are recorded.
- Previous prices are preserved when prices increase or decrease again.

Users can filter the dashboard by:

- Price changed this scan
- Price dropped this scan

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

Restocked products retain their original first-seen dates and price history.

## Browser Behavior

Headless mode is enabled by default.

The tracker runs Chrome or Edge using a separate temporary browser session
without accessing existing browser profiles, cookies, or open tabs.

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
python tracker.py
```

### Visible browser scan

```bash
python tracker.py --visible
```

### Select Chrome

```bash
python tracker.py --browser chrome
```

### Select Edge

```bash
python tracker.py --browser edge
```

### Increase navigation delay

```bash
python tracker.py --delay 5
```

### Regenerate dashboard without scanning

```bash
python tracker.py --render-only
```

### Inspect a saved HTML page

```bash
python tracker.py --inspect-html "page1.html"
```

### Import previously saved HTML pages

```bash
python tracker.py --html-files "page1.html" "page2.html"
```

## Data Persistence

`products.json` stores the merchandise database and tracking history.

Do not delete this file unless you intend to reset all tracking data.

Backing up this file is recommended before upgrading or modifying the
tracker.

## Testing and Limitations

Pagination, inventory validation, price history, and temporary file
cleanup have been tested using simulated browser pages.

Live website changes or access restrictions may affect scanning.

Product images are loaded from GoodsRepublic and may become unavailable
if the original images are removed.

## Future Development

- GitHub Actions automation
- GitHub Pages dashboard hosting
- Additional merchandise websites
- Combined multi-store dashboard
- Filtering by source website
- Cross-store price comparisons

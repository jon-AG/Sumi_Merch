# Sumi\_Merch

**Checks for New Sumi Merch!**



SUMI MERCH TRACKER — Windows



QUICK START

1\. Extract this ZIP into a normal folder. Do not run files from inside the ZIP.

2\. Install Python 3.10+ from https://www.python.org/downloads/ if needed.

&#x20;  Have Google Chrome or Microsoft Edge installed.

3\. Double-click Setup.bat once. This installs Playwright (internet required)

&#x20;  and prepares the dashboard. No separate browser download is needed.

4\. Double-click Update.bat whenever you want a fresh scan.

&#x20;  Chrome (or Edge if Chrome cannot launch) runs headlessly, without opening

&#x20;  a visible browser window. The tracker navigates each page in order, saves

&#x20;  each page's rendered HTML temporarily, and parses that local copy.

&#x20;  After a successful scan, index.html opens in your default browser.

&#x20;  To watch the browser during a scan, run Update-Visible.bat instead.

5\. To view the last scan without visiting the shop, open index.html.



UPGRADING FROM THE OLD TRACKER

This ZIP contains only program files: products.json and index.html are

not bundled, so you can extract over your existing SumiMerchTracker folder

without overwriting inventory history. Back up products.json first and run

Update.bat (or Setup.bat if browser support has not been installed). On a

fresh installation, Setup.bat creates the initial database and dashboard.



BROWSER BEHAVIOR

\- The tracker no longer uses Python HTTP requests to fetch search pages.

\- Incomplete thumbnail, product name, or product link metadata no longer

&#x20; stops an otherwise valid product listing. Known details are preserved

&#x20; (or shown as unavailable), with a warning on the listing. The full result

&#x20; count, IDs, inventory filter, page numbers and price checks still apply.

\- It runs your installed Chrome or Edge in a separate headless browser

&#x20; session by default, without taking over your existing tabs, profile, or

&#x20; cookies. Update-Visible.bat selects the optional visible browser mode.

\- Each page is saved temporarily as page\_0001.html, page\_0002.html, etc.

&#x20; in the Windows temporary folder. The files and their directory are

&#x20; removed automatically after a normal scan, error, or Ctrl+C cancellation.

&#x20; If a page cannot be parsed, last\_failed\_page.html is kept separately for

&#x20; troubleshooting. It can be deleted afterward.

&#x20; A forced process termination may leave temporary files behind.

\- It waits at least two seconds between page navigations (three by default).

\- A website may still block automated browser visits, including headless

&#x20; visits. The tracker stops on

&#x20; HTTP errors (including 403/429), missing result markup, unexpected

&#x20; redirects, or invalid pages. It does not retry or solve access challenges.

\- No credentials or existing browser profile access is needed.



WHAT IT TRACKS

\- Each distinct product ID, full name, thumbnail URL, latest known USD price,

&#x20; first-seen date, last-seen-in-stock date, status, and linked product page.

\- Price history stores the initial observed price and subsequent changes

&#x20; with the successful scan timestamp. Unchanged prices are not duplicated.

&#x20; A red down arrow indicates the most recent drop; a blue up arrow indicates

&#x20; the most recent increase. The indicator stays until the next change and

&#x20; its tooltip shows the date.

\- The Price history dropdown appears only when an item has multiple saved

&#x20; price points, in both gallery and table views. Every increase and decrease

&#x20; remains in the history. Filter Price changed this scan or Price dropped

&#x20; this scan to see recent changes.

\- On upgrading, the previous saved price becomes the baseline on the next

&#x20; successful scan. The tracker cannot recover earlier unrecorded changes.

&#x20; A retained sold-out price has no reliable observation date, so its

&#x20; legacy baseline is marked date unknown.

\- The gallery defaults to available listings. Switch to All tracked or Out

&#x20; of stock to see older unavailable listings, or filter New / Restocked.

\- Dates use your browser's time zone. First seen means first discovered by

&#x20; this tracker, not the date GoodsRepublic originally listed the product.

\- Images use the shop's thumbnail URLs and load in your browser as needed;

&#x20; images require internet access and may disappear if the shop removes them.



INVENTORY SAFETY

The tracker detects the page count at every scan, uses the site's in-stock

filter, and checks each listing for the sold-out HTML label. New sold-out

listings are excluded. Previously available listings remain in the database

if they sell out or go missing from the full result set. A missing search

result is treated as presumed out of stock, not proof that it is unavailable.

Restocked products keep their original first-seen date.



No inventory changes are committed unless the scan is complete, each page

is distinct, and the number of unique listings matches the site result count.

The prior inventory remains if any page is incomplete, blocked, duplicated,

or has unexpected markup.



FILES

tracker.py              Browser scanner and database updater

dashboard\_template.html Dashboard layout (source)

products.json           Persistent inventory, generated by the tracker

index.html              Self-contained dashboard, generated by the tracker

Setup.bat               Installs browser support and checks Python

Update.bat              Headless browser scan and open dashboard

Update-Visible.bat      Visible browser scan and open dashboard



OPTIONAL COMMANDS (Command Prompt, from this folder)

py -3 tracker.py --visible

py -3 tracker.py --browser chrome

py -3 tracker.py --browser edge

py -3 tracker.py --delay 5

py -3 tracker.py --render-only

py -3 tracker.py --inspect-html "page1.html"

py -3 tracker.py --html-files "page1.html" "page2.html" ... (all pages in order)



TESTING

The previous HTML parser and inventory validation are retained. Browser capture logic,

temporary-file cleanup, and complete scan validation were exercised against

mock browser pages. Actual browser launch, Windows behavior, and a live

GoodsRepublic scan have not been verified here.




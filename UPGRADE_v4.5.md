# FinSight v4.5 — Live company search

Copy the contents of this ZIP into your existing GitHub Desktop repository and replace matching files. Preserve `.git`. Commit and push, then deploy the latest commit on Render. The existing Render start command and GitHub Pages settings do not change. No Streamlit or new account is required.

## Search
Type at least two characters of a company name or ticker. The frontend debounces requests and cancels obsolete searches. `/api/search?q=...` queries Yahoo Finance via `yfinance.Search`; results show company name, ticker and exchange. The target and optional comma-separated peer input support suggestions. Selecting a new target clears preset peers to avoid irrelevant comparisons. Select a matching listing or type a ticker directly.

## Data recovery
The previous legacy API is still the primary source. Missing annual fields can trigger a dynamically fetched Yahoo statement page for that same ticker, with explicit currency, unit scale and annual period checks. No company-specific financial values or manually maintained filing anchors are used. Partial data remains partial; unverified currency groups are excluded. The new parser supports conventional tables and financial row grids; Yahoo can change or block those pages. Its live compatibility has not been verified.

## Deployment verification
- https://finsight-equity-terminal.onrender.com/api/health should show version 4.5.
- https://finsight-equity-terminal.onrender.com/api/search?q=Asian%20Paints should return results if Yahoo is available.
- Refresh GitHub Pages with Ctrl+F5. Search Asian Paints and choose NSE or BSE. Try the target without peers first.
- `python check_live.py` generates `finsight_live_check.json` if any data remains unavailable.

## Checks performed
66 network-free automated tests passed. Chromium inline UI test with mocked lookup responses verified dropdown, keyboard selection, peer selection and ticker submission. Live Yahoo/Render requests and normal browser navigation were blocked in the build environment, so Asian Paints recovery in production is not confirmed. Yahoo data coverage and terms apply; confirm public redistribution permission before making financial datasets publicly available.

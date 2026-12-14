# FinSight 4.1 — Yahoo metadata repair

Copy these files into the root of the existing Git repository, preserving `.git` and all other project files. Commit and push. Render must redeploy the latest commit. If automatic deployment is disabled, use Manual Deploy > Deploy latest commit.

Verify `https://finsight-equity-terminal.onrender.com/api/health` returns version `4.1` before retrying the existing GitHub Pages dashboard. No URL or frontend configuration changes are needed.

The previous adapter required both `Ticker.info.currency` and `Ticker.info.financialCurrency`. The new adapter separately resolves the listing currency from Yahoo quote/history/fast_info metadata and reporting currency from Yahoo financial metadata or dated annual statement currency codes. It rejects conflicting or unavailable reporting currencies instead of assuming the currency of the exchange. The annual fallback uses an internal yfinance transport method and may need adjustment if Yahoo changes its API. Historical shares and locally benchmarked beta (when supported) are fallbacks, with provenance exported in the Inputs sheet. Beta fallback requires at least 52 aligned weekly returns.

Validation: 39 automated tests passed against the existing project with mocked upstream data. Actual Yahoo/Render connectivity was not accessible from the build environment. No synthetic financial values are used at runtime. Yahoo Finance is unofficial through yfinance; public redistribution and usage terms should be checked before public distribution.

# FinSight | Equity Terminal 4.0

**Custom financial research workstation — HTML, CSS, JavaScript and FastAPI. No Streamlit.**

A responsive, dark institutional-style research dashboard with ticker search, daily historical prices, company financials, FCFF discounted cash flow, WACC and terminal-growth sensitivity, scenarios, reverse DCF, peer multiples, and Excel research reports. No fictional company is shipped in the application. Test fixtures are confined to `tests/`.

## Deployment: keep your current GitHub Pages URL

GitHub Pages serves the custom dashboard; the Python API retrieves Yahoo Finance data. Both can live in one GitHub repository. Render also serves the same dashboard at its own URL if you want to skip GitHub Pages.

1. Back up your current repository. In GitHub Desktop choose Repository > Show in Explorer. Replace the old project files with the contents of this ZIP, preserving the hidden `.git` directory. Remove old `app.py`, `.streamlit/`, `app-url.js`, `docs/app-url.js`, `docs/sample.js` and obsolete demo outputs if present. Do not delete `.git`. Commit and push to `main`.
2. Visit https://dashboard.render.com/ and connect GitHub. Create a **Web Service** from `NayanGrover/finsight-equity-terminal` (or import the included `render.yaml` as a Blueprint). Choose the Free instance, Python runtime, main branch, and the repository root. Build command: `pip install -r requirements.txt`. Start command: `uvicorn server:app --host 0.0.0.0 --port $PORT`. Set environment variable `PYTHON_VERSION=3.12.10`. Health check path: `/api/health`.
3. Once the Render service is deployed, open its actual HTTPS URL and test `/api/health`. Open the root URL to see the custom dashboard, and try `ASIANPAINT.NS` or another primary listing. Yahoo Finance may block cloud requests, rate-limit requests or omit required data; check the service logs for upstream failures.
4. In your local repository open **`docs/config.js`**. Set `window.FINSIGHT_API_BASE = "https://YOUR-ACTUAL-SERVICE.onrender.com";` (replace the example with the actual URL, without a trailing slash). Commit and push. This is the only API URL config file.
5. GitHub Pages settings can remain `main / (root)` or `main /docs`; both entry points load the same assets and configuration. Your existing URL `https://nayangrover.github.io/finsight-equity-terminal/` is the dashboard, not a redirect or Streamlit embed. If you fork or change GitHub usernames, update the CORS origin in `server.py`.

Render's free service may sleep after 15 minutes idle. Initial requests can take longer while it wakes; free usage limits and upstream data access apply. The full service is not deployed by this ZIP. No API keys are required by this implementation, and no secret belongs in client JS.

## Local run (Windows)

Double-click `run_windows.bat` or run the following in PowerShell from the project directory:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn server:app --host 127.0.0.1 --port 8000
```

Then open http://127.0.0.1:8000/ in a browser. The local and Render dashboards use a same-origin API, regardless of the GitHub Pages API URL.

## Research methodology

- Yahoo Finance via yfinance: latest available unadjusted daily close for the reference price, adjusted price series for charts, latest shared annual statement date, shares outstanding and beta.
- International primary listings: e.g. ASIANPAINT.NS (INR), AAPL (USD), SHEL.L (GBP), SAP.DE (EUR), 7203.T (JPY). Availability is provider-dependent. Known pence/cents quote conventions are normalized to major currency units. Financial statements in different reporting currencies are converted at a dated Yahoo FX rate; no invented FX rate is substituted. Peer market caps and EV are displayed in their own currencies; medians are dimensionless.
- FCFF proxy = EBIT × (1 − tax) + D&A − capex + cash-flow working-capital contribution. Five-year forecast and Gordon-growth terminal value. CAPM and WACC use editable analyst assumptions, which are illustrative and **not** automatically calibrated to the selected country's market rates. Reconcile all data against filings before relying on it.
- At least two valid peers per multiple; invalid or unavailable peers are reported and omitted. Banks/financial institutions, known depositary receipts and non-equities are not supported. Missing required data or nonpositive base FCFF blocks the DCF rather than fabricating a value. Unverified Yahoo classifications and cross-listing share bases may still need manual checks.
- Browser valuations respond instantly to assumptions. Excel exports use the same source snapshot cached for 15 minutes; reload if it expires. The workbook is a research snapshot, not a standalone formula-driven valuation model.
- Data is retrieved on request (or from a short-lived in-memory cache), not a streaming exchange feed. Yahoo Finance is an unofficial data source for yfinance; check Yahoo's terms and data redistribution rights before public or commercial use. No guaranteed availability.

## Tests

```bash
python -m pytest tests -q
```

31 checks passed in the build environment, covering valuation, mocked Yahoo data, currency normalization/translation, API, Excel reports, and browser/Python numerical parity (Node required for parity). A separate Chromium test with injected mock responses verified navigation, sliders, currency formatting, download behavior, mobile width and failed-load handling. Actual Yahoo network access and deployed Render/GitHub Pages were not verified. No sample-company numbers are presented on the deployed dashboard.

**Educational portfolio project, not investment advice.**

# FinSight Analytics | Equity Terminal

**Project 01 · Fundamental valuation workstation**

![Equity Terminal browser dashboard](docs/preview.png)

![DCF and sensitivity workspace](docs/valuation-preview.png)

## Publish the browser demo on GitHub Pages

1. Create a public GitHub repository (suggested name `finsight-equity-terminal`).
2. Upload the contents of this project folder, including `docs/`, `.github/` and `.streamlit/`, to `main`.
3. In Settings → Pages → Build and deployment, choose Deploy from a branch, `main`, and `/docs`; save.
4. Open the published Pages URL shown by GitHub.

The static demo runs without Python, credentials, CDN packages or a live data feed. Seven model sliders recalculate DCF, scenarios, sensitivity and reverse DCF. Navigation, chart periods and JSON download work in the browser. The demo is explicitly fictional; live data and Excel exports require the Streamlit app. For local preview open `docs/index.html` or run `python -m http.server 8000 --directory docs`.

## Full Python deployment

Connect your repository to [Streamlit Community Cloud](https://share.streamlit.io/), select `main` and entry point `app.py`. The live data adapter requires internet access; use offline mode as the first check.

## Browser validation

`node tests/browser_engine.test.js` runs eight numerical assertions. The browser UI was smoke-tested in Chromium with locally inlined assets: initial render, navigation, sliders, reset, invalid-input guard, JSON export, chart periods and mobile horizontal width. Direct local URL navigation was blocked in the build environment, so deployed hosting has not been verified. GitHub Actions configuration runs the Python tests, offline CLI and JavaScript checks on pushes and pull requests; the workflow has not yet run on GitHub.


A reproducible Python research workflow for fundamental valuation. Inspired by *3 Finance Projects for Your Resume: Complete Build Guide*, pp. 4–14. Educational, not investment advice.

## Quick start (Windows)

Extract the ZIP into a folder. Install Python 3.10–3.12 if necessary. Double-click `run_windows.bat`. It creates an isolated environment, installs dependencies and opens the Streamlit application. Alternatively, in PowerShell from the extracted folder:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Start with Offline demonstration; the sample is fictional. For live analysis select Live Yahoo Finance, enter WMT and COST,TGT,KR,BJ (illustrative retail peer universe), click Load research universe and set dated assumptions. Verify the company financials against filings before publication. Never mix the synthetic company or peers with live data. The live target is limited to USD-denominated US companies; banks, insurers and companies with negative base FCFF are not supported. Peers must share the target currency. Peer selection is the analyst's responsibility.

## Command-line mode

```powershell
.\.venv\Scripts\python.exe terminal.py --offline
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe terminal.py --ticker WMT --peers COST TGT KR BJ --rf 0.043 --erp 0.05 --tax 0.21 --kd 0.055 --terminal-growth 0.025 --growth 0.08 0.07 0.06 0.05 0.04 --sources "Illustrative inputs; replace with dated sources"
```

The command's numerical assumptions are examples, not current market observations. Update them before using live data. Offline outputs are bundled in `outputs/offline/`. Live output will be written to `outputs/<TICKER>/` only after a successful run. The workbook is a formatted analysis snapshot, not a spreadsheet-native recalculating model: regenerate it in Python after changing assumptions.

## Architecture and analytical design

- `valuation.py`: CAPM, WACC, five-year DCF, terminal-value share, sensitivity, peer median valuation, financial ratios, bear/base/bull, and reverse DCF.
- `data.py`: Yahoo adapter and separately labelled reproducible fictional data; missing required rows, mismatched currencies and invalid peer universes cause explicit errors.
- `reports.py`: chart rendering, Markdown tear sheet and ten-sheet Excel report.
- `terminal.py`: CLI, output generation.
- `app.py`: Streamlit UI with assumption inputs, tables, charts and downloads.
- `tests/`: numerical and export tests.

Valuation is an enterprise FCFF model: FCFF = CFO − absolute capex + after-tax interest expense (a US GAAP approximation, not a general definition of FCFF). Interest expense is not necessarily equal to cash interest paid; verify classification and normalise nonrecurring operating/working-capital items. The synthetic sample uses the guide's base cash flow directly as an assumed FCFF. WACC uses current equity market cap and book debt as a proxy for market debt. Net debt = debt − cash equivalents; other nonoperating assets, minority interests, pensions and lease treatment require analyst adjustments. Historical chart uses adjusted prices and the current valuation reference uses unadjusted close. The Yahoo annual statement period is the most recent common available period, not TTM. No automatic stale-price or peer-period alignment check is implemented: review the recorded dates.

Bear/base/bull shifts the five forecast growth inputs by −3/0/+3 percentage points with WACC and terminal growth fixed. This is an illustrative stress, not a statistical confidence interval. Reverse DCF solves for a constant five-year FCFF growth rate holding WACC and terminal growth fixed. Sensitivity uses ±1 percentage point WACC and ±0.5 point terminal growth in five increments, blanks invalid cells. Nonpositive multiple denominators are excluded, and each peer's source and dates are recorded.

## Market input sourcing checklist

Before making a public case study, replace the illustrative rates and fill the sources/date field with actual sources. Start with:
- US 10-year Treasury yield: https://fred.stlouisfed.org/series/DGS10
- Equity risk premium and industry checks: https://pages.stern.nyu.edu/~adamodar/New_Home_Page/data.html
- SEC annual filings: https://www.sec.gov/edgar/search/
- Yahoo financials: the source URL recorded for each company.

Tax, cost of debt, growth and normalised FCFF require company-specific judgment. Confirm shares, cash, debt, and price dates. Market input sourcing is manual by design. This is not a point-in-time historical research database.

## Verification status

17 automated checks passed in the build environment. The CLI generated the offline Excel file, charts and research summary. The fictional sample reproduces the source guide's $86.12 DCF value (reference price $47.55). This is not evidence of investment returns or an actual stock's valuation. Streamlit and yfinance were unavailable in the build environment: the UI was syntax-checked only and live network behaviour has not been verified. The first local live run may require field mapping updates. The included dependency ranges are not a fully locked environment.

## Free hosting (optional)

Push this project (without `.venv/` or private data) to a GitHub repository and connect it to Streamlit Community Cloud. Choose `app.py` as the entry point. The dashboard is designed for that workflow, but deployment has not been tested; Yahoo may limit requests from shared hosting.

## Resume wording (after you verify your real-company run)

Built a Python equity research terminal integrating DCF, CAPM/WACC, peer-multiple valuation, reverse DCF and scenario/sensitivity analysis, with an interactive Streamlit dashboard and automated Excel reporting; validated the calculation and reporting engine using 17 automated tests. Add your real company case study and quantified results only after validation. Do not present demo values as actual market evidence.

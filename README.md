# FinSight | Equity Terminal

**Global equity research workspace · Live Yahoo Finance · Python / Streamlit**

FinSight retrieves actual listed-company market prices and financial statements, builds a five-year FCFF DCF, compares peer multiples, and exports a research snapshot. There is no fictional company, offline demo or fallback to invented data in the application. Network-free fixtures exist only in automated tests.

## Deploy the live dashboard

1. Put the contents of this repository in a public GitHub repository (not the ZIP itself).
2. Visit [Streamlit Community Cloud](https://share.streamlit.io/), sign in with GitHub and create an app.
3. Select your repository and branch (`main`), set the main file to `app.py`, and select Python 3.12 if offered. Deploy.
4. Open the resulting `*.streamlit.app` address. Select a research universe, or enter your own ticker, and click **Load research universe**.

GitHub Pages cannot execute Python. The included `index.html` and `docs/index.html` are static landing pages, not financial dashboards. To connect them to your deployed app, edit `app-url.js` in the selected publishing folder and set `window.FINSIGHT_APP_URL` to your actual Streamlit URL. Commit and push. In Settings → Pages, choose main / root or main / docs. Alternatively, share the Streamlit link directly.

### Updating an older FinSight repository

In GitHub Desktop select Repository → Show in Explorer. Keep the hidden `.git` directory, but remove old `docs`, `outputs`, `tests`, and any previous static demonstration HTML/JS assets. Extract this archive's contents into the repository root, replacing matching files. Commit all deletions and changes, then Push origin. Existing Streamlit deployments should rebuild after the push. Do not preserve old sample screenshots or reports in the deployed website.

## Local development (Windows)

Double-click `run_windows.bat`, or run:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

CLI example (assumptions are illustrative, not verified market inputs):

```powershell
python terminal.py --ticker ASIANPAINT.NS --peers BERGEPAINT.NS INDIGOPNTS.NS KANSAINER.NS --rf .065 --erp .05 --tax .25 --kd .08 --terminal-growth .04
```

## Research capabilities

- Yahoo Finance via `yfinance`: five-year adjusted history, latest available unadjusted daily close, annual income statement, balance sheet and cash flow statement, shares outstanding and beta.
- International ticker support: e.g. `ASIANPAINT.NS`, `MARUTI.NS`, `AAPL`, `MSFT`, `7203.T`, `SAP.DE`, `SHEL.L`. Availability and peer suitability must be confirmed at runtime.
- CAPM/WACC, five-year FCFF DCF, terminal-value concentration, 5×5 sensitivity, bear/base/bull paths, bounded reverse DCF and median P/E, EV/EBITDA and EV/Sales.
- Downloadable Excel analysis snapshot and Markdown research summary. Excel is not a standalone formula model.

## Currency methodology

The model uses the security's **major listing currency**, read from Yahoo, rather than hard-coding USD. All price and financial inputs are normalized before valuation. If the quote uses pence (`GBp`/`GBX`), prices are divided by 100 and shown in GBP. If reporting currency differs from the normalized listing currency, financial amounts are translated using the latest available Yahoo FX daily close at or before the reference price date, within ten days. This is a valuation-date translation approximation, not an accounting translation of historical flows. FX rate, date and source are recorded; missing FX data blocks the affected company. Each peer's multiples are computed in its own consistent currency, with at least two valid peers per multiple. No cross-currency market caps are aggregated. Use primary listings; ADRs and nonstandard share classes require additional reconciliation.

## Methodology and limitations

FCFF proxy = operating income × (1 − tax) + D&A − capex + cash-flow statement change in working capital (cash contribution sign). It avoids assuming that interest paid is classified in operating cash flow internationally. Verify the statement line definitions, one-off adjustments, capex and cash balances against filings. Nonpositive starting FCFF and invalid WACC/terminal growth block the DCF. Financial companies require a different model. Annual data may be stale and prices are daily closes, not streaming quotes. Assumption presets are illustrative only; choose currency-consistent risk-free rates, equity risk premiums, debt costs and terminal growth and record sources/dates. Yahoo may throttle requests or omit statement rows. Missing target data produces an explicit error; missing peers are excluded and disclosed. No fake data is substituted. Yahoo Finance is a third-party source; review its terms before public redistribution or commercial use.

## Verification

`python -m pytest tests -q` runs valuation and mocked Yahoo adapter tests, including INR/USD/GBP, pence normalization, FX translation, missing peers, missing target data and no-peer behavior. Live Yahoo requests and the Streamlit runtime are not verified in the build environment; validate them on deployment. GitHub Actions runs the network-free tests on pushes and PRs.

Educational project; not investment advice. Model outputs are not recommendations.

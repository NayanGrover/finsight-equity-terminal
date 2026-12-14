# FinSight Equity Terminal 4.6 — adaptive assumptions

Replace matching repository files with this package (preserve `.git`). Commit and push to `main` in GitHub Desktop, deploy latest commit in the existing Render service, then hard refresh GitHub Pages. The existing API URL is retained in `docs/config.js`. No Streamlit, paid API or additional hosting account required.

## What changes
- Company search, currency normalization, market history, existing valuations, partial-data handling and the dark dashboard are retained.
- No global numerical assumptions are applied to the deployed dashboard. Every successful load starts from a fresh company snapshot. Sidebar sliders and exact percentage entry are editable; Reset restores that company's automatic estimates. The Methodology & sources tab and Excel export include both applied and automatically estimated rates, data sources, and override flags.
- Blank peer input triggers a bounded Yahoo Industry lookup (up to three region/venue-matched candidates when supported). Automatic candidates must pass industry, currency and company-country checks. Explicit user peers take precedence. No automatic peer group is guaranteed.

## Methodology (estimates, not facts)
| Input | Automatic method |
|---|---|
| Risk-free rate | FRED DGS10 less the Damodaran US sovereign spread; for non-USD currencies, convert the nominal rate using IMF medium-term CPI differentials. This is a currency proxy, not a local government bond quote. |
| Equity risk premium | Damodaran total equity risk premium for the Yahoo headquarters country; not weighted geographic exposure. |
| Cost of debt | Yahoo annual interest expense divided by average opening/closing debt where available; otherwise closing debt. Historical cost proxy rather than a marginal borrowing yield. |
| Tax | Country statutory corporate tax proxy from Damodaran; if unavailable, valid company effective tax rate. Reported effective tax is also displayed. |
| Growth | Longest available comparable annual revenue CAGR (up to four years). Where at least two comparable same-industry, same-reporting-currency peers are present, blend 70% company and 30% peer median; otherwise company-only, or peer-only if company history is absent. Revenue growth proxies FCFF growth under a constant FCFF/revenue assumption. |
| Terminal growth | IMF median medium-term CPI compounded with 50% of median real GDP growth for the listing-currency economy. This 50% is a conservative modelling policy, not an IMF forecast of the company. |
| Fade | (Year-one growth − terminal growth) / 4; converges to terminal growth by year five. Negative fade means recovery. |

The DCF requires positive FCFF, finite assumptions and WACC > terminal growth. If a source is missing, fails, or lies outside supported model bounds, the relevant assumption remains blank and may be entered manually; market data, valid ratios, peer multiples and Excel export remain available. No invented figures, manually maintained company financials or fixed global defaults are used. CLI takes the same automatic estimates unless explicit decimal-rate overrides are provided. Existing unit-test fixtures retain their example assumptions only for regression checks.

## Sources and deployment limits
- Yahoo Finance via yfinance (company and peer statements, industry metadata and price history).
- https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/ctryprem.html (table publication date is shown; may be older than today's date).
- https://fred.stlouisfed.org/series/DGS10 (latest available observation on/before price date).
- https://www.imf.org/external/datamapper/api/v1/help (PCPIPCH and NGDP_RPCH; median available projections between current year +2 and +5).
- Additional dependencies: requests, pycountry. Public endpoints need no key but can be blocked/rate-limited or change schema. Review rights and terms before public data redistribution.
- Historical rates are not future borrowing costs; headquarters country is not a multinational exposure model; same industry does not establish comparability; macro forecast dates and input availability vary. Unsupported currencies or countries, cross-currency revenue history, banks and depositary receipts may have incomplete estimates. A successful company-specific calculation is not guaranteed for every ticker. The Asian Paints Yahoo financial-statement issue is not independently resolved by this update.

## Tests
`python -m pytest -q` — 73 passing offline tests; Python/JavaScript parity, new adaptive input logic, regional peer discovery, and partial Excel export. Live external HTTP requests could not be verified in the build environment. Chromium navigation was blocked by the environment, so deployed UI interaction still needs verification. API health: `/api/health` should report `4.6`.

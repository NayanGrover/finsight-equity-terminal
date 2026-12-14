# FinSight 4.7 — Macro source recovery

Copy the files in this archive into the existing repository root, preserving `.git`. Commit and push, redeploy the latest commit on Render, then hard-refresh GitHub Pages. No new services or API keys. The existing Render URL is retained in docs/config.js.

The screenshot for Reliance showed company financial data and market ratios, but four missing assumptions (`rf`, `erp`, `term`, `fade`). This release updates macro source recovery, not company financial figures.

- Country risk: published Damodaran HTML table, then official downloadable workbook (alternate NYU host supported). Header variants and Excel percentage cells are parsed. A missing headquarters field can use an explicitly labelled matching listing-market ERP proxy on supported exchanges; statutory tax is not inferred from it.
- Risk-free rate: FRED daily DGS10 CSV, then FRED text table; subtract US default spread and translate to listing currency using a common inflation basis. No fixed interest rates. A Treasury observation must be within 14 days of the reference date.
- Inflation / real GDP: IMF DataMapper v2 then v1 and IMF WEO SDMX CSV, then World Bank historical median of up to five recent annual observations (at least three, latest no older than three years). Historical observations are explicitly labelled as proxies and not forecasts. World Bank uses the euro area aggregate for EUR. Fallback sources are not company-specific tables. IMF API endpoint versions are attempted independently and failures logged.
- Terminal growth: retains the prior inflation + half real GDP growth compounding policy, not a guaranteed forecast. Growth fade remains calculated from the company/industry growth estimate and terminal growth. DCF remains unavailable if necessary data are absent or WACC is not greater than terminal growth.
- Independent macro calls run concurrently to reduce wait time. Sources and warnings are visible under Methodology & Sources and in Excel. The dashboard design, Yahoo Finance provider, search and currency handling are unchanged.

## Verify deployment

Open https://finsight-equity-terminal.onrender.com/api/health and confirm version 4.7. Load RELIANCE.NS. The methodology tab should identify the actual country and macro sources used. If still incomplete, run `python check_live.py` from the repository, then inspect `finsight_live_check.json`, which now includes assumption values, sources, context and warnings. The Render logs will show source HTTP/schema failures.

## Validation

79 automated tests passed offline, including simulated country-risk HTML failure, IMF version failure, IMF SDMX recovery, World Bank historical fallback, missing company country, stale historical data rejection, FRED CSV failure, and a complete DCF after recovering the four missing assumptions. JavaScript syntax checked. No live Render or source API requests succeeded from the restricted build environment. Source availability, exact returned schemas, deployed performance and actual Reliance valuation remain unverified. No numerical company overrides or invented macro values included.

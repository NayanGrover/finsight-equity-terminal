# FinSight 4.3 — data resilience upgrade

Extract into the existing repository root, replacing matching files. Preserve `.git`, current Render settings and existing repository. Commit/push, then deploy latest commit on Render. Both GitHub Pages publishing directories are supported; the configured API remains `https://finsight-equity-terminal.onrender.com`. Confirm `/api/health` says `4.3` and refresh the dashboard. No new service or API key.

## Fixes
- Yahoo's TotalRevenue migration: use `EQ2CG_12M` / `restatedValue` when the legacy annual field is absent. Never silently substitute OperatingRevenue (https://github.com/ranaroussi/yfinance/issues/3095 and https://github.com/abhnxvj/yfinance/commit/f844bb109a9add005745f1fe261ee6028a004775).
- Normalize spaced and CamelCase rows. Query absent annual fields together with the official legacy identifiers; explicitly sourced debt and operating EBITDA derivations only. All statement figures use one annual period; no silent TTM/annual mixing.
- Retain audited currency anchors from 4.2, but verify against recovered revenue. Missing reporting currency or FX blocks unverified statement values, not the market history. Conflicting currency evidence is rejected. No default currency, zero-filled inputs, or fictional company figures.
- Missing revenue/EBITDA/net income/equity only disables dependent calculations. Missing critical DCF inputs or nonpositive FCFF disables DCF, not price or comparable analysis. Partial Excel reports remain available. Missing cells are blank; the Inputs sheet contains warnings and field provenance. Peer multiples require two usable observations, and each peer's currency is handled separately.
- HTML/JS/CSS design remains unchanged, and browser assets are cache-busted. GitHub and Render URLs are unchanged.

## Validation
67 pytest checks passed, covering all ten individually absent statement fields, v2 revenue + missing currency recovery, metadata failures, missing full statements, fiscal-period mismatch, partial reports and JS/Python agreement. Chromium checked full and partial dashboard rendering using inlined assets and mocked responses. No live Yahoo Finance or Render requests could be completed in the build environment (network/DNS restricted). These tests do not guarantee Yahoo will return all the fields in production.

For one consolidated deployed check, run `python check_live.py` from the repository after Render reports version 4.3. It saves `finsight_live_check.json` containing actual values, missing inputs, source warnings and peer errors for six international tickers. The script is optional and does not require installing dependencies. Do not publish raw diagnostic files without checking data licensing.

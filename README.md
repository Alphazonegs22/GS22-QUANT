# GS22 QUANT — Institutional Market Intelligence Terminal

A standalone browser dashboard for live public-market monitoring and evidence-first research.

## Current dashboard

Open `index.html` in a browser or publish the repository with GitHub Pages.

### Live public data
- Binance USD-M Futures public REST endpoints: 24-hour tickers, klines, open interest, premium/funding, order book depth and aggregate trades.
- Chart intervals: 3m, 15m, 1h, 1d and 1w.
- Five-timeframe alignment table based on the latest six candles.
- Global news discovery via the public GDELT DOC API, refreshed periodically.
- News keyword, price-move, funding and visible order-book imbalance alerts.
- Browser notifications require the user to grant permission.

### Source monitor and limitations
The dashboard lists Glassnode, CoinGlass, Investing.com, Bloomberg, LSEG Workspace, Kpler and S&P Global Commodity Insights / Platts as separate source connectors with official links and access requirements.

These institutional sources are **not connected** in this release. Glassnode, CoinGlass, Bloomberg, LSEG, Kpler and Platts require suitable API access, subscriptions or entitlements. Investing.com is not scraped. Macro, commodity benchmarks, shipping flows, licensed news terminals and liquidation feeds are not represented with invented values. They remain marked as requiring an authorized feed.

### Important research limitations
- Public exchange order-book depth is not hidden liquidity and cannot identify institutions.
- The five-timeframe alignment is a descriptive candle/volume summary, not a calibrated AI prediction.
- News keyword classification is not causal attribution or sentiment verification.
- Alerts run only while the browser tab is open.
- API availability, rate limits, geographic access and CORS policies may affect live feeds.
- No trading orders are placed; no exchange API keys are requested.

## Safety
Never put API secrets in frontend code or commit them to this repository. Any future licensed provider integration should use a backend service and server-side secret storage.

# GS22 QUANT — Combined Intelligence Engine (Phase 1)

This repository now contains the dashboard plus a separate Python API foundation for combined quantitative + order-flow research.

## API local run
Python 3.12+
```bash
python -m venv .venv
# Windows PowerShell:
.venv\\Scripts\\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload
```
Open http://127.0.0.1:8000/docs

## Endpoints
- GET /api/health
- GET /api/assets
- GET /api/analyze/BTC (also ETH, SOL, XAUT)

## Data and method (current prototype)
- Binance USD-M public REST: 1m/15m/1h candles, depth, aggregate trades, funding, open interest.
- XAUT attempts Binance USD-M, then Bybit linear candles. Other XAUT flow/derivatives feeds may be unavailable.
- EMA 9/21, RSI 14, MACD histogram, ATR%, volume z-score.
- Top-of-book depth imbalance, taker buy/sell delta and a top-5%-notional large-trade proxy.
- Weighted multi-timeframe score (1m 20%, 15m 35%, 1h 45%) blended with flow, funding and OI change.

## Important limitations
This is an early research prototype, NOT institutional-grade or a validated predictive model. The UP/DOWN/SIDEWAYS percentages are normalized heuristic scores, not calibrated probabilities. Large trades are not proof of whale identity; public order books cannot identify institutions or hidden orders. Exchange coverage is not yet all instruments or all venues. News, macro feeds, liquidation stream, historical backtesting, model calibration, alerting and VPS deployment are later phases. No orders are placed and no exchange API keys are requested.

Never expose API secrets in frontend code or commit them to this repository.

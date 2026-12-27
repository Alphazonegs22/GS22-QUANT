from __future__ import annotations
import math
from typing import Any
import numpy as np
import pandas as pd

def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, x))))

def indicators(rows: list[list[Any]]) -> dict:
    df = pd.DataFrame(rows, columns=["ts","open","high","low","close","volume"])
    for c in ["open","high","low","close","volume"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    close, high, low, vol = df.close, df.high, df.low, df.volume
    ema_fast = close.ewm(span=9, adjust=False).mean()
    ema_slow = close.ewm(span=21, adjust=False).mean()
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi = (100 - 100/(1+rs)).fillna(50)
    tr = pd.concat([high-low, (high-close.shift()).abs(), (low-close.shift()).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1/14, adjust=False).mean()
    macd = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
    macd_signal = macd.ewm(span=9, adjust=False).mean()
    vmean = vol.rolling(20).mean()
    vstd = vol.rolling(20).std().replace(0, np.nan)
    last = len(df)-1
    return {
        "price": float(close.iloc[last]),
        "ema9": float(ema_fast.iloc[last]),
        "ema21": float(ema_slow.iloc[last]),
        "ema_spread_pct": float((ema_fast.iloc[last]/ema_slow.iloc[last]-1)*100),
        "rsi14": float(rsi.iloc[last]),
        "macd_hist": float((macd-macd_signal).iloc[last]),
        "atr_pct": float(atr.iloc[last]/close.iloc[last]*100) if close.iloc[last] else 0,
        "volume_z": float(((vol.iloc[last]-vmean.iloc[last])/vstd.iloc[last])) if pd.notna(vstd.iloc[last]) else 0,
        "return_pct": float((close.iloc[last]/close.iloc[-2]-1)*100) if len(df)>1 else 0,
    }

def analyse(frames: dict, flow: dict, funding: float | None, oi_change_pct: float | None) -> dict:
    scores = []
    weights = {"1m": 0.20, "15m": 0.35, "1h": 0.45}
    details = {}
    for tf, w in weights.items():
        x = frames[tf]
        trend = math.tanh(x["ema_spread_pct"] / 0.12)
        momentum = math.tanh(x["macd_hist"] / max(x["price"]*0.00015, 1e-9))
        rsi = max(-1, min(1, (x["rsi14"]-50)/18))
        vol_adj = 1.0 if x["volume_z"] > -0.5 else 0.65
        s = (0.45*trend + 0.35*momentum + 0.20*rsi) * vol_adj
        scores.append(w*s)
        details[tf] = {"score": round(s,3), **x}
    ob = float(flow.get("orderbook_imbalance",0))
    cvd = float(flow.get("taker_delta_ratio",0))
    whale = float(flow.get("large_trade_delta_ratio",0))
    flow_score = max(-1,min(1,0.45*ob + 0.35*cvd + 0.20*whale))
    funding_score = 0.0 if funding is None else max(-1,min(1,-funding*500))
    oi_score = 0.0 if oi_change_pct is None else max(-1,min(1,oi_change_pct/2))
    raw = sum(scores) + 0.22*flow_score + 0.05*funding_score + 0.08*oi_score
    # Probabilities are model scores, not statistically calibrated forecasts.
    up = _sigmoid(raw*2.2)
    down = _sigmoid(-raw*2.2)
    sideways = max(0.05, 1-abs(raw)*1.25)
    total = up+down+sideways
    probs = {"up": round(up/total*100,1), "down": round(down/total*100,1), "sideways": round(sideways/total*100,1)}
    direction = max(probs, key=probs.get).upper()
    reasons = []
    if details["1h"]["score"] > 0.2: reasons.append("1h trend/momentum positive")
    elif details["1h"]["score"] < -0.2: reasons.append("1h trend/momentum negative")
    if flow_score > 0.15: reasons.append("order-flow pressure is buy-dominant")
    elif flow_score < -0.15: reasons.append("order-flow pressure is sell-dominant")
    if abs(oi_score) > 0.25: reasons.append("open-interest change is elevated; interpret with price and flow")
    if not reasons: reasons.append("signals are mixed or weak")
    return {"direction": direction, "probabilities": probs, "model_score": round(raw,4),
            "timeframes": details, "flow": flow, "funding_rate": funding,
            "open_interest_change_pct": oi_change_pct, "reasons": reasons,
            "disclaimer": "Heuristic research score, not a calibrated probability or guaranteed prediction."}

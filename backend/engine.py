from __future__ import annotations
import math
from typing import Any
import numpy as np
import pandas as pd

def _clip(x: float, lo: float = -1.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, float(x)))

def indicators(rows: list[list[Any]]) -> dict:
    df = pd.DataFrame(rows, columns=["ts","open","high","low","close","volume"])
    for c in ["open","high","low","close","volume"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=["open","high","low","close","volume"]).reset_index(drop=True)
    if len(df) < 30:
        raise ValueError("At least 30 valid candles are required")
    o,h,l,c,v = df.open,df.high,df.low,df.close,df.volume
    last = len(df)-1
    prev = max(0,last-1)

    # Short-horizon price impulse and its acceleration (no MACD).
    ret1 = c.pct_change(1)*100
    ret3 = c.pct_change(3)*100
    ret5 = c.pct_change(5)*100
    accel = (ret3-ret3.shift(2)).fillna(0)
    momentum = _clip(ret3.iloc[last]/0.35)
    acceleration = _clip(accel.iloc[last]/0.18)

    # Candle pressure: close location and body strength.
    candle_range = (h-l).replace(0,np.nan)
    close_location = ((2*c-h-l)/candle_range).replace([np.inf,-np.inf],0).fillna(0)
    body_pressure = ((c-o)/candle_range).replace([np.inf,-np.inf],0).fillna(0)
    pressure = _clip(0.6*close_location.iloc[last]+0.4*body_pressure.iloc[last])

    # Rolling VWAP displacement and volume participation.
    typical = (h+l+c)/3
    vol_sum = v.rolling(20).sum()
    vwap = (typical*v).rolling(20).sum()/vol_sum.replace(0,np.nan)
    vwap_dev = ((c/vwap)-1)*100
    vwap_dev = vwap_dev.replace([np.inf,-np.inf],0).fillna(0)
    vol_mean = v.rolling(20).mean()
    vol_std = v.rolling(20).std().replace(0,np.nan)
    volume_z = ((v-vol_mean)/vol_std).replace([np.inf,-np.inf],0).fillna(0)

    # Donchian location and breakout distance use only prior candles.
    prior_high = h.shift(1).rolling(20).max()
    prior_low = l.shift(1).rolling(20).min()
    channel_width = (prior_high-prior_low).replace(0,np.nan)
    channel_pos = ((c-prior_low)/channel_width).replace([np.inf,-np.inf],0.5).fillna(0.5)
    breakout = 1.0 if c.iloc[last] > prior_high.iloc[last] else (-1.0 if c.iloc[last] < prior_low.iloc[last] else 0.0)

    # Efficiency ratio separates directional movement from chop.
    net_move = (c-c.shift(10)).abs()
    path_move = c.diff().abs().rolling(10).sum().replace(0,np.nan)
    efficiency = (net_move/path_move).replace([np.inf,-np.inf],0).fillna(0)

    # ATR is retained as a volatility/risk measure, not a directional trigger.
    tr = pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
    atr = tr.ewm(alpha=1/14,adjust=False).mean()
    atr_pct = (atr/c*100).replace([np.inf,-np.inf],0).fillna(0)

    return {
        "price": float(c.iloc[last]),
        "return_1_pct": float(ret1.iloc[last]) if pd.notna(ret1.iloc[last]) else 0.0,
        "momentum_3_pct": float(ret3.iloc[last]) if pd.notna(ret3.iloc[last]) else 0.0,
        "momentum_5_pct": float(ret5.iloc[last]) if pd.notna(ret5.iloc[last]) else 0.0,
        "momentum_impulse": round(momentum,4),
        "momentum_acceleration": round(acceleration,4),
        "candle_pressure": round(pressure,4),
        "vwap_deviation_pct": float(vwap_dev.iloc[last]),
        "volume_z": float(volume_z.iloc[last]),
        "channel_position": float(channel_pos.iloc[last]),
        "breakout_state": breakout,
        "efficiency_ratio": float(efficiency.iloc[last]),
        "atr_pct": float(atr_pct.iloc[last]),
    }

def analyse(frames: dict, flow: dict, funding: float | None, oi_change_pct: float | None) -> dict:
    weights = {"1m":0.20,"15m":0.35,"1h":0.45}
    details = {}
    weighted_score = 0.0
    for tf,w in weights.items():
        x=frames[tf]
        vwap_signal=_clip(x["vwap_deviation_pct"]/0.20)
        channel_signal=_clip((x["channel_position"]-0.5)*2)
        volume_confirm=0.65 if x["volume_z"] < -0.5 else 1.0
        # Adaptive directional score from price impulse, acceleration,
        # candle pressure, VWAP and prior-range breakout/position.
        raw=(0.24*x["momentum_impulse"]+
             0.18*x["momentum_acceleration"]+
             0.22*x["candle_pressure"]+
             0.18*vwap_signal+
             0.10*channel_signal+
             0.08*x["breakout_state"])
        # Penalize noisy, non-directional conditions without forcing a side.
        directional_quality=0.55+0.45*_clip(x["efficiency_ratio"],0,1)
        score=_clip(raw*volume_confirm*directional_quality)
        details[tf]={"score":round(score,4),**x}
        weighted_score+=w*score

    ob=_clip(flow.get("orderbook_imbalance",0))
    cvd=_clip(flow.get("taker_delta_ratio",0))
    large=_clip(flow.get("large_trade_delta_ratio",0))
    flow_score=_clip(0.40*ob+0.40*cvd+0.20*large)
    funding_score=0.0 if funding is None else _clip(-float(funding)*500)
    oi_score=0.0 if oi_change_pct is None else _clip(float(oi_change_pct)/2)
    # OI is contextual: rising OI strengthens the prevailing price/flow move,
    # but by itself does not determine direction.
    price_flow_sign=_clip(0.65*weighted_score+0.35*flow_score)
    oi_confirmation=_clip(oi_score*price_flow_sign)
    raw=_clip(0.72*weighted_score+0.20*flow_score+0.04*funding_score+0.04*oi_confirmation)

    # Softmax-like score conversion with a volatility/chop-aware neutral bias.
    avg_eff=sum(weights[t]*details[t]["efficiency_ratio"] for t in weights)
    neutral_bias=0.30*(1-_clip(avg_eff,0,1))
    up_logit=2.8*raw
    down_logit=-2.8*raw
    side_logit=neutral_bias+0.35*(1-abs(raw))
    logits=[up_logit,down_logit,side_logit]
    exps=[math.exp(max(-10,min(10,z))) for z in logits]
    total=sum(exps)
    probs={"up":round(exps[0]/total*100,1),
           "down":round(exps[1]/total*100,1),
           "sideways":round(exps[2]/total*100,1)}
    direction=max(probs,key=probs.get).upper()
    reasons=[]
    if flow_score>0.15: reasons.append("Aggressive buying / bid-side flow is stronger")
    elif flow_score< -0.15: reasons.append("Aggressive selling / ask-side flow is stronger")
    if details["1m"]["breakout_state"]>0 or details["15m"]["breakout_state"]>0: reasons.append("Price is testing or breaking a recent upper range")
    if details["1m"]["breakout_state"]<0 or details["15m"]["breakout_state"]<0: reasons.append("Price is testing or breaking a recent lower range")
    if abs(details["15m"]["momentum_acceleration"])>0.35: reasons.append("Short-term momentum acceleration is elevated")
    if avg_eff<0.25: reasons.append("Market is choppy; sideways risk is elevated")
    if abs(funding_score)>0.4: reasons.append("Funding is stretched; crowded-position risk is elevated")
    if not reasons: reasons.append("Price-action and flow signals are mixed")
    return {
        "direction":direction,"probabilities":probs,"model_score":round(raw,4),
        "timeframes":details,"flow":flow,"funding_rate":funding,
        "open_interest_change_pct":oi_change_pct,"reasons":reasons,
        "engine":"GS22 QUANT price-action + order-flow v2 (MACD removed)",
        "disclaimer":"Research scores, not calibrated probabilities or guaranteed forecasts. Public trade-size data cannot verify whale or institutional identities."
    }

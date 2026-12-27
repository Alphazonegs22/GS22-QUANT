from __future__ import annotations
import asyncio, os, time
from typing import Optional
import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from engine import indicators, analyse

app = FastAPI(title="GS22 QUANT Intelligence API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS","*").split(","), allow_methods=["*"], allow_headers=["*"])
BINANCE="https://fapi.binance.com"
BYBIT="https://api.bybit.com"
SYMBOLS={"BTC":"BTCUSDT","ETH":"ETHUSDT","SOL":"SOLUSDT","XAUT":"XAUTUSDT"}
INTERVALS={"1m":"1m","15m":"15m","1h":"1h"}

async def get(client, url, params=None):
    r=await client.get(url,params=params,timeout=12)
    r.raise_for_status()
    return r.json()

async def binance_klines(client,symbol,interval):
    data=await get(client,f"{BINANCE}/fapi/v1/klines",{"symbol":symbol,"interval":interval,"limit":120})
    return [[x[0],x[1],x[2],x[3],x[4],x[5]] for x in data]

async def bybit_klines(client,symbol,interval):
    iv={"1m":"1","15m":"15","1h":"60"}[interval]
    data=await get(client,f"{BYBIT}/v5/market/kline",{"category":"linear","symbol":symbol,"interval":iv,"limit":120})
    if data.get("retCode") != 0: raise ValueError(data.get("retMsg","Bybit error"))
    rows=list(reversed(data["result"]["list"]))
    return [[x[0],x[1],x[2],x[3],x[4],x[5]] for x in rows]

async def load_klines(client, asset, interval):
    symbol=SYMBOLS[asset]
    try:
        return await binance_klines(client,symbol,interval),"Binance USD-M"
    except Exception:
        if asset != "XAUT": raise
        return await bybit_klines(client,symbol,interval),"Bybit linear"

async def flow_data(client, asset):
    symbol=SYMBOLS[asset]
    try:
        depth=await get(client,f"{BINANCE}/fapi/v1/depth",{"symbol":symbol,"limit":100})
        trades=await get(client,f"{BINANCE}/fapi/v1/aggTrades",{"symbol":symbol,"limit":500})
        bids=sum(float(p)*float(q) for p,q in depth["bids"][:20])
        asks=sum(float(p)*float(q) for p,q in depth["asks"][:20])
        ob=(bids-asks)/(bids+asks) if bids+asks else 0
        buy=sell=large_buy=large_sell=0.0
        notionals=[float(t["p"])*float(t["q"]) for t in trades]
        threshold=sorted(notionals)[int(len(notionals)*0.95)] if notionals else float("inf")
        for t,n in zip(trades,notionals):
            qty=n
            # Binance m=True means buyer was maker, so aggressor was seller.
            if t["m"]: sell+=qty
            else: buy+=qty
            if qty>=threshold:
                if t["m"]: large_sell+=qty
                else: large_buy+=qty
        total=buy+sell
        return {"orderbook_imbalance":ob,"taker_delta_ratio":(buy-sell)/total if total else 0,
                "large_trade_delta_ratio":(large_buy-large_sell)/(large_buy+large_sell) if large_buy+large_sell else 0,
                "large_trade_threshold_usdt":threshold,"large_trade_sample_count":len(trades),
                "source":"Binance depth + aggregate trades","note":"Large-trade proxy from top 5% of sampled trade notionals; not verified whale identity."}
    except Exception as e:
        if asset=="XAUT":
            return {"orderbook_imbalance":0,"taker_delta_ratio":0,"large_trade_delta_ratio":0,"source":"unavailable","note":str(e)}
        raise

async def derivatives(client,asset):
    symbol=SYMBOLS[asset]
    try:
        p=await get(client,f"{BINANCE}/fapi/v1/premiumIndex",{"symbol":symbol})
        oi=await get(client,f"{BINANCE}/fapi/v1/openInterest",{"symbol":symbol})
        hist=await get(client,f"{BINANCE}/futures/data/openInterestHist",{"symbol":symbol,"period":"5m","limit":2})
        change=None
        if len(hist)>=2 and float(hist[-2]["sumOpenInterest"]):
            change=(float(hist[-1]["sumOpenInterest"])/float(hist[-2]["sumOpenInterest"])-1)*100
        return float(p["lastFundingRate"]),change,{"open_interest":float(oi["openInterest"]),"mark_price":float(p["markPrice"])}
    except Exception:
        if asset=="XAUT": return None,None,{"note":"Derivatives feed unavailable for XAUT on selected venue"}
        raise

@app.get("/api/health")
async def health():
    return {"status":"ok","service":"GS22 QUANT Intelligence API","version":"0.1.0","timestamp":int(time.time())}

@app.get("/api/assets")
async def assets():
    return {"assets":[{"asset":a,"symbol":s,"timeframes":["1m","15m","1h"]} for a,s in SYMBOLS.items()]}

@app.get("/api/analyze/{asset}")
async def analyze_asset(asset: str):
    asset=asset.upper()
    if asset not in SYMBOLS: raise HTTPException(404,"Supported assets: BTC, ETH, SOL, XAUT")
    async with httpx.AsyncClient() as client:
        try:
            loaded=await asyncio.gather(*(load_klines(client,asset,tf) for tf in INTERVALS))
            frames={tf:indicators(item[0]) for tf,item in zip(INTERVALS,loaded)}
            flow=await flow_data(client,asset)
            funding,oi_change,deriv=await derivatives(client,asset)
            result=analyse(frames,flow,funding,oi_change)
            result.update({"asset":asset,"symbol":SYMBOLS[asset],"data_sources":{tf:loaded[i][1] for i,tf in enumerate(INTERVALS)},"derivatives":deriv,"as_of":int(time.time())})
            return result
        except Exception as e:
            raise HTTPException(502,f"Market data unavailable: {str(e)[:240]}")

@app.get("/")
async def root():
    return {"message":"GS22 QUANT API online","docs":"/docs","health":"/api/health"}

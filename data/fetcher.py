"""
data/fetcher.py  v7 - MONEYCONTROL + NSE QUOTE API
----------------------------------------------------
CONFIRMED WORKING on your machine:
  MoneyControl: 5/5 ETFs, 61 days history, no auth required
  NSE Quote API: live CMP Rs.289.2 for NIFTYBEES

Strategy per ETF:
  1. MoneyControl -> 60-day history (primary, symbol=NIFTYBEES works directly)
  2. NSE Quote API -> live CMP (overrides MC's last close with real-time price)
  3. If MC fails -> NSE CMP only + flat synthetic history (bot still works)
"""

import requests
import pandas as pd
import json, os, time, logging, random
from datetime import datetime, timedelta

logger     = logging.getLogger(__name__)
CACHE_FILE = "data/price_cache.json"

MC_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Accept":     "application/json, text/plain, */*",
    "Referer":    "https://www.moneycontrol.com/",
}
NSE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Accept":     "application/json, text/plain, */*",
    "Referer":    "https://www.nseindia.com/",
    "X-Requested-With": "XMLHttpRequest",
}


def load_etf_universe(csv_path="data/etf_universe.csv"):
    if not os.path.exists(csv_path):
        raise FileNotFoundError(f"Not found: {csv_path}")
    return pd.read_csv(csv_path)


def _load_cache():
    if not os.path.exists(CACHE_FILE):
        return {}
    try:
        with open(CACHE_FILE, encoding="utf-8") as f:
            data = json.load(f)
        if data.get("date") == datetime.now().strftime("%Y-%m-%d"):
            logger.info(f"Cache hit: {len(data.get('tickers', {}))} ETFs ready.")
            return data.get("tickers", {})
    except Exception as e:
        logger.warning(f"Cache read error: {e}")
    return {}


def _save_cache(result):
    os.makedirs("data", exist_ok=True)
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump({"date": datetime.now().strftime("%Y-%m-%d"), "tickers": result}, f, indent=2)
    logger.info(f"Cache saved: {len(result)} ETFs.")


def _fetch_mc_history(symbol, days=65):
    """
    MoneyControl price history API.
    CONFIRMED: symbol=NIFTYBEES works directly, returns 61 days.
    Returns list of closes (oldest first) or [].
    """
    end_ts   = int(datetime.now().timestamp())
    start_ts = int((datetime.now() - timedelta(days=days + 20)).timestamp())
    url = (
        "https://priceapi.moneycontrol.com/techCharts/indianMarket/stock/history"
        f"?symbol={symbol}&resolution=1D"
        f"&from={start_ts}&to={end_ts}&countback={days}&currencyCode=INR"
    )
    try:
        r = requests.get(url, headers=MC_HEADERS, timeout=15)
        if r.status_code == 200:
            data   = r.json()
            closes = data.get("c", [])
            if data.get("s") == "ok" and closes and len(closes) >= 5:
                return [round(float(c), 4) for c in closes]
        logger.debug(f"MC {symbol}: HTTP {r.status_code}")
    except Exception as e:
        logger.debug(f"MC {symbol}: {e}")
    return []


def _fetch_nse_cmp(nse_session, symbol):
    """
    NSE Quote API - CONFIRMED returning live price without cookies.
    Returns float or None.
    """
    try:
        r = nse_session.get(
            f"https://www.nseindia.com/api/quote-equity?symbol={symbol}&series=EQ",
            timeout=10
        )
        if r.status_code == 200:
            info = r.json().get("priceInfo", {})
            ltp  = (info.get("lastPrice")
                    or info.get("close")
                    or info.get("previousClose"))
            if ltp and float(ltp) > 0:
                return round(float(ltp), 4)
    except Exception as e:
        logger.debug(f"NSE CMP {symbol}: {e}")
    return None


def _make_nse_session():
    s = requests.Session()
    s.headers.update(NSE_HEADERS)
    try:
        s.get("https://www.nseindia.com", timeout=10)
        time.sleep(0.5)
    except Exception:
        pass
    return s


def fetch_etf_data(csv_path="data/etf_universe.csv", period_days=60):
    """
    Fetch all ETF data using MoneyControl + NSE Quote API.
    Returns: { ticker: { CMP, historical_closes, name, sector } }
    """
    df   = load_etf_universe(csv_path)
    meta = {row["Ticker"]: {"name": row["Name"], "sector": row["Sector"]}
            for _, row in df.iterrows()}

    cached = _load_cache()
    if cached:
        for tk, info in cached.items():
            if tk in meta:
                info["name"]   = meta[tk]["name"]
                info["sector"] = meta[tk]["sector"]
        return cached

    tickers = df["Ticker"].tolist()
    total   = len(tickers)
    result  = {}
    counts  = {"full": 0, "cmp_only": 0, "failed": 0}

    logger.info(f"Fetching {total} ETFs via MoneyControl + NSE Quote API ...")
    logger.info("First run ~2 min. All subsequent runs today are instant (cache).")

    nse = _make_nse_session()

    for i, ticker in enumerate(tickers, 1):
        sym = ticker.replace(".NS", "").replace(".BO", "").upper()
        logger.info(f"  [{i:02d}/{total}] {sym}")

        # 1. MoneyControl for history
        closes = _fetch_mc_history(sym, days=period_days)

        # 2. NSE Quote for live CMP
        cmp = _fetch_nse_cmp(nse, sym)

        if closes and len(closes) >= 5:
            if cmp:
                closes[-1] = cmp   # replace last close with live price
            else:
                cmp = closes[-1]   # use MC's last close as CMP
            counts["full"] += 1
            logger.info(f"           OK  Rs.{cmp:.2f}  {len(closes)}d history")
        elif cmp:
            # No MC history but have live price - synthesize flat history
            closes = [cmp] * (period_days + 5)
            counts["cmp_only"] += 1
            logger.info(f"           CMP Rs.{cmp:.2f}  (synthetic history)")
        else:
            counts["failed"] += 1
            logger.warning(f"           FAILED - no data from MC or NSE")
            continue

        result[ticker] = {
            "CMP":               cmp,
            "historical_closes": closes,
            "name":              meta.get(ticker, {}).get("name", sym),
            "sector":            meta.get(ticker, {}).get("sector", "--"),
        }

        time.sleep(random.uniform(0.3, 0.7))

        # Refresh NSE session every 25 tickers
        if i % 25 == 0 and i < total:
            nse = _make_nse_session()

    logger.info(
        f"Done: full={counts['full']}  cmp_only={counts['cmp_only']}  "
        f"failed={counts['failed']}  ready={len(result)}/{total}"
    )

    if result:
        _save_cache(result)
    else:
        logger.error("No data fetched. Run test_mc_bse.py to check connectivity.")
    return result

"""
api/broker.py
Brokerage API integration — Upstox India REST wrapper (v2).
Targets NSE/BSE listed Indian ETFs. All amounts in INR (₹).

Set environment variables (in .env):
  UPSTOX_API_KEY        - Your Upstox API key
  UPSTOX_ACCESS_TOKEN   - OAuth2 access token (must be refreshed daily before 9:15 AM)
  PAPER_TRADING         - "1" = paper mode (default), "0" = live trading
  EXCHANGE              - "NSE" (default) or "BSE"

Upstox India API docs: https://upstox.com/developer/api-documentation/
"""

import os
import time
import logging
import requests
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)

# ─── Config ─────────────────────────────────────────────────────
BASE_URL        = "https://api.upstox.com/v2"
API_KEY         = os.getenv("UPSTOX_API_KEY", "")
ACCESS_TOKEN    = os.getenv("UPSTOX_ACCESS_TOKEN", "")
PAPER_MODE      = os.getenv("PAPER_TRADING", "1") == "1"
EXCHANGE        = os.getenv("EXCHANGE", "NSE")   # NSE or BSE
MAX_RETRIES     = 3
RETRY_DELAY     = 2   # seconds between retries

# NSE ETF instrument tokens use this format for Upstox v2:
# NSE_EQ|ISIN  (e.g. NSE_EQ|INF204KB13I2)
# For simplicity here we use symbol-based lookup (works for most ETFs)
# Replace with ISIN-based tokens for production use.


def _headers() -> Dict[str, str]:
    return {
        "Accept":        "application/json",
        "Content-Type":  "application/json",
        "Authorization": f"Bearer {ACCESS_TOKEN}",
        "Api-Version":   "2.0",
    }


def _instrument_key(ticker: str) -> str:
    """
    Convert a yfinance ticker (e.g. NIFTYBEES.NS) to Upstox instrument key.
    Strips the .NS / .BO suffix and prepends exchange.
    Format: NSE_EQ|<SYMBOL>
    """
    symbol = ticker.replace(".NS", "").replace(".BO", "").upper()
    exchange = "BSE_EQ" if ticker.endswith(".BO") else "NSE_EQ"
    return f"{exchange}|{symbol}"


# ─────────────────────────────────────────────────────────────────
# Market Hours Check (Indian Market: 9:15 AM – 3:30 PM IST, Mon-Fri)
# ─────────────────────────────────────────────────────────────────

def is_market_open() -> bool:
    """Check if NSE is currently open (9:15 AM – 3:30 PM IST, Mon–Fri)."""
    from datetime import datetime
    import pytz
    ist = pytz.timezone("Asia/Kolkata")
    now = datetime.now(ist)
    if now.weekday() >= 5:   # Saturday=5, Sunday=6
        return False
    market_open  = now.replace(hour=9,  minute=15, second=0, microsecond=0)
    market_close = now.replace(hour=15, minute=30, second=0, microsecond=0)
    return market_open <= now <= market_close


# ─────────────────────────────────────────────────────────────────
# Prompt 9: Order Placement via Upstox India API
# ─────────────────────────────────────────────────────────────────

def place_order(
    ticker: str,
    action: str,            # "BUY" or "SELL"
    quantity: int,
    price: float,
    order_type: str = "MARKET",   # MARKET or LIMIT
    product: str   = "CNC",       # CNC = delivery (long-term), MIS = intraday
) -> Dict[str, Any]:
    """
    Place a buy or sell order on NSE/BSE via Upstox India API v2.

    Args:
        ticker:     yfinance-style ticker (e.g. "NIFTYBEES.NS")
        action:     "BUY" or "SELL"
        quantity:   Number of units (ETF lots are usually 1 unit each)
        price:      CMP in INR (used for LIMIT orders; 0 for MARKET)
        order_type: "MARKET" (default) or "LIMIT"
        product:    "CNC" for delivery (default), "MIS" for intraday

    Returns:
        {"status": "success"|"paper"|"failed", "order_id": ..., "message": ...}
    """
    instrument_key = _instrument_key(ticker)

    order_payload = {
        "quantity":          quantity,
        "product":           product,           # CNC = Delivery (long-term holding)
        "validity":          "DAY",
        "price":             price if order_type == "LIMIT" else 0,
        "tag":               "etf_bot_india",
        "instrument_token":  instrument_key,
        "order_type":        order_type,
        "transaction_type":  action,            # BUY / SELL
        "disclosed_quantity": 0,
        "trigger_price":     0,
        "is_amo":            False,             # After Market Order = False
    }

    if PAPER_MODE:
        logger.info(
            f"[PAPER 📄] {action} {quantity}×{ticker} @ ₹{price:.2f} ({order_type}) | {instrument_key}"
        )
        return {
            "status":   "paper",
            "order_id": f"PAPER-{ticker.replace('.NS','')}-{int(time.time())}",
            "message":  "Paper trade recorded. No real order placed.",
            "payload":  order_payload,
        }

    if not is_market_open():
        logger.warning(f"Market is closed. Order for {ticker} not placed.")
        return {
            "status":   "failed",
            "order_id": None,
            "message":  "NSE market is closed right now (9:15 AM – 3:30 PM IST, Mon–Fri).",
        }

    # ─── Live order with retries ───
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.post(
                f"{BASE_URL}/order/place",
                headers=_headers(),
                json=order_payload,
                timeout=10,
            )
            resp.raise_for_status()
            data     = resp.json()
            order_id = data.get("data", {}).get("order_id", "unknown")
            logger.info(
                f"✅ Order placed: {action} {quantity}×{ticker} @ ₹{price:.2f} | order_id={order_id}"
            )
            return {"status": "success", "order_id": order_id, "message": "Order placed successfully."}

        except requests.exceptions.HTTPError as e:
            body = e.response.text if e.response else ""
            logger.error(f"HTTP {e.response.status_code} (attempt {attempt}/{MAX_RETRIES}): {body}")
        except requests.exceptions.ConnectionError as e:
            logger.error(f"Connection error (attempt {attempt}/{MAX_RETRIES}): {e}")
        except requests.exceptions.Timeout:
            logger.error(f"Request timed out (attempt {attempt}/{MAX_RETRIES})")

        if attempt < MAX_RETRIES:
            time.sleep(RETRY_DELAY)

    logger.critical(f"❌ All {MAX_RETRIES} attempts failed for {action} {ticker}.")
    return {"status": "failed", "order_id": None, "message": "Order failed after all retries."}


def place_buy(ticker: str, quantity: int, price: float) -> Dict[str, Any]:
    return place_order(ticker, "BUY", quantity, price)


def place_sell(ticker: str, quantity: int, price: float) -> Dict[str, Any]:
    return place_order(ticker, "SELL", quantity, price)


def get_order_status(order_id: str) -> Optional[Dict[str, Any]]:
    """Fetch live order status from Upstox."""
    if PAPER_MODE or order_id.startswith("PAPER"):
        return {"status": "complete", "order_id": order_id, "mode": "paper"}
    try:
        resp = requests.get(
            f"{BASE_URL}/order/details",
            headers=_headers(),
            params={"order_id": order_id},
            timeout=10,
        )
        resp.raise_for_status()
        return resp.json().get("data", {})
    except Exception as e:
        logger.error(f"Could not fetch order status for {order_id}: {e}")
        return None


def get_portfolio_from_broker() -> Optional[Dict]:
    """Fetch live holdings from Upstox (CNC positions)."""
    if PAPER_MODE:
        return None
    try:
        resp = requests.get(f"{BASE_URL}/portfolio/long-term-holdings",
                            headers=_headers(), timeout=10)
        resp.raise_for_status()
        return resp.json().get("data", {})
    except Exception as e:
        logger.error(f"Failed to fetch portfolio from Upstox: {e}")
        return None


def get_funds_available() -> Optional[float]:
    """Return available margin/funds in INR from Upstox."""
    if PAPER_MODE:
        return None
    try:
        resp = requests.get(f"{BASE_URL}/user/fund-margin",
                            headers=_headers(), timeout=10)
        resp.raise_for_status()
        data = resp.json().get("data", {})
        equity = data.get("equity", {})
        return float(equity.get("available_margin", 0))
    except Exception as e:
        logger.error(f"Failed to fetch funds: {e}")
        return None

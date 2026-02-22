"""
logic/portfolio.py
Holdings tracker backed by SQLite.
Tracks: Ticker, Total Quantity, Transactions, Avg Price, Last Purchase Price.
"""

import sqlite3
import json
import logging
from datetime import datetime
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)

DB_PATH = "data/portfolio.db"


# ─────────────────────────────────────────────
# Prompt 6: Holdings Tracker
# ─────────────────────────────────────────────

def get_connection(db_path: str = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def initialize_db(db_path: str = DB_PATH) -> None:
    """Create holdings and trade_log tables if they don't exist."""
    with get_connection(db_path) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS holdings (
                ticker              TEXT PRIMARY KEY,
                total_quantity      REAL    NOT NULL DEFAULT 0,
                avg_price           REAL    NOT NULL DEFAULT 0,
                last_purchase_price REAL    NOT NULL DEFAULT 0,
                avg_count           INTEGER NOT NULL DEFAULT 0,
                transactions        TEXT    NOT NULL DEFAULT '[]'
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS trade_log (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker      TEXT    NOT NULL,
                action      TEXT    NOT NULL,  -- BUY / SELL
                quantity    REAL    NOT NULL,
                price       REAL    NOT NULL,
                timestamp   TEXT    NOT NULL,
                reason      TEXT,
                pnl         REAL
            )
        """)
        conn.commit()
    logger.info("Database initialized.")


def load_holdings(db_path: str = DB_PATH) -> Dict[str, Dict[str, Any]]:
    """Return all current holdings as a dict keyed by ticker."""
    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT * FROM holdings").fetchall()
    result = {}
    for row in rows:
        result[row["ticker"]] = {
            "ticker":               row["ticker"],
            "total_quantity":       row["total_quantity"],
            "avg_price":            row["avg_price"],
            "last_purchase_price":  row["last_purchase_price"],
            "avg_count":            row["avg_count"],
            "transactions":         json.loads(row["transactions"]),
        }
    return result


def add_buy(
    ticker: str,
    quantity: float,
    price: float,
    db_path: str = DB_PATH,
    reason: str = "BUY signal",
) -> None:
    """Record a buy: update holdings and trade_log."""
    now = datetime.now().isoformat()
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM holdings WHERE ticker = ?", (ticker,)
        ).fetchone()

        if row:
            old_qty  = row["total_quantity"]
            old_avg  = row["avg_price"]
            new_qty  = old_qty + quantity
            new_avg  = round(((old_avg * old_qty) + (price * quantity)) / new_qty, 4)
            txns     = json.loads(row["transactions"])
            txns.append({"date": now, "qty": quantity, "price": price, "action": "BUY"})
            avg_count = row["avg_count"] + (1 if old_qty > 0 else 0)  # count only re-buys

            conn.execute("""
                UPDATE holdings
                SET total_quantity=?, avg_price=?, last_purchase_price=?,
                    avg_count=?, transactions=?
                WHERE ticker=?
            """, (new_qty, new_avg, price, avg_count, json.dumps(txns), ticker))
        else:
            txns = [{"date": now, "qty": quantity, "price": price, "action": "BUY"}]
            conn.execute("""
                INSERT INTO holdings
                  (ticker, total_quantity, avg_price, last_purchase_price, avg_count, transactions)
                VALUES (?, ?, ?, ?, 0, ?)
            """, (ticker, quantity, price, price, json.dumps(txns)))

        conn.execute("""
            INSERT INTO trade_log (ticker, action, quantity, price, timestamp, reason)
            VALUES (?, 'BUY', ?, ?, ?, ?)
        """, (ticker, quantity, price, now, reason))
        conn.commit()
    logger.info(f"BUY recorded: {ticker} × {quantity} @ {price}")


def remove_holding(
    ticker: str,
    sell_price: float,
    db_path: str = DB_PATH,
    reason: str = "SELL signal",
) -> Optional[Dict[str, Any]]:
    """
    Record a full SELL and remove from holdings.
    Returns the closed holding dict (for trade log), or None if not found.
    """
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM holdings WHERE ticker = ?", (ticker,)
        ).fetchone()
        if not row:
            logger.warning(f"Tried to sell {ticker} but not in holdings.")
            return None

        quantity  = row["total_quantity"]
        avg_price = row["avg_price"]
        pnl       = round((sell_price - avg_price) * quantity, 4)
        now       = datetime.now().isoformat()

        conn.execute("DELETE FROM holdings WHERE ticker = ?", (ticker,))
        conn.execute("""
            INSERT INTO trade_log (ticker, action, quantity, price, timestamp, reason, pnl)
            VALUES (?, 'SELL', ?, ?, ?, ?, ?)
        """, (ticker, quantity, sell_price, now, reason, pnl))
        conn.commit()

    logger.info(f"SELL recorded: {ticker} × {quantity} @ {sell_price} | PnL={pnl}")
    return {"ticker": ticker, "quantity": quantity, "avg_price": avg_price, "pnl": pnl}

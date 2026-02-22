"""
utils/trade_log.py
Prompt 11: SQLite trade log for completed trades.
Stores: Ticker, Buy Date/Price, Sell Date/Price, Quantity, P/L, Sell Reason.
"""

import sqlite3
import logging
from datetime import datetime
from typing import Optional, List, Dict, Any

logger = logging.getLogger(__name__)
DB_PATH = "data/portfolio.db"


def log_completed_trade(
    ticker: str,
    buy_date: str,
    buy_price: float,
    sell_date: str,
    sell_price: float,
    quantity: float,
    avg_buy_price: float,
    sell_reason: str,
    db_path: str = DB_PATH,
) -> None:
    """Insert a completed trade record into the completed_trades table."""
    pnl = round((sell_price - avg_buy_price) * quantity, 4)
    pnl_pct = round(((sell_price - avg_buy_price) / avg_buy_price) * 100, 4) if avg_buy_price else 0

    with sqlite3.connect(db_path) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS completed_trades (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker          TEXT    NOT NULL,
                buy_date        TEXT    NOT NULL,
                buy_price       REAL    NOT NULL,
                sell_date       TEXT    NOT NULL,
                sell_price      REAL    NOT NULL,
                quantity        REAL    NOT NULL,
                avg_buy_price   REAL    NOT NULL,
                pnl             REAL    NOT NULL,
                pnl_pct         REAL    NOT NULL,
                sell_reason     TEXT
            )
        """)
        conn.execute("""
            INSERT INTO completed_trades
              (ticker, buy_date, buy_price, sell_date, sell_price,
               quantity, avg_buy_price, pnl, pnl_pct, sell_reason)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (ticker, buy_date, buy_price, sell_date, sell_price,
              quantity, avg_buy_price, pnl, pnl_pct, sell_reason))
        conn.commit()

    icon = "✅" if pnl >= 0 else "🔴"
    logger.info(f"{icon} Trade logged: {ticker} | P/L={pnl} ({pnl_pct:.2f}%) | {sell_reason}")


def get_trade_history(
    ticker: Optional[str] = None,
    db_path: str = DB_PATH,
) -> List[Dict[str, Any]]:
    """Retrieve completed trades, optionally filtered by ticker."""
    query = "SELECT * FROM completed_trades"
    params: tuple = ()
    if ticker:
        query += " WHERE ticker = ?"
        params = (ticker,)
    query += " ORDER BY sell_date DESC"

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(query, params).fetchall()

    return [dict(r) for r in rows]


def print_summary(db_path: str = DB_PATH) -> None:
    """Print a quick portfolio performance summary to stdout."""
    trades = get_trade_history(db_path=db_path)
    if not trades:
        print("No completed trades yet.")
        return

    total_pnl  = sum(t["pnl"] for t in trades)
    wins       = [t for t in trades if t["pnl"] >= 0]
    losses     = [t for t in trades if t["pnl"] < 0]
    win_rate   = round(len(wins) / len(trades) * 100, 1)

    print(f"\n{'─'*50}")
    print(f"  Total trades : {len(trades)}")
    print(f"  Win / Loss   : {len(wins)} / {len(losses)}  ({win_rate}% win rate)")
    print(f"  Total P/L    : {total_pnl:+.2f}")
    print(f"{'─'*50}\n")

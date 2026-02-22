"""
utils/backtest.py
Prompt 12: Backtesting engine.
Simulates all trading logic on 1 year of historical data and reports results.

Usage:
    python utils/backtest.py
"""

import logging
import pandas as pd
import yfinance as yf
from datetime import datetime, timedelta
from typing import Dict, Any, List
from data.create_etf_universe import ETF_UNIVERSE
from logic.signals import compute_dma_and_rank, decide_buy_target
from logic.risk import scan_for_exits, find_averaging_candidate, AVERAGING_MAX_ROUNDS

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.WARNING)

# ─── Backtest config ────────────────────────
CAPITAL_PER_TRADE   = 10_000    # USD per buy order
START_DATE          = (datetime.today() - timedelta(days=365)).strftime("%Y-%m-%d")
END_DATE            = datetime.today().strftime("%Y-%m-%d")
DMA_PERIOD          = 20
PROFIT_TARGET_PCT   = 6.0
CATASTROPHE_PCT     = 80.0
AVERAGING_DROP_PCT  = 2.5


def run_backtest(
    capital_per_trade: float = CAPITAL_PER_TRADE,
    start_date: str          = START_DATE,
    end_date: str            = END_DATE,
) -> Dict[str, Any]:
    """
    Simulate all trading logic day-by-day on 1 year of historical data.

    Returns summary dict with trade list and final portfolio value.
    """
    tickers = [t[0] for t in ETF_UNIVERSE]

    print(f"📥 Downloading 1-year data for {len(tickers)} ETFs …")
    raw = yf.download(
        tickers=tickers,
        start=start_date,
        end=end_date,
        interval="1d",
        auto_adjust=True,
        progress=False,
        group_by="ticker",
    )

    # Build per-ticker daily close dict
    price_dict: Dict[str, pd.Series] = {}
    for tk in tickers:
        try:
            s = raw[tk]["Close"].dropna()
            if len(s) >= DMA_PERIOD + 1:
                price_dict[tk] = s
        except Exception:
            pass

    trading_days = sorted(set.intersection(*[set(s.index) for s in price_dict.values()]))
    print(f"📅 Simulating {len(trading_days)} trading days ({start_date} → {end_date})")

    # ─── Simulated portfolio ───
    holdings: Dict[str, Dict[str, Any]] = {}   # ticker → {qty, avg_price, last_price, avg_count}
    completed_trades: List[Dict[str, Any]] = []
    cash_deployed   = 0.0

    for i, day in enumerate(trading_days):
        if i < DMA_PERIOD:
            continue    # need enough history for DMA

        # Build market_data snapshot for this day
        market_data: Dict[str, Dict[str, Any]] = {}
        for tk, series in price_dict.items():
            history = series[series.index <= day]
            if len(history) < DMA_PERIOD:
                continue
            cmp = float(history.iloc[-1])
            market_data[tk] = {
                "CMP":               cmp,
                "historical_closes": history.tolist(),
                "name":              tk,
                "sector":            "",
            }

        # ── Check exits ──
        sell_signals = scan_for_exits(
            holdings, market_data,
            profit_target_pct=PROFIT_TARGET_PCT,
            catastrophe_stop_pct=CATASTROPHE_PCT,
        )
        for sig in sell_signals:
            tk  = sig["ticker"]
            cmp = sig["cmp"]
            h   = holdings.pop(tk)
            pnl = round((cmp - h["avg_price"]) * h["qty"], 2)
            completed_trades.append({
                "ticker":     tk,
                "buy_price":  h["avg_price"],
                "sell_price": cmp,
                "qty":        h["qty"],
                "pnl":        pnl,
                "reason":     sig["reason"],
                "sell_date":  str(day.date()),
            })

        # ── Rank & decide buy ──
        ranked = compute_dma_and_rank(market_data, DMA_PERIOD)
        target, reason = decide_buy_target(ranked, holdings)

        if target:
            cmp = market_data[target]["CMP"]
            qty = round(capital_per_trade / cmp, 4)
            if target in holdings:
                h = holdings[target]
                new_qty = h["qty"] + qty
                h["avg_price"] = round(
                    (h["avg_price"] * h["qty"] + cmp * qty) / new_qty, 4
                )
                h["qty"] = new_qty
                h["last_price"] = cmp
                h["avg_count"]  = h.get("avg_count", 0) + 1
            else:
                holdings[target] = {
                    "qty":       qty,
                    "avg_price": cmp,
                    "last_price": cmp,
                    "avg_count": 0,
                }
            cash_deployed += capital_per_trade

        else:
            # Averaging pass
            avg_ticker, avg_cmp, avg_reason = find_averaging_candidate(
                {tk: {**h, "total_quantity": h["qty"],
                      "last_purchase_price": h["last_price"],
                      "avg_count": h.get("avg_count", 0)}
                 for tk, h in holdings.items()},
                market_data,
            )
            if avg_ticker and avg_cmp:
                cmp = avg_cmp
                qty = round(capital_per_trade / cmp, 4)
                h   = holdings[avg_ticker]
                new_qty = h["qty"] + qty
                h["avg_price"] = round(
                    (h["avg_price"] * h["qty"] + cmp * qty) / new_qty, 4
                )
                h["qty"]       = new_qty
                h["last_price"] = cmp
                h["avg_count"]  = h.get("avg_count", 0) + 1
                cash_deployed  += capital_per_trade

    # ── Final portfolio valuation (last day prices) ──
    last_day = trading_days[-1]
    portfolio_value = 0.0
    open_positions  = []
    for tk, h in holdings.items():
        cmp = float(price_dict[tk][price_dict[tk].index <= last_day].iloc[-1])
        val = round(cmp * h["qty"], 2)
        pnl = round((cmp - h["avg_price"]) * h["qty"], 2)
        portfolio_value += val
        open_positions.append({"ticker": tk, "value": val, "pnl": pnl})

    total_pnl = sum(t["pnl"] for t in completed_trades)
    wins  = [t for t in completed_trades if t["pnl"] >= 0]

    summary = {
        "trades":           len(completed_trades),
        "wins":             len(wins),
        "losses":           len(completed_trades) - len(wins),
        "win_rate_pct":     round(len(wins) / max(len(completed_trades), 1) * 100, 1),
        "realized_pnl":     round(total_pnl, 2),
        "open_positions":   len(open_positions),
        "portfolio_value":  round(portfolio_value, 2),
        "cash_deployed":    round(cash_deployed, 2),
        "completed_trades": completed_trades,
        "open_pos_detail":  open_positions,
    }
    return summary


if __name__ == "__main__":
    result = run_backtest()
    print("\n" + "═" * 55)
    print("  📊 BACKTEST RESULTS")
    print("═" * 55)
    print(f"  Trades completed  : {result['trades']}")
    print(f"  Win / Loss        : {result['wins']} / {result['losses']}  ({result['win_rate_pct']}%)")
    print(f"  Realized P/L      : ${result['realized_pnl']:,.2f}")
    print(f"  Open positions    : {result['open_positions']}")
    print(f"  Portfolio value   : ${result['portfolio_value']:,.2f}")
    print(f"  Capital deployed  : ${result['cash_deployed']:,.2f}")
    print("═" * 55)

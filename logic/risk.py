"""
logic/risk.py
Averaging logic (Prompt 7), Exit strategy (Prompt 8), and
Catastrophe stop-loss (Prompt 10).
"""

import logging
from typing import Dict, Any, List, Optional, Tuple

logger = logging.getLogger(__name__)

# ─── Configurable thresholds ────────────────
AVERAGING_DROP_PCT      = 2.5   # CMP must be < last_purchase_price by this %
AVERAGING_MAX_ROUNDS    = 3     # Max times we can average a single position
PROFIT_TARGET_PCT       = 6.0   # Sell if profit ≥ this % from avg_price
CATASTROPHE_STOP_PCT    = 80.0  # Sell if CMP < this % of avg_price (20% loss)


# ─────────────────────────────────────────────
# Prompt 7: Averaging Logic
# ─────────────────────────────────────────────

def find_averaging_candidate(
    holdings: Dict[str, Dict[str, Any]],
    market_data: Dict[str, Dict[str, Any]],
    drop_threshold_pct: float = AVERAGING_DROP_PCT,
    max_avg_rounds: int = AVERAGING_MAX_ROUNDS,
) -> Tuple[Optional[str], Optional[float], str]:
    """
    Scan holdings for ETFs where CMP is below last_purchase_price by ≥ drop_threshold_pct.
    Among those eligible (avg_count < max_avg_rounds), pick the one with the biggest drop.

    Returns:
        (ticker, cmp, reason) or (None, None, reason_str)
    """
    candidates: List[Dict[str, Any]] = []

    for ticker, holding in holdings.items():
        md = market_data.get(ticker)
        if not md:
            logger.warning(f"No market data for held ticker {ticker}.")
            continue

        cmp             = md["CMP"]
        last_price      = holding["last_purchase_price"]
        avg_count       = holding["avg_count"]

        if avg_count >= max_avg_rounds:
            logger.info(f"{ticker}: averaging limit reached ({avg_count}/{max_avg_rounds}).")
            continue

        drop_pct = round(((last_price - cmp) / last_price) * 100, 4)

        if drop_pct >= drop_threshold_pct:
            candidates.append(
                {
                    "ticker":   ticker,
                    "cmp":      cmp,
                    "drop_pct": drop_pct,
                    "avg_count": avg_count,
                }
            )

    if not candidates:
        return None, None, "No averaging candidates found."

    # Pick biggest drop
    best = max(candidates, key=lambda x: x["drop_pct"])
    reason = (
        f"Averaging {best['ticker']}: CMP dropped {best['drop_pct']:.2f}% below "
        f"last purchase price. Round {best['avg_count'] + 1}/{max_avg_rounds}."
    )
    return best["ticker"], best["cmp"], reason


# ─────────────────────────────────────────────
# Prompt 8: Exit Strategy
# ─────────────────────────────────────────────

def scan_for_exits(
    holdings: Dict[str, Dict[str, Any]],
    market_data: Dict[str, Dict[str, Any]],
    profit_target_pct: float = PROFIT_TARGET_PCT,
    catastrophe_stop_pct: float = CATASTROPHE_STOP_PCT,
) -> List[Dict[str, Any]]:
    """
    Scan holdings and generate SELL signals.

    Triggers:
      1. Profit ≥ profit_target_pct from avg_price  → "PROFIT_TARGET"
      2. CMP < catastrophe_stop_pct% of avg_price   → "CATASTROPHE_STOP" (Prompt 10)

    Returns:
        List of sell signals:
        [{"ticker": "SPY", "quantity": 10, "cmp": 480.0, "reason": "PROFIT_TARGET"}, ...]
    """
    signals: List[Dict[str, Any]] = []

    for ticker, holding in holdings.items():
        md = market_data.get(ticker)
        if not md:
            continue

        cmp       = md["CMP"]
        avg_price = holding["avg_price"]
        quantity  = holding["total_quantity"]

        if avg_price <= 0:
            continue

        profit_pct = round(((cmp - avg_price) / avg_price) * 100, 4)

        # Catastrophe stop-loss (Prompt 10) — checked first (priority)
        cmp_vs_avg_pct = (cmp / avg_price) * 100
        if cmp_vs_avg_pct < catastrophe_stop_pct:
            loss_pct = round(100 - cmp_vs_avg_pct, 2)
            signals.append({
                "ticker":   ticker,
                "quantity": quantity,
                "cmp":      cmp,
                "avg_price": avg_price,
                "profit_pct": profit_pct,
                "reason":   f"CATASTROPHE_STOP (loss {loss_pct:.2f}% > 20%)",
            })
            logger.warning(f"🚨 CATASTROPHE STOP for {ticker}: loss {loss_pct:.2f}%")

        # Profit target
        elif profit_pct >= profit_target_pct:
            signals.append({
                "ticker":   ticker,
                "quantity": quantity,
                "cmp":      cmp,
                "avg_price": avg_price,
                "profit_pct": profit_pct,
                "reason":   f"PROFIT_TARGET ({profit_pct:.2f}% ≥ {profit_target_pct}%)",
            })
            logger.info(f"✅ PROFIT TARGET hit for {ticker}: {profit_pct:.2f}%")

    return signals

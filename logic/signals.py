"""
logic/signals.py
Computes 20 DMA, deviation from CMP, and ranks ETFs for trade decisions.
"""

import logging
from typing import Dict, Any, List, Tuple

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────
# Prompt 4: 20 DMA & Ranking
# ─────────────────────────────────────────────

def compute_dma_and_rank(
    market_data: Dict[str, Dict[str, Any]],
    dma_period: int = 20,
) -> List[Dict[str, Any]]:
    """
    Compute 20-Day Moving Average and % deviation from CMP for each ETF.

    Returns:
        Sorted list of dicts (lowest deviation first):
        [
          {
            "ticker": "SPY",
            "cmp": 450.12,
            "dma_20": 445.30,
            "deviation_pct": 1.08,   # positive = CMP above DMA (overbought)
          },
          ...
        ]
    """
    ranked: List[Dict[str, Any]] = []

    for ticker, info in market_data.items():
        closes = info.get("historical_closes", [])
        cmp = info.get("CMP", 0)

        if len(closes) < dma_period:
            logger.warning(
                f"{ticker}: only {len(closes)} closes, need {dma_period} for DMA — skipping."
            )
            continue

        dma = round(sum(closes[-dma_period:]) / dma_period, 4)
        deviation_pct = round(((cmp - dma) / dma) * 100, 4) if dma else 0.0

        ranked.append(
            {
                "ticker": ticker,
                "name": info.get("name", ""),
                "sector": info.get("sector", ""),
                "cmp": cmp,
                "dma_20": dma,
                "deviation_pct": deviation_pct,
            }
        )

    # Sort by lowest deviation (closest to or below DMA = best value)
    ranked.sort(key=lambda x: x["deviation_pct"])
    return ranked


# ─────────────────────────────────────────────
# Prompt 5: Buying Decision Tree
# ─────────────────────────────────────────────

def decide_buy_target(
    ranked_etfs: List[Dict[str, Any]],
    holdings: Dict[str, Any],
    top_n: int = 5,
) -> Tuple[str | None, str]:
    """
    Determine which ETF to buy today using the ranked list and current portfolio.

    Decision tree:
      1. If Rank-1 ETF is not already held → buy it.
      2. Else scan ranks 2-5 for first ETF not yet held → buy it.
      3. If all top-N are held → activate averaging logic (caller handles this).

    Args:
        ranked_etfs:  Output of compute_dma_and_rank().
        holdings:     Current holdings dict {ticker: {...}}.
        top_n:        How many top-ranked ETFs to consider (default 5).

    Returns:
        (ticker | None, reason_str)
        None means "trigger averaging logic" (all top-N already held).
    """
    if not ranked_etfs:
        return None, "No ETFs in ranked list."

    top = ranked_etfs[:top_n]

    # Rule 1: Rank-1 not held
    rank1 = top[0]["ticker"]
    if rank1 not in holdings:
        return rank1, f"Rank-1 ETF {rank1} not held — buying."

    # Rule 2: First unheld from ranks 2-5
    for etf in top[1:]:
        if etf["ticker"] not in holdings:
            return etf["ticker"], (
                f"Rank-1 ({rank1}) already held; "
                f"buying first unheld: {etf['ticker']} (deviation {etf['deviation_pct']}%)."
            )

    # Rule 3: All top-N held → averaging logic
    tickers_str = ", ".join(e["ticker"] for e in top)
    return None, f"All top-{top_n} ETFs held ({tickers_str}). Activating averaging logic."

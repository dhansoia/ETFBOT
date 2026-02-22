"""
main.py - ETF Trading Bot India - 70 ETFs
FIXED: Resolved TypeError (string indices must be integers) in decide_buy_target
"""

import os, sys, argparse, schedule, time, sqlite3
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

from utils.logger             import setup_logger
from data.create_etf_universe import create_etf_universe
from data.fetcher             import fetch_etf_data
from logic.signals            import compute_dma_and_rank
from logic.risk               import scan_for_exits, find_averaging_candidate
from logic.portfolio          import initialize_db, load_holdings, add_buy, remove_holding
from api.broker               import place_buy, place_sell, PAPER_MODE
from utils.trade_log          import print_summary

# --- CONFIGURATION ---
CAPITAL  = float(os.getenv("CAPITAL_PER_TRADE", "50000"))
MAX_HOLD = int(os.getenv("MAX_HOLDINGS", "10"))
TOP_N    = int(os.getenv("TOP_N", "5"))
ETF_CSV  = "data/etf_universe.csv"
CACHE    = "data/price_cache.json"

# --- FIXED FUNCTION ---
def decide_buy_target(ranked, holdings, top_n, max_hold):
    """
    Handles cases where holdings might be returned as strings or dictionaries.
    Ensures we don't exceed the portfolio limit.
    """
    if len(holdings) >= max_hold:
        return None, f"MAX_POSITIONS_REACHED ({len(holdings)}/{max_hold})"
    
    # Flexible extraction of already held tickers
    held_tickers = set()
    for h in holdings:
        if isinstance(h, dict) and 'ticker' in h:
            held_tickers.add(h['ticker'])
        else:
            held_tickers.add(str(h))
    
    # Iterate through the top ranked ETFs
    for etf in ranked[:top_n]:
        ticker = etf['ticker']
        if ticker not in held_tickers:
            return ticker, "TOP_RANKED_SIGNAL"
            
    return None, "NO_NEW_TOP_RANKED_SIGNAL"

def reset_data():
    for f in [CACHE, ETF_CSV]:
        if os.path.exists(f):
            os.remove(f)
            print(f"[OK] Deleted {f}")
    print("[OK] Reset complete. Will re-fetch all data on next run.")

def step_fetch(log):
    log.info("[1/5] Fetching ETF market data (Stooq + NSE Bhavcopy) ...")
    if not os.path.exists(ETF_CSV):
        log.info("      Creating ETF universe CSV ...")
        create_etf_universe(ETF_CSV)
    data = fetch_etf_data(ETF_CSV)
    log.info(f"      Data ready for {len(data)} ETFs.")
    return data

def step_rank(market_data, log):
    log.info("[2/5] Computing 20-DMA rankings ...")
    ranked = compute_dma_and_rank(market_data)
    if ranked:
        log.info(f"      Ranked {len(ranked)} ETFs. Top-5 buys:")
        for e in ranked[:5]:
            sym = e['ticker'].replace('.NS','')
            log.info(f"        #{ranked.index(e)+1} {sym:<16s}  CMP=Rs.{e['cmp']:>8.2f}  DMA=Rs.{e['dma_20']:>8.2f}  Dev={e['deviation_pct']:>+7.2f}%")
    return ranked

def step_signals(ranked, market_data, holdings, log):
    log.info("[3/5] Generating buy/sell signals ...")
    
    sells = scan_for_exits(holdings, market_data)
    for s in sells:
        log.info(f"      SELL: {s['ticker']}  {s['reason']}")
    if not sells:
        log.info("      No exits triggered.")

    # Uses the FIXED function defined above
    buy_ticker, buy_reason = decide_buy_target(ranked, holdings, TOP_N, MAX_HOLD)
    
    if buy_ticker:
        log.info(f"      BUY:  {buy_ticker}  {buy_reason}")
    else:
        log.info(f"      No direct buy. {buy_reason}")
        avg_tk, _, avg_reason = find_averaging_candidate(holdings, market_data)
        if avg_tk:
            buy_ticker = avg_tk
            log.info(f"      AVG:  {buy_ticker}  {avg_reason}")
        else:
            log.info(f"      {avg_reason}")
            
    return sells, buy_ticker

def step_orders(sells, buy_ticker, market_data, holdings, log):
    log.info("[4/5] Placing orders ...")
    
    for sig in sells:
        tk, cmp, qty = sig["ticker"], sig["cmp"], int(sig["quantity"])
        result = place_sell(tk, qty, cmp)
        if result["status"] in ("success", "paper"):
            remove_holding(tk, cmp, reason=sig["reason"])
            log.info(f"      [OK] SELL {tk.replace('.NS','')} x{qty} @ Rs.{cmp:.2f}")

    if buy_ticker and buy_ticker in market_data:
        cmp = market_data[buy_ticker]["CMP"]
        qty = max(1, int(CAPITAL // cmp))
        result = place_buy(buy_ticker, qty, cmp)
        if result["status"] in ("success", "paper"):
            add_buy(buy_ticker, qty, cmp, reason="Signal BUY")
            log.info(f"      [OK] BUY  {buy_ticker.replace('.NS','')} x{qty} @ Rs.{cmp:.2f}  Total=Rs.{cmp*qty:,.0f}")
    elif not buy_ticker:
        log.info("      No buy execution needed.")

def run_pipeline():
    log  = setup_logger("etf_bot")
    mode = "PAPER" if PAPER_MODE else "LIVE"
    log.info("=" * 60)
    log.info(f"  ETF BOT INDIA | {mode} | {datetime.now():%Y-%m-%d %H:%M:%S} IST")
    log.info(f"  Stooq+Bhavcopy | Rs.{CAPITAL:,.0f}/trade | Max {MAX_HOLD} positions")
    log.info("=" * 60)
    
    try:
        initialize_db()
        holdings    = load_holdings()
        market_data = step_fetch(log)
        
        if not market_data:
            log.error("No market data available.")
            return
            
        ranked             = step_rank(market_data, log)
        sells, buy_ticker  = step_signals(ranked, market_data, holdings, log)
        
        holdings           = load_holdings()
        step_orders(sells, buy_ticker, market_data, holdings, log)
        
        log.info("[5/5] Summary:")
        print_summary()
        log.info("[DONE] Pipeline complete.\n")
        
    except Exception as e:
        log.critical(f"Pipeline crashed: {e}", exc_info=True)

def start_scheduler(run_time="15:00"):
    logger = setup_logger("etf_bot")
    logger.info(f"Scheduler: runs Mon-Fri at {run_time} IST.")
    schedule.every().monday.at(run_time).do(run_pipeline)
    schedule.every().tuesday.at(run_time).do(run_pipeline)
    schedule.every().wednesday.at(run_time).do(run_pipeline)
    schedule.every().thursday.at(run_time).do(run_pipeline)
    schedule.every().friday.at(run_time).do(run_pipeline)
    
    run_pipeline()
    while True:
        schedule.run_pending()
        time.sleep(30)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--schedule", action="store_true")
    parser.add_argument("--paper",    action="store_true")
    parser.add_argument("--reset",    action="store_true")
    parser.add_argument("--time",     default="15:00")
    args = parser.parse_args()

    if args.paper: os.environ["PAPER_TRADING"] = "1"
    if args.reset:
        reset_data()
        sys.exit(0)

    if args.schedule:
        start_scheduler(args.time)
    else:
        run_pipeline()
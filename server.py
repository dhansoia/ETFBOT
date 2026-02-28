"""
server.py - Dashboard API
Run: python server.py
Open: etf_dashboard.html in browser
"""
from flask import Flask, jsonify
from flask_cors import CORS
import sqlite3, json, os
from datetime import datetime

app = Flask(__name__)
CORS(app)
DB_PATH    = "data/portfolio.db"
CACHE_FILE = "data/price_cache.json"

def db():
    if not os.path.exists(DB_PATH): return None
    c = sqlite3.connect(DB_PATH); c.row_factory = sqlite3.Row; return c

def cache():
    if not os.path.exists(CACHE_FILE): return {}
    try:
        with open(CACHE_FILE, encoding="utf-8") as f: return json.load(f).get("tickers", {})
    except: return {}

@app.route("/api/status")
def status():
    try:
        import pytz; now = datetime.now(pytz.timezone("Asia/Kolkata"))
    except: now = datetime.now()
    h,m = now.hour, now.minute
    is_open = h>=9 and (h<15 or (h==15 and m<=30)) and 1<=now.weekday()<=4
    c = cache()
    cd = None
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, encoding="utf-8") as f: cd = json.load(f).get("date")
        except: pass
    return jsonify({"time_ist": now.strftime("%H:%M:%S"), "date": now.strftime("%Y-%m-%d"),
                    "market_open": is_open, "paper_mode": os.getenv("PAPER_TRADING","1")=="1",
                    "etfs_cached": len(c), "cache_date": cd})

@app.route("/api/holdings")
def holdings():
    conn = db()
    if not conn: return jsonify([])
    c = cache(); rows = conn.execute("SELECT * FROM holdings").fetchall(); out = []
    for r in rows:
        tk = r["ticker"]; md = c.get(tk, {})
        cmp = md.get("CMP", r["avg_price"]); avg = r["avg_price"]; qty = r["total_quantity"]
        pnl = round((cmp-avg)*qty, 2); pct = round(((cmp-avg)/avg)*100, 2) if avg else 0
        out.append({"ticker": tk, "name": md.get("name", tk), "sector": md.get("sector","--"),
                    "qty": qty, "avg_price": avg, "cmp": cmp, "last_buy": r["last_purchase_price"],
                    "avg_count": r["avg_count"], "value": round(cmp*qty,2), "pnl": pnl, "pnl_pct": pct})
    conn.close(); return jsonify(out)

@app.route("/api/rankings")
def rankings():
    c = cache()
    if not c: return jsonify([])
    ranked = []
    for tk, info in c.items():
        closes = info.get("historical_closes", []); cmp = info.get("CMP", 0)
        if len(closes) < 20: continue
        dma20 = round(sum(closes[-20:])/20, 4)
        dev   = round(((cmp-dma20)/dma20)*100, 4) if dma20 else 0
        ranked.append({"ticker": tk, "name": info.get("name", tk), "sector": info.get("sector","--"),
                       "cmp": cmp, "dma20": dma20, "dev": dev})
    ranked.sort(key=lambda x: x["dev"])
    conn = db(); held = set()
    if conn:
        held = {r["ticker"] for r in conn.execute("SELECT ticker FROM holdings").fetchall()}
        conn.close()
    for i,e in enumerate(ranked):
        e["rank"] = i+1
        e["signal"] = "HELD" if e["ticker"] in held else ("BUY" if i==0 else ("WATCH" if i<5 else "HOLD"))
    return jsonify(ranked)

@app.route("/api/trades")
def trades():
    conn = db()
    if not conn: return jsonify([])
    try: result = [dict(r) for r in conn.execute("SELECT * FROM completed_trades ORDER BY sell_date DESC LIMIT 100").fetchall()]
    except: result = []
    conn.close(); return jsonify(result)

@app.route("/api/alerts")
def alerts():
    conn = db()
    if not conn: return jsonify([])
    try:
        rows = conn.execute("SELECT * FROM trade_log ORDER BY timestamp DESC LIMIT 20").fetchall()
        result = []
        for r in rows:
            action = r["action"]; pnl = r["pnl"] or 0
            atype = "BUY" if action=="BUY" else ("PROFIT" if pnl>0 else ("AVG" if "AVG" in (r["reason"] or "") else "SELL"))
            result.append({"type": atype,
                           "msg": f"{action} {r['ticker']} x{int(r['quantity'])} @ Rs.{r['price']:.2f}  {r['reason'] or ''}".strip(),
                           "time": (r["timestamp"] or "")[:19].replace("T"," ")})
    except: result = []
    conn.close(); return jsonify(result)

@app.route("/api/summary")
def summary():
    conn = db(); c = cache()
    if not conn: return jsonify({"total_value":0,"total_pnl":0,"realized_pnl":0,"positions":0})
    rows = conn.execute("SELECT * FROM holdings").fetchall()
    tv = tc = 0.0
    for r in rows:
        cmp = c.get(r["ticker"],{}).get("CMP", r["avg_price"])
        tv += cmp*r["total_quantity"]; tc += r["avg_price"]*r["total_quantity"]
    try:
        real  = conn.execute("SELECT COALESCE(SUM(pnl),0) as t FROM completed_trades").fetchone()["t"]
        wins  = conn.execute("SELECT COUNT(*) as c FROM completed_trades WHERE pnl>=0").fetchone()["c"]
        total = conn.execute("SELECT COUNT(*) as c FROM completed_trades").fetchone()["c"]
    except: real = wins = total = 0
    conn.close()
    return jsonify({"total_value": round(tv,2), "total_cost": round(tc,2),
                    "total_pnl": round(tv-tc,2), "pnl_pct": round((tv-tc)/tc*100 if tc else 0,2),
                    "realized_pnl": round(real,2), "positions": len(rows),
                    "wins": wins, "total_trades": total,
                    "win_rate": round(wins/total*100,1) if total else 0})

@app.route("/api/sectors")
def sectors():
    conn = db(); c = cache()
    if not conn: return jsonify([])
    rows = conn.execute("SELECT * FROM holdings").fetchall()
    sm = {}
    for r in rows:
        md = c.get(r["ticker"],{}); cmp = md.get("CMP", r["avg_price"])
        sec = md.get("sector","Unknown"); val = cmp*r["total_quantity"]
        sm[sec] = sm.get(sec,0) + val
    conn.close(); total = sum(sm.values())
    return jsonify([{"sector":s,"value":round(v,2),"pct":round(v/total*100,2) if total else 0}
                    for s,v in sorted(sm.items(), key=lambda x:-x[1])])

if __name__ == "__main__":
    print("="*55)
    print("  ETF Bot Dashboard API  |  70 ETFs  |  NSE Data")
    print("  http://localhost:5000")
    print("  Open etf_dashboard.html in your browser")
    print("="*55)
    app.run(debug=False, port=5000, host="127.0.0.1")

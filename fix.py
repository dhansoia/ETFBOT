import sqlite3
import os

DB_PATH = "data/portfolio.db"

def fix():
    if not os.path.exists(DB_PATH):
        print("Database not found. Run main.py first.")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    print("Checking database tables...")
    
    # Create completed_trades if it doesn't exist
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS completed_trades (
            ticker TEXT,
            buy_date TEXT,
            sell_date TEXT,
            quantity REAL,
            buy_price REAL,
            sell_price REAL,
            pnl REAL,
            pnl_pct REAL,
            sell_reason TEXT
        )""")
    
    # Ensure trade_log also exists
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS trade_log (
            timestamp TEXT,
            ticker TEXT,
            action TEXT,
            quantity REAL,
            price REAL,
            pnl REAL,
            reason TEXT
        )""")

    conn.commit()
    conn.close()
    print("[OK] Database tables fixed! You can now run main.py without crashing.")

if __name__ == "__main__":
    fix()
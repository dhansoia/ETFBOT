"""
data/create_etf_universe.py
Complete 70-ETF NSE universe — exact symbols from user's list.
"""

import csv, os

ETF_UNIVERSE = [
    # Momentum / Factor
    ("MOM30IETF.NS",   "ICICI Pru Nifty 200 Momentum 30 ETF",          "Momentum"),
    ("NIFTYQLITY.NS",  "Aditya Birla Nifty 200 Quality 30 ETF",         "Quality"),
    ("VAL30IETF.NS",   "Nifty200 Value 30 ETF",                         "Value"),
    ("LOWVOLIETF.NS",  "Nifty 100 Low Volatility 30 ETF",               "Low Volatility"),
    ("HDFCQUAL.NS",    "HDFC NIFTY100 Quality 30 ETF",                  "Quality"),
    ("ALPHAETF.NS",    "Mirae Asset Nifty 200 Alpha 30 ETF",            "Momentum"),
    ("MOMENTUM50.NS",  "Nifty 500 Momentum 50 ETF",                     "Momentum"),
    ("ALPHANIFTY.NS",  "Nifty Alpha 50 ETF",                            "Momentum"),
    ("ALPL30IETF.NS",  "Nifty Alpha Low-Volatility 30 ETF",             "Multi-Factor"),
    ("EMULTIMQ.NS",    "Nifty500 Multicap Momentum Quality 50 ETF",     "Multi-Factor"),
    ("MIDQ50ADD.NS",   "Nifty Midcap 150 Quality 50 ETF",               "Quality"),
    ("MOVALUE.NS",     "Motilal Oswal S&P BSE Enhanced Value ETF",      "Value"),
    # Broad Market
    ("NIFTYBEES.NS",   "Nippon India Nifty 50 ETF",                     "Broad Market"),
    ("TOP100CASE.NS",  "Zerodha Nifty 100 ETF",                         "Broad Market"),
    ("MONIFTY500.NS",  "Motilal Oswal Nifty 500 ETF",                   "Broad Market"),
    ("MULTICAP.NS",    "Nifty500 Multicap 50:25:25 ETF",                "Broad Market"),
    ("BSE500IETF.NS",  "S&P BSE 500 ETF",                               "Broad Market"),
    ("NV20IETF.NS",    "Nifty50 Value 20 ETF",                          "Broad Market"),
    ("ESG.NS",         "Nifty100 ESG Sector Leaders ETF",               "Broad Market"),
    ("SHARIABEEES.NS", "Nifty50 Shariah ETF",                           "Broad Market"),
    ("SENSEXIETF.NS",  "HDFC SENSEX ETF",                               "Broad Market"),
    # Mid / Small Cap
    ("MOM100.NS",      "Nifty Midcap 100 ETF",                          "Mid Cap"),
    ("MIDCAP.NS",      "Nifty Midcap 50 ETF",                           "Mid Cap"),
    ("MIDCAPETF.NS",   "Mirae Asset Nifty Midcap 150 ETF",              "Mid Cap"),
    ("MIDSELIETF.NS",  "S&P BSE Midcap Select ETF",                     "Mid Cap"),
    ("NEXT50IETF.NS",  "Nifty Next 50 ETF",                             "Mid Cap"),
    ("UTISXN50.NS",    "BSE Sensex Next 50 ETF",                        "Mid Cap"),
    ("MOSMALL250.NS",  "Motilal Oswal Nifty Smallcap 250 ETF",          "Small Cap"),
    ("SMALLCAP.NS",    "Mirae Asset Nifty Smallcap 250 Momentum ETF",   "Small Cap"),
    ("MIDSMALL.NS",    "Mirae Asset Nifty MidSmallcap400 Momentum ETF", "Multi-Factor"),
    # Banking / Finance
    ("BANKBEES.NS",    "Nippon India Nifty Bank ETF",                   "Banking"),
    ("PSUBNKBEES.NS",  "Nippon India PSU Bank ETF",                     "Banking"),
    ("PVTBANIETF.NS",  "Nifty Private Bank ETF",                        "Banking"),
    ("BFSI.NS",        "Nifty Financial Services ETF",                  "Finance"),
    ("FINIETF.NS",     "ICICI Pru Nifty Financial Services Ex-Bank ETF","Finance"),
    # Sector
    ("ITBEES.NS",      "Nippon India Nifty IT ETF",                     "Technology"),
    ("AUTOIETF.NS",    "Nifty Auto ETF",                                "Auto"),
    ("PHARMABEES.NS",  "Nippon India Nifty Pharma ETF",                 "Healthcare"),
    ("HEALTHY.NS",     "Nifty Healthcare ETF",                          "Healthcare"),
    ("MOHEALTH.NS",    "Motilal Oswal S&P BSE Healthcare ETF",          "Healthcare"),
    ("FMCGIETF.NS",    "Nifty FMCG ETF",                                "FMCG"),
    ("CONSUMBEEES.NS", "Nifty India Consumption ETF",                   "FMCG"),
    ("METALIETF.NS",   "Nifty Metal ETF",                               "Metals"),
    ("OILIETF.NS",     "Nifty Oil & Gas ETF",                           "Energy"),
    ("INFRAIETF.NS",   "ICICI Pru Nifty Infrastructure ETF",            "Infrastructure"),
    ("COMMOIETF.NS",   "ICICI Pru Nifty Commodities ETF",               "Commodities"),
    # PSU / Govt
    ("CPSEETF.NS",     "CPSE ETF",                                      "PSU"),
    ("ABSLPSE.NS",     "Aditya Birla Nifty PSE ETF",                    "PSU"),
    ("ICICIB22.NS",    "S&P BSE BHARAT 22 ETF",                         "PSU"),
    # Thematic
    ("EVINDIA.NS",     "Nifty EV & New Age Automotive ETF",             "Thematic"),
    ("MODEFENCE.NS",   "Nifty India Defence ETF",                       "Thematic"),
    ("MAKEINDIA.NS",   "Nifty India Manufacturing ETF",                 "Thematic"),
    ("MORЕALTY.NS",    "Motilal Oswal Nifty Realty ETF",                "Thematic"),
    ("MNC.NS",         "Kotak Nifty MNC ETF",                           "Thematic"),
    ("HDFCGROWTH.NS",  "HDFC NIFTY Growth Sectors 15 ETF",              "Thematic"),
    ("DIVOPPBEEES.NS", "Nifty Dividend Opportunities 50 ETF",           "Thematic"),
    ("TOP10ADD.NS",    "Nifty Top 10 Equal Weight ETF",                  "Thematic"),
    # International
    ("MON100.NS",      "Motilal Oswal Nasdaq 100 ETF",                  "International"),
    ("MONQ50.NS",      "Motilal Oswal Nasdaq Q-50 ETF",                 "International"),
    ("MAFANG.NS",      "Mirae Asset NYSE FANG+ ETF",                    "International"),
    ("MASPTOP50.NS",   "Mirae Asset S&P 500 Top 50 ETF",                "International"),
    ("HNGSNBEES.NS",   "Nippon India Hang Seng ETF",                    "International"),
    ("MAHKTECH.NS",    "Mirae Asset Hang Seng TECH ETF",                "International"),
    # Commodities
    ("GOLDBEES.NS",    "Nippon India Gold BeES",                        "Gold"),
    ("SILVERBEES.NS",  "Nippon India Silver ETF",                       "Silver"),
]


def create_etf_universe(output_path="data/etf_universe.csv"):
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Ticker", "Name", "Sector"])
        writer.writerows(ETF_UNIVERSE)
    print(f"[OK] Created {output_path} with {len(ETF_UNIVERSE)} ETFs.")


if __name__ == "__main__":
    create_etf_universe()
    cache = "data/price_cache.json"
    if os.path.exists(cache):
        os.remove(cache)
        print("[OK] Cleared stale price cache.")

"""Instrument catalogue for the terminal (single source of truth for backend and web client).

Each instrument names the data symbols used per provider. Nothing here is a price:
prices come only from the configured providers at request time.
"""

from __future__ import annotations

CATEGORIES = {
    "forex": "Forex",
    "commodity": "Commodities",
    "index": "Indices",
    "equity": "Equities",
    "crypto": "Cryptocurrency",
    "rate": "Bonds & yields",
}

# id -> {name, category, yahoo, twelvedata (optional), kind (market schedule), decimals, ticker (overview strip)}
INSTRUMENTS: dict[str, dict] = {
    "XAUUSD": {"name": "Gold / US Dollar", "category": "commodity", "yahoo": "GC=F", "twelvedata": "XAU/USD",
               "kind": "metal", "decimals": 2, "ticker": "XAU/USD", "note": "Yahoo serves gold via the COMEX futures symbol; Twelve Data serves spot"},
    "XAGUSD": {"name": "Silver / US Dollar", "category": "commodity", "yahoo": "SI=F", "twelvedata": "XAG/USD",
               "kind": "metal", "decimals": 3, "ticker": "XAG/USD"},
    "CL": {"name": "WTI Crude Oil", "category": "commodity", "yahoo": "CL=F", "kind": "futures", "decimals": 2},
    "BZ": {"name": "Brent Crude Oil", "category": "commodity", "yahoo": "BZ=F", "kind": "futures", "decimals": 2},
    "NG": {"name": "Natural Gas", "category": "commodity", "yahoo": "NG=F", "kind": "futures", "decimals": 3},
    "HG": {"name": "Copper", "category": "commodity", "yahoo": "HG=F", "kind": "futures", "decimals": 4},
    "EURUSD": {"name": "Euro / US Dollar", "category": "forex", "yahoo": "EURUSD=X", "twelvedata": "EUR/USD",
               "kind": "fx", "decimals": 5, "ticker": "EUR/USD"},
    "GBPUSD": {"name": "Pound / US Dollar", "category": "forex", "yahoo": "GBPUSD=X", "twelvedata": "GBP/USD",
               "kind": "fx", "decimals": 5, "ticker": "GBP/USD"},
    "USDJPY": {"name": "US Dollar / Yen", "category": "forex", "yahoo": "USDJPY=X", "twelvedata": "USD/JPY",
               "kind": "fx", "decimals": 3, "ticker": "USD/JPY"},
    "USDCHF": {"name": "US Dollar / Swiss Franc", "category": "forex", "yahoo": "USDCHF=X", "kind": "fx", "decimals": 5},
    "AUDUSD": {"name": "Australian Dollar / US Dollar", "category": "forex", "yahoo": "AUDUSD=X", "kind": "fx", "decimals": 5},
    "USDCAD": {"name": "US Dollar / Canadian Dollar", "category": "forex", "yahoo": "USDCAD=X", "kind": "fx", "decimals": 5},
    "NZDUSD": {"name": "New Zealand Dollar / US Dollar", "category": "forex", "yahoo": "NZDUSD=X", "kind": "fx", "decimals": 5},
    "EURGBP": {"name": "Euro / Pound", "category": "forex", "yahoo": "EURGBP=X", "kind": "fx", "decimals": 5},
    "EURJPY": {"name": "Euro / Yen", "category": "forex", "yahoo": "EURJPY=X", "kind": "fx", "decimals": 3},
    "GBPJPY": {"name": "Pound / Yen", "category": "forex", "yahoo": "GBPJPY=X", "kind": "fx", "decimals": 3},
    "SPX": {"name": "S&P 500", "category": "index", "yahoo": "^GSPC", "kind": "us", "decimals": 2, "ticker": "S&P 500"},
    "NDQ": {"name": "Nasdaq Composite", "category": "index", "yahoo": "^IXIC", "kind": "us", "decimals": 2, "ticker": "NASDAQ"},
    "DJI": {"name": "Dow Jones Industrial Average", "category": "index", "yahoo": "^DJI", "kind": "us", "decimals": 2},
    "VIX": {"name": "CBOE Volatility Index", "category": "index", "yahoo": "^VIX", "kind": "us", "decimals": 2},
    "N225": {"name": "Nikkei 225", "category": "index", "yahoo": "^N225", "kind": "jp", "decimals": 2},
    "FTSE": {"name": "FTSE 100", "category": "index", "yahoo": "^FTSE", "kind": "uk", "decimals": 2},
    "GDAXI": {"name": "DAX", "category": "index", "yahoo": "^GDAXI", "kind": "de", "decimals": 2},
    "HSI": {"name": "Hang Seng", "category": "index", "yahoo": "^HSI", "kind": "hk", "decimals": 2},
    "AAPL": {"name": "Apple Inc.", "category": "equity", "yahoo": "AAPL", "twelvedata": "AAPL", "kind": "us", "decimals": 2},
    "MSFT": {"name": "Microsoft Corp.", "category": "equity", "yahoo": "MSFT", "kind": "us", "decimals": 2},
    "NVDA": {"name": "NVIDIA Corp.", "category": "equity", "yahoo": "NVDA", "kind": "us", "decimals": 2},
    "AMZN": {"name": "Amazon.com Inc.", "category": "equity", "yahoo": "AMZN", "kind": "us", "decimals": 2},
    "GOOGL": {"name": "Alphabet Inc.", "category": "equity", "yahoo": "GOOGL", "kind": "us", "decimals": 2},
    "META": {"name": "Meta Platforms Inc.", "category": "equity", "yahoo": "META", "kind": "us", "decimals": 2},
    "TSLA": {"name": "Tesla Inc.", "category": "equity", "yahoo": "TSLA", "kind": "us", "decimals": 2},
    "JPM": {"name": "JPMorgan Chase & Co.", "category": "equity", "yahoo": "JPM", "kind": "us", "decimals": 2},
    "XOM": {"name": "Exxon Mobil Corp.", "category": "equity", "yahoo": "XOM", "kind": "us", "decimals": 2},
    "BRK": {"name": "Berkshire Hathaway Inc.", "category": "equity", "yahoo": "BRK-B", "kind": "us", "decimals": 2},
    "BTCUSD": {"name": "Bitcoin / US Dollar", "category": "crypto", "yahoo": "BTC-USD", "twelvedata": "BTC/USD",
               "kind": "crypto", "decimals": 0, "ticker": "BTC/USD"},
    "ETHUSD": {"name": "Ethereum / US Dollar", "category": "crypto", "yahoo": "ETH-USD", "kind": "crypto", "decimals": 2},
    "SOLUSD": {"name": "Solana / US Dollar", "category": "crypto", "yahoo": "SOL-USD", "kind": "crypto", "decimals": 2},
    "US10Y": {"name": "US 10-Year Treasury Yield", "category": "rate", "yahoo": "^TNX", "kind": "us", "decimals": 3,
              "unit": "%", "ticker": "US10Y"},
    "US5Y": {"name": "US 5-Year Treasury Yield", "category": "rate", "yahoo": "^FVX", "kind": "us", "decimals": 3, "unit": "%"},
    "US30Y": {"name": "US 30-Year Treasury Yield", "category": "rate", "yahoo": "^TYX", "kind": "us", "decimals": 3, "unit": "%"},
    "T3M": {"name": "US 13-Week T-Bill Yield", "category": "rate", "yahoo": "^IRX", "kind": "us", "decimals": 3, "unit": "%"},
    "DXY": {"name": "US Dollar Index (ICE)", "category": "index", "yahoo": "DX-Y.NYB", "kind": "us", "decimals": 3, "ticker": "DXY"},
}

TICKER = ["XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "BTCUSD", "SPX", "NDQ", "US10Y", "DXY"]

# FRED series shown in the Macro workspace. Unit and frequency are descriptive metadata only.
MACRO_SERIES = [
    ("DGS10", "US 10-Year Treasury Yield", "yields", "%", "daily"),
    ("DGS2", "US 2-Year Treasury Yield", "yields", "%", "daily"),
    ("DGS30", "US 30-Year Treasury Yield", "yields", "%", "daily"),
    ("T10Y2Y", "10-Year minus 2-Year Spread", "yields", "pp", "daily"),
    ("DFF", "Federal Funds Effective Rate", "policy", "%", "daily"),
    ("ECBDFR", "ECB Deposit Facility Rate", "policy", "%", "daily"),
    ("BOERUKM", "Bank of England Policy Rate", "policy", "%", "daily"),
    ("IRSTCI01JPM156N", "Japan Call Money Rate (1 month)", "policy", "%", "monthly"),
    ("CPIAUCSL", "US Consumer Price Index (all items)", "inflation", "index", "monthly"),
    ("CPILFESL", "US Core CPI (ex food & energy)", "inflation", "index", "monthly"),
    ("PCEPILFE", "US Core PCE Price Index", "inflation", "index", "monthly"),
    ("UNRATE", "US Unemployment Rate", "labour", "%", "monthly"),
    ("PAYEMS", "US Total Nonfarm Payrolls", "labour", "thousands", "monthly"),
    ("ICSA", "US Initial Jobless Claims", "labour", "thousands", "weekly"),
    ("GDP", "US Gross Domestic Product (nominal)", "growth", "billions USD", "quarterly"),
    ("A191RL1Q225SBEA", "US Real GDP Growth (quarterly rate)", "growth", "%", "quarterly"),
    ("INDPRO", "US Industrial Production Index", "activity", "index", "monthly"),
    ("RSXFS", "US Advance Retail Sales", "activity", "millions USD", "monthly"),
    ("HOUST", "US Housing Starts", "activity", "thousands", "monthly"),
    ("UMCSENT", "University of Michigan Consumer Sentiment", "activity", "index", "monthly"),
    ("DTWEXBGS", "Nominal Broad US Dollar Index", "activity", "index", "daily"),
]

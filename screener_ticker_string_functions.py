"""
screener_tickerstring_functions.py

Functions for screener.py that load and manipulate ticker strings 

This file exists because I need to use these functions at the beginning of 
  screener.py but I don't want to clutter the top of that file 
"""

import csv
from pathlib import Path

# Relative paths from this file to the data/ folder  
DATA_PATH = Path(__file__).parent / "data"
INPUT_PATH = DATA_PATH / "input"

# Read a CSV file and produce one CSV string of uppercase tickers 
def create_ticker_string_from_file(filename: str) -> str:
    tickers_file = INPUT_PATH / filename
    return ", ".join(
        ticker.strip()
        for ticker in tickers_file.read_text().split(",")
        if ticker.strip()  # If line had extra commma at end, ignore it
    )


# Combine several strings of tickers into one large one 
def combine_ticker_strings(*ticker_strings: str) -> str:
    seen: dict[str, None] = {}  # No duplicates. 
    for blob in ticker_strings:
        for raw in blob.split(","):
            ticker = raw.strip().upper()
            if ticker:
                seen[ticker] = None
    return ", ".join(seen)

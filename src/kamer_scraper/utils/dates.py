import re
import pandas as pd
from datetime import datetime

MONTHS_NL = {
    "januari": 1, "februari": 2, "maart": 3, "april": 4, "mei": 5, "juni": 6,
    "juli": 7, "augustus": 8, "september": 9, "oktober": 10, "november": 11, "december": 12
}
DATE_RE = re.compile(r"(\d{1,2})\s+([a-zà-ÿ]+)\s+(\d{4})", re.I)

def parse_nl_date(s: str) -> pd.Timestamp:
    m = DATE_RE.search(s)
    if not m:
        raise ValueError(f"Cannot parse date: {s}")
    d, mth, y = m.groups()
    return pd.Timestamp(datetime(int(y), MONTHS_NL[mth.lower()], int(d)))

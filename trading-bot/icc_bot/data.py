"""Prices. Kraken's public feed for paper trading, Binance's public archive for backtests. No account or key needed."""
import csv
import io
import json
import re
import time
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .strategy import TIMEFRAMES, Candle

ARCHIVE = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
KRAKEN = "https://api.kraken.com/0/public/OHLC"


def _get(url, tries=4):
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                return r.read()
        except OSError:
            if attempt == tries - 1:
                raise
            time.sleep(2 ** attempt)


# ---- live prices ----

def parse_kraken(payload, timeframe, now):
    """Closed candles only: the last row is always the unfinished one, and we check the clock too."""
    if payload.get("error"):
        raise OSError("Kraken said: " + "; ".join(payload["error"]))
    rows = next(v for k, v in payload["result"].items() if k != "last")
    out = [Candle(int(r[0]), *(float(x) for x in r[1:5])) for r in rows[:-1]]
    return [c for c in out if c.time + TIMEFRAMES[timeframe] <= now]


def kraken_candles(symbol, timeframe, now=None):
    url = f"{KRAKEN}?pair={symbol}&interval={TIMEFRAMES[timeframe] // 60}"
    return parse_kraken(json.loads(_get(url)), timeframe, now or time.time())


# ---- saved candles ----

def load(path):
    if not Path(path).exists():
        return []
    with open(path, newline="") as f:
        return [Candle(int(r[0]), *(float(x) for x in r[1:])) for r in csv.reader(f)]


def append(path, candles):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", newline="") as f:
        csv.writer(f).writerows(candles)


def resample(hourly, timeframe):
    """Build 4h or daily candles (UTC) from hourly ones. The last, unfinished one is left out."""
    size, out = TIMEFRAMES[timeframe], []
    for c in hourly:
        start = c.time - c.time % size
        if out and out[-1].time == start:
            p = out[-1]
            out[-1] = Candle(start, p.open, max(p.high, c.high), min(p.low, c.low), c.close)
        else:
            out.append(Candle(start, *c[1:]))
    if out and hourly[-1].time + 3600 < out[-1].time + size:
        out.pop()
    return out


# ---- history for backtests ----

def _month(key):
    with zipfile.ZipFile(io.BytesIO(_get(f"{ARCHIVE}/{key}"))) as z:
        text = z.read(z.namelist()[0]).decode()
    rows = []
    for r in csv.reader(io.StringIO(text)):
        if r and r[0].isdigit():
            t = int(r[0])
            t //= 1_000_000 if t > 1e14 else 1000  # newer files use microseconds
            rows.append(Candle(t, *(float(x) for x in r[1:5])))
    return rows


def download(symbol, path, interval="1h"):
    """Full history for one market, saved as a CSV file."""
    def keys(kind, start=""):
        prefix = f"data/spot/{kind}/klines/{symbol}/{interval}/{symbol}-{interval}-{start}"
        listing = _get(f"{ARCHIVE}?prefix={prefix}&max-keys=1000").decode()
        return [k for k in re.findall(r"<Key>([^<]+)</Key>", listing) if k.endswith(".zip")]
    months = keys("monthly")
    last = re.search(r"(\d{4})-(\d\d)\.zip$", months[-1])
    y, m = int(last[1]), int(last[2])
    days = keys("daily", f"{y + m // 12}-{m % 12 + 1:02d}")
    with ThreadPoolExecutor(8) as pool:
        rows = {c.time: c for part in pool.map(_month, months + days) for c in part}
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).unlink(missing_ok=True)
    append(path, [rows[t] for t in sorted(rows)])
    return len(rows)

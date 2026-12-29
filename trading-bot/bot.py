#!/usr/bin/env python3
"""ICC paper trading bot. Real prices, pretend money.

  python3 bot.py paper        run the bot (Ctrl+C to stop, run again to carry on)
  python3 bot.py paper --once check once and exit, for use with a scheduler
  python3 bot.py status       balance, open trades and results so far
  python3 bot.py resume       allow new trades again after the drawdown limit was hit (stop the bot first)
  python3 bot.py download     get price history for backtests
  python3 bot.py backtest     test the rules on that history
"""
import argparse
import csv
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from icc_bot import data
from icc_bot.engine import Engine, describe, events
from icc_bot.paper import PaperBot, stamp
from icc_bot.report import summary

HERE = Path(__file__).resolve().parent


def backtest(cfg, folder, since=None):
    candles = {}
    for m in cfg["markets"]:
        hourly = data.load(folder / f"{m}-1h.csv")
        if not hourly:
            sys.exit(f"No price history for {m}. Run: python3 bot.py download")
        candles[m] = {tf: hourly if tf == "1h" else data.resample(hourly, tf)
                      for tf in {t for p in cfg["chart_pairs"] for t in p} | {"1h"}}
    limit, cfg = cfg["max_drawdown_halt_pct"], {**cfg, "max_drawdown_halt_pct": 100}
    e = Engine(cfg)
    start = min(c["1h"][0].time for c in candles.values())
    for closed_at, _, m, tf, c in events(candles):
        e.on_candle(m, tf, c, trade=since is None or closed_at > since)
    trades, peak, stop = e.account.closed, cfg["starting_balance"], None
    for t in trades:
        peak = max(peak, t["balance"])
        if stop is None and t["balance"] <= peak * (1 - limit / 100):
            stop = t["closed"]
    print(f"Backtest from {stamp(since or start)[:10]}")
    print(summary(trades, cfg["starting_balance"]))
    if stop:
        print(f"The {limit}% drawdown limit would have stopped the bot on {stamp(stop)[:10]}. "
              "The figures above ignore that and carry on.")
    return trades


def status(cfg, folder):
    f = folder / "account.json"
    if not f.exists():
        return print("The bot has not run yet. Start it with: python3 bot.py paper")
    s = json.loads(f.read_text())
    a = s["account"]
    print(f"Pretend balance {a['balance']:,.2f}   last checked {stamp(s['done_until'])}"
          + ("   HALTED (python3 bot.py resume)" if a["halted"] else ""))
    for m, t in a["positions"].items():
        print(f"Open: {m} {describe(t)}, since {stamp(t['opened'])}")
    if not a["positions"]:
        print("No open trades.")
    trades = []
    if (folder / "trades.csv").exists():
        with open(folder / "trades.csv", newline="") as h:
            for r in csv.DictReader(h):
                trades.append({**r, "side": int(r["side"]), "closed": int(r["closed"]),
                               **{k: float(r[k]) for k in ("r", "pnl", "balance")}})
    print(summary(trades, cfg["starting_balance"]))


def resume(folder):
    f = folder / "account.json"
    if not f.exists():
        sys.exit("The bot has not run yet.")
    s = json.loads(f.read_text())
    s["account"].update(halted=False, peak=s["account"]["balance"])
    f.write_text(json.dumps(s, indent=1))
    print("New trades are allowed again. The drawdown limit now counts from the current balance.")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices="paper status resume download backtest".split())
    p.add_argument("--once", action="store_true", help="with paper: check once and exit")
    p.add_argument("--config", type=Path, default=HERE / "config.json")
    a = p.parse_args()
    cfg = json.loads(a.config.read_text())
    if a.command == "paper":
        bot = PaperBot(cfg, HERE / "state")
        try:
            bot.step() if a.once else bot.run()
        except OSError as e:
            sys.exit(f"Could not get prices ({e}). Nothing was changed; try again later.")
        except KeyboardInterrupt:
            print("\nStopped. Run the same command to carry on.")
    elif a.command == "status":
        status(cfg, HERE / "state")
    elif a.command == "resume":
        resume(HERE / "state")
    elif a.command == "download":
        with ThreadPoolExecutor() as pool:
            jobs = {m: pool.submit(data.download, i["archive"], HERE / "data" / f"{m}-1h.csv")
                    for m, i in cfg["markets"].items()}
            for m, job in jobs.items():
                print(f"{m}: {job.result():,} hourly candles")
    else:
        backtest(cfg, HERE / "data")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Paper trading bot. Real prices, pretend money.

  python3 bot.py paper        run the bot (Ctrl+C to stop, run again to carry on)
  python3 bot.py paper --once check once and exit, for use with a scheduler
  python3 bot.py status       balance, holdings and results so far
  python3 bot.py resume       trade again after the drawdown limit was hit (stop the bot first)
  python3 bot.py download     get price history for backtests
  python3 bot.py backtest     test the rules on that history

It follows the momentum rules. Add --rules icc to any command for the ICC checklist instead.
Each set of rules has its own pretend account, so both can run at the same time.
"""
import argparse
import csv
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from icc_bot import data, settings
from icc_bot.engine import Engine, describe, events, play
from icc_bot.momentum import MomentumEngine
from icc_bot.paper import PaperBot, stamp
from icc_bot.report import growth, summary

HERE = Path(__file__).resolve().parent


def history(folder, market, tf):
    candles = data.load(folder / f"{market}-{tf}.csv")
    if not candles:
        sys.exit(f"No price history for {market}. Run the download command first, with the same --rules.")
    return candles


def backtest_icc(cfg, folder, since=None):
    candles = {}
    for m in cfg["markets"]:
        hourly = history(folder, m, "1h")
        candles[m] = {tf: hourly if tf == "1h" else data.resample(hourly, tf)
                      for tf in {t for p in cfg["chart_pairs"] for t in p} | {"1h"}}
    limit, cfg = cfg["max_drawdown_halt_pct"], {**cfg, "max_drawdown_halt_pct": 100}
    e = Engine(cfg)
    start = min(c["1h"][0].time for c in candles.values())
    for closed_at, _, m, tf, c in events(candles):
        e.on_candle(m, tf, c, trade=since is None or closed_at > since)
    trades = e.account.closed
    print(f"ICC backtest from {stamp(since or start)[:10]}")
    print(summary(trades, cfg["starting_balance"]))
    limit_note(limit, cfg["starting_balance"], [(t["closed"], t["balance"]) for t in trades])
    return trades


def backtest_momentum(cfg, folder, since=None):
    """Starts in 2022 unless told otherwise: the rule was chosen on the years before."""
    since = since or int(datetime(2022, 1, 1, tzinfo=timezone.utc).timestamp())
    evs = events({m: {"1d": history(folder, m, "1d")} for m in cfg["markets"]})
    limit, cfg = cfg["max_drawdown_halt_pct"], {**cfg, "max_drawdown_halt_pct": 100}
    e = MomentumEngine(cfg)
    play(e, [x for x in evs if x[0] < since], lambda m, tf: False)
    play(e, [x for x in evs if x[0] >= since])
    print(f"Momentum backtest from {stamp(since)[:10]}")
    print(growth(e.days, cfg["starting_balance"]))
    if len(e.account.hold_from) < len(cfg["markets"]):
        print(f"Buy and hold here is only {', '.join(e.account.hold_from)}: the others had no prices yet on the first day.")
    print(f"Trades {len(e.trades)}   costs paid {sum(t['cost'] for t in e.trades):,.2f}")
    limit_note(limit, cfg["starting_balance"], [(d["time"], d["balance"]) for d in e.days])
    return e


def limit_note(limit, start, balances):
    peak = start
    for t, b in balances:
        peak = max(peak, b)
        if b <= peak * (1 - limit / 100):
            return print(f"The {limit}% drawdown limit would have stopped the bot on {stamp(t)[:10]}. "
                         "The figures above ignore that and carry on.")


def read_rows(path, *numbers):
    if not path.exists():
        return []
    with open(path, newline="") as h:
        return [{**r, **{k: float(r[k]) for k in numbers}} for r in csv.DictReader(h)]


def status(cfg, folder):
    f = folder / "account.json"
    if not f.exists():
        return print("The bot has not run yet with these rules. Start it with: python3 bot.py paper")
    s = json.loads(f.read_text())
    a = s["account"]
    halted = "   HALTED (see the resume command)" if a["halted"] else ""
    if cfg["rules"] == "icc":
        print(f"ICC   pretend balance {a['balance']:,.2f}   last checked {stamp(s['done_until'])}{halted}")
        for m, t in a["positions"].items():
            print(f"Open: {m} {describe(t)}, since {stamp(t['opened'])}")
        if not a["positions"]:
            print("No open trades.")
        rows = read_rows(folder / "trades.csv", "r", "pnl", "balance", "closed", "side")
        return print(summary(rows, cfg["starting_balance"]))
    w = MomentumEngine(cfg, a).account
    print(f"Momentum   pretend balance {w.balance:,.2f}   prices up to {stamp(s['done_until'])}{halted}")
    for m in w.prices:
        value = w.units.get(m, 0) * w.prices[m]
        print(f"  {m:5} {value:9,.2f}  {value / w.balance:4.0%}   higher than {w.ups.get(m, 0)} of {len(cfg['look_back_days'])} look-backs")
    print(f"  Cash  {w.cash:9,.2f}  {w.cash / w.balance:4.0%}")
    days = read_rows(folder / "balance.csv", "time", "balance", "buy_and_hold")
    print(growth(days, cfg["starting_balance"]) if days else "No trades yet. The first come after the next daily close, 00:00 UTC.")


def resume(cfg, folder):
    f = folder / "account.json"
    if not f.exists():
        sys.exit("The bot has not run yet with these rules.")
    s = json.loads(f.read_text())
    balance = s["account"]["balance"] if cfg["rules"] == "icc" else MomentumEngine(cfg, s["account"]).account.balance
    s["account"].update(halted=False, peak=balance)
    f.write_text(json.dumps(s, indent=1))
    print("The bot can trade again. The drawdown limit now counts from the current balance.")


def move_old_state(state):
    """The first version of the bot only knew ICC and kept its files directly in state/."""
    if (state / "account.json").exists() and not (state / "icc").exists():
        (state / "icc").mkdir()
        for name in ("account.json", "trades.csv", "log.txt", "candles"):
            if (state / name).exists():
                (state / name).rename(state / "icc" / name)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices="paper status resume download backtest".split())
    p.add_argument("--rules", choices=("momentum", "icc"), help="default: the one named in config.json")
    p.add_argument("--once", action="store_true", help="with paper: check once and exit")
    p.add_argument("--since", type=lambda d: int(datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()),
                   help="with backtest: first day to trade, like 2024-01-31")
    a = p.parse_args()
    cfg = settings.load(a.rules)
    move_old_state(HERE / "state")
    folder = HERE / "state" / cfg["rules"]
    if a.command == "paper":
        bot = PaperBot(cfg, folder)
        try:
            bot.step() if a.once else bot.run()
        except OSError as e:
            sys.exit(f"Could not get prices ({e}). Nothing was changed; try again later.")
        except KeyboardInterrupt:
            print("\nStopped. Run the same command to carry on.")
    elif a.command == "status":
        status(cfg, folder)
    elif a.command == "resume":
        resume(cfg, folder)
    elif a.command == "download":
        tf = "1h" if cfg["rules"] == "icc" else "1d"
        with ThreadPoolExecutor() as pool:
            jobs = {m: pool.submit(data.download, i["archive"], HERE / "data" / f"{m}-{tf}.csv", tf)
                    for m, i in cfg["markets"].items()}
            for m, job in jobs.items():
                print(f"{m}: {job.result():,} candles")
    else:
        (backtest_icc if cfg["rules"] == "icc" else backtest_momentum)(cfg, HERE / "data", a.since)


if __name__ == "__main__":
    main()

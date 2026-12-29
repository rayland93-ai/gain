#!/usr/bin/env python3
"""Trading bot. Practises with pretend money, and can trade for real on Kraken.

  python3 bot.py paper        run the bot (Ctrl+C to stop, run again to carry on)
  python3 bot.py paper --once check once and exit, for use with a scheduler
  python3 bot.py status       balance, holdings and results so far
  python3 bot.py resume       trade again after the drawdown limit was hit (stop the bot first)
  python3 bot.py download     get price history for backtests
  python3 bot.py backtest     test the rules on that history

It follows the momentum rules. Add --rules icc to any command for the ICC checklist instead.
Each set of rules has its own pretend account, so both can run at the same time.

Trading on Kraken (momentum only). Read "Trading for real" in README.md first:

  python3 bot.py connect      enter your Kraken key and check it
  python3 bot.py live         test mode: Kraken checks the orders, nothing is placed
  python3 bot.py live --real  REAL MONEY: places real orders
  python3 bot.py stop         off switch: no more trades (add --sell to also sell what the bot holds)
  python3 bot.py start        switch it back on, also after the bot stopped itself
"""
import argparse
import csv
import getpass
import json
import socket
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from icc_bot import data, kraken, settings
from icc_bot.engine import Engine, describe, events, play
from icc_bot.kraken import Kraken, Refused
from icc_bot.live import LiveBot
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
    show_wallet(cfg, f"Momentum   pretend balance {{:,.2f}}   prices up to {stamp(s['done_until'])}{halted}", a, folder,
                cfg["starting_balance"], "No trades yet. The first come after the next daily close, 00:00 UTC.")


def live_status(cfg, state):
    for name, title in (("live", "REAL MONEY"), ("live-test", "Kraken test mode")):
        f = state / name / "account.json"
        if f.exists():
            s = json.loads(f.read_text())
            off = state / name / "STOP"
            print()
            show_wallet(cfg, f"{title}   bot's balance {{:,.2f}}"
                        + (f"   OFF: {off.read_text()}" if off.exists() else "")
                        + ("   HALTED at the drawdown limit" if s["wallet"]["halted"] else ""),
                        s["wallet"], state / name, s["money"], "No finished day yet.")


def show_wallet(cfg, title, saved, folder, start, nothing):
    w = MomentumEngine(cfg, saved).account
    print(title.format(w.balance))
    for m in w.prices:
        value = w.units.get(m, 0) * w.prices[m]
        print(f"  {m:5} {value:9,.2f}  {value / w.balance:4.0%}   higher than {w.ups.get(m, 0)} of {len(cfg['look_back_days'])} look-backs")
    print(f"  Cash  {w.cash:9,.2f}  {w.cash / w.balance:4.0%}")
    days = read_rows(folder / "balance.csv", "time", "balance", "buy_and_hold")
    print(growth(days, start) if days else nothing)


def resume(cfg, folder):
    f = folder / "account.json"
    if not f.exists():
        sys.exit("The bot has not run yet with these rules.")
    s = json.loads(f.read_text())
    balance = s["account"]["balance"] if cfg["rules"] == "icc" else MomentumEngine(cfg, s["account"]).account.balance
    s["account"].update(halted=False, peak=balance)
    f.write_text(json.dumps(s, indent=1))
    print("The bot can trade again. The drawdown limit now counts from the current balance.")


# ---- Kraken ----

def connect(cfg):
    print("""This needs an API key from Kraken: a password that lets a program use your account.

On kraken.com, open Settings > API and create a key. Switch on only:
  - Query funds
  - Query open orders & trades
  - Query closed orders & trades
  - Create & modify orders
  - Cancel & close orders
Leave WITHDRAW off. Never paste the key into a chat, an email or a website.
""")
    k = Kraken(input("API key: ").strip(), getpass.getpass("Private key (stays hidden while you paste it): ").strip())
    try:
        k.check_key()
        symbols = {m: i["kraken"] for m, i in cfg["markets"].items()}
        patient, instant = k.fees(symbols)
        rules, quotes = k.markets(symbols), k.quotes(symbols)
        for m, r in rules.items():
            try:
                k.private("AddOrder", validate="true", pair=r["symbol"], type="buy", ordertype="limit", oflags="fciq,post",
                          volume=f"{r['min_units']:.8f}", price=f"{quotes[m]['bid']:.{r['decimals']}f}")
                print(f"  {m}: Kraken accepts a test order (nothing was placed)")
            except Refused as e:
                if "Permission" in str(e):
                    raise Refused(f"The key needs the permission 'Create & modify orders' ({e}).")
                print(f"  {m}: Kraken would refuse an order: {e}")
        dollars = k.balances().get("ZUSD", 0)
    except (Refused, OSError, ValueError) as e:  # ValueError: the private key is not a real one
        sys.exit(f"Not saved. {e}")
    kraken.save_key(k.key, k.secret)
    print(f"""
The key works, and it can't withdraw money. Saved on this computer in {kraken.KEY_FILE}
US dollars in your account: {dollars:,.2f}. Your fee: {patient:.2f}% for patient orders, {instant:.2f}% for instant ones.
Next, run test mode: python3 bot.py live""")


def only_one():
    """Two bots on one account would trade against each other. The port is freed when the program ends."""
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", 47653))
    except OSError:
        sys.exit("The Kraken bot is already running on this computer.")
    return s


def live(cfg, state, real, once):
    k = kraken.load_key()
    if not k:
        sys.exit("No Kraken key yet. Run: python3 bot.py connect")
    lock = only_one()  # noqa: F841 (kept open until the program ends)
    k.check_key()
    folder = state / ("live" if real else "live-test")
    if real and not (folder / "account.json").exists():
        agree(cfg, k, state)
    bot = LiveBot(cfg, folder, k, real)
    bot.save()
    print(f"{'REAL MONEY' if real else 'Test mode: nothing is placed'}. Trades once a day after 00:00 UTC. Ctrl+C to close.")
    if bot.stop_file.exists():
        print(f"The bot is switched off ({bot.stop_file.read_text()}). Switch it on with: python3 bot.py start")
    bot.step() if once else bot.run()


def agree(cfg, k, state):
    money, symbols = cfg["live"]["max_money"], {m: i["kraken"] for m, i in cfg["markets"].items()}
    if not (state / "live-test" / "account.json").exists():
        sys.exit("Run test mode first, without --real: python3 bot.py live")
    if money < 200:
        sys.exit("max_money in config.json is below 200. Many orders would be too small for Kraken.")
    b = k.balances()
    dollars = b.get("ZUSD", 0) + b.get("USD.F", 0)
    if dollars < money:
        sys.exit(f"max_money in config.json is {money:,.2f}, but your Kraken account has {dollars:,.2f} US dollars.")
    patient, instant = k.fees(symbols)
    print(f"""
YOU ARE ABOUT TO TRADE REAL MONEY.

- The bot will buy and sell on your Kraken account by itself, starting now, with {money:,.2f} US dollars.
- You can lose most of it. This rule is not proven: in testing it fell as much as 27%, more than half
  of all months lost money, and the future can be worse. Only use money you can afford to lose.
- Your fee is {patient:.2f}% to {instant:.2f}% on every trade. The test assumed 0.40%.
- It only sells coins it bought itself. Don't sell or move those by hand while it runs.
""")
    if input("Type TRADE REAL MONEY to go ahead: ").strip() != "TRADE REAL MONEY":
        sys.exit("Nothing was started.")


def switch(state, on, sell):
    folders = [f for f in (state / "live", state / "live-test") if (f / "account.json").exists()]
    if not folders:
        sys.exit("The Kraken bot has not run yet.")
    for f in folders:
        if not on:
            (f / "STOP").write_text("sell everything" if sell else "switched off")
            continue
        lock = only_one()  # the account file must not change under a running bot
        s = json.loads((f / "account.json").read_text())
        w = s["wallet"]
        if w["halted"]:
            w.update(halted=False, peak=w["cash"] + sum(n * w["prices"][m] for m, n in w["units"].items()))
            (f / "account.json").write_text(json.dumps(s, indent=1))
        (f / "STOP").unlink(missing_ok=True)
        lock.close()
    if on:
        return print("Switched on. Now start it with: python3 bot.py live --real   (or without --real for test mode)")
    print("Switched off. A running bot notices within 15 seconds and cancels any waiting order.")
    if sell:
        print("A running bot also sells what it holds. If it isn't running, run it once: python3 bot.py live --real --once")


def move_old_state(state):
    """The first version of the bot only knew ICC and kept its files directly in state/."""
    if (state / "account.json").exists() and not (state / "icc").exists():
        (state / "icc").mkdir()
        for name in ("account.json", "trades.csv", "log.txt", "candles"):
            if (state / name).exists():
                (state / name).rename(state / "icc" / name)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices="paper status resume download backtest connect live stop start".split())
    p.add_argument("--rules", choices=("momentum", "icc"), help="default: the one named in config.json")
    p.add_argument("--once", action="store_true", help="with paper or live: check once and exit")
    p.add_argument("--real", action="store_true", help="with live: REAL MONEY")
    p.add_argument("--sell", action="store_true", help="with stop: also sell what the bot holds")
    p.add_argument("--since", type=lambda d: int(datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()),
                   help="with backtest: first day to trade, like 2024-01-31")
    a = p.parse_args()
    kraken_command = a.command in ("connect", "live", "stop", "start")
    if kraken_command and a.rules == "icc":
        sys.exit("ICC can only be used with pretend money. It lost money in testing.")
    cfg = settings.load("momentum" if kraken_command else a.rules)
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
    elif a.command == "connect":
        connect(cfg)
    elif a.command == "live":
        try:
            live(cfg, HERE / "state", a.real, a.once)
        except (Refused, OSError, ValueError) as e:
            sys.exit(f"Stopped: {e}")
        except KeyboardInterrupt:
            print("\nClosed. A waiting order expires by itself. Run the same command to carry on.")
    elif a.command in ("stop", "start"):
        switch(HERE / "state", a.command == "start", a.sell)
    elif a.command == "status":
        status(cfg, folder)
        live_status(settings.load("momentum"), HERE / "state")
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

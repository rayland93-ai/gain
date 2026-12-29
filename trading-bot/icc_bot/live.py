"""Trades the momentum rule on Kraken.

In test mode Kraken checks every order but none is placed. In real mode the orders are real.

How it stays safe:
- It has its own purse: it starts with `max_money` and only ever sells coins it bought itself.
- An order is written to disk before it is sent. If the answer is lost or the computer stops, the bot
  first finds out what became of that order. It never sends an order again without knowing.
- Orders are limit orders, so a price jump cannot fill them at a silly price, and they expire by themselves.
- If anything doesn't add up it stops trading, says why, and waits for you.
"""
import csv
import json
import math
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from . import data
from .kraken import Refused
from .momentum import DAY, MomentumEngine, Wallet, plan


def stamp(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


class Stop(Exception):
    """Something needs a person. The bot stops trading until `python3 bot.py start`."""


class LiveBot:
    def __init__(self, cfg, folder, kraken, real, sleep=time.sleep, say=print, candles=None):
        self.cfg, self.live, self.k, self.real = cfg, cfg["live"], kraken, real
        self.sleep, self.say, self.dir = sleep, say, Path(folder)
        self.candles = candles or (lambda symbol, now: data.kraken_candles(symbol, "1d", now))
        self.symbols = {m: i["kraken"] for m, i in cfg["markets"].items()}
        self.dir.mkdir(parents=True, exist_ok=True)
        f = self.dir / "account.json"
        s = json.loads(f.read_text()) if f.exists() else {}
        self.money = s.get("money", self.live["max_money"])
        self.wallet = Wallet({"starting_balance": self.money}, s.get("wallet"))
        self.orders = s.get("orders", {})       # sent, result not yet booked
        self.day_done = s.get("day_done", 0)
        self.day = s.get("day", {"start": 0, "since": 0, "traded": 0})
        self.rules = None

    # ---- files ----

    @property
    def stop_file(self):
        return self.dir / "STOP"

    def save(self):
        tmp = self.dir / "account.tmp"
        with open(tmp, "w") as f:
            json.dump({"money": self.money, "wallet": self.wallet.to_dict(), "orders": self.orders,
                       "day_done": self.day_done, "day": self.day}, f, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.dir / "account.json")

    def log(self, text, t=None):
        line = f"{stamp(t or time.time())}  {'' if self.real else 'TEST  '}{text}"
        self.say(line)
        self.write("log.txt", lambda f: f.write(line + "\n"))

    def write(self, name, how):
        """A log that can't be written, say because it is open in Excel, must never disturb the trading."""
        try:
            with open(self.dir / name, "a", newline="") as f:
                how(f)
        except OSError as e:
            self.say(f"Could not write to {name} ({e})")

    def row(self, name, row):
        new = not (self.dir / name).exists()

        def add(f):
            w = csv.DictWriter(f, list(row))
            if new:
                w.writeheader()
            w.writerow(row)
        self.write(name, add)

    # ---- one visit ----

    def step(self):
        """Trade today's daily close if that hasn't been done yet. Safe to call as often as you like."""
        try:
            self.settle()
            wish = self.stop_file.read_text() if self.stop_file.exists() else None
            if wish is not None:
                if wish.startswith("sell") and self.wallet.units:
                    self.sell_everything()
                return
            now = self.k.time()
            today = now - now % DAY
            if self.day_done == today:
                return
            target = self.targets(now, today)
            if target is not None:
                self.trade(now, today, target)
        except Stop as e:
            self.stop_file.write_text(str(e))
            self.log(f"STOPPED: {e} No more trades until you run: python3 bot.py start")
            try:
                self.settle(cancel=True)
            except Stop:
                pass

    def targets(self, now, today):
        engine = MomentumEngine(self.cfg)
        for m, s in self.symbols.items():
            candles = self.candles(s, now)
            if not candles or candles[-1].time + DAY != today:
                if self.day.get("told") != today:
                    self.day["told"] = today
                    self.log(f"No daily price yet for {m}. Waiting for it.", now)
                return None
            for c in candles:
                engine.on_candle(m, "1d", c)
            self.sleep(1.1)
        target = engine.targets()
        self.wallet.ups = engine.account.ups
        return target

    def trade(self, now, today, target):
        if self.day["start"] != today:
            self.day = {"start": today, "since": now, "traded": 0}
        self.rules = self.k.markets(self.symbols)
        fee = self.k.fees(self.symbols)
        for _ in range(max(1, 50 // self.live["order_minutes"])):  # keep at it for most of an hour
            self.refresh()
            w = self.wallet
            if w.hold_from is None:
                w.hold_from = dict(w.prices)
            if w.hit_limit(self.cfg["max_drawdown_halt_pct"]):
                self.log("HALTED: the drawdown limit was reached. Selling everything.", now)
            now = self.k.time()
            instant = w.halted or now - self.day["since"] > self.live["patience_hours"] * 3600
            if not self.round({} if w.halted else target, instant, fee):
                self.day_done = today
                self.save()
                hold = w.hold_value(self.money)
                self.row("balance.csv", {"time": today, "balance": w.balance, "buy_and_hold": hold})
                self.log(f"Done for today. Balance {w.balance:,.2f}, buy and hold {hold:,.2f}", now)
                return
            if self.stop_file.exists():
                return
        # not finished: the next visit carries on

    def sell_everything(self):
        self.rules = self.k.markets(self.symbols)
        fee = self.k.fees(self.symbols)
        for _ in range(5):
            self.refresh()
            if not self.round({}, True, fee, stopping=True):
                break
        self.stop_file.write_text("switched off")
        self.save()
        self.log(f"Finished selling. Balance {self.wallet.balance:,.2f}"
                 + "".join(f". Still holding {n:.8g} {m}" for m, n in self.wallet.units.items()))

    def refresh(self):
        """Current prices, and a check that the coins and dollars the bot counts on are really there."""
        self.quote = self.k.quotes(self.symbols)
        w = self.wallet
        for m, q in self.quote.items():
            if not 0 < q["bid"] <= q["ask"] < q["bid"] * 1.02:
                raise ValueError(f"the {m} prices look wrong: buy {q['bid']}, sell {q['ask']}")
            w.prices[m] = (q["bid"] + q["ask"]) / 2
        for m in w.units:
            if m not in self.rules:
                raise Stop(f"The bot holds {m}, but it was removed from config.json. Put it back.")
        if not self.real:
            return
        have = self.k.balances()
        for m in list(w.units):
            r = self.rules[m]
            real = have.get(r["coin"], 0) + have.get(r["coin_name"] + ".F", 0)  # .F = earning rewards, still tradable
            if real < w.units[m] * 0.98:
                raise Stop(f"Kraken shows {real:.8g} {m}, but the bot bought {w.units[m]:.8g}. Were some sold or moved?")
            w.units[m] = min(w.units[m], real)
        dollars = have.get("ZUSD", 0) + have.get("USD.F", 0)
        if dollars < w.cash * 0.98 - 0.01:
            raise Stop(f"Kraken shows {dollars:,.2f} US dollars, but the bot counts on {w.cash:,.2f}.")
        w.cash = min(w.cash, dollars)

    # ---- orders ----

    def round(self, target, instant, fee, stopping=False):
        """Send one set of orders and book the results. Returns False when there is nothing left to do."""
        w, tried = self.wallet, 0
        moves = plan(w, target, self.cfg["min_trade_pct"])
        for selling in (True, False):
            cash = w.cash
            for change, m in moves:
                if (change < 0) != selling:
                    continue
                if self.stop_file.exists() and not stopping:
                    self.settle(cancel=True)
                    return True
                price = self.limit_price(m, selling, instant)
                if selling:
                    units = w.units[m] if target.get(m, 0) == 0 else min(w.units[m], -change / w.prices[m])
                else:
                    if change > w.balance * self.live["max_order_pct"] / 100:
                        raise Stop(f"A {m} order of {change:,.2f} is above the limit for one order.")
                    units = min(change, cash / (1 + fee[instant] / 100)) / price
                units = math.floor(units * 1e8) / 1e8
                r = self.rules[m]
                if not r["open"] or units < r["min_units"] or units * price < r["min_money"]:
                    continue  # closed, or too small for Kraken
                if self.day["traded"] + units * price > 3 * max(self.money, w.balance):
                    raise Stop("The bot has traded far more today than it ever should.")
                if not selling:
                    cash -= units * price * (1 + fee[instant] / 100)
                tried += 1
                if not self.send(m, "sell" if selling else "buy", units, price, instant, fee):
                    self.sleep(10)  # refused, so give it a moment before the next try
            self.settle()
        return tried > 0

    def limit_price(self, m, selling, instant):
        q, d = self.quote[m], self.rules[m]["decimals"]
        if instant:  # take what is on offer, but never more than 0.5% away from it
            return round(q["bid"] * 0.995 if selling else q["ask"] * 1.005, d)
        return q["ask"] if selling else q["bid"]  # join the queue

    def send(self, m, side, units, price, instant, fee):
        now = self.k.time()
        order = {"id": str(uuid.uuid4()), "market": m, "side": side, "volume": f"{units:.8f}", "price": price,
                 "sent": now, "ends": now + (30 if instant else self.live["order_minutes"] * 60)}
        ask = {"pair": self.rules[m]["symbol"], "type": side, "ordertype": "limit", "volume": order["volume"],
               "price": f"{price:.{self.rules[m]['decimals']}f}", "cl_ord_id": order["id"],
               # Kraken must drop the order if it arrives late, so "not found" later really means "never placed"
               "deadline": datetime.fromtimestamp(now + 30, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
        if instant:
            ask.update(timeinforce="IOC", oflags="fciq")
        else:
            ask.update(timeinforce="GTD", expiretm=order["ends"], oflags="fciq,post")
        text = f"{m}: {side.upper()} {units:.8g} at {price:,.6g} ({units * price:,.2f})"
        if not self.real:
            try:
                self.k.private("AddOrder", validate="true", **ask)
                self.log(f"{text}. Kraken accepts this order. Not placed", now)
            except Refused as e:
                self.log(f"{text}. Kraken would refuse this order: {e}", now)
            money = units * price
            self.book(order, units, money, money * fee[instant] / 100)
            self.save()
            return True
        self.orders[order["id"]] = order
        self.save()  # before sending
        try:
            order["txid"] = self.k.private("AddOrder", **ask)["txid"][0]
            self.log(f"{text}. Order sent", now)
        except Refused as e:
            del self.orders[order["id"]]
            self.save()
            if any(x in str(e) for x in ("Permission", "Invalid key", "Invalid signature", "Insufficient")):
                raise Stop(f"Kraken refused an order: {e}.")
            self.log(f"{text}. Kraken refused it: {e}", now)
            return False
        except (OSError, ValueError, KeyError) as e:
            self.log(f"{text}. No clear answer from Kraken ({e}). Checking what happened to it", now)
        self.save()
        return True

    def settle(self, cancel=False):
        """Wait until every sent order is finished, then book exactly what was bought or sold."""
        while self.orders:
            now = self.k.time()
            for order in list(self.orders.values()):
                o = self.k.find_order(order)
                if o is None:
                    if order.get("txid") and now > order["ends"] + 600:
                        raise Stop(f"Kraken confirmed a {order['market']} order ({order['txid']}) but can't find it any "
                                   "more. Look it up on Kraken before starting again.")
                    if order.get("txid") or now < order["sent"] + 120:
                        continue  # it should still show up
                    self.log(f"{order['market']}: the {order['side']} order never reached Kraken", now)
                    del self.orders[order["id"]]
                    self.save()
                    continue
                order["txid"] = order.get("txid") or o["txid"]
                if o["status"] in ("closed", "canceled", "expired"):
                    del self.orders[order["id"]]
                    self.book(order, float(o["vol_exec"]), float(o["cost"]), float(o["fee"]))
                    self.save()
                elif cancel or self.stop_file.exists() or now > order["ends"] + 30:
                    try:
                        self.k.private("CancelOrder", txid=order["txid"])
                    except Refused:
                        pass  # it finished in the meantime, or it expires by itself
            if self.orders:
                self.sleep(5)

    def book(self, order, units, money, fee):
        w, m, side = self.wallet, order["market"], order["side"]
        if units <= 0:
            return self.log(f"{m}: the {side} order was not filled")
        sign = 1 if side == "buy" else -1
        w.cash -= sign * money + fee
        w.units[m] = w.units.get(m, 0) + sign * units
        if w.units[m] < 1e-8:
            del w.units[m]
        self.day["traded"] += money
        self.row("trades.csv", {"time": int(order["sent"]), "market": m, "action": side.upper(), "price": money / units,
                                "amount": money, "cost": fee, "holding": w.units.get(m, 0) * money / units})
        self.log(f"{m}: {'BOUGHT' if sign == 1 else 'SOLD'} {units:.8g} at {money / units:,.6g} for {money:,.2f}, fee {fee:,.2f}")

    # ---- running ----

    def run(self):
        """Look every hour, and check the off switch every 15 seconds. Stop with Ctrl+C."""
        while True:
            wait = 60
            try:
                self.step()
                wait = 3600 - time.time() % 3600 + 20
            except (OSError, ValueError, KeyError, Refused) as e:
                self.log(f"Problem talking to Kraken ({e}). Trying again in a minute.")
            seen, end = self.stop_file.exists(), time.time() + wait
            while time.time() < end and self.stop_file.exists() == seen:
                self.sleep(min(15, max(0, end - time.time())))

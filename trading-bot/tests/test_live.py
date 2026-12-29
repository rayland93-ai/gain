import json
import os
import random
import tempfile
import unittest
import urllib.parse
from pathlib import Path

from icc_bot import kraken, settings
from icc_bot.kraken import Kraken, Refused, sign
from icc_bot.live import LiveBot
from icc_bot.momentum import DAY, MomentumEngine
from icc_bot.engine import events, play
from tests.test_bot import daily

CFG = settings.load("momentum")
PAIRS = {"XBTUSD": ("XXBT", "XBT"), "ETHUSD": ("XETH", "ETH"), "XRPUSD": ("XXRP", "XRP"),
         "LTCUSD": ("XLTC", "LTC"), "ADAUSD": ("ADA", "ADA"), "PAXGUSD": ("PAXG", "PAXG")}


OWN = 0.5  # the owner already has this much of every coin, and the bot must never touch it


class Crash(BaseException):
    """The computer loses power."""


class FakeKraken:
    """Behaves like Kraken's servers: balances, a queue, expiry, lost answers. `trouble` is the chance of each problem."""

    def __init__(self, books, start, seed=0, trouble=0.0, dollars=1000.0, fill=1.0):
        self.books, self.now, self.rnd, self.trouble, self.fill = books, float(start), random.Random(seed), trouble, fill
        self.coins = {"ZUSD": dollars, **{coin: OWN for coin, _ in PAIRS.values()}}
        self.lag = 0  # seconds before a new order shows up when you look for it
        self.orders, self.calls, self.permissions, self.withdraw = {}, [], ["query-funds", "modify-trades"], False

    def sleep(self, seconds):
        self.now += seconds

    def price(self, s):
        c = [x for x in self.books[s] if x.time <= self.now][-1]
        return c.open + (c.close - c.open) * (self.now - c.time) / DAY

    def candles(self, s, now):
        return [c for c in self.books[s] if c.time + DAY <= now]

    def progress(self):
        for o in self.orders.values():
            if o["status"] != "open":
                continue
            late = self.now > o["expiretm"]
            if o["ioc"] or self.now > o["opentm"] + 60:
                part = 1.0 if self.rnd.random() < self.fill else self.rnd.choice([0, 0, 0.3, 0.7])
                units = round(float(o["vol"]) * part, 8)
                self.settle(o, units)
                o["status"] = "closed" if part == 1 else "expired" if not o["ioc"] else "canceled"
            elif late:
                o["status"] = "expired"

    def settle(self, o, units):
        coin, money = PAIRS[o["pair"]][0], units * o["at"]
        fee, sign_ = money * (0.008 if o["ioc"] else 0.004), 1 if o["descr"]["type"] == "buy" else -1
        self.coins[coin] = self.coins.get(coin, 0) + sign_ * units
        self.coins["ZUSD"] -= sign_ * money + fee
        assert self.coins[coin] > -1e-7 and self.coins["ZUSD"] > -1e-6, "overdrawn"
        o.update(vol_exec=f"{units:.8f}", cost=str(money), fee=str(fee))

    def __call__(self, url, body=None, headers=None):
        self.now += 0.3
        self.progress()
        name = url.split("/")[-1].split("?")[0]
        q = dict(urllib.parse.parse_qsl(body if body is not None else url.partition("?")[2]))
        self.calls.append((name, q))
        if self.rnd.random() < self.trouble:
            raise self.rnd.choice([OSError("timed out"), Crash()])      # never arrived
        answer = self.answer(name, q)
        if self.rnd.random() < self.trouble:
            raise self.rnd.choice([OSError("connection lost"), Crash()])  # arrived, but the answer is lost
        return answer if "error" in answer else {"error": [], "result": answer}

    def answer(self, name, q):
        if name == "Time":
            return {"unixtime": int(self.now)}
        if name == "Assets":
            return {c: {"altname": a} for c, a in PAIRS.values()}
        if name == "AssetPairs":
            return {s: {"altname": s, "base": PAIRS[s][0], "pair_decimals": 5, "ordermin": "0.0001", "costmin": "0.5"}
                    for s in q["pair"].split(",")}
        if name == "Ticker":
            p = self.price(q["pair"])
            return {q["pair"]: {"a": [f"{p * 1.0002:.5f}"], "b": [f"{p * 0.9998:.5f}"]}}
        if name == "Balance":
            return {k: str(v) for k, v in self.coins.items()}
        if name == "TradeVolume":
            return {"fees": {s: {"fee": "0.8000"} for s in PAIRS}, "fees_maker": {s: {"fee": "0.4000"} for s in PAIRS}}
        if name == "GetApiKeyInfo":
            return {"permissions": self.permissions}
        if name == "WithdrawMethods":
            return [] if self.withdraw else {"error": ["EGeneral:Permission denied"]}
        if name == "AddOrder":
            if q.get("validate"):
                return {"descr": {}}
            assert not any(o["cl_ord_id"] == q["cl_ord_id"] for o in self.orders.values()), "the same order twice"
            ioc = q["timeinforce"] == "IOC"
            mid = self.price(q["pair"])
            txid = f"O{len(self.orders)}"
            self.orders[txid] = {"status": "open", "opentm": self.now, "expiretm": self.now + 1 if ioc else float(q["expiretm"]),
                                 "vol": q["volume"], "vol_exec": "0", "cost": "0", "fee": "0", "cl_ord_id": q["cl_ord_id"],
                                 "descr": {"type": q["type"]}, "pair": q["pair"], "ioc": ioc,
                                 "at": mid if ioc else float(q["price"])}
            self.orders[txid]["shows"] = self.now + self.rnd.random() * self.lag
            if ioc:
                self.progress()
            return {"txid": [txid], "descr": {}}
        if name == "CancelOrder":
            o = self.orders[q["txid"]]
            if o["status"] != "open":
                return {"error": ["EOrder:Unknown order"]}
            o["status"] = "canceled"
            return {"count": 1}
        if name == "QueryOrders":
            return {t: o for t, o in self.orders.items() if t == q["txid"] and self.now >= o["shows"]}
        if name in ("OpenOrders", "ClosedOrders"):
            is_open = name == "OpenOrders"
            return {"open" if is_open else "closed": {t: o for t, o in self.orders.items()
                    if (o["status"] == "open") == is_open and self.now >= o["shows"] and q.get("cl_ord_id") in (None, o["cl_ord_id"])}}
        raise AssertionError(name)


SECRET = "c2VjcmV0"


class LiveTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.books = {i["kraken"]: daily(420, s + 1) for s, i in enumerate(CFG["markets"].values())}
        self.lines = []

    def bot(self, server, real=True, folder="live", **live):
        cfg = {**CFG, "max_drawdown_halt_pct": live.pop("halt", 100), "live": {**CFG["live"], "max_money": 500, **live}}
        return LiveBot(cfg, Path(self.tmp.name) / folder, Kraken("k", SECRET, server), real,
                       server.sleep, self.lines.append, server.candles)

    def ledger_matches(self, bot, server, close=1e-6):
        """What the bot thinks it did must be exactly what happened at the exchange."""
        w = bot.wallet
        for m, i in CFG["markets"].items():
            coin = PAIRS[i["kraken"]][0]
            self.assertAlmostEqual(server.coins[coin] - OWN, w.units.get(m, 0), delta=close)
        self.assertAlmostEqual(server.coins["ZUSD"] - 500, w.cash, delta=0.02)

    def test_signature_matches_krakens_published_example(self):
        self.assertEqual(sign("/0/private/AddOrder", 1616492376594,
                              "nonce=1616492376594&ordertype=limit&pair=XBTUSD&price=37500&type=buy&volume=1.25",
                              "kQH5HW/8p1uGOVjbgWA7FunAmGO8lsSUXNsu3eow76sz84Q18fWxnyRzBHCd3pd5nE9qa99HAZtuZuj6F1huXg=="),
                         "4/dpxb3iT4tp/ZCVEwSnEsLxx0bqyhLpdfOpc6fn7OR8+UClSV5n9E6aSS8MPtnRfp32bAb0nmbRn6H8ndwLUQ==")

    def test_test_mode_never_places_an_order(self):
        server = FakeKraken(self.books, 300 * DAY + 60)
        bot = self.bot(server, real=False)
        for _ in range(60):
            bot.step()
            server.now += DAY
        adds = [q for n, q in server.calls if n == "AddOrder"]
        self.assertGreater(len(adds), 20)
        self.assertTrue(all(q["validate"] == "true" for q in adds))
        self.assertEqual(server.orders, {})
        self.assertEqual(set(server.coins.values()), {1000.0, OWN})

    def test_real_orders_follow_the_tested_rule(self):
        server = FakeKraken(self.books, 300 * DAY + 60)
        bot = self.bot(server)
        for _ in range(100):
            bot.step()
            server.now = (server.now // DAY + 1) * DAY + 60
        self.ledger_matches(bot, server)
        paper = MomentumEngine({**CFG, "max_drawdown_halt_pct": 100, "starting_balance": 500})
        evs = events({m: {"1d": self.books[i["kraken"]]} for m, i in CFG["markets"].items()})
        play(paper, [e for e in evs if e[0] < 300 * DAY], lambda m, tf: False)
        play(paper, [e for e in evs if 300 * DAY <= e[0] < 400 * DAY])
        self.assertGreater(len(paper.trades), 30)
        self.assertAlmostEqual(bot.wallet.balance / paper.account.balance, 1, delta=0.02)
        self.assertEqual(set(bot.wallet.units), set(paper.account.units))
        adds = [q for n, q in server.calls if n == "AddOrder"]
        self.assertTrue(all(q["oflags"] == "fciq,post" and float(q["volume"]) * float(q["price"]) < 200 for q in adds))

    def test_one_day_is_traded_once(self):
        server = FakeKraken(self.books, 300 * DAY + 60)
        bot = self.bot(server)
        bot.step()
        n = len(server.orders)
        self.assertGreater(n, 0)
        for _ in range(20):
            server.now += 3600
            self.bot(server).step()
        self.assertEqual(len(server.orders), n)

    def test_lost_answers_part_fills_and_crashes_never_break_the_books(self):
        lost = crashes = orders = 0
        for seed in range(25):
            server = FakeKraken(self.books, 300 * DAY + 60, seed, trouble=0.02, fill=0.6)
            server.lag = 90
            folder = f"chaos{seed}"
            bot = self.bot(server, folder=folder)
            for _ in range(500):
                try:
                    bot.step()
                    server.now += 3600
                except (OSError, ValueError):
                    lost += 1
                    server.now += 60
                except Crash:
                    crashes += 1
                    server.now += self.rnd_wait(seed)
                    bot = self.bot(server, folder=folder)
                self.assertLessEqual(500 - (server.coins["ZUSD"] - 500), 501)  # never spends more than its share
                self.assertGreaterEqual(min(server.coins.values()), OWN - 1e-7)  # never sells the owner's coins
            server.trouble = 0
            bot = self.bot(server, folder=folder)
            bot.step()
            self.assertFalse(bot.stop_file.exists(), self.lines[-3:])
            self.ledger_matches(bot, server)
            orders += len(server.orders)
        self.assertGreater(min(lost, crashes), 50)
        self.assertGreater(orders, 300)

    @staticmethod
    def rnd_wait(seed):
        return [1, 90, 700, 40000][seed % 4]

    def test_unfilled_patient_orders_become_instant(self):
        server = FakeKraken(self.books, 300 * DAY + 60, fill=0)
        server.rnd.choice = lambda options: 0  # nothing ever fills
        bot = self.bot(server)
        for _ in range(9):
            bot.step()
            server.now += 3000
        kinds = [q["timeinforce"] for n, q in server.calls if n == "AddOrder"]
        self.assertEqual((kinds[0], kinds[-1]), ("GTD", "IOC"))
        self.assertEqual(bot.wallet.cash, 500)

    def test_stops_when_coins_or_dollars_are_missing(self):
        for coin in ("ZUSD", None):
            server = FakeKraken(self.books, 300 * DAY + 60)
            bot = self.bot(server, folder=str(coin))
            bot.step()
            held = coin or next(PAIRS[CFG["markets"][m]["kraken"]][0] for m in bot.wallet.units if m != "BTC")
            server.coins[held] = 0
            n, server.now = len(server.orders), server.now + DAY
            bot.step()
            self.assertTrue(bot.stop_file.exists())
            self.assertIn("STOPPED", self.lines[-1])
            server.now += DAY
            bot.step()
            self.assertEqual(len(server.orders), n)

    def test_off_switch_and_sell(self):
        server = FakeKraken(self.books, 300 * DAY + 60)
        bot = self.bot(server)
        bot.step()
        self.assertGreater(len(bot.wallet.units), 0)
        n = len(server.orders)
        bot.stop_file.write_text("switched off")
        server.now += DAY
        bot.step()
        self.assertEqual(len(server.orders), n)
        bot.stop_file.write_text("sell everything")
        bot.step()
        self.assertEqual(bot.wallet.units, {})
        self.ledger_matches(bot, server)

    def test_off_switch_cancels_a_waiting_order(self):
        server = FakeKraken(self.books, 300 * DAY + 60)
        bot = self.bot(server)
        plain = server.sleep

        def sleep(s):
            if any(o["status"] == "open" for o in server.orders.values()):
                bot.stop_file.write_text("switched off")
            plain(min(s, 1))
        bot.sleep = sleep
        bot.step()
        self.assertTrue(server.orders)
        self.assertEqual({o["status"] for o in server.orders.values()}, {"canceled"})
        self.assertEqual((bot.orders, bot.wallet.units, bot.wallet.cash), ({}, {}, 500))

    def test_drawdown_limit_sells_for_real(self):
        server = FakeKraken(self.books, 300 * DAY + 60)
        bot = self.bot(server, halt=3)
        for _ in range(110):
            bot.step()
            server.now += DAY
            if bot.wallet.halted:
                break
        self.assertTrue(bot.wallet.halted)
        self.assertEqual(bot.wallet.units, {})
        self.ledger_matches(bot, server)

    def test_a_refused_order_is_not_called_done(self):
        server = FakeKraken(self.books, 300 * DAY + 60)
        bot, answer = self.bot(server), server.answer
        server.answer = lambda n, q: {"error": ["EOrder:Rate limit exceeded"]} if n == "AddOrder" else answer(n, q)
        bot.step()
        self.assertEqual((bot.day_done, bot.orders), (0, {}))
        server.answer = answer
        bot.step()
        self.assertEqual(bot.day_done, 300 * DAY)

    def test_keys_that_can_withdraw_are_refused(self):
        server = FakeKraken(self.books, 300 * DAY + 60)
        k = Kraken("k", SECRET, server)
        k.check_key()
        server.permissions = ["query-funds", "withdraw-funds"]
        self.assertRaises(Refused, k.check_key)
        server.permissions, server.withdraw = [], True
        self.assertRaises(Refused, k.check_key)

    def test_key_file_is_private(self):
        f = Path(self.tmp.name) / "deep" / "kraken.json"
        for secret in ("a", "b"):
            kraken.save_key("k", secret, f)
        self.assertEqual(json.loads(f.read_text()), {"key": "k", "secret": "b"})
        if os.name != "nt":  # Windows keeps the home folder private in its own way
            self.assertEqual(f.stat().st_mode & 0o77, 0)
        self.assertEqual(kraken.load_key(f).secret, "b")
        self.assertIsNone(kraken.load_key(f.parent / "none"))


if __name__ == "__main__":
    unittest.main()

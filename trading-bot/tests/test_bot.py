import io
import json
import math
import random
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import bot as commands
from icc_bot import data, settings
from icc_bot.account import Account
from icc_bot.engine import Engine, events, play
from icc_bot.momentum import MomentumEngine, volatility
from icc_bot.paper import PaperBot
from icc_bot.strategy import Candle, IccStrategy, Signal, Swings, mirror

CFG = settings.load("icc")
MOM = settings.load("momentum")
ONE = {**CFG, "markets": {"BTC": CFG["markets"]["BTC"]}}
H = 3600
D = 86400


def walk(hours, seed, start=0, price=100.0, vol=0.012):
    """Random hourly candles with slow waves, so swings and trends appear."""
    rnd, out = random.Random(seed), []
    for i in range(hours):
        o = price
        price *= math.exp(rnd.gauss(0.003 * math.sin(i / 90), vol))
        out.append(Candle(start + i * H, o, max(o, price) * (1 + rnd.random() * vol / 3),
                          min(o, price) * (1 - rnd.random() * vol / 3), price))
    return out


def charts(hourly):
    return {"1h": hourly, "4h": data.resample(hourly, "4h"), "1d": data.resample(hourly, "1d")}


def run(cfg, candles):
    e = Engine(cfg)
    for _, _, m, tf, c in events(candles):
        e.on_candle(m, tf, c)
    return e.account


class StrategyTest(unittest.TestCase):
    def test_swing_is_only_known_n_candles_later(self):
        s = Swings(2)
        for i, x in enumerate([5, 4, 3, 4, 5]):
            self.assertEqual(s.lows, [])
            s.push(Candle(i, x, x, x, x))
        self.assertEqual(s.lows, [(2, 3)])

    def test_textbook_sell_then_mirrored_buy(self):
        """Daily-style story on 4h/1h: downtrend, first break, bounce, structure break, lower high, new low."""
        # each number is the close of one 4h candle; the last leg is written hour by hour
        big = [100, 104, 108, 112, 108, 104, 100, 96, 100, 104, 107, 104, 100, 96, 92, 96, 99, 102, 99, 95, 90]
        hourly, last, t = [], 100.0, 0
        for target in big:
            for k in range(4):
                nxt = last + (target - last) / (4 - k)
                hourly.append(Candle(t, last, max(last, nxt) + .1, min(last, nxt) - .1, nxt))
                last, t = nxt, t + H
        legs = [91, 92, 93, 94, 93.5, 93, 92.7, 93.4, 94.2, 95, 95.6, 94.5, 93.5, 92.4, 91.8, 92.3, 93, 93.6, 93, 92.6, 92.2]
        for x in legs:
            hourly.append(Candle(t, last, max(last, x) + .1, min(last, x) - .1, x))
            last, t = x, t + H
        for flip, side in ((lambda c: c, -1), (lambda c: Candle(c.time, *(x + 300 for x in mirror(c)[1:])), 1)):
            bars = [flip(c) for c in hourly]
            s, found = IccStrategy(("4h", "1h")), []
            for _, _, _, tf, c in events({"X": {"1h": bars, "4h": data.resample(bars, "4h")}}):
                found += s.on_candle(tf, c)
            self.assertEqual([f.side for f in found], [side])
            stop, target = (93.7, 90) if side == -1 else (300 - 93.7, 300 - 90)
            self.assertAlmostEqual(found[0].stop, stop)       # just past the lower high
            self.assertAlmostEqual(found[0].target, target)   # the end of the indication
            self.assertEqual(found[0].time, bars[-1].time + H)  # only once the last candle has closed

    def test_no_peeking_at_the_future(self):
        bars, cfg = walk(6000, 1), {**ONE, "max_drawdown_halt_pct": 100}
        full = run(cfg, {"BTC": charts(bars)}).closed
        self.assertGreater(len(full), 5)
        for cut in (2500, 4001, 5333):
            part = run(cfg, {"BTC": charts(bars[:cut])}).closed
            self.assertEqual(part, [t for t in full if t["closed"] <= bars[cut - 1].time + H][:len(part)])
            self.assertGreaterEqual(len(part), sum(t["closed"] <= bars[cut - 1].time - 24 * H for t in full))


class AccountTest(unittest.TestCase):
    def trade(self, side=1, stop=95.0, target=None, price=100.0, **cfg):
        a = Account({**CFG, **cfg})
        a.queue("BTC", Signal(side, stop, target or 100 + 20 * side, "1d/4h", 0))
        return a, a.open_pending("BTC", price, 0, None)

    def test_risk_is_one_percent(self):
        a, (t, _) = self.trade()
        self.assertAlmostEqual(t["size"] * 5, 20)
        done = a.check_exit("BTC", Candle(H, 100, 101, 94, 96), None)
        self.assertEqual((done["exit"], done["reason"]), (95, "stop"))
        self.assertAlmostEqual(a.balance, 2000 - 20 - 0.001 * 100 * 4)  # the risk plus costs

    def test_gap_through_the_stop_fills_at_the_worse_price(self):
        for side, stop, bar in ((1, 95, Candle(H, 90, 92, 89, 91)), (-1, 105, Candle(H, 110, 111, 108, 109))):
            a, _ = self.trade(side, stop)
            self.assertEqual(a.check_exit("BTC", bar, None)["exit"], bar.open)

    def test_trend_exit_uses_the_close(self):
        a, _ = self.trade()
        self.assertIsNone(a.check_exit("BTC", Candle(H, 100, 110, 99, 108), 107))
        self.assertEqual(a.check_exit("BTC", Candle(2 * H, 108, 109, 104, 106), 107)["exit"], 106)

    def test_bad_trades_are_refused(self):
        for kw, why in (({"stop": 99.5}, "costs"), ({"price": 94.0}, "past the stop"), ({"price": 121.0}, "end of the indication")):
            _, (t, reason) = self.trade(**kw)
            self.assertIsNone(t)
            self.assertIn(why, reason)

    def test_limits(self):
        a, (t, _) = self.trade(max_leverage=0.1)
        self.assertAlmostEqual(t["size"] * t["entry"], 200)
        a, _ = self.trade(max_open_risk_pct=1.5)
        a.queue("ETH", Signal(1, 95, 120, "1d/4h", 0))
        self.assertIn("open risk", a.open_pending("ETH", 100, 0, None)[1])
        self.assertIn("already", a.queue("BTC", Signal(1, 95, 120, "1d/4h", 0)))

    def test_drawdown_limit_stops_new_trades(self):
        a, _ = self.trade(max_drawdown_halt_pct=1)
        a.check_exit("BTC", Candle(H, 100, 101, 94, 96), None)
        self.assertIn("halted", a.queue("BTC", Signal(1, 95, 120, "1d/4h", 0)))


class DataTest(unittest.TestCase):
    def test_kraken_unfinished_candle_is_dropped(self):
        rows = [[i * H, "1", "2", "0.5", "1.5", "1", "9", 3] for i in range(4)]
        payload = {"error": [], "result": {"XXBTZUSD": rows, "last": 2 * H}}
        self.assertEqual([c.time for c in data.parse_kraken(payload, "1h", 4 * H)], [0, H, 2 * H])
        self.assertEqual([c.time for c in data.parse_kraken(payload, "1h", 2.5 * H)], [0, H])
        self.assertEqual(data.parse_kraken(payload, "1h", 9 * H)[0], Candle(0, 1, 2, .5, 1.5))
        with self.assertRaises(OSError):
            data.parse_kraken({"error": ["EGeneral:Too many requests"], "result": {}}, "1h", 0)

    def test_resample_leaves_out_the_unfinished_candle(self):
        bars = walk(10, 1)
        out = data.resample(bars, "4h")
        self.assertEqual([c.time for c in out], [0, 4 * H])
        self.assertEqual((out[0].open, out[0].close, out[0].high), (bars[0].open, bars[3].close, max(b.high for b in bars[:4])))


class PaperTest(unittest.TestCase):
    """Runs the live bot against a pretend exchange that only shows the last 720 candles, like Kraken."""

    def setUp(self):
        self.cfg = {**CFG, "max_drawdown_halt_pct": 100, "require_trend": False, "markets": {k: CFG["markets"][k] for k in ("BTC", "ETH")}}
        self.book = {self.cfg["markets"][m]["kraken"]: charts(walk(4000, s)) for m, s in (("BTC", 1), ("ETH", 2))}
        self.clock = 2000 * H + 20

    def bot(self, folder, feed=None):
        return PaperBot(self.cfg, folder, feed or self.feed, lambda: self.clock, 0, lambda line: None)

    def feed(self, symbol, tf, now):
        return [c for c in self.book[symbol][tf] if c.time + data.TIMEFRAMES[tf] <= now][-720:]

    def drive(self, folder, hours, restart_every=None, skip=()):
        self.clock, bot = 2000 * H + 20, self.bot(folder)
        for i in range(hours):
            if i not in skip:
                if restart_every and i % restart_every == 0:
                    bot = self.bot(folder)
                bot.step()
            self.clock += H
        bot.step()
        f = Path(folder) / "trades.csv"
        return f.read_text() if f.exists() else ""

    def test_restarts_and_downtime_change_nothing(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b, tempfile.TemporaryDirectory() as c:
            steady = self.drive(a, 1500)
            self.assertGreater(steady.count("\n"), 5)
            self.assertEqual(steady, self.drive(b, 1500, restart_every=97))
            self.assertEqual(steady, self.drive(c, 1500, restart_every=250, skip=set(range(300, 420)) | set(range(901, 960))))

    def test_first_run_takes_no_old_trades(self):
        with tempfile.TemporaryDirectory() as d:
            bot = self.bot(d)
            bot.step()
            self.assertEqual((bot.engine.account.positions, bot.engine.account.pending), ({}, {}))
            self.assertFalse((Path(d) / "trades.csv").exists())

    def test_adding_a_market_later_does_not_trade_its_past(self):
        with tempfile.TemporaryDirectory() as d:
            both = self.cfg["markets"]
            self.cfg = {**self.cfg, "markets": {"BTC": both["BTC"]}}
            self.bot(d).step()
            self.clock += H
            self.cfg = {**self.cfg, "markets": both}
            bot = self.bot(d)
            bot.step()
            self.assertNotIn("ETH", (Path(d) / "trades.csv").read_text() if (Path(d) / "trades.csv").exists() else "")
            self.assertNotIn("ETH", {**bot.engine.account.positions, **bot.engine.account.pending})

    def test_failed_download_changes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            bot = self.bot(d)
            bot.step()
            before = {p.name: p.read_bytes() for p in Path(d).rglob("*") if p.is_file()}
            self.clock += 5 * H

            def broken(symbol, tf, now):
                if symbol == self.cfg["markets"]["ETH"]["kraken"]:
                    raise OSError("no internet")
                return self.feed(symbol, tf, now)
            bot.feed = broken
            with self.assertRaises(OSError):
                bot.step()
            self.assertEqual(before, {p.name: p.read_bytes() for p in Path(d).rglob("*") if p.is_file()})


def daily(n, seed):
    """Random daily candles with long waves."""
    return [c._replace(time=i * D) for i, c in enumerate(walk(n, seed, vol=0.03))]


class MomentumTest(unittest.TestCase):
    def setUp(self):
        self.cfg = {**MOM, "max_drawdown_halt_pct": 100, "markets": {k: MOM["markets"][k] for k in ("BTC", "ETH")}}

    def engine(self, books, **cfg):
        e = MomentumEngine({**self.cfg, **cfg})
        play(e, events({m: {"1d": cs} for m, cs in books.items()}))
        return e

    def test_position_size_by_hand(self):
        # up 1% and 3% in turn, so it is above every look-back; then a fall below only the 20-day one
        closes = [100.0]
        for i in range(230):
            closes.append(closes[-1] * (1.03 if i % 2 else 1.01))
        up = [Candle(i * D, x, x, x, x) for i, x in enumerate(closes)]
        e = self.engine({"BTC": up})
        vol = volatility(closes, 30)
        self.assertAlmostEqual(vol, (30 * 0.01 ** 2 / 29 * 365) ** 0.5)
        self.assertAlmostEqual(e.targets()["BTC"], 1.0)  # 40 / 19 is above 1, so capped
        dip = closes + [closes[-22] * 0.99]
        e = self.engine({"BTC": [Candle(i * D, x, x, x, x) for i, x in enumerate(dip)]})
        self.assertAlmostEqual(e.targets()["BTC"], 2 / 3 * 0.4 / volatility(dip, 30))

    def test_falling_market_is_all_cash_and_history_is_required(self):
        down = [Candle(i * D, x, x, x, x) for i, x in enumerate(1000 * 0.99 ** i for i in range(260))]
        self.assertEqual(self.engine({"BTC": down}).trades, [])
        self.assertEqual(self.engine({"BTC": daily(200, 1)}).trades, [])
        self.assertEqual(self.engine({"BTC": down}).account.balance, 2000)

    def test_no_money_appears_or_disappears(self):
        books = {"BTC": daily(900, 1), "ETH": daily(900, 2)}
        e = self.engine(books)
        self.assertGreater(len(e.trades), 100)
        cash, units, price = 2000.0, {}, {}
        for t in e.trades:
            sign = 1 if t["action"] == "BUY" else -1
            cash -= sign * t["amount"] + t["cost"]
            units[t["market"]] = units.get(t["market"], 0) + sign * t["amount"] / t["price"]
            self.assertGreaterEqual(cash, -1e-6)  # never borrows
            self.assertGreaterEqual(units[t["market"]], -1e-9)  # never sells short
        end = cash + sum(n * books[m][-1].close for m, n in units.items())
        self.assertAlmostEqual(end, e.account.balance, 6)

    def test_no_peeking_at_the_future(self):
        books = {"BTC": daily(700, 1), "ETH": daily(700, 2)}
        full = self.engine(books)
        for cut in (333, 500):
            part = self.engine({m: cs[:cut] for m, cs in books.items()})
            self.assertEqual(part.trades, [t for t in full.trades if t["time"] <= cut * D])
            self.assertEqual(part.days, [d for d in full.days if d["time"] <= cut * D])

    def test_drawdown_limit_sells_everything(self):
        e = self.engine({"BTC": daily(900, 1), "ETH": daily(900, 2)}, max_drawdown_halt_pct=8)
        self.assertTrue(e.account.halted)
        self.assertEqual(e.account.units, {})
        self.assertEqual(e.account.balance, e.account.cash)
        self.assertLess(e.trades[-1]["time"], e.days[-1]["time"])  # and stayed out


class MomentumPaperTest(unittest.TestCase):
    def setUp(self):
        self.cfg = {**MOM, "max_drawdown_halt_pct": 100, "markets": {k: MOM["markets"][k] for k in ("BTC", "ETH", "GOLD")}}
        self.book = {i["kraken"]: daily(500, s) for s, i in enumerate(self.cfg["markets"].values())}
        self.clock, self.late = 0, 0

    def feed(self, symbol, tf, now):
        now -= self.late if symbol == "ETHUSD" else 0
        return [c for c in self.book[symbol] if c.time + D <= now]

    def bot(self, folder):
        return PaperBot(self.cfg, folder, self.feed, lambda: self.clock, 0, lambda line: None)

    def drive(self, restart_every=None, skip=(), late=0):
        self.clock, self.late = 300 * D + 7 * H, late
        with tempfile.TemporaryDirectory() as d:
            bot = self.bot(d)
            for i in range(150 * 4):
                if i not in skip:
                    if restart_every and i % restart_every == 0:
                        bot = self.bot(d)
                    bot.step()
                self.clock += 6 * H
            bot.step()
            return (Path(d) / "trades.csv").read_text(), (Path(d) / "balance.csv").read_text()

    def test_restarts_downtime_and_late_prices_change_nothing(self):
        steady = self.drive()
        self.assertGreater(steady[0].count("\n"), 30)
        self.assertEqual(steady[1].count("\n"), 151)  # the title row and one row a day
        self.assertEqual(steady, self.drive(restart_every=7))
        self.assertEqual(steady, self.drive(restart_every=50, skip=set(range(100, 160)) | set(range(301, 330))))
        self.assertEqual(steady, self.drive(late=5 * H))   # one market's daily price arrives hours later
        self.assertEqual(steady, self.drive(late=5 * H, restart_every=1))

    def test_first_run_waits_for_the_next_daily_close(self):
        with tempfile.TemporaryDirectory() as d:
            self.clock = 300 * D + 7 * H
            bot = self.bot(d)
            bot.step()
            self.assertEqual(bot.engine.account.units, {})
            self.clock = 301 * D - 1
            bot.step()
            self.assertFalse((Path(d) / "balance.csv").exists())
            self.clock = 301 * D + 20
            bot.step()
            self.assertEqual((Path(d) / "balance.csv").read_text().count("\n"), 2)

    def test_added_and_removed_markets(self):
        with tempfile.TemporaryDirectory() as d:
            full = self.cfg
            self.cfg = {**full, "markets": {k: full["markets"][k] for k in ("BTC", "ETH")}}
            self.clock = 300 * D + 20
            self.bot(d).step()
            self.clock += D
            self.bot(d).step()
            self.cfg = full
            self.clock += H
            self.bot(d).step()  # learns GOLD, but trades nothing in the middle of the day
            self.assertEqual((Path(d) / "balance.csv").read_text().count("\n"), 2)
            self.cfg = {**full, "markets": {"GOLD": full["markets"]["GOLD"]}}
            self.clock += D
            bot = self.bot(d)
            bot.step()
            self.assertLessEqual(set(bot.engine.account.units), {"GOLD"})  # the removed ones were sold


class CommandTest(unittest.TestCase):
    def test_resume(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "account.json"
            f.write_text(json.dumps({"done_until": 0, "account": {
                "cash": 500.0, "units": {"BTC": 2}, "prices": {"BTC": 100}, "peak": 2000, "halted": True}}))
            with redirect_stdout(io.StringIO()):
                commands.resume(MOM, Path(d))
            a = json.loads(f.read_text())["account"]
            self.assertEqual((a["halted"], a["peak"], a["cash"]), (False, 700, 500))

    def test_files_from_the_first_version_are_kept_as_icc(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "account.json").write_text("{}")
            (Path(d) / "candles").mkdir()
            commands.move_old_state(Path(d))
            commands.move_old_state(Path(d))
            self.assertEqual({p.name for p in (Path(d) / "icc").iterdir()}, {"account.json", "candles"})
            self.assertEqual([p.name for p in Path(d).iterdir()], ["icc"])


if __name__ == "__main__":
    unittest.main()

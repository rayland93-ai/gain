"""Momentum, buys only. The rule and its test results are in RESEARCH.md.

Once a day, after the daily candle closes (00:00 UTC), each market gets an equal slice of the
balance. The bot fills a third of that slice for each look-back (20, 60, 120 days) where the price
is higher now than it was then, and less when the market is unusually wild. The rest stays in cash.
"""
from .strategy import TIMEFRAMES

DAY = TIMEFRAMES["1d"]


def ups(closes, look_backs):
    """How many look-backs show a higher price now."""
    return sum(closes[-1] > closes[-1 - n] for n in look_backs)


def volatility(closes, days):
    """Yearly volatility of daily returns."""
    r = [b / a - 1 for a, b in zip(closes[-days - 1:], closes[-days:])]
    mean = sum(r) / days
    return (sum((x - mean) ** 2 for x in r) / (days - 1) * 365) ** 0.5


def plan(wallet, target, min_trade_pct):
    """The changes that bring the holdings to the target shares, as (money, market). Sells come first."""
    total, moves = wallet.balance, []
    for m in sorted(set(wallet.units) | set(target)):
        have = wallet.units.get(m, 0) * wallet.prices[m]
        want = target.get(m, 0) * total
        if want == 0 and have > 0 or abs(want - have) >= total * min_trade_pct / 100 and want != have:
            moves.append((want - have, m))
    return sorted(moves)


class Wallet:
    """Pretend cash and holdings."""

    def __init__(self, cfg, saved=None):
        s = saved or {}
        self.cash = s.get("cash", float(cfg["starting_balance"]))
        self.units = s.get("units", {})
        self.prices = s.get("prices", {})
        self.peak = s.get("peak", self.cash)
        self.halted = s.get("halted", False)
        self.ups = s.get("ups", {})            # for the status screen
        self.hold_from = s.get("hold_from")    # prices on day one, to compare with buying and holding

    def to_dict(self):
        return dict(vars(self))

    @property
    def balance(self):
        return self.cash + sum(n * self.prices[m] for m, n in self.units.items())

    def hit_limit(self, drop_pct):
        """True once, when the balance has fallen this far from its peak."""
        self.peak = max(self.peak, self.balance)
        if self.halted or self.balance > self.peak * (1 - drop_pct / 100):
            return False
        self.halted = True
        return True

    def hold_value(self, start):
        """The starting balance split equally on day one and left alone."""
        h = {m: p for m, p in (self.hold_from or {}).items() if m in self.prices}
        return start * sum(self.prices[m] / p for m, p in h.items()) / len(h) if h else start


class MomentumEngine:
    charts = ["1d"]

    def __init__(self, cfg, saved=None, log=None):
        self.cfg, self.account, self.log = cfg, Wallet(cfg, saved), log or (lambda time, text: None)
        self.closes = {m: [] for m in cfg["markets"]}
        self.closed_at = {}
        self.trades, self.days = [], []

    def on_candle(self, market, tf, c, trade=True):
        self.closes[market].append(c.close)
        self.closed_at[market] = c.time + DAY
        self.account.prices[market] = c.close

    def targets(self):
        """Share of the balance to hold in each market."""
        c = self.cfg
        ready = {m: p for m, p in self.closes.items() if len(p) > c["min_history_days"]}
        out = {m: 0.0 for m, p in self.closes.items() if p}
        for m, p in ready.items():
            self.account.ups[m] = ups(p, c["look_back_days"])
            size = min(1, c["target_volatility_pct"] / 100 / max(volatility(p, c["volatility_days"]), 1e-9))
            out[m] = self.account.ups[m] / len(c["look_back_days"]) * size / len(ready)
        return out

    def end_of_time(self, t, trade=True):
        """Every candle that closed at `t` is in. Rebalance if all markets have one."""
        w = self.account
        missing = [m for m, last in self.closed_at.items() if last != t]
        if missing:
            if trade:
                self.log(t, f"No daily price yet for {', '.join(missing)}. Nothing changed; waiting for it.")
            return
        target = self.targets()
        if not trade:
            return
        if w.hold_from is None:
            w.hold_from = {m: w.prices[m] for m in target}
        if w.hit_limit(self.cfg["max_drawdown_halt_pct"]):
            self.log(t, "HALTED: the drawdown limit was reached. Selling everything. No new trades.")
        if w.halted:
            target = {}
        self._rebalance(t, target)
        self.days.append({"time": t, "balance": w.balance, "buy_and_hold": self.hold_value()})
        done = [x for x in self.trades if x["time"] == t]
        self.log(t, f"Balance {w.balance:,.2f}, buy and hold {self.hold_value():,.2f}"
                    + ("" if done else ". No trades today"))

    def _rebalance(self, t, target):
        w = self.account
        for change, m in plan(w, target, self.cfg["min_trade_pct"]):
            fee = self.cfg["costs"].get(m, 0.1) / 200  # half the round trip on each side
            if change > 0:
                change = min(change, w.cash / (1 + fee))
                if change <= 0:
                    continue
            sell_all = change < 0 and target.get(m, 0) == 0
            w.units[m] = 0 if sell_all else w.units.get(m, 0) + change / w.prices[m]
            w.cash -= change + abs(change) * fee
            if not w.units[m]:
                del w.units[m]
            row = {"time": t, "market": m, "action": "BUY" if change > 0 else "SELL", "price": w.prices[m],
                   "amount": abs(change), "cost": abs(change) * fee, "holding": w.units.get(m, 0) * w.prices[m]}
            self.trades.append(row)
            self.log(t, f"{m}: {row['action']} {row['amount']:,.2f} at {row['price']:,.6g}. Now holding {row['holding']:,.2f}")

    def hold_value(self):
        return self.account.hold_value(self.cfg["starting_balance"])

    def outputs(self):
        """New rows for the CSV files, handed over once."""
        out = {"trades.csv": self.trades, "balance.csv": self.days}
        self.trades, self.days = [], []
        return out

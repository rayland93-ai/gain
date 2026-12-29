"""Feeds candles to the strategies and the account in the right order.
The backtest and the live paper bot both use this, so they behave the same way."""
from .account import Account
from .strategy import TIMEFRAMES, IccStrategy


def events(candles):
    """Every candle of every market in the order it closed, smaller charts first.
    candles = {market: {timeframe: [Candle, ...]}}"""
    out = [(c.time + TIMEFRAMES[tf], TIMEFRAMES[tf], m, tf, c)
           for m, by_tf in candles.items() for tf, cs in by_tf.items() for c in cs]
    out.sort(key=lambda e: e[:3])
    return out


class Engine:
    def __init__(self, cfg, account=None, log=None):
        self.cfg = cfg
        self.account = account or Account(cfg)
        self.log = log or (lambda time, text: None)
        self.strategies = {m: [IccStrategy(tuple(p), cfg["swing_bars"], cfg["require_trend"], cfg["allow_shorts"])
                               for p in cfg["chart_pairs"]] for m in cfg["markets"]}

    def exit_level(self, market, pair, side):
        return next(s for s in self.strategies[market] if s.pair == pair).exit_level(side)

    def on_candle(self, market, tf, c, trade=True):
        """trade=False only teaches the strategy the chart history."""
        a = self.account
        if trade and tf == "1h":
            if market in a.pending:
                p = a.pending[market]
                t, why = a.open_pending(market, c.open, c.time, self.exit_level(market, p["pair"], p["side"]))
                self.log(c.time, f"{market}: OPENED {describe(t)}" if t else f"{market}: trade cancelled, {why}")
            if market in a.positions:
                t = a.positions[market]
                done = a.check_exit(market, c, self.exit_level(market, t["pair"], t["side"]))
                if done:
                    self.log(done["closed"], f"{market}: CLOSED at {done['exit']:,.2f} ({done['reason']}), "
                                             f"{done['r']:+.2f}R, {done['pnl']:+,.2f}. Balance {a.balance:,.2f}")
                    if a.halted:
                        self.log(done["closed"], "HALTED: the drawdown limit was reached. No new trades.")
        for s in self.strategies[market]:
            for sig in s.on_candle(tf, c):
                if trade:
                    why = a.queue(market, sig)
                    word = "BUY" if sig.side == 1 else "SELL"
                    self.log(sig.time, f"{market}: {word} signal on {sig.pair}, stop {sig.stop:,.2f}"
                                       + (f". Skipped: {why}" if why else ". Opens at the next candle"))


def describe(t):
    return (f"{'BUY' if t['side'] == 1 else 'SELL'} {t['size']:.6g} at {t['entry']:,.2f}, stop {t['stop']:,.2f}, "
            f"risk {t['risk']:,.2f} ({t['pair']})")

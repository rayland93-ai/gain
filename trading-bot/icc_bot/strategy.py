"""The ICC rules from the checklist, one closed candle at a time.

Everything is written for a SELL. A BUY is the same logic on mirrored (negated) prices, so the
two sides can never drift apart. A swing is only known `n` candles after it forms, and nothing
here ever sees an unfinished candle.
"""
from collections import namedtuple

Candle = namedtuple("Candle", "time open high low close")  # time = open time, unix seconds, UTC
Signal = namedtuple("Signal", "side stop target pair time")  # side: -1 sell, +1 buy
TIMEFRAMES = {"1h": 3600, "4h": 14400, "1d": 86400}


def mirror(c):
    return Candle(c.time, -c.open, -c.low, -c.high, -c.close)


class Swings:
    """Swing highs and lows marked on candle bodies."""

    def __init__(self, n):
        self.n, self.bars, self.highs, self.lows = n, [], [], []

    def push(self, c):
        self.bars.append(c)
        i = len(self.bars) - 1 - self.n
        if i < self.n:
            return
        window = self.bars[i - self.n:i + self.n + 1]
        top = [max(b.open, b.close) for b in window]
        bottom = [min(b.open, b.close) for b in window]
        # on a tie the earliest candle is the swing
        if top.index(max(top)) == self.n:
            self.highs.append((i, top[self.n]))
        if bottom.index(min(bottom)) == self.n:
            self.lows.append((i, bottom[self.n]))


class SellSetup:
    """Indication -> correction -> structure break -> lower high -> continuation."""

    def __init__(self, n, require_trend):
        self.high_tf, self.low_tf = Swings(n), Swings(n)
        self.require_trend = require_trend
        self.active = False
        self.used_low = None

    def trend_is_down(self):
        h, l = self.high_tf.highs, self.high_tf.lows
        return len(h) > 1 and len(l) > 1 and h[-1][1] < h[-2][1] and l[-1][1] < l[-2][1]

    def exit_level(self):
        """Hold until a candle closes above this: the latest swing high on the bigger chart."""
        return self.high_tf.highs[-1][1] if self.high_tf.highs else None

    def on_high_tf(self, c):
        """A candle closed on the bigger chart. Is it a first break of the last swing low?"""
        s = self.high_tf
        if s.lows and c.close < s.lows[-1][1] and s.lows[-1][0] != self.used_low:
            self.used_low = s.lows[-1][0]  # only the first break of a swing counts
            if self.trend_is_down() or not self.require_trend:
                self._start(c, s.lows[-1][0])
        s.push(c)

    def _start(self, c, swing_index):
        bars = self.low_tf.bars
        first = len(bars)
        while first and bars[first - 1].time >= c.time:
            first -= 1
        if first == len(bars):
            return  # no smaller-chart candles for this period yet
        self.active, self.broken = True, None
        self.protection = max([c.high] + [b.high for b in self.high_tf.bars[swing_index:]])
        self._new_extreme(first)
        for i in range(first + 1, len(bars)):
            if min(bars[i].open, bars[i].close) <= self.extreme:
                self._new_extreme(i)
            else:
                self.bounce_high = max(self.bounce_high, bars[i].high)

    def _new_extreme(self, i):
        b = self.low_tf.bars[i]
        self.extreme, self.extreme_i = min(b.open, b.close), i
        self.bounce_high = float("-inf")

    def on_low_tf(self, c):
        """A candle closed on the smaller chart. Returns (stop, target) when it is time to sell."""
        s = self.low_tf
        s.push(c)
        t = len(s.bars) - 1
        if not self.active:
            return None
        if min(c.open, c.close) < self.extreme:
            if self.broken is not None:
                self.active = False  # the move finished without us
                return None
            self._new_extreme(t)
            return None
        self.bounce_high = max(self.bounce_high, c.high)
        if c.close > self.protection:
            self.active = False  # the bounce broke the last major high
            return None
        if self.broken is None:
            if s.lows and s.lows[-1][0] > self.extreme_i and c.close < s.lows[-1][1]:
                self.broken, self.broken_i, self.broken_high = s.lows[-1][1], t, self.bounce_high
        elif c.close > self.broken_high:
            self.broken = None  # the correction carried on; look for a new structure break
        elif s.highs and s.highs[-1][0] > self.broken_i and c.close < self.broken:
            lower_high = max(b.high for b in s.bars[self.broken_i + 1:])
            if lower_high < self.broken_high:
                self.active = False
                return lower_high, self.extreme
        return None


class IccStrategy:
    """Both sides of one market on one pair of charts, e.g. ("1d", "4h")."""

    def __init__(self, pair, n=3, require_trend=True, allow_shorts=True):
        self.high, self.low = pair
        self.pair = f"{self.high}/{self.low}"
        self.sell = SellSetup(n, require_trend)
        self.buy = SellSetup(n, require_trend)
        self.allow_shorts = allow_shorts

    def on_candle(self, timeframe, c):
        """Feed one closed candle. Smaller charts must be fed before bigger ones."""
        signals = []
        for side, setup, bar in ((-1, self.sell, c), (1, self.buy, mirror(c))):
            if timeframe == self.low:
                hit = setup.on_low_tf(bar)
                if hit and (side == 1 or self.allow_shorts):
                    stop, target = (x * -side for x in hit)
                    signals.append(Signal(side, stop, target, self.pair, c.time + TIMEFRAMES[self.low]))
            elif timeframe == self.high:
                setup.on_high_tf(bar)
        return signals

    def exit_level(self, side):
        level = (self.sell if side == -1 else self.buy).exit_level()
        return None if level is None else level * -side

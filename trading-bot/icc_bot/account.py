"""A pretend account: position size, stops, exits and safety limits. No real orders."""


class Account:
    def __init__(self, cfg, saved=None):
        self.cfg = cfg
        s = saved or {}
        self.balance = s.get("balance", float(cfg["starting_balance"]))
        self.peak = s.get("peak", self.balance)
        self.halted = s.get("halted", False)
        self.positions = s.get("positions", {})  # market -> open trade
        self.pending = s.get("pending", {})      # market -> trade to open at the next candle
        self.closed = []                         # trades closed since this object was made

    def to_dict(self):
        return {k: getattr(self, k) for k in ("balance", "peak", "halted", "positions", "pending")}

    def cost(self, market):
        return self.cfg["markets"][market]["round_trip_cost_pct"] / 100

    def queue(self, market, sig):
        """Accept a signal. Returns None, or the reason it was skipped."""
        if self.halted:
            return "trading is halted after the drawdown limit"
        if market in self.positions or market in self.pending:
            return "already in a trade on this market"
        self.pending[market] = {"side": sig.side, "stop": sig.stop, "target": sig.target, "pair": sig.pair}
        return None

    def open_pending(self, market, price, time, exit_level):
        """Fill a queued trade at the open of the next candle. Returns (trade, None) or (None, reason)."""
        p = self.pending.pop(market)
        side, distance = p["side"], (price - p["stop"]) * p["side"]
        if distance <= 0:
            return None, "price opened past the stop"
        if (p["target"] - price) * side <= 0:
            return None, "price already reached the end of the indication"
        if exit_level is not None and (price - exit_level) * side <= 0:
            return None, "the bigger trend has already broken"
        if self.cost(market) * price > distance * self.cfg["max_cost_share_of_risk_pct"] / 100:
            return None, "costs are too big next to the stop distance"
        risk = self.balance * self.cfg["risk_per_trade_pct"] / 100
        open_risk = sum(t["risk"] for t in self.positions.values())
        if open_risk + risk > self.balance * self.cfg["max_open_risk_pct"] / 100 + 1e-9:
            return None, "total open risk is at its limit"
        used = sum(t["size"] * t["entry"] for t in self.positions.values())
        room = self.balance * self.cfg["max_leverage"] - used
        size = min(risk / distance, room / price)
        if size <= 0:
            return None, "no room left under the leverage limit"
        trade = {"market": market, "side": side, "pair": p["pair"], "opened": time, "entry": price,
                 "stop": p["stop"], "target": p["target"], "size": size, "risk": size * distance}
        self.positions[market] = trade
        return trade, None

    def check_exit(self, market, c, exit_level):
        """Run one closed 1h candle against the open trade. If in doubt, the stop is hit first."""
        t = self.positions.get(market)
        if not t:
            return None
        side, stop = t["side"], t["stop"]
        if (c.low if side == 1 else c.high) * side <= stop * side:
            # filled at the stop, or at the open if price jumped past it
            price = stop if c.time == t["opened"] else min(stop * side, c.open * side) * side
            return self._close(t, price, c.time, "stop")
        if exit_level is not None and (c.close - exit_level) * side < 0:
            return self._close(t, c.close, c.time + 3600, "trend broke")
        return None

    def _close(self, t, price, time, reason):
        pnl = (price - t["entry"]) * t["side"] * t["size"] - self.cost(t["market"]) * t["entry"] * t["size"]
        self.balance += pnl
        self.peak = max(self.peak, self.balance)
        if self.balance <= self.peak * (1 - self.cfg["max_drawdown_halt_pct"] / 100):
            self.halted = True
            self.pending.clear()
        done = {**t, "closed": time, "exit": price, "pnl": pnl, "r": pnl / t["risk"],
                "reason": reason, "balance": self.balance}
        del self.positions[t["market"]]
        self.closed.append(done)
        return done

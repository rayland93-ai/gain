"""Turns results into plain numbers."""
from datetime import datetime, timezone


def growth(days, start):
    """For momentum: how the balance moved, next to buying and holding the same markets."""
    if not days:
        return "No results yet."
    out, years = [], (days[-1]["time"] - days[0]["time"]) / 86400 / 365
    for name, key in (("Momentum    ", "balance"), ("Buy and hold", "buy_and_hold")):
        values = [d[key] for d in days]
        peak, drop = start, 0
        for v in values:
            peak = max(peak, v)
            drop = max(drop, 1 - v / peak)
        yearly = f"   per year {(values[-1] / start) ** (1 / years) - 1:+.1%}" if years >= 1 else ""
        out.append(f"{name}  {start:,.0f} -> {values[-1]:,.0f} ({values[-1] / start - 1:+.1%}){yearly}   worst drop {drop:.0%}")
    if years >= 1:
        ends = {datetime.fromtimestamp(d["time"] - 1, timezone.utc).year: d["balance"] for d in days[1:]}
        prev, parts = start, []
        for y, v in ends.items():
            parts.append(f"{y} {v / prev - 1:+.0%}")
            prev = v
        out.append("By year: " + "   ".join(parts))
    return "\n".join(out)


def summary(trades, start):
    if not trades:
        return "No closed trades yet."
    rs = [t["r"] for t in trades]
    peak, drop, streak, worst = start, 0, 0, 0
    for t in trades:
        peak = max(peak, t["balance"])
        drop = max(drop, 1 - t["balance"] / peak)
        streak = 0 if t["pnl"] > 0 else streak + 1
        worst = max(worst, streak)
    top = max(1, len(rs) // 50)
    rest = sorted(rs)[:-top]
    out = [f"Trades {len(rs)}   winners {sum(r > 0 for r in rs) / len(rs):.0%}   average {sum(rs) / len(rs):+.2f}R per trade",
           f"Balance {start:,.0f} -> {trades[-1]['balance']:,.0f}   worst drop {drop:.0%}   longest losing run {worst}"]
    if rest:
        out.append(f"Average without the best {top} trade{'s' * (top > 1)}: {sum(rest) / len(rest):+.2f}R")
    groups = (("By market", lambda t: t["market"]), ("By side", lambda t: "buy" if t["side"] == 1 else "sell"),
              ("By charts", lambda t: t["pair"]),
              ("By year", lambda t: str(datetime.fromtimestamp(t["closed"], timezone.utc).year)))
    for name, key in groups:
        by = {}
        for t in trades:
            by.setdefault(key(t), []).append(t["r"])
        out.append(f"{name}: " + "   ".join(f"{k} {sum(v) / len(v):+.2f}R ({len(v)})" for k, v in sorted(by.items())))
    return "\n".join(out)

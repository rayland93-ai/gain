"""The live paper bot: real prices, pretend money.

Candles are saved to disk. After a restart the strategy is rebuilt from them, and any candles
that closed while the bot was off are played in order, so a restart does not change its decisions.
"""
import csv
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from . import data
from .engine import Engine, events, play
from .momentum import MomentumEngine
from .strategy import TIMEFRAMES

ENGINES = {"icc": Engine, "momentum": MomentumEngine}


def stamp(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


class PaperBot:
    def __init__(self, cfg, folder, feed=data.kraken_candles, now=time.time, pause=1.1, say=print):
        self.cfg, self.dir, self.feed, self.now, self.pause, self.say = cfg, Path(folder), feed, now, pause, say
        self.dir.mkdir(parents=True, exist_ok=True)
        f = self.dir / "account.json"
        saved = json.loads(f.read_text()) if f.exists() else {}
        self.done_until = saved.get("done_until")  # every candle closed up to here has been handled
        self.engine = ENGINES[cfg["rules"]](cfg, saved.get("account"), self._log)
        self.charts = self.engine.charts
        self.last, self.rows = {}, {}
        if self.done_until is not None:
            old = {m: {tf: data.load(self._file(m, tf)) for tf in self.charts} for m in cfg["markets"]}
            for m, by_tf in old.items():
                for tf, cs in by_tf.items():
                    if cs:
                        self.last[m, tf] = cs[-1].time
            late = [e for e in events(old) if e[0] > self.done_until]
            play(self.engine, [e for e in events(old) if e[0] <= self.done_until], lambda m, tf: False)
            self.unplayed = late  # saved to disk, but the bot stopped before acting on them
        else:
            self.unplayed = []

    def _file(self, market, tf):
        return self.dir / "candles" / f"{market}-{tf}.csv"

    def _log(self, t, text):
        line = f"{stamp(t)}  {text}"
        self.say(line)
        with open(self.dir / "log.txt", "a") as f:
            f.write(line + "\n")

    def step(self):
        """Fetch new closed candles, act on them, save. Safe to call as often as you like."""
        now = self.now()
        fresh, known = {}, set(self.last)
        for m, info in self.cfg["markets"].items():
            fresh[m] = {}
            for tf in self.charts:
                last = self.last.get((m, tf))
                if last is not None and now < last + 2 * TIMEFRAMES[tf]:
                    fresh[m][tf] = []  # the next candle has not closed yet
                    continue
                got = self.feed(info["kraken"], tf, now)
                new = [c for c in got if last is None or c.time > last]
                if last is not None and new and new[0].time > last + TIMEFRAMES[tf]:
                    self._log(now, f"WARNING: {m} {tf} prices are missing from {stamp(last)} to {stamp(new[0].time)}")
                fresh[m][tf] = new
                time.sleep(self.pause)
        # only save once every market has answered, so a failed download never leaves a half-finished step
        for m, by_tf in fresh.items():
            for tf, new in by_tf.items():
                if new:
                    data.append(self._file(m, tf), new)
                    self.last[m, tf] = new[-1].time
        evs = sorted(self.unplayed + events(fresh), key=lambda e: e[:3])
        self.unplayed = []
        if self.done_until is None:
            play(self.engine, evs, lambda m, tf: False)  # first run: learn the charts, trade only from now on
            self._log(now, f"Started with a pretend balance of {self.engine.account.balance:,.2f}. Watching "
                           + ", ".join(self.cfg["markets"])
                           + (". First trades after the next daily close, 00:00 UTC" if self.charts == ["1d"] else ""))
            self.done_until = now
        else:
            # a market just added to the config only learns its history
            play(self.engine, evs, lambda m, tf: (m, tf) in known)
        if evs:
            self.done_until = max(self.done_until, evs[-1][0])
        self._save()

    def _save(self):
        for name, rows in self.engine.outputs().items():
            rows = self.rows.setdefault(name, []) + rows
            self.rows[name] = rows
            if rows:
                f = self.dir / name
                new = not f.exists()
                try:
                    with open(f, "a", newline="") as h:
                        w = csv.DictWriter(h, list(rows[0]))
                        if new:
                            w.writeheader()
                        w.writerows(rows)
                    self.rows[name] = []
                except PermissionError:  # open in Excel, for example: keep the rows for next time
                    self.say(f"Could not write to {name}. Is it open in another program?")
        tmp = self.dir / "account.tmp"
        tmp.write_text(json.dumps({"done_until": self.done_until, "account": self.engine.account.to_dict()}, indent=1))
        os.replace(tmp, self.dir / "account.json")

    def run(self):
        """Wake up shortly after every hour. Stop with Ctrl+C."""
        while True:
            try:
                self.step()
                wait = 3600 - self.now() % 3600 + 20
            except (OSError, ValueError, StopIteration) as e:
                self._log(self.now(), f"Could not get prices ({e}). Trying again in a minute.")
                wait = 60
            time.sleep(wait)

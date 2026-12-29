"""Reads config.json and hands each set of rules a flat list of its own settings."""
import json
from pathlib import Path

FILE = Path(__file__).resolve().parent.parent / "config.json"


def load(rules=None, path=FILE):
    raw = json.loads(Path(path).read_text())
    rules = rules or raw["rules"]
    own = raw[rules]
    markets = {m: raw["markets"][m] for m in own["markets"]}
    return {**own, "rules": rules, "starting_balance": raw["starting_balance"], "markets": markets,
            "costs": {m: own.get("round_trip_cost_pct", i["round_trip_cost_pct"]) for m, i in raw["markets"].items()}}

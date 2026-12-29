"""Kraken account access for live trading. Prices for paper trading are in data.py and need no key."""
import base64
import hashlib
import hmac
import json
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path

URL = "https://api.kraken.com"
KEY_FILE = Path.home() / ".trading-bot" / "kraken.json"  # outside the project, so it is never zipped or uploaded


class Refused(Exception):
    """Kraken answered and said no, so nothing happened. Any other failure means we don't know."""


def sign(path, nonce, body, secret):
    digest = hashlib.sha256((str(nonce) + body).encode()).digest()
    return base64.b64encode(hmac.new(base64.b64decode(secret), path.encode() + digest, hashlib.sha512).digest()).decode()


def _send(url, body=None, headers=None):
    request = urllib.request.Request(url, body.encode() if body is not None else None, headers or {})
    with urllib.request.urlopen(request, timeout=30) as r:
        return json.loads(r.read())


class Kraken:
    def __init__(self, key="", secret="", send=_send):
        self.key, self.secret, self.send, self.nonce = key, secret, send, 0

    @staticmethod
    def _result(answer):
        errors = [e for e in answer.get("error", []) if not e.startswith("W")]  # W = warning
        if errors:
            text = "; ".join(errors)
            unsure = any(e.startswith("EService") or "Internal error" in e for e in errors)
            raise OSError(f"Kraken said: {text}") if unsure else Refused(text)
        return answer["result"]

    def public(self, name, **params):
        return self._result(self.send(f"{URL}/0/public/{name}?{urllib.parse.urlencode(params)}"))

    def private(self, name, **params):
        """Sent once and never repeated here: repeating an order could buy twice."""
        self.nonce = max(self.nonce + 1, time.time_ns() // 1000)
        path, body = f"/0/private/{name}", urllib.parse.urlencode({"nonce": self.nonce, **params})
        return self._result(self.send(URL + path, body, {
            "API-Key": self.key, "API-Sign": sign(path, self.nonce, body, self.secret),
            "Content-Type": "application/x-www-form-urlencoded"}))

    # ---- what the bot needs ----

    def time(self):
        return self.public("Time")["unixtime"]

    def markets(self, symbols):
        """Order rules for each symbol, like XBTUSD."""
        pairs = {v["altname"]: v for v in self.public("AssetPairs", pair=",".join(symbols.values())).values()}
        names = self.public("Assets")
        return {m: {"symbol": s, "coin": pairs[s]["base"], "coin_name": names[pairs[s]["base"]]["altname"],
                    "decimals": pairs[s]["pair_decimals"], "min_units": float(pairs[s]["ordermin"]),
                    "min_money": float(pairs[s].get("costmin", 0)), "open": pairs[s].get("status", "online") == "online"}
                for m, s in symbols.items()}

    def quotes(self, symbols):
        """Best buy and sell price for each market."""
        out = {}
        for m, s in symbols.items():
            (row,) = self.public("Ticker", pair=s).values()
            out[m] = {"bid": float(row["b"][0]), "ask": float(row["a"][0])}
        return out

    def balances(self):
        return {k: float(v) for k, v in self.private("Balance").items()}

    def fees(self, symbols):
        """Your account's fee in percent for each market: patient orders, instant orders."""
        r = self.private("TradeVolume", pair=",".join(symbols.values()))
        instant = max(float(f["fee"]) for f in r["fees"].values())
        patient = max((float(f["fee"]) for f in (r.get("fees_maker") or {}).values()), default=instant)
        return patient, instant

    def find_order(self, order):
        """What became of an order, or None if Kraken never got it."""
        if order.get("txid"):
            return self.private("QueryOrders", txid=order["txid"]).get(order["txid"])
        for name, key in (("OpenOrders", "open"), ("ClosedOrders", "closed")):
            for txid, o in self.private(name, cl_ord_id=order["id"])[key].items():
                if (o.get("cl_ord_id") or order["id"]) == order["id"] and o["descr"]["type"] == order["side"] \
                        and abs(float(o["vol"]) - float(order["volume"])) < 1e-9 and o["opentm"] >= order["sent"] - 60:
                    return {**o, "txid": txid}
        return None

    def check_key(self):
        """Raises Refused with a plain explanation unless the key can trade and cannot withdraw."""
        try:
            allowed = self.private("GetApiKeyInfo").get("permissions", [])
        except Refused as e:
            if "Invalid key" in str(e) or "Invalid signature" in str(e):
                raise Refused("Kraken doesn't recognise this key. Check that both parts were copied completely.")
            allowed = []
        can_withdraw = any("withdraw" in p.lower() for p in allowed)
        if not can_withdraw:
            try:
                self.private("WithdrawMethods")
                can_withdraw = True
            except Refused as e:
                if "Permission denied" not in str(e):
                    raise Refused(f"Could not confirm that this key can't withdraw money ({e}).")
        if can_withdraw:
            raise Refused("This key can withdraw money. Make a new one with 'Withdraw' switched off.")
        for name, label in (("Balance", "Query funds"), ("OpenOrders", "Query open orders & trades"),
                            ("ClosedOrders", "Query closed orders & trades")):
            try:
                self.private(name)
            except Refused as e:
                raise Refused(f"The key needs the permission '{label}' ({e}).")


def save_key(key, secret, path=KEY_FILE):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        json.dump({"key": key, "secret": secret}, f)


def load_key(path=KEY_FILE):
    if not path.exists():
        return None
    k = json.loads(path.read_text())
    return Kraken(k["key"], k["secret"])

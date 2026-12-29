# ICC paper trading bot

Follows the ICC checklist (indication, correction, continuation) on live prices with **pretend money**. It never places a real order, and it needs no exchange account or key.

## Read this first

**These rules lost money in testing.** Backtest on BTC, ETH and gold, August 2017 to December 2026, with the settings in this folder:

| | |
|---|---|
| Trades | 246 (17% winners) |
| Average per trade | -0.07R (R = the amount risked) |
| Balance | $2,000 became $1,549 |
| Worst drop | 53% |
| Longest losing run | 31 trades |
| Random entries, same stops and exits | +0.43R per trade |

The 20% drawdown limit would have stopped the bot in August 2020. Other settings gave averages from -0.07R to +0.28R, and none was clearly better than zero. Picking the best-looking one is how backtests mislead people, so the settings follow the checklist instead.

Use the bot to watch the method work in real time without risking anything.

## Start

You need Python 3.9 or newer. There is nothing else to install.

```bash
python3 bot.py paper
```

It checks prices just after every hour and prints each signal, trade and result. Stop it with Ctrl+C. Run the same command to carry on where it left off.

| Command | What it does |
|---|---|
| `python3 bot.py paper` | Run the bot |
| `python3 bot.py paper --once` | Check once and exit, for a scheduler |
| `python3 bot.py status` | Balance, open trades and results |
| `python3 bot.py resume` | Allow new trades again after the drawdown limit (stop the bot first) |
| `python3 bot.py download` | Get price history for backtests |
| `python3 bot.py backtest` | Test the rules on that history |
| `python3 -m unittest` | Run the tests |

The computer has to be on for the bot to run. If it is off for a while, the bot catches up on the candles it missed. After more than about 30 days some hourly prices are gone, and it prints a warning.

Results are saved in `state/`: `trades.csv` (every trade), `log.txt` and `account.json`. Delete `state/` to start again.

## How it trades (a sell; buys are the reverse)

1. **Trend:** the last two swing highs and the last two swing lows on the bigger chart are both falling.
2. **Indication:** a candle closes below the last swing low for the first time. The bot does not trade this.
3. **Correction:** price bounces without closing above the last major high.
4. **Continuation:** on the smaller chart the bounce breaks its own last swing low, makes a lower high, then closes back below that low. The bot sells at the next candle.
5. **Stop:** at the lower high.
6. **Exit:** when an hourly candle closes above the latest swing high on the bigger chart, or at the stop.

It uses daily with 4 hour charts, and 4 hour with 1 hour charts.

## Settings (`config.json`)

| Setting | Meaning |
|---|---|
| `starting_balance` | Pretend money to start with |
| `risk_per_trade_pct` | Percent of the balance lost if the stop is hit |
| `max_open_risk_pct` | Most risk allowed across all open trades |
| `max_leverage` | Biggest total position, as a multiple of the balance |
| `max_drawdown_halt_pct` | Stop opening trades after this drop from the peak |
| `max_cost_share_of_risk_pct` | Skip a trade if costs are more than this share of its risk |
| `allow_shorts` | `false` for buys only |
| `swing_bars` | Candles on each side that make a swing |
| `require_trend` | `false` to skip step 1 of the rules |
| `chart_pairs` | Bigger and smaller chart to use together |
| `round_trip_cost_pct` | Fees and spread to get in and out. **Set this to what your exchange charges**; many charge more than 0.10% |

Gold is PAXG, a token that follows the gold price.

## Why it has no real-money mode

The rules have not shown an edge, so real orders would most likely lose money. Paper results are also a little kinder than reality: they leave out overnight financing and slippage beyond the cost setting.

This is a learning tool, not financial advice.

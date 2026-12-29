# Paper trading bot

Trades live prices with **pretend money**. It never places a real order, and it needs no exchange account or key.

It has two sets of rules, each with its own pretend account:

- **Momentum** (the default): the one rule that passed the test in [RESEARCH.md](RESEARCH.md).
- **ICC**: the checklist from the videos (indication, correction, continuation).

## Read this first

**Momentum is promising, not proven. ICC lost money.** Backtests with the settings in this folder:

| | Momentum | ICC |
|---|---|---|
| Period | January 2022 to December 2026 | August 2017 to December 2026 |
| Markets | BTC, ETH, XRP, LTC, ADA, gold | BTC, ETH, gold |
| $2,000 became | $3,282 (+10.4% a year) | $1,549 |
| Worst drop | 17% | 53% |

Momentum was chosen using the years before 2022, so only the later years are a fair test. Things to know about it:

- **A few months made all the profit.** Without the best 3 of 60 months it lost money, and more than half of all months were losers.
- **It lost 17% in 2022 and 5% in 2026.**
- **Fees matter.** At 0.50% to get in and out it made 6.7% a year, and at 0.80% it made 4.0%.
- **It can trail buying and holding.** From August 2017 it grew $2,000 to $10,467, while holding BTC and ETH reached $16,655 with an 87% drop on the way.
- **A few months of paper trading cannot prove it works.** With results this uneven, that takes years. A short run shows whether the bot behaves and whether you could live with its losses.

## Start

You need Python 3.9 or newer. There is nothing else to install.

```bash
python3 bot.py paper
```

Leave it running. Momentum trades once a day, just after 00:00 UTC, so **nothing happens until the first midnight UTC**. Some days have no trades, and in falling markets it can sit in cash for weeks. Stop it with Ctrl+C. Run the same command to carry on where it left off.

| Command | What it does |
|---|---|
| `python3 bot.py paper` | Run the bot |
| `python3 bot.py paper --once` | Check once and exit, for a scheduler |
| `python3 bot.py status` | Balance, holdings, and the result next to buying and holding |
| `python3 bot.py resume` | Trade again after the drawdown limit (stop the bot first) |
| `python3 bot.py download` | Get price history for backtests |
| `python3 bot.py backtest` | Test the rules on that history (`--since 2017-08-17` for all of it) |
| `python3 -m unittest` | Run the tests |

Add `--rules icc` to any command to use ICC. To run both, use two terminal windows.

The computer has to be on for the bot to run. If it was off, the bot catches up on the days it missed, using the prices it would have traded at. ICC can only catch up on about 30 days.

Results are saved in `state/momentum` and `state/icc`: `trades.csv` (every trade), `balance.csv` (momentum's daily balance), `log.txt` and `account.json`. Delete a folder to start that account again.

## How momentum trades

Once a day, for each market:

1. Compare the price with 20, 60 and 120 days ago.
2. Give each market an equal slice of the balance. Fill a third of the slice for each comparison where the price is higher now. The rest stays in cash.
3. Hold less when the market is wild: multiply by 40% / (yearly volatility over the last 30 days), never above 1.

It only buys and sells what it holds. It never borrows or bets on falling prices. There is no fixed stop on each trade: a falling price takes it out over days, so a sudden crash can cost more than you expect. If the balance falls 30% from its peak, it sells everything and stops.

## How ICC trades (a sell; buys are the reverse)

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
| `rules` | Which rules run when you don't add `--rules` |
| `starting_balance` | Pretend money to start with |
| `round_trip_cost_pct` | Fees and spread to get in and out. **Set this to what your exchange charges**; many charge more than 0.10% |
| **Momentum** | |
| `look_back_days`, `volatility_days`, `target_volatility_pct` | The numbers in the rule above. Changing them means the test no longer applies |
| `min_history_days` | Days of prices a market needs before it is traded |
| `min_trade_pct` | Skip changes smaller than this share of the balance |
| `max_drawdown_halt_pct` | Sell everything and stop after this drop from the peak |
| **ICC** | |
| `risk_per_trade_pct` | Percent of the balance lost if the stop is hit |
| `max_open_risk_pct` | Most risk allowed across all open trades |
| `max_leverage` | Biggest total position, as a multiple of the balance |
| `max_drawdown_halt_pct` | Stop opening trades after this drop from the peak |
| `max_cost_share_of_risk_pct` | Skip a trade if costs are more than this share of its risk |
| `allow_shorts` | `false` for buys only |
| `swing_bars` | Candles on each side that make a swing |
| `require_trend` | `false` to skip step 1 of the rules |
| `chart_pairs` | Bigger and smaller chart to use together |

Gold is PAXG, a token that follows the gold price.

## Why it has no real-money mode

ICC lost money, and momentum passed one test narrowly. Paper results are also a little kinder than reality: momentum trades at the exact daily closing price, and nothing accounts for slippage beyond the cost setting.

This is a learning tool, not financial advice.

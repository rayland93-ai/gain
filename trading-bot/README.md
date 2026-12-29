# Trading bot

Trades crypto and gold by fixed rules. It practises with **pretend money**, and it can trade **real money on Kraken** if you connect your account.

It has two sets of rules, each with its own pretend account:

- **Momentum** (the default): the one rule that passed the test in [RESEARCH.md](RESEARCH.md). Only this one can trade for real.
- **ICC**: the checklist from the videos (indication, correction, continuation). Pretend money only.

## Read this first

**Momentum is promising, not proven. ICC lost money.** Backtests with the settings in this folder:

| | Momentum | ICC |
|---|---|---|
| Period | January 2022 to December 2026 | August 2017 to December 2026 |
| Markets | BTC, ETH, XRP, LTC, ADA, gold | BTC, ETH, gold |
| Fee assumed, each way | 0.40% | 0.05% |
| $2,000 became | $3,061 (+8.9% a year) | $1,549 |
| Worst drop | 19% | 53% |

Momentum was chosen using the years before 2022, so only the later years are a fair test. Things to know about it:

- **A few months made all the profit.** 37 of 60 months lost money. Without the best 3 it lost 3.4% a year.
- **It lost 15% in 2022 and 8% in 2026.** Before 2022 it once fell 27%.
- **Fees decide whether it makes money.** With instant orders at Kraken's 0.80% it made 3.8% a year instead of 8.9%. That is why the bot uses patient orders and skips small trades.
- **It can trail buying and holding.** From August 2017 it grew $2,000 to $9,070, while holding BTC and ETH reached $16,655 with an 87% drop on the way.
- **A few months of running cannot prove it works.** With results this uneven, that takes years.

## Start with pretend money

You need Python 3.9 or newer. There is nothing else to install. On Windows, type `py` instead of `python3` in every command.

```bash
python3 bot.py paper
```

Leave it running. Momentum trades once a day, just after 00:00 UTC, so **nothing happens until the first midnight UTC**. Many days have no trades, and in falling markets it can sit in cash for weeks. Stop it with Ctrl+C. Run the same command to carry on where it left off.

| Command | What it does |
|---|---|
| `python3 bot.py paper` | Run the bot with pretend money |
| `python3 bot.py paper --once` | Check once and exit, for a scheduler |
| `python3 bot.py status` | Balance, holdings, and the result next to buying and holding |
| `python3 bot.py resume` | Trade again after the drawdown limit (stop the bot first) |
| `python3 bot.py download` | Get price history for backtests |
| `python3 bot.py backtest` | Test the rules on that history (`--since 2017-08-17` for all of it) |
| `python3 -m unittest` | Run the tests |

Add `--rules icc` to any of these to use ICC. To run both, use two terminal windows.

The computer has to be on and awake for the bot to run. If it was off, the bot catches up on the days it missed, using the prices it would have traded at. ICC can only catch up on about 30 days.

Results are saved in `state/momentum` and `state/icc`: `trades.csv` (every trade), `balance.csv` (momentum's daily balance), `log.txt` and `account.json`. Delete a folder to start that account again.

## Trading for real

**The order code has been tested against a simulated Kraken, not with a real account.** Go through the steps in order, start small, and compare the first trades with what Kraken shows.

**1. Prepare Kraken.** You need a verified account with US dollars in it, at least the amount in `max_money` in `config.json` (200 to start with; less makes many orders too small for Kraken).

**2. Make a key.** On kraken.com, open Settings > API and create a key with only these permissions: Query funds, Query open orders & trades, Query closed orders & trades, Create & modify orders, Cancel & close orders. **Leave Withdraw off.** Then run this and enter the key:

```bash
python3 bot.py connect
```

The bot refuses a key that can withdraw money. It saves the key only on this computer, in `.trading-bot` in your home folder. Never paste it into a chat or an email.

**3. Test mode.** The bot does everything for real except the last step: Kraken checks each order but does not place it.

```bash
python3 bot.py live
```

Let it run for at least a week.

**4. Real money.** The first time, it explains the risk and asks you to type a sentence. It then trades by itself.

```bash
python3 bot.py live --real
```

**Off switch**, from a second terminal window:

```bash
python3 bot.py stop
```

This cancels waiting orders and stops new ones, but keeps what the bot holds. To sell that too:

```bash
python3 bot.py stop --sell
```

To switch it on again, or after the bot stopped itself, run `python3 bot.py start` and then the `live` command.

### What protects your money

- It starts with `max_money` and only sells coins it bought itself. Anything else in your account is left alone.
- Orders are limit orders with an expiry time, so a sudden jump can't fill them at a silly price.
- If an answer from Kraken gets lost or the computer crashes, it first finds out what happened to the order. It never just sends it again.
- Before each round of orders it checks that the coins and dollars it counts on are really there.
- If something doesn't add up, it stops trading, says why, and waits for you.
- If its balance falls 30% from the peak, it sells everything and stops. A fast crash can go past that.

None of this protects you from the rule itself losing money.

### Good to know

- Orders wait in the queue at the best price, which costs half the fee. If one hasn't filled after 6 hours, the bot pays the higher fee and trades at once.
- It makes about 220 trades a year. In many countries every sale counts for tax. `trades.csv` in `state/live` lists them all.
- Don't sell or move the bot's coins by hand while it runs. It will notice and stop.
- To change the amount later: `stop --sell`, wait until everything is sold, delete `state/live`, change `max_money`, and start again.

## How momentum trades

Once a day, for each market:

1. Compare the price with 20, 60 and 120 days ago.
2. Give each market an equal slice of the balance. Fill a third of the slice for each comparison where the price is higher now. The rest stays in cash.
3. Hold less when the market is wild: multiply by 40% / (yearly volatility over the last 30 days), never above 1.
4. Skip changes smaller than 4% of the balance, to save fees.

It only buys and sells what it holds. It never borrows or bets on falling prices. There is no fixed stop on each trade: a falling price takes it out over days, so a sudden crash can cost more than you expect.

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
| `round_trip_cost_pct` | Fees and spread to get in and out, for pretend trades. Momentum has its own: 0.80%, Kraken's fee for patient orders on a small account |
| **Momentum** | |
| `look_back_days`, `volatility_days`, `target_volatility_pct` | The numbers in the rule above. Changing them means the test no longer applies |
| `min_history_days` | Days of prices a market needs before it is traded |
| `min_trade_pct` | Skip changes smaller than this share of the balance |
| `max_drawdown_halt_pct` | Sell everything and stop after this drop from the peak |
| `live`: `max_money` | US dollars the bot starts with on Kraken |
| `live`: `max_order_pct` | Stop if a single buy would be larger than this share of the balance |
| `live`: `order_minutes` | How long a patient order waits before it is renewed |
| `live`: `patience_hours` | After this long without a fill, use instant orders |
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

## Limits

ICC lost money, and momentum passed one test narrowly. Pretend results are a little kinder than reality: momentum trades at the exact daily closing price.

This is a learning tool, not financial advice.

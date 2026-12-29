# Search for rules that beat random

The bot now trades the momentum rule below by default.

## Update: Kraken's real fees

The test below assumed 0.10% to get in and out. Since July 2026 a small Kraken account pays 0.40% (patient orders) or 0.80% (instant orders) each way, so 0.80% or 1.60% in and out. January 2022 to December 2026, original markets:

| In and out | Trading every change of 1% or more | Only changes of 4% or more |
|---|---|---|
| 0.10% | +10.4% a year | +13.6% a year |
| 0.80% | +4.0% | +8.9% |
| 1.60% | -2.8% | +3.8% |

The 4% was chosen on the years before 2022, where it had the best risk-adjusted return of the six sizes tried (1, 2, 3, 4, 6 and 8%) at both Kraken fees. Even so, 2022-2026 had been looked at before, so this is weaker evidence than the first test. At 0.80% it beat 99.8% of random timings on the original markets and 95.8% on the 12 new coins; random timing pays the same fees here.

**Result:** one simple rule narrowly passed a test fixed in advance. It is not ICC. Treat it as the best candidate so far, not as proven.

## The rule: momentum, buys only

Once a day, for each market:

1. Compare today's price with the price 20, 60 and 120 days ago.
2. Hold one third of a full position for each comparison where today is higher. If none is, hold cash.
3. Shrink the position when the market is wild: multiply by 40% / (yearly volatility over the last 30 days), never above 1.

Money is split equally between the markets. There are no sells short and no fixed stops. A falling price takes you out.

## How it was tested

The plan was written before any result was seen. Five common rule types (momentum, breakout, price against its average, crossing averages, buying dips) were compared using data to the end of 2021. The best one was then judged once on January 2022 to December 2026, against 2,000 copies of itself with the same exposure but random timing. To pass, it had to beat 95% of them in both groups of markets. Costs were 0.10% to get in and out.

| 2022-2026 | Original: BTC, ETH, XRP, LTC, ADA, gold | 12 new coins |
|---|---|---|
| Beat this share of random timings | 96.9% | 95.4% |
| Return per year | +10.5% | +7.2% |
| Worst drop | 17% | 20% |
| Buy and hold, same sizing: return per year | +4.1% | -1.8% |
| Buy and hold, same sizing: worst drop | 55% | 53% |
| Return per year if costs are 0.50% | +6.6% | +3.9% |

New coins: BNB, DOGE, LINK, TRX, ETC, XLM, EOS, NEO, BCH, ATOM, SOL, DOT.

## What held up

- Separate code gave the same result.
- On scrambled prices the test wrongly passed 2.8% of the time, so it is not too easy.
- All three look-back settings scored above random on the data used to choose it.

## What did not

- **It depends on a few months.** Without the best 3 of 60 months it loses 3.1% a year on the original markets and 4.5% on the new coins. 53-60% of months lose money.
- **The profit itself is not certain.** The likely range for its risk-adjusted return includes zero, and its lead over buy and hold is not statistically clear.
- **The two groups are nearly one test.** Their daily results are 0.85 correlated, because coins move together.
- **It is a close pass.** Trading one day late, the new coins beat 92.7% of random timings and would have failed.
- **It lost money in 2022 and 2026:** -16% and -5% on the original markets.
- Most of the new coins are ones that survived, which flatters any test that buys.

## Does ICC add anything?

No. ICC trades that agreed with momentum averaged +0.20R, and those that disagreed +0.19R. With the full checklist rules, the trades that agreed did worse (-0.14R against +0.06R). None of these differences is statistically clear.

This is analysis, not financial advice.

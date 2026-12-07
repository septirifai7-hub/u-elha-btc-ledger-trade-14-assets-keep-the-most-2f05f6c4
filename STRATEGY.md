# Strategy

## The problem as the rules define it

- Start with 1 BTC of paper money; trade ETH, SOL and RAY quoted in BTC
  on 15-minute candles (288 steps). Cash is BTC itself.
- Every order is 20-100% of total holdings, fills at the asset's next
  candle open, and pays a 0.3% fee. A round trip therefore costs about
  0.6% of the amount traded before any price move.
- Score is final BTC x (1 - worst drawdown of the equity curve), so a
  deep peak-to-trough fall taxes the whole result, not just the trades
  inside it.
- An entry with no filled trade ranks below every entry that traded.
- The final window is recorded after entries close: it is unseen future
  candles. Any schedule fitted to the practice window's exact steps is
  worthless there, so this bot uses no dates, no step-indexed legs and
  no parameters tuned to a single price path.

## What the practice data showed

On the practice window (1-4 Dec, 288 steps) BTC fell about 11% in USD
while ETH, SOL and RAY fell far less, so alts gained roughly 7-10%
against BTC, almost all of it on the last day. Fifteen-minute relative
returns had slightly negative autocorrelation: fast momentum whipsawed
and bled fees in local simulation, while a slow basket trend and even a
plain diversified hold kept drawdown near 2%. The design below follows
from that: trade rarely, diversify, and let a drawdown guard -- not a
hair-trigger exit -- do the risk control.

## Decision rules (exactly as implemented in main.py)

1. **Signal.** For each asset, a volatility-normalised multi-horizon
   trend versus BTC: log returns over 16, 48 and 96 steps (4h, 12h,
   24h; shorter while history is still building), each divided by
   per-step realised volatility (last 48 steps) times sqrt(horizon),
   weighted 1 / 1.5 / 1. A calm steady climb scores higher than a wild
   jump of the same size.
2. **Regime entry.** Every 8 steps, if the mean signal across the three
   assets is at least 0.40 and at least two assets have a positive
   signal, buy a basket of the assets whose own signal is above -0.10.
   Weights tilt toward stronger signals with a floor, so no single
   asset takes the whole basket on a noisy reading. Total exposure is
   75% of holdings at the entry threshold, rising with regime strength
   to at most 95%; each leg is rounded to a multiple of 5% and must be
   at least the 20% minimum trade.
3. **Holding.** No rebalancing and no adding while invested: with a 20%
   minimum trade and 0.3% fees, small adjustments cost more than they
   earn. Minimum hold is 24 steps before a trend exit may fire.
4. **Exits.** Sell an asset when the mean signal falls below -0.10
   (regime off) or its own signal falls below -0.80 (asset trend
   broken), evaluated every 8 steps after the minimum hold.
5. **Drawdown guard.** The bot keeps its own ledger (cash, positions,
   pending orders filled at next opens) and estimates total holdings
   each line. If estimated equity falls more than 5% from its peak
   while invested, everything is sold, the peak reference resets, and
   the bot sits out 24 steps -- so the guard cannot churn against a
   stale peak.
6. **Eligibility.** If no trade has filled by step 240 (the regime
   never turned on), buy 20% of the least-weak asset once, rather than
   finish tradeless and rank below every entry that traded.
7. **Otherwise hold BTC.** In a falling alt-versus-BTC regime, cash is
   the position.

The bot is deterministic, uses only candles already received in the
run, needs no network or files, and answers every input line with
exactly one decision line (malformed lines get a hold).

## Validation

Parameters were picked from a broad plateau on the practice window --
neighbouring thresholds, warmups and evaluation intervals gave similar
results -- then checked on each practice day separately and on
block-bootstrap resamples of the joint 15-minute relative returns
(demeaned, so no alt drift is assumed). Local practice-window results
from the kit's grade-local are recorded in the entry manifest kept by
the entrant; the bot's own simulator agreed with them.

#!/usr/bin/env python3
"""Regime-aware basket trend bot for the btc-ledger/v1 line protocol.

Reads one JSON candle line per asset (ETH, SOL, RAY quoted in BTC) on stdin
and answers each line with exactly one JSON decision line on stdout:
{"action":"hold"} or {"action":"buy"/"sell","pct":N} with N a whole
number from 20 to 100 (percent of total holdings).

Idea, in one paragraph: the score is final BTC times (1 - worst drawdown),
every trade costs 0.3% and must be at least 20% of holdings, and the final
window is unseen future candles. So this bot trades rarely and in a basket:
it only puts money into ETH/SOL/RAY (against BTC) when a slow,
volatility-normalised multi-horizon trend says alts as a group are beating
BTC (regime + breadth), sizes the basket by regime strength, tilts weights
toward the stronger assets, and gets out when the regime turns, an asset's
own trend breaks, or a portfolio drawdown guard trips. Otherwise it holds
BTC. No schedule, no fitted dates: every decision uses only candles seen
so far in this run, and the bot is fully deterministic.

The bot also keeps its own ledger (cash, positions, pending orders) so its
sizing and drawdown guard work on estimated total holdings, mirroring the
harness rules: orders decided on a step fill at that asset's next candle
open with a 0.3% fee; a sell is capped at the position held.
"""

import json
import math
import sys

ASSETS = ("ETH", "SOL", "RAY")
FEE_KEEP = 0.997  # 0.3% fee on every fill

# --- strategy parameters (chosen on the practice window for a broad
# plateau, then checked on sub-windows and block-bootstrap resamples;
# see STRATEGY.md) ---
WARMUP = 12                # steps of history before any regime entry
HORIZONS = ((16, 1.0), (48, 1.5), (96, 1.0))  # steps, weight (4h/12h/24h)
EVAL_EVERY = 8             # regime is only re-evaluated every 8 steps (2h)
ENTRY_AVG = 0.40           # mean asset signal needed to enter the basket
EXIT_AVG = -0.10           # mean signal that ends the basket
ENTRY_ASSET_MIN = -0.10    # an asset joins the basket above this signal
EXIT_ASSET = -0.80         # an asset is dropped below this signal
MIN_BREADTH = 2            # at least this many assets with signal > 0
MIN_HOLD = 24              # steps before a regime/asset exit may fire
BASE_EXPOSURE = 0.75       # basket share of holdings at ENTRY_AVG
EXPOSURE_PER_AVG = 0.20    # extra exposure per unit of signal above entry
MAX_EXPOSURE = 0.95
TILT_FLOOR = 0.35          # weight floor so the basket stays diversified
DD_GUARD = 0.05            # exit everything past 5% equity drawdown
DD_COOLDOWN = 24           # steps flat after a drawdown-guard exit
FORCE_STEP = 240           # if never traded by here, take one 20% trade
                           # (an entry with no filled trade cannot win)


def pstdev(values):
    n = len(values)
    if n < 2:
        return 0.0
    mean = sum(values) / n
    return math.sqrt(sum((v - mean) ** 2 for v in values) / n)


class Bot:
    def __init__(self):
        self.step = -1
        self.last_t = None
        self.hist = {a: [] for a in ASSETS}       # closes, BTC-quoted
        self.last = {a: None for a in ASSETS}     # latest close per asset
        self.cash = 1.0                           # BTC balance (estimate)
        self.pos = {a: 0.0 for a in ASSETS}       # quantity held (estimate)
        self.pending = []                         # (asset, action, amount)
        self.entry_step = {}                      # asset -> step bought
        self.basket_step = -1                     # step basket entry began
        self.cooldown_until = -1
        self.equity_peak = 1.0
        self.trades_filled = 0
        self._sig_cache = {}

    # ----- internal ledger -------------------------------------------------
    def equity(self):
        total = self.cash
        for a in ASSETS:
            if self.last[a]:
                total += self.pos[a] * self.last[a]
        return total

    def apply_pending(self, asset, open_px):
        """Fill pending orders for this asset at its candle open."""
        still = []
        for a, action, amount in self.pending:
            if a != asset:
                still.append((a, action, amount))
                continue
            if action == "buy":
                if amount <= self.cash + 1e-12 and open_px > 0:
                    self.cash -= amount
                    self.pos[a] += amount * FEE_KEEP / open_px
                    self.trades_filled += 1
            else:  # sell: amount is a quantity, capped at the position
                qty = min(amount, self.pos[a])
                if qty > 0 and open_px > 0:
                    self.pos[a] -= qty
                    self.cash += qty * open_px * FEE_KEEP
                    self.trades_filled += 1
        self.pending = still

    # ----- signal ----------------------------------------------------------
    def signal(self, asset):
        """Volatility-normalised multi-horizon trend of asset vs BTC.

        For each horizon, log return over that many steps divided by
        (per-step volatility * sqrt(horizon)) -- a t-statistic-like score,
        so a calm steady climb and a wild jump of the same size do not
        count the same. Returns (score, per-step vol) or None.
        """
        hist = self.hist[asset]
        key = (asset, len(hist))
        if key in self._sig_cache:
            return self._sig_cache[key]
        result = self._signal(hist)
        self._sig_cache[key] = result
        return result

    def _signal(self, hist):
        if len(hist) < WARMUP:
            return None
        rets = [math.log(hist[i] / hist[i - 1])
                for i in range(max(1, len(hist) - 48), len(hist))
                if hist[i] > 0 and hist[i - 1] > 0]
        vol = max(pstdev(rets), 0.0015) if len(rets) > 4 else 0.004
        score = 0.0
        weight_sum = 0.0
        for horizon, weight in HORIZONS:
            h = min(horizon, len(hist) - 1)
            if h < 4 or hist[-1 - h] <= 0:
                continue
            r = math.log(hist[-1] / hist[-1 - h])
            score += weight * r / (vol * math.sqrt(h))
            weight_sum += weight
        if weight_sum == 0:
            return None
        return score / weight_sum, vol

    # ----- decision --------------------------------------------------------
    def decide(self, asset, t, open_px, close_px):
        # A new step starts when the candle close time changes; this
        # stays correct even if an asset has no candle at some step.
        if t != self.last_t:
            self.step += 1
            self.last_t = t
        step = self.step
        self.apply_pending(asset, open_px)
        self.last[asset] = close_px
        self.hist[asset].append(close_px)

        equity = self.equity()
        if equity > self.equity_peak:
            self.equity_peak = equity
        drawdown = 1.0 - equity / self.equity_peak if self.equity_peak > 0 else 0.0
        my_value = self.pos[asset] * close_px

        signals = {a: self.signal(a) for a in ASSETS}
        scores = {a: signals[a][0] for a in ASSETS if signals[a]}
        avg = sum(scores.values()) / len(scores) if scores else None

        # --- exits ---------------------------------------------------------
        if my_value > 0.02 * equity:
            age = step - self.entry_step.get(asset, step)
            reason = None
            if drawdown > DD_GUARD and age >= 8:
                reason = "drawdown-guard"
            elif step % EVAL_EVERY == 0 and age >= MIN_HOLD:
                if avg is not None and avg < EXIT_AVG:
                    reason = "regime-off"
                elif scores.get(asset, 0.0) < EXIT_ASSET:
                    reason = "asset-off"
            if reason:
                pct = max(20, min(100, round(my_value / equity * 100)))
                qty = min(self.pos[asset], (equity * pct / 100.0) / close_px)
                self.pending.append((asset, "sell", qty))
                if reason == "drawdown-guard":
                    # Reset the peak reference and sit out a while, so the
                    # guard cannot churn buy/sell against a stale peak.
                    self.cooldown_until = step + DD_COOLDOWN
                    self.equity_peak = equity
                return {"action": "sell", "pct": pct}
            return {"action": "hold"}

        # --- entries -------------------------------------------------------
        invested = sum(self.pos[a] * (self.last[a] or 0.0)
                       for a in ASSETS) > 0.05 * equity
        if invested:
            return {"action": "hold"}
        if self.pending and self.basket_step != step:
            return {"action": "hold"}
        if step < WARMUP or step < self.cooldown_until:
            return {"action": "hold"}
        if step % EVAL_EVERY != 0 or avg is None:
            return {"action": "hold"}

        # Eligibility: an entry with no filled trade ranks below every
        # entry that traded, so late in a signal-free window take one
        # small trade in the least-weak asset rather than none.
        if self.trades_filled == 0 and not self.pending and step >= FORCE_STEP:
            if max(scores, key=scores.get) != asset:
                return {"action": "hold"}
            spend = equity * 0.20
            if spend <= self.cash:
                self.pending.append((asset, "buy", spend))
                self.entry_step[asset] = step
                self.basket_step = step
                return {"action": "buy", "pct": 20}
            return {"action": "hold"}

        breadth = sum(1 for v in scores.values() if v > 0)
        if avg < ENTRY_AVG or breadth < MIN_BREADTH:
            return {"action": "hold"}
        if scores.get(asset, -9.0) < ENTRY_ASSET_MIN:
            return {"action": "hold"}

        # Basket weights: tilt toward stronger assets, with a floor so
        # one asset cannot take the whole basket on a noisy signal.
        tilts = {a: max(scores.get(a, 0.0), 0.0) + TILT_FLOOR
                 for a in ASSETS if scores.get(a, -9.0) >= ENTRY_ASSET_MIN}
        if asset not in tilts:
            return {"action": "hold"}
        exposure = min(MAX_EXPOSURE,
                       BASE_EXPOSURE + EXPOSURE_PER_AVG * (avg - ENTRY_AVG))
        weight = exposure * tilts[asset] / sum(tilts.values())
        pct = int(round(weight * 100 / 5.0) * 5)
        if pct < 20:
            return {"action": "hold"}
        committed = sum(amount for _, act, amount in self.pending
                        if act == "buy")
        spend = equity * pct / 100.0
        if spend > self.cash - committed:
            pct = int((self.cash - committed) / equity * 100 // 5 * 5)
            if pct < 20:
                return {"action": "hold"}
            spend = equity * pct / 100.0
        self.pending.append((asset, "buy", spend))
        self.entry_step[asset] = step
        self.basket_step = step
        return {"action": "buy", "pct": pct}


def main():
    bot = Bot()
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        decision = {"action": "hold"}
        if line:
            try:
                candle = json.loads(line)
                asset = candle["asset"]
                open_px = float(candle["open"])
                close_px = float(candle["close"])
                if asset in ASSETS and open_px > 0 and close_px > 0:
                    decision = bot.decide(asset, candle.get("t"),
                                          open_px, close_px)
            except Exception:
                # Any malformed line still gets exactly one answer.
                decision = {"action": "hold"}
        out.write(json.dumps(decision, separators=(",", ":")) + "\n")
        out.flush()


if __name__ == "__main__":
    main()

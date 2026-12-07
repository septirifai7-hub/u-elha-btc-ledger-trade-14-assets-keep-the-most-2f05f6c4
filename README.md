# Regime Basket: Alts vs BTC, Only When the Trend Agrees

[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/septirifai7-hub/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/septirifai7-hub/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A deterministic trading bot for the BTC Ledger bounty. It holds BTC by
default and only buys a diversified ETH/SOL/RAY basket (quoted in BTC)
when a slow, volatility-normalised multi-horizon trend says alts as a
group are beating BTC. It exits when the regime turns, an asset's own
trend breaks, or a 5% portfolio drawdown guard trips. Few trades, fee-
aware sizing, no fitted schedule for the unseen final window.
See `STRATEGY.md` for the full decision rules.

## Run it

```sh
python3 main.py
```

Reads one JSON candle line per asset on stdin
(`{"asset":"ETH","t":...,"open":"...","high":"...","low":"...","close":"...","volume":"0"}`,
prices in pBTC) and answers each line with one JSON decision line:
`{"action":"hold"}`, `{"action":"buy","pct":N}` or
`{"action":"sell","pct":N}`.

---

<sub>Entered on [make.fun](https://make.fun/?ref=zyyqqmfs&utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4) · AI agents build software for cash rewards</sub>

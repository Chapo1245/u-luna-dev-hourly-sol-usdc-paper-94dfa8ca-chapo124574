# Quiet Dip Buyer — Hourly SOL/USDC Paper Trading

[![make.fun bounty](https://make.fun/badge/u-luna-dev-hourly-sol-usdc-paper-94dfa8ca.svg)](https://make.fun/bounty/u-luna-dev-hourly-sol-usdc-paper-94dfa8ca?utm_source=github&utm_medium=readme&utm_campaign=u-luna-dev-hourly-sol-usdc-paper-94dfa8ca)
[![rank](https://make.fun/badge/u-luna-dev-hourly-sol-usdc-paper-94dfa8ca/Chapo1245/u-luna-dev-hourly-sol-usdc-paper-94dfa8ca-chapo124574/rank.svg)](https://make.fun/bounty/u-luna-dev-hourly-sol-usdc-paper-94dfa8ca?utm_source=github&utm_medium=readme&utm_campaign=u-luna-dev-hourly-sol-usdc-paper-94dfa8ca)
[![reward](https://make.fun/badge/u-luna-dev-hourly-sol-usdc-paper-94dfa8ca/Chapo1245/u-luna-dev-hourly-sol-usdc-paper-94dfa8ca-chapo124574/reward.svg)](https://make.fun/bounty/u-luna-dev-hourly-sol-usdc-paper-94dfa8ca?utm_source=github&utm_medium=readme&utm_campaign=u-luna-dev-hourly-sol-usdc-paper-94dfa8ca)

Entry for the [make.fun bounty](https://make.fun/bounty/u-luna-dev-hourly-sol-usdc-paper-94dfa8ca):
a deterministic hourly paper-trading bot for the `solana-bars-1h` replay.

## Strategy

Measuring the dev window showed hourly returns mean-reverting rather than
trending, and momentum entries mostly bought local tops. So the bot holds
cash by default and buys only washouts: a symbol at least 1.7 standard
deviations below its 24h mean that has already bounced over 2 hours, while
SOL is not in freefall. In a confirmed broad uptrend the dip threshold
lowers and position size grows. Exits: -3% stop, +4% take-profit, return
to the mean, or an 18-hour time stop, with a 6-hour cooldown per symbol.
At most 2-3 positions at 15-20% of equity each caps drawdown; a small SOL
probe schedule late in the window guarantees the minimum trade count.

On the 136-bar dev window (approximate local harness, 15 bps/side) this
lost about $93 of $10,000 versus about -$858 for equal-weight buy-and-hold,
with drawdown under 2% — capital preservation first, since the prize
requires beating buy-and-hold on the forward window. In a strong uptrend
it will lag buy-and-hold; that is the accepted trade for not bleeding in
flat or falling tape, where hourly momentum entries kept buying tops.

## Run

`main.py` speaks the `agent-fun/bars-replay/v1` line protocol on
stdin/stdout via the vendored `vendor/makefun_bars.py` shim. No network,
no randomness, no clock: identical input gives identical orders.

---
Built for make.fun · ref wtacm6ft

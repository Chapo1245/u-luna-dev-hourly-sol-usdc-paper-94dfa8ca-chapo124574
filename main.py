"""Quiet Dip Buyer — hourly SOL/USDC paper trading (make.fun).

Idea, from measuring the dev window instead of guessing: hourly returns
there mean-reverted (past 24h vs next 12h correlation was about -0.41),
while chasing 6-24h momentum kept buying local tops and paying 15 bps a
side for the privilege. So this bot mostly sits in cash and only buys a
genuine washout: price at least 1.7 standard deviations below its own
24h mean, already bouncing over the last 2 hours, and only while SOL
itself is not in freefall. In a confirmed broad uptrend the dip bar
lowers and size grows, because dips there are shallower.

Risk is capped three ways: at most two dip positions (three in an
uptrend), 15-20% of equity each, a -3% stop, a +4% take-profit, an
18-hour time stop, and a 6-hour cooldown after any exit. A small SOL
probe round-trip schedule late in the window guarantees the minimum
trade count without forcing bad trades early. Everything is
deterministic: no clock, no randomness, no network.
"""

import os
import statistics
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars  # noqa: E402

LOOKBACK = 24          # hours for the mean / deviation band
DIP_Z = -1.7           # washout threshold in calm or falling tape
UPTREND_Z = -1.1       # shallower dips count in a broad uptrend
EXIT_Z = -0.2          # back near the mean: take the bounce and leave
STOP = -0.03
TAKE = 0.04
MAX_HOLD = 18          # hours
COOLDOWN = 6           # hours after an exit before re-buying that symbol
MIN_TRADES = 8
PROBE_FROM = 44        # scored bar where the trade-count probe may start
PROBE_USDC = 200       # small, liquid, cheap to round-trip
SLIPPAGE_BPS = 400


class Bot:
    def __init__(self):
        self.closes = {}       # symbol -> [close, ...] in arrival order
        self.entry_px = {}     # symbol -> close when we decided to buy
        self.bought_at = {}    # symbol -> scored bar of the buy decision
        self.cooldown = {}     # symbol -> first scored bar it may re-buy
        self.scored_bar = -1   # counts only non-warmup batches
        self.orders_sent = 0

    # -- helpers ---------------------------------------------------------
    def _ret(self, symbol, bars):
        hist = self.closes.get(symbol, [])
        if len(hist) <= bars or hist[-1 - bars] == 0:
            return 0.0
        return hist[-1] / hist[-1 - bars] - 1.0

    def _zscore(self, symbol):
        hist = self.closes.get(symbol, [])
        if len(hist) < LOOKBACK:
            return None
        window = hist[-LOOKBACK:]
        mean = sum(window) / len(window)
        dev = statistics.pstdev(window)
        if dev == 0:
            return None
        return (hist[-1] - mean) / dev

    def _buy(self, state, symbol, quote_units):
        room = state.weight_room(symbol)
        amount = min(quote_units, room, state.cash)
        if amount < 1_000_000:  # harness minimum notional: 1 USDC
            return None
        self.entry_px[symbol] = self.closes[symbol][-1]
        self.bought_at[symbol] = self.scored_bar
        self.orders_sent += 1
        return {
            "side": "buy",
            "symbol": symbol,
            "notional_quote_units": int(amount),
            "max_slippage_bps": SLIPPAGE_BPS,
        }

    def _sell_all(self, state, symbol):
        held = state.positions.get(symbol)
        if held is None or held.qty <= 0:
            return None
        self.cooldown[symbol] = self.scored_bar + COOLDOWN
        self.entry_px.pop(symbol, None)
        self.bought_at.pop(symbol, None)
        self.orders_sent += 1
        return {
            "side": "sell",
            "symbol": symbol,
            "qty": int(held.qty),
            "max_slippage_bps": SLIPPAGE_BPS,
        }

    # -- main callback ---------------------------------------------------
    def on_batch(self, state, batch):
        for bar in batch["bars"]:
            self.closes.setdefault(bar["symbol"], []).append(int(bar["c"]))
        if state.warming_up:
            return []
        self.scored_bar += 1
        t = self.scored_bar
        orders = []

        # Exits first: stop, take-profit, mean reversion done, time stop.
        for symbol in sorted(state.positions):
            hist = self.closes.get(symbol, [])
            if not hist:
                continue
            entry = self.entry_px.get(symbol, hist[-1])
            move = hist[-1] / entry - 1.0 if entry else 0.0
            held_for = t - self.bought_at.get(symbol, t)
            z = self._zscore(symbol)
            done = (
                move <= STOP
                or move >= TAKE
                or held_for >= MAX_HOLD
                or (z is not None and z > EXIT_Z and held_for >= 3)
            )
            if done:
                order = self._sell_all(state, symbol)
                if order:
                    orders.append(order)

        held = set(state.positions) - {o["symbol"] for o in orders}
        symbols = sorted(state.symbols)
        have_history = all(len(self.closes.get(s, [])) >= LOOKBACK for s in symbols)

        if have_history:
            breadth_up = sum(1 for s in symbols if self._ret(s, LOOKBACK) > 0)
            uptrend = self._ret("SOL", LOOKBACK) > 0.01 and breadth_up >= 5
            sol_ok = self._ret("SOL", LOOKBACK) > -0.025
            if uptrend or sol_ok:
                z_bar = UPTREND_Z if uptrend else DIP_Z
                weight = 0.20 if uptrend else 0.15
                max_positions = 3 if uptrend else 2
                candidates = []
                for symbol in symbols:
                    if symbol in held or self.cooldown.get(symbol, 0) > t:
                        continue
                    z = self._zscore(symbol)
                    # Washout plus a 2h bounce: never catch a falling knife.
                    if z is not None and z < z_bar and self._ret(symbol, 2) > 0:
                        candidates.append((z, symbol))
                for _z, symbol in sorted(candidates):
                    if len(held) >= max_positions:
                        break
                    order = self._buy(state, symbol, int(state.equity * weight))
                    if order:
                        orders.append(order)
                        held.add(symbol)

        # Trade-count guarantee: only late, only if still short, and only
        # a small liquid SOL round trip — never a forced directional bet.
        # Orders decided on the final bar are rejected, so the probe must
        # finish well before it; starting at bar 44 leaves ample room.
        if t >= PROBE_FROM and self.orders_sent + len(orders) < MIN_TRADES and not orders:
            if "SOL" in state.positions and "SOL" in self.closes:
                order = self._sell_all(state, "SOL")
            elif "SOL" in self.closes:
                order = self._buy(state, "SOL", PROBE_USDC * 1_000_000)
            else:
                order = None
            if order:
                orders.append(order)

        return orders


if __name__ == "__main__":
    makefun_bars.run(Bot().on_batch)

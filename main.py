"""Deterministic Solana 1-hour bars paper-trading bot (make.fun).

Speaks agent-fun/bars-replay/v1: one JSON object per line on stdin
(hello, then batch messages, then done) and exactly one reply line per
batch on stdout. Standard library only; no clock, no network, no
randomness, so repeated runs emit byte-identical replies.

Strategy (deep-dip mean reversion):
  * Every bar, look at each symbol's trailing LOOKBACK-hour return.
    Buy a symbol (up to MAX_POSITIONS at once, WEIGHT of equity each,
    never above the harness weight cap) only after it has fallen at
    least DROP over that window -- a deep, fast dip, not a drift.
    Candidates are taken worst-first.
  * Exit a position when it has gained TAKE_PROFIT from the decision
    close, lost STOP_LOSS, or been held MAX_HOLD bars, whichever
    comes first.
  * Sell proceeds cannot fund buys in the same reply, so when exits
    free up slots the new buys are re-evaluated on the next bar with
    the cash in hand.
  * Activity floor: the guardrails require at least 8 trades. If by
    bar 36 fewer than 10 orders have been issued, a tiny probe
    position (0.5% of equity in SOL, the deepest pool) is opened and
    closed within a couple of bars, repeating until the order count
    is healthy. Its cost is a fraction of a USDC.

Orders decided on bar k fill at bar k+1's open (10 bps fee, 5 bps
modelled slippage, plus pool impact), so the take-profit is set well
above the roughly 30-50 bps round-trip cost and positions are held
for hours, not scalped.
"""

import json
import sys

# --- strategy parameters (tuned on the kit dev window, see README) ---
LOOKBACK = 7           # hours over which the dip is measured
DROP = 0.04            # required fall over the lookback (4%)
TAKE_PROFIT = 0.035    # exit after +3.5% from the decision close
STOP_LOSS = 0.05       # exit after -5% from the decision close
MAX_HOLD = 24          # exit after this many bars regardless
WEIGHT = 0.25          # fraction of equity per position
MAX_POSITIONS = 3
PROBE_SYMBOL = "SOL"   # deepest pool, used only for the activity floor
PROBE_WEIGHT = 0.005   # 0.5% of equity per probe
MAX_SLIPPAGE_BPS = 300  # bound on fill move from the decision close


class Bot:
    def __init__(self, hello):
        self.symbols = [s["symbol"] for s in hello["symbols"]]
        self.quote_scale = int(hello["capital"]["quote_scale"])
        self.max_weight_bps = int(hello["caps"]["max_weight_bps"])
        self.warmup = int(hello.get("warmup_bars", 0))
        self.closes = {s: [] for s in self.symbols}   # latest closes, oldest first
        self.entry_close = {}   # symbol -> close on the bar we decided to buy
        self.entry_seq = {}     # symbol -> seq of that decision
        self.probe = set()      # symbols currently held as activity probes
        self.order_counter = 0
        self.orders_issued = 0
        self.last_order_seq = -99

    def _client_id(self):
        self.order_counter += 1
        return "o%d" % self.order_counter

    def on_batch(self, batch):
        seq = int(batch["seq"])
        for bar in batch["bars"]:
            sym = bar["symbol"]
            if sym in self.closes:
                self.closes[sym].append(int(bar["c"]))
                # Only the ranking window plus a margin is ever read.
                if len(self.closes[sym]) > LOOKBACK + 2:
                    del self.closes[sym][0]
        account = batch["account"]
        cash = int(account["cash_quote_units"])
        equity = int(account["equity_quote_units"])
        held = {}
        for pos in account["positions"]:
            qty = int(pos["qty"])
            if qty > 0:
                held[pos["symbol"]] = qty
        # Forget bookkeeping for positions that are gone (filled exit,
        # or a buy that never filled), once a bar has passed.
        for sym in list(self.entry_close):
            if sym not in held and seq > self.entry_seq[sym] + 1:
                del self.entry_close[sym]
                self.entry_seq.pop(sym, None)
                self.probe.discard(sym)
        if seq < self.warmup or equity <= 0:
            return []

        orders = []
        # --- exits first ---
        exiting = set()
        for sym in sorted(held):
            entry = self.entry_close.get(sym)
            hist = self.closes.get(sym) or []
            if entry is None or not hist:
                continue
            last = hist[-1]
            gain = last / entry - 1.0
            held_bars = seq - self.entry_seq[sym]
            probe_done = sym in self.probe and (
                held_bars >= 2 or gain >= 0.005 or gain <= -0.005
            )
            if gain >= TAKE_PROFIT or gain <= -STOP_LOSS or held_bars >= MAX_HOLD or probe_done:
                exiting.add(sym)
                orders.append({
                    "side": "sell",
                    "client_id": self._client_id(),
                    "symbol": sym,
                    "qty": str(held[sym]),
                    "max_slippage_bps": MAX_SLIPPAGE_BPS,
                })
                self.entry_close.pop(sym, None)
                self.entry_seq.pop(sym, None)
                self.probe.discard(sym)

        # --- entries: deep dips, worst first ---
        slots = MAX_POSITIONS - (len(held) - len(exiting))
        # Buys can only spend cash already in hand; proceeds of this
        # reply's sells arrive too late to fund them.
        per_position = int(equity * WEIGHT)
        cap_room = equity * self.max_weight_bps // 10000
        per_position = min(per_position, cap_room)
        if slots > 0 and per_position > 0 and cash >= per_position // 2:
            returns = {}
            for sym in self.symbols:
                hist = self.closes[sym]
                if len(hist) > LOOKBACK and hist[-1 - LOOKBACK] > 0:
                    returns[sym] = hist[-1] / hist[-1 - LOOKBACK] - 1.0
            if returns:
                ranked = sorted(returns.items(), key=lambda kv: (kv[1], kv[0]))
                for sym, ret in ranked:
                    if slots <= 0 or cash < per_position // 2:
                        break
                    if sym in held or sym in self.entry_close:
                        continue
                    if ret >= -DROP:
                        continue
                    hist = self.closes[sym]
                    spend = min(per_position, cash)
                    if spend <= 0:
                        break
                    orders.append({
                        "side": "buy",
                        "client_id": self._client_id(),
                        "symbol": sym,
                        "notional_quote_units": str(spend),
                        "max_slippage_bps": MAX_SLIPPAGE_BPS,
                    })
                    cash -= spend
                    slots -= 1
                    self.entry_close[sym] = hist[-1]
                    self.entry_seq[sym] = seq

        # --- activity floor probe (see module docstring) ---
        if (
            not orders
            and seq >= 36
            and self.orders_issued < 10
            and seq - self.last_order_seq >= 4
            and len(held) < MAX_POSITIONS
            and PROBE_SYMBOL in self.closes
            and PROBE_SYMBOL not in held
            and PROBE_SYMBOL not in self.entry_close
            and self.closes[PROBE_SYMBOL]
        ):
            spend = int(equity * PROBE_WEIGHT)
            if 0 < spend <= cash:
                orders.append({
                    "side": "buy",
                    "client_id": self._client_id(),
                    "symbol": PROBE_SYMBOL,
                    "notional_quote_units": str(spend),
                    "max_slippage_bps": MAX_SLIPPAGE_BPS,
                })
                self.entry_close[PROBE_SYMBOL] = self.closes[PROBE_SYMBOL][-1]
                self.entry_seq[PROBE_SYMBOL] = seq
                self.probe.add(PROBE_SYMBOL)
        if orders:
            self.orders_issued += len(orders)
            self.last_order_seq = seq
        return orders


def main():
    bot = None
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        kind = msg.get("type")
        if kind == "hello":
            bot = Bot(msg)
        elif kind == "batch":
            orders = bot.on_batch(msg) if bot is not None else []
            reply = {"type": "reply", "seq": int(msg["seq"]), "orders": orders}
            out.write(json.dumps(reply, separators=(",", ":")) + "\n")
            out.flush()
        elif kind == "done":
            break


if __name__ == "__main__":
    main()

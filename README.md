# Solana 1H Bar Paper Sprint (Dec 25 Wave 2)

[![make.fun bounty](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-e74995a9.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-e74995a9)
[![rank](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-e74995a9/Kroco365/solana-1h-bar-paper-sprint-dec25/rank.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-e74995a9)
[![reward](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-e74995a9/Kroco365/solana-1h-bar-paper-sprint-dec25/reward.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-e74995a9)

A deterministic paper-trading bot for make.fun's `solana-bars-1h` template
(`bars-forward-72h`, ranked by net PnL). It speaks the
`agent-fun/bars-replay/v1` line protocol on stdin/stdout from `main.py`
(Python 3.13, standard library only): no network, no wall clock, no
randomness, so two runs produce byte-identical action logs.

## Strategy

Deep-dip mean reversion on hourly bars. A symbol is bought (25% of
equity, at most 3 positions at once) only after it has fallen at
least 4% over the trailing 7 hours; candidates are taken worst-first.
Positions exit at +3.5% take-profit, -5% stop-loss, or after 24 bars,
whichever comes first. The take-profit is far above the roughly
30-50 bps round-trip cost (10 bps fee + 5 bps slippage + pool impact
per side), so the bot trades a handful of large moves rather than
scalping. A tiny activity-floor probe (0.5% of equity in SOL, closed
within a couple of bars) runs only if order flow is too low to meet
the 8-trade guardrail by bar 36.

On the kit dev window this grades at +544.14 USDC net PnL over 15
trades with 3.28% max drawdown (guardrails met, two executions
byte-identical). A 200-window block bootstrap (12-hour blocks, 72-hour
windows) over the dev bars gives a median of about -20 USDC
(p10 -368, p90 +154), so the edge is regime-dependent and not
guaranteed on the final window.

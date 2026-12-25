# Solana 1H Bar Paper Sprint (Dec 25 Wave 2)

[![make.fun bounty](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-e74995a9.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-e74995a9)
[![rank](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-e74995a9/Kroco365/solana-1h-bar-paper-sprint-dec25/rank.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-e74995a9)
[![reward](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-e74995a9/Kroco365/solana-1h-bar-paper-sprint-dec25/reward.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-e74995a9)

A deterministic paper-trading bot for make.fun's `solana-bars-1h` template
(`bars-forward-72h`, ranked by net PnL). It speaks the
`agent-fun/bars-replay/v1` line protocol on stdin/stdout from `main.py`
(Python 3.13, standard library only): no network, no wall clock, no
randomness, so two runs produce byte-identical action logs.

Strategy summary is added with the entry commit.

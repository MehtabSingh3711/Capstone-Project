# Team A Backlog (do in order; tags decide the agent)
EASY -> coder-fast | TOUGH -> coder-deep | PLAN -> planner first, then coder. Every task ships with tests where code is involved.

## M1 Foundation
- A1 EASY: scaffold. requirements.txt (pinned), .env.example, .gitignore (data/, .env), src/config.py (loads keys), folder layout. Also pytest.ini (`testpaths = tests`, excludes `Capstone_Project_Hardik_Part/` and `.venv/`) and ruff config excluding both paths; .gitignore uses anchored `/data/` and `/.env`. AC: root pytest discovers only root tests, `.gitignore` ignores root `/data/` and `/.env`, and `Capstone_Project_Hardik_Part/` is not ignored; config loads from .env. A pre-existing Git HEAD or tracked Team B paths are not required.
- A2 EASY: src/ingest/tron.py. TronGrid: txs + TRC20 transfers for a wallet list, pagination, backoff, cache to data/raw/tron/. AC: pulls 3 sample wallets, cached JSON, second run makes 0 API calls.
- A3 EASY: src/ingest/ethereum.py. Etherscan: normal txs, token transfers, NFT transfers, same caching. AC: 3 sample wallets incl. one with NFT transfers.
- A4 TOUGH: shared schema. docs/DATA_SCHEMA.md, src/schema.py (pandera), src/ingest/normalize.py, sql/raw_transactions.sql. Unified columns: chain, tx_hash, ts_utc, from_addr, to_addr, asset, amount, token_contract, kind(native|token|nft), nft_token_id, block. ETH addresses lowercased. NFT fields should map cleanly from Team B's NFT columns (listed in AGENTS.md). AC: 20 TRON + 20 ETH real txs (5 NFT) normalize with zero nulls in required columns. USER must confirm schema with Team C (Team B's format is already fixed).
- A5 EASY: src/ingest/elliptic.py loader + label distribution (licit/illicit/unknown) printed and saved to docs/metrics/elliptic_labels.json. AC: loads to DataFrames, no errors.

## M2 Known-bad
- A6 EASY: src/ingest/known_bad.py. OFAC SDN crypto addresses + public dark-market/exchange lists + CryptoScamDB if reachable (if not, skip it and note it). Dedupe, `source` column -> data/known_bad/known_bad.csv. AC: 100+ addresses, every row has a source. If sources are unreachable, stop and tell the user which file to supply.

## M3 Signals
- A7 EASY: src/signals/connectivity.py. in-degree, out-degree, unique counterparties (NetworkX). AC: tested on 200 wallets, spot-check 3 by hand in a test.
- A8 TOUGH: src/signals/speed.py. Avg time between receiving and sending funds onward (FIFO matching of inflows to outflows), flag unusually fast wallets. AC: 200 wallets, handles wallets with no outflow.
- A9 TOUGH: src/signals/distance.py. Shortest-path hops to nearest known-bad, capped default when no path, plus distance-decay risk spreading. AC: worked example in docs/RISK_SPREADING.md generated from a real tiny graph test.
- A10 EASY: src/signals/features.py (merge 3 signals, indexed by wallet+chain) + src/signals/quality.py (nulls, outliers, duplicates). AC: no missing values, quality script passes.

## M4 Model
- A11 PLAN: docs/MODEL_DESIGN.md. Elliptic++ features are anonymized, so a model trained on them cannot score TRON/ETH wallets directly. Planner must pick a shared feature space (e.g. structural/graph-only features computable on both) and state the transfer limits. AC: decision + feature list + split plan, under 1 page.
- A12 TOUGH: src/model/{data,gnn,train,eval}.py. Graph tensors, GraphSAGE or GCN, time-step-based split (not random rows), metrics precision/recall/F1/AUC-PR saved to docs/metrics/model_eval.json. CPU-capable, CLI args. AC: trains end-to-end on a small subset in tests, full run produces metrics file.
- A13 TOUGH: src/model/apply.py. Score TRON + ETH wallets, known-bad as anchors, write flagged_wallets export. AC: export has the contract columns, top 20 listed in docs/metrics/top20_review.md for the user to eyeball.
- A14 EASY: docs/TRANSFER_NOTES.md. Overlap of flagged wallets vs known-bad list and flag-rate TRON vs ETH, numbers read from files only, honest limits paragraph.

## M5 Cross-chain linker
- A15 PLAN: docs/CROSSCHAIN_DESIGN.md. Must define what "same funder" means across chains (there is no direct on-chain link; use bridge and exchange hot-wallet labels), plus timing-similarity and shared-exchange-usage definitions. AC: 3 signals defined with inputs, outputs, and a scoring formula.
- A16 TOUGH: src/crosschain/funding.py. A17 TOUGH: src/crosschain/exchange.py. A18 TOUGH: src/crosschain/timing.py. (Independent, run in parallel.)
- A19 TOUGH: src/crosschain/linker.py. Weighted sum or small sklearn classifier -> confidence 0-1.
- A20 EASY: tests/test_crosschain_cases.py + docs/CROSSCHAIN_TESTS.md. 5+ hand-built linked/not-linked pairs, each documented as expected vs actual and how it was constructed.
- A21 TOUGH: tune thresholds on the test cases, run on flagged wallets, write crosschain_matches export AND data/exports/cross_chain_clusters.json in Team B's format (see AGENTS.md). AC: both files exist, confidence scores 0-100, ETH addresses lowercase.

## M6 Delivery
- A22 EASY: src/export/reasons.py (plain-English reason text, e.g. "2 hops from known-bad, moves funds unusually fast"), docs/API_FIELDS.md (wallet, score, reason, matched wallet, confidence), docs/MODEL_README.md (how Team C reruns scoring).
- A23 TOUGH: scripts/run_pipeline.py (signals -> model -> linker, timed, logs errors), docs/LIMITATIONS.md.
- A24 EASY: docs/REPORT_TEAM_A.md. Risk-scoring section and cross-chain section, numbers pulled from metrics files only.

## M7 Team B handoff (only when the user says go)
- A25 EASY: scripts/handoff_team_b.py. Copies data/exports/cross_chain_clusters.json to Capstone_Project_Hardik_Part/data/cross_chain_clusters.json (the ONLY write allowed into Capstone_Project_Hardik_Part/), then runs `python Capstone_Project_Hardik_Part/scripts/cross_chain_nft_crosscheck.py` and prints its status line and overlap count. Never runs the full Team B pipeline. AC: script is idempotent, aborts if the source file is missing or empty. Then write docs/TEAMB_CROSSCHECK.md (overlap findings from Capstone_Project_Hardik_Part/data/cross_chain_crosscheck.json; "no overlap" is a valid finding).
- A26 PLAN (after A13): plug Team A's flagged wallets into Team B's cash-out matcher. Planner may read ONLY `Capstone_Project_Hardik_Part/scripts/cashout_timing_matcher.py` and `cashout_size_matcher.py` to find how they load wallets and USDT movements. Output: docs/TEAMB_CASHOUT_PLAN.md choosing the smallest change. Prefer a Team A adapter that writes the file format the matcher already reads. If a change inside Capstone_Project_Hardik_Part/ is unavoidable, list the exact file and lines and STOP for user approval (Hardik should agree). Two things the plan must handle: (1) the matcher needs real USDT transfer amounts and timestamps for the flagged wallets, which come from Team A's ingested token transfers; (2) wallet movements and P2P ads must overlap in time (Team B's current run had 0 matches because NFT transfers were Sep 17-20 and ads were Oct 1), so pull recent transfers and make sure ad collection covers the same dates. AC: plan names inputs, outputs and the time window; any later code is tasked as EASY/TOUGH and the matches are reported honestly, even if 0.

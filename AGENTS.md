# Team A Modules — Cross-Chain Crypto Risk Dashboard (Capstone)

You are the Lead Orchestrator. Delegate; never write production code yourself. Keep your own context small.
Deadline: submit Mon 7 Dec 2026. Module freeze: 30 Nov 2026.

## Scope (build ONLY this)
One person builds all of Team A (Sakshi + Mehtab):
1. TRON + Ethereum ingestion into one shared schema
2. Known-bad wallet list (OFAC + public sources)
3. Graph signals (connectivity, money-movement speed, distance-to-known-bad) -> feature table
4. GNN risk model trained on Elliptic++, applied to TRON/ETH
5. Cross-chain linker (3 signals -> match confidence) + hand-built test cases
6. Exports + docs for Team C

Out of scope: dashboard/API/frontend/deploy (Team C). NFT detector and P2P matcher are DONE (Team B) and live in `Capstone_Project_Hardik_Part/` (see "Team B folder").
**Backlog and source of truth: `.codex/TASKS.md`** (task IDs, order, files, acceptance criteria).

## Stack & commands (valid after task A1)
Python 3.11, pandas, networkx, torch + torch_geometric, scikit-learn, pandera, requests, python-dotenv, pytest, ruff.
Windows: use `python -m ...`, forward slashes, no bash-only syntax.
- Install: `pip install -r requirements.txt`
- Test: `python -m pytest -q`
- Lint: `ruff check src tests`
- Full pipeline: `python scripts/run_pipeline.py`
No local GPU: all code must run on CPU. Training scripts take CLI args and stay notebook-free so they can run on Colab/Kaggle.

## Layout (main folder)
Capstone_Project_Hardik_Part/   <- Team B's finished work. READ-ONLY. See next section.
data/{raw,processed,known_bad,exports}  (root-level data/ only; gitignored except exports/*.csv samples)
src/{config.py, schema.py, ingest/, signals/, model/, crosschain/, export/}
tests/ (mirrors src/)   scripts/   sql/   docs/   .codex/
Root `pytest.ini` sets `testpaths = tests`; ruff excludes `Capstone_Project_Hardik_Part`. Team A tooling never touches Team B's tests or code.

## Team B folder: `Capstone_Project_Hardik_Part/` (READ-ONLY)
Finished, 36 tests passing. Do NOT read, edit, lint, or run anything in it, except task A25. Its pipeline (`run_full_pipeline.py`) overwrites its own data files, so never run it. Files use CRLF line endings; leave them.
Everything you need is below. If a task needs more, read only the one file the task names.
- Contents: NFT wash-trade detector, P2P ad collector + red-flag classifier, cash-out matcher, Streamlit demo, dashboard feed API (`scripts/dashboard_api.py`), API contract `data/api_contract_spec.json`.
- Its flagged-wallet scores are Ethereum-only, 0-100 scale, addresses lowercase `0x...`. Its cash-out matcher currently runs on its own NFT wash-flagged wallets because Team A's flagged wallets did not exist yet. Plan: Team A's flagged wallets get plugged into it in task A26.
- Its cross-check script reads `Capstone_Project_Hardik_Part/data/cross_chain_clusters.json` (list, or object with `clusters` or `pairs`). Each record: `cluster_id`, `eth_wallet`, `tron_wallet`, `confidence_score` (0-100), `bridge_protocol`, `bridge_volume_usdt`, `bridge_timestamp`. Only `eth_wallet` and `confidence_score` are required; missing optional fields are fine. Current status there: AWAITING_UPSTREAM_CROSS_CHAIN_FEED. Team A's cross-chain export must produce this file.
- Its NFT table columns (for A4 schema alignment only): tx_hash, block_number, collection_id, contract_address, token_id, from_address, to_address, timestamp_iso, value_eth, marketplace, is_mint.
- Its protocol exclusion list is `config/protocols.json` (address -> name). Reuse it as exchange/protocol labels in A15-A18 by copying the file into `data/known_bad/`, not by importing from Team B code.
- Its `.env` uses `P2P_SALT_KEY` only. Do not reuse that name or file; Team A uses the root `.env`.

## Token hygiene (every agent)

- Read only files named in your task and their direct imports. No repo-wide exploration, no recursive listings.
- Never print/cat data files or raw API responses. Use shape, dtypes, `head(5)`, or schema only.
- Never paste full file contents or full diffs into reports. Do not re-read files you just wrote.
- Spawn prompts contain only: task ID, exact files, acceptance criteria, interfaces needed. Never conversation history.
- Report caps: coders 8 lines, checker 10 lines, planner 40 lines, deep-review 60 lines.

## Routing
1. Task tagged EASY/TOUGH in TASKS.md -> straight to `coder-fast` (EASY) / `coder-deep` (TOUGH). No planner.
2. `planner` only for tasks tagged PLAN, or new work not in TASKS.md that touches 3+ files.
3. Run independent tasks in parallel, max 3 agents, never two agents on the same file.
4. Coders write their own tests and run them before reporting.
5. `checker` once per milestone batch (not per file): full pytest + ruff + acceptance criteria.
6. Checker fixes: log, send to the coder, re-check only the failed items.
7. `deep-review` only when the user explicitly asks for a deep review / phase review / final audit.

## Change log
Single file `.codex/changes/CHANGELOG.md`, one line per task or suggested edit:
`- [ ] A9 | coder-deep | src/signals/distance.py | what + why`
Write all lines for a dispatch in one edit BEFORE dispatching. Mark `[x]` only after checker PASS.
Edits suggested by checker, deep-review, or the user get logged too.

## Git
After each checker PASS: `git add -A && git commit -m "A9: <short>"`. No push unless asked. Never commit `.env` or `data/`.

## Hard rules
- Secrets: keys only via `.env` through `src/config.py`. Never read, print, or commit `.env`.
- Honesty: any metric or number in docs must come from a saved output file (`docs/metrics/*.json`, `data/exports/`). Never invent or estimate. Label what is real, synthetic, or hand-built. State the Bitcoin (Elliptic++) -> TRON/ETH transfer limits plainly.
- Shared contract: `docs/DATA_SCHEMA.md` and the export columns below are signed off with other teams. Changing them needs user approval.
- Ingestion: back off on rate limits, cache raw responses in `data/raw/`, never re-fetch cached wallets.
- Reproducibility: seed=42 everywhere, pin versions in requirements.txt.
- Do not ask the user questions mid-task unless blocked on a missing key or file. Otherwise make a documented assumption in the task's doc or changelog line.

## Export contracts (consumed by Team C)
All scores use the 0-100 scale to match Team B's contract.
- `data/exports/flagged_wallets.parquet` + `.csv`: wallet, chain, risk_score (0-100), reason
- `data/exports/crosschain_matches.parquet` + `.csv`: wallet_a, chain_a, wallet_b, chain_b, confidence (0-100), evidence
- `data/exports/cross_chain_clusters.json`: Team B format above (eth_wallet, tron_wallet, confidence_score 0-100, cluster_id, plus optional fields). Generated from crosschain_matches. Copied into Team B's folder only by task A25.

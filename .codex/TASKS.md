# Team A Backlog (do in order unless a note says otherwise; tags decide the agent)
EASY -> coder-fast | TOUGH -> coder-deep | PLAN -> planner first, then coder. Every task with code ships with tests.
Status: [x] done, [ ] open. Dates: module freeze 30 Nov 2026, submission 7 Dec 2026.

## Priority order for the remaining time
1. M5 cross-chain (A15-A21) is the critical path. It is the biggest unfinished deliverable.
2. M8 diagnostics (A27) runs in parallel with M5 because it touches different files. It must not delay M5. A28 starts only after A21 is complete.
3. M6 delivery (A22-A24) then M7 handoff (A25, A26, only when the user says go).

## M1 Foundation
- [x] A1 EASY: scaffold. requirements.txt (pinned), .env.example, .gitignore (anchored `/data/`, `/.env`), src/config.py (loads keys), folder layout, pytest.ini (`testpaths = tests`, excludes `team_b/` and `.venv/`), ruff config excluding both. AC: root pytest finds only root tests; `team_b/` is not ignored; config loads from .env.
- [x] A2 EASY: src/ingest/tron.py. TronGrid txs + TRC20 transfers, pagination, backoff, cache to data/raw/tron/. AC: 3 sample wallets, cached JSON, second run makes 0 API calls.
- [x] A3 EASY: src/ingest/ethereum.py. Etherscan normal txs, token transfers, NFT transfers, same caching. AC: 3 sample wallets incl. one with NFT transfers.
- [x] A4 TOUGH: shared schema. docs/DATA_SCHEMA.md, src/schema.py (pandera), src/ingest/normalize.py, sql/raw_transactions.sql. Columns: chain, tx_hash, ts_utc, from_addr, to_addr, asset, amount, token_contract, kind(native|token|nft), nft_token_id, block. ETH addresses lowercased. AC: 20 TRON + 20 ETH real txs (5 NFT), zero nulls in required columns.
- [x] A5 EASY: src/ingest/elliptic.py loader + label distribution to docs/metrics/elliptic_labels.json.

## M2 Known-bad
- [x] A6 EASY: src/ingest/known_bad.py. OFAC SDN crypto addresses + public lists, deduped, `source` column -> data/known_bad/known_bad.csv. AC: 100+ addresses, every row has a source.

## M3 Signals
- [x] A7 EASY: src/signals/connectivity.py (in-degree, out-degree, unique counterparties).
- [x] A8 TOUGH: src/signals/speed.py (FIFO inflow-to-outflow timing, flag fast wallets).
- [x] A9 TOUGH: src/signals/distance.py (hops to nearest known-bad, capped default, distance-decay spreading) + docs/RISK_SPREADING.md.
- [x] A10 EASY: src/signals/features.py + src/signals/quality.py. AC: no missing values, quality script passes.

## M4 Model
- [x] A11 PLAN: docs/MODEL_DESIGN.md (shared feature space, transfer limits).
- [x] A12 TOUGH: GNN training and evaluation. Done in two parts: the Bitcoin GraphSAGE experiment (scripts/train_gnn.py, kept as an experiment) and the Ethereum RGCN on XBlock (notebooks/xblock_phishing_rgcn.ipynb, run on Kaggle). Metrics are in docs/metrics/.
- [x] A13 TOUGH: src/model/apply.py. Ethereum rows use the RGCN checkpoint cutoff, TRON rows use a 75/100 rule cutoff. Writes data/exports/flagged_wallets.{csv,parquet} and docs/metrics/top20_review.md.
- [x] A14 EASY: docs/TRANSFER_NOTES.md (numbers from files only, honest limits).

## M5 Cross-chain linker (CRITICAL PATH)
- [x] A15 PLAN: docs/CROSSCHAIN_DESIGN.md. Define "same funder" across chains using bridge and exchange hot-wallet labels (no direct on-chain link exists), plus timing-similarity and shared-exchange-usage. AC: 3 signals defined with inputs, outputs, scoring formula. Under 1.5 pages.
- [x] A16 TOUGH: src/crosschain/funding.py.
- [x] A17 TOUGH: src/crosschain/exchange.py. (A16-A18 are independent, run in parallel after A15.)
- [x] A18 TOUGH: src/crosschain/timing.py.
- [x] A19 TOUGH: src/crosschain/linker.py. Weighted sum or small sklearn classifier, confidence 0-1.
- [x] A20 EASY: tests/test_crosschain_cases.py + docs/CROSSCHAIN_TESTS.md. 5+ hand-built linked and not-linked pairs, each documented as expected vs actual and how it was built (label them hand-built).
- [x] A21 TOUGH: verify the fixed funding gate, minimum two positive signals and C>=0.60 on test cases, run on flagged wallets, write crosschain_matches.{csv,parquet} AND data/exports/cross_chain_clusters.json in Team B's format. AC: all files exist, confidence 0-100, ETH addresses lowercase.

## M6 Delivery
- [x] A22 EASY: src/export/reasons.py (plain-English reasons), docs/API_FIELDS.md, docs/MODEL_README.md (how Team C reruns scoring).
- [x] A23 TOUGH: scripts/run_pipeline.py (signals -> model -> linker, timed, logs errors), docs/LIMITATIONS.md. LIMITATIONS must state the 1:50 result honestly (see A29).
- [x] A24 EASY: docs/REPORT_TEAM_A.md. Risk-scoring and cross-chain sections, numbers from metrics files only.

## M7 Team B handoff (only when the user says go)
- [x] A25 EASY: scripts/handoff_team_b.py. Copies data/exports/cross_chain_clusters.json to team_b/data/cross_chain_clusters.json (the only direct write allowed into that folder). Separately run `python team_b/scripts/cross_chain_nft_crosscheck.py`, prints its status line and overlap count. Never runs the full Team B pipeline. AC: idempotent, aborts if the source is missing; a valid [] prints EMPTY FEED (0 clusters) and continues. Record the cross-check in docs/TEAMB_CROSSCHECK.md ("no overlap" is a valid finding).
- [ ] A26 PLAN (after A13): plug Team A's flagged wallets into Team B's cash-out matcher. Planner may read ONLY `team_b/scripts/cashout_timing_matcher.py` and `cashout_size_matcher.py`. Output docs/TEAMB_CASHOUT_PLAN.md choosing the smallest change; prefer a Team A adapter that writes the format the matcher already reads. If a change inside team_b/ is unavoidable, list the exact file and lines and STOP for user approval. Plan must handle: (1) real USDT amounts and timestamps from Team A's ingested token transfers; (2) wallet movements and P2P ads must overlap in time (the last run had 0 matches: NFT transfers Sep 17-20, ads Oct 1). AC: plan names inputs, outputs, time window; matches reported honestly, even if 0.

## M8 Model diagnostics (timebox: 2 days total, runs parallel to M5, must not delay it)
Why: the Ethereum RGCN scored precision 75.1% on a balanced test but 7.3% on a 1:50 test (recall 80% in both). The per-wallet scores and splits were never saved, so nothing can be re-ranked. M8 saves them, measures review-budget performance, and checks whether simpler models do as well.
- [x] A27 TOUGH: save per-wallet outputs and add a ranking report. Copy notebooks/xblock_phishing_rgcn.ipynb to notebooks/xblock_phishing_rgcn_v2_saveouts.ipynb (never edit the original). Same model, features, sampling, seeds, threshold. Add saving to /kaggle/working/xblock_phishing_results/:
  - predictions_{train,validation,test_balanced,test_pressure}.csv: address, split, isp, score, predicted, is_pressure_extra
  - splits.json: address lists per split and cohort, plus percentile cutoffs
  - graph_nodes_{train,validation,test}.csv: address, in_degree, out_degree, pagerank
  - features_{train,validation,test}.csv: 16 scaled inputs, address, isp
  End the notebook with a PASS/MISMATCH check against balanced [[147,53],[40,160]] and pressure 160 caught / 2,020 false alarms. On MISMATCH, report only, do not fix.
  Also write scripts/rank_eval.py (--pred-dir, --out, no torch). On test_pressure: precision@k and recall@k for k=20,100,500,2180; per-10,000-wallet equivalents; FPR at 80% recall; ROC AUC; AP; 95% bootstrap CIs (1000 resamples, seed 42); score thresholds giving exactly 20 and 100 alerts. Output docs/metrics/rank_eval.json plus a markdown table. Tests in tests/test_rank_eval.py on tiny data labeled synthetic.
  AC: pytest and ruff pass. Report lists the Kaggle steps (datasets to attach, files to download, local path under data/processed/). Do not touch src/, data/exports/, apply.py, or team_b/. Mark [x] only after the user's Kaggle rerun passes the sanity check.
- [x] A28 TOUGH (after A21 and A27): one documented notebook, MLflow tracking, interactive HTML report.
  - Notebook: `notebooks/model_comparison_mlflow.ipynb`. Readable section intros explain what, why, and how to read outputs. Short cells, no hidden state, runs top to bottom. Never edit existing notebooks, src/, data/exports/, apply.py, or team_b/.
  - Use identical frozen v2/v3 validation, test, and 1:50 pressure wallets. Train on 200+200, 418+418, 418+2,090, and 418+4,180 where specified. Regenerate missing features or graphs using unchanged v3_scale code and report it. Seeds 42/43/44.
  - On 418+2,090 try 20 random configurations per model: degree-only, logistic regression, LightGBM, Random Forest, XGBoost, RBF-SVM, tabular MLP, GraphSAGE, GAT, RGCN. Main RGCN adds all four cohorts, both 80k and 400k caps at 200+200, six configs per scale condition, and roles-on/off on 418+2,090. Select by validation AP only; evaluate test once per model with its selected config. Report all models and config counts.
  - MLflow local file store mlruns/ (gitignore), one experiment with parent per model and child per config and seed. Log params, cohort, seed, time, validation and selected-config test ROC AUC, AP, P/R@20/100/500, FPR at 80% recall, and saved prediction CSV artifacts. Tag selected configs and register the overall validation winner locally without promotion. Show mlflow ui instructions.
  - Save docs/metrics/baselines_eval.json with models, search spaces, tried configs, selections, validation AP, test metrics and paired-bootstrap deltas vs RGCN 418+2,090 (1,000 resamples, seed 42).
  - Last cell writes reports/model_comparison.html, a single offline file. Black terminal theme, green/amber text, blinking cursor, prompt headings; embed Monocraft from official releases with SIL OFL license in HTML comment and monospace fallback. Inline Plotly for hover, zoom, and legend toggles. Include sortable leaderboard, AUC with CIs, P/R curves k=1..2180, RGCN training-size effect, hyperparameter scatter, validation vs test AP, roles comparison, run counts/timings, limitations, and model/cohort filters. Render all values from saved metrics.
  - Private new Kaggle kernel with both XBlock and Etherscan roles datasets, T4 for graph models, CPU for tabular. Download mlruns/, executed notebook, offline HTML and baselines_eval.json. Verify MLflow runs, offline charts/font, pytest, Ruff, and commit code/docs/notebook/HTML only. Report models/run counts, validation winner, ROC AUC table, paths and Kaggle runtime in eight lines.
- [x] A29 EASY (after A28): update LIMITATIONS, REPORT_TEAM_A and the offline model comparison from saved JSON; clarify validation, paired sweeps and future work, and regenerate the notebook report without training.
- [x] A30 TOUGH (parallel to M5, timebox 1 day): training-size experiment. Copy notebooks/xblock_phishing_rgcn_v2_saveouts.ipynb to notebooks/xblock_phishing_rgcn_v3_scale.ipynb (never edit the original). Keep validation and test wallets, the pressure set, scoring dates and test sampling IDENTICAL to v2. Change only the train cohort: (0) 200+200 baseline; (1) all train-cohort positives not in val/test + equal negatives; (2) same positives + 5x negatives; (3) + 10x negatives, with pos_weight in the BCE loss. Raise the train edge cap for runs 1-3 and record it. 3 seeds (42, 43, 44) per run. Save per-run predictions_test_pressure.csv and a summary docs/metrics/scale_eval.json: train positive/negative counts, ROC AUC, AP, precision@k and recall@k (k=20,100,500) with bootstrap CIs. Do not tune anything on test; early stopping on validation only. First print how many train-cohort positives exist before running. Do not touch src/, data/exports/, apply.py, or team_b/. Run on Kaggle with the same two datasets and T4 as before. Report in 8 lines. A30 stays open until the user approves.
- [x] A15b EASY (before A16): build data/known_bad/bridge_links.csv with columns chain, tx_hash, wallet, counterpart_chain, counterpart_wallet, protocol, source_url, verified. Only publicly documented bridge transfers with a source_url. Copy team_b/config/protocols.json into data/known_bad/ (that file only). If fewer than 10 rows can be verified, write and report the verified count. Do not invent rows.
- [x] A31 EASY: expand data/known_bad/bridge_links.csv with publicly linked Ethereum/TRON bridge transfers verified on-chain through src/config.py. Keep schema and existing row, dedupe by tx_hash. Rerun A21 in temporary exports, run pytest and Ruff, and report the verified rows and match counts. Do not commit data/.
- [x] A32 EASY: synthetic demo of the unchanged cross-chain linker. Create labeled inputs and outputs in data/demo, scripts/run_crosschain_demo.py, docs/CROSSCHAIN_DEMO.md, and tests guarding real exports. Run pytest and Ruff, commit code/docs only.
- [x] A34 EASY: rename Team B to team_b, update references and ignore rules, run safety checks and root tests, then commit locally. Preserve all Team B file contents.
- [ ] A35 EASY (after A34, before A33): read-only Team B audit, with docs/TEAMB_AUDIT.md covering inventory, evidence, history, and three proposed workstreams.
- [ ] A33 EASY (after A35): write docs/TEAM_SPLIT.md and docs/PRESENTATION_OUTLINE.md; use TEAMB_AUDIT.md for Team B and leave names as placeholders until confirmed.

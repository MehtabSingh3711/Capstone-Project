# Presentation workstreams

**Repository uploaded by Mehtab; each member developed and presents their own part.** Names and assignments are to be confirmed before presenting. The six workstreams below describe presentation responsibility, not proof of individual authorship. Team B history was unavailable before the bulk folder import, so B1–B3 remain placeholders until the team assigns Hardik, Saurav and Vansh Chaudhary.

## Team A — shared evidence

### Workstream A1 — Rashmi: data, schema and graph signals

- Slide topics: address-risk problem and data sources; normalized transaction schema; known-bad reference list; connectivity and movement features; graph feature limits.
- Key files: `docs/DATA_SCHEMA.md`, `src/schema.py`, `src/ingest/normalize.py`, `src/signals/`, `data/known_bad/`.
- Reproduce (documented; do not run for this presentation task): `./.venv/Scripts/python.exe -c "import json; from pathlib import Path; import pandas as pd; from src.ingest.normalize import normalize_ethereum, normalize_tron; [(lambda f: print(c, len(f), int((f.kind == 'nft').sum()), int((f[['chain','tx_hash','ts_utc','from_addr','asset','kind']].isna().sum().sum()), int(f.block.isna().sum())))(pd.concat([n(json.loads(p.read_text(encoding='utf-8'))) for p in sorted((Path('data/raw')/c).glob('*.json'))], ignore_index=True)) for c,n in [('tron',normalize_tron),('ethereum',normalize_ethereum)]]`.
- Verified figures: cached normalized TRON rows 1,649 and Ethereum rows 1,217 (`docs/DATA_SCHEMA.md`); Ethereum NFT rows 151 (`docs/DATA_SCHEMA.md`); missing core-required values 0 in both snapshots (`docs/DATA_SCHEMA.md`); missing block values 1 in TRON (`docs/DATA_SCHEMA.md`).
- Limitation to state: these counts describe existing caches, not complete chain histories; public known-bad labels are incomplete and a match is evidence for review, not proof of wrongdoing.
- Viva questions:
  1. Why normalize both chains?  
     It gives downstream code one shared set of column names and meanings.  
     Chain-specific differences still need careful conversion.
  2. What does a known-bad list tell us?  
     It provides addresses already reported by public sources.  
     It is incomplete and does not establish that an unlisted address is safe.
  3. Why preserve amount as Decimal?  
     It avoids precision loss while representing token quantities.  
     It does not convert tokens into a common currency value.
  4. What is a graph feature?  
     It summarizes how a wallet connects to other wallets or moves funds.  
     It is a clue based on observed transactions, not identity proof.
  5. What does a missing block mean?  
     Some cached TRON token events did not include one.  
     The schema permits that narrow case when neither event nor matching native cache has it.

### Workstream A2 — Mehtab: Ethereum risk model and evaluation

- Slide topics: XBlock phishing labels and proxy negatives; graph model intuition; frozen RGCN and score cutoff; balanced versus pressure evaluation; model comparison, MLflow and offline report.
- Key files: `docs/REPORT_TEAM_A.md`, `docs/LIMITATIONS.md`, `docs/metrics/xblock_rgcn_eval.json`, `docs/metrics/rank_eval.json`, `docs/metrics/baselines_eval.json`, `notebooks/model_comparison_mlflow.ipynb`, `reports/model_comparison.html`.
- Reproduce command (documented; do not run for this presentation task): `python scripts/rank_eval.py --pred-dir data/processed/xblock_phishing_results --out docs/metrics/rank_eval.json`.
- Verified figures: original model precision 75.1% balanced and 7.3% pressure at 80% recall (`docs/metrics/xblock_rgcn_eval.json`); pressure ROC AUC 0.859 (`docs/metrics/rank_eval.json`); 10 compared models, 708 config-seed runs, 10 parent runs, 1 registry run = 719 total (`docs/metrics/baselines_eval.json`); GraphSAGE pressure ROC AUC 0.8881 and XGBoost pressure AP 0.5410 (`docs/metrics/baselines_eval.json`).
- Limitation to state: unknown/unflagged wallets are proxy negatives, the test is retrospective and case-enriched, and scores are uncalibrated; these figures are not real-world accuracy.
- Viva questions:
  1. What does the RGCN learn?  
     It learns from wallet features and the types of connections between wallets.  
     It outputs a ranking score for XBlock-style phishing risk.
  2. Why are there two precision results?  
     The balanced test has equal positive and negative counts, while the pressure test has many more negatives.  
     With more negatives, a fixed recall can produce many more false alerts.
  3. What does ROC AUC measure?  
     It measures how often a positive is ranked above a negative across thresholds.  
     It does not tell us the best operating threshold or guarantee live accuracy.
  4. Why compare ten models?  
     Different models rank wallets differently on the saved evaluation cohorts.  
     No single model leads on every metric, and selection used validation AP.
  5. Is the 0.38 cutoff a probability threshold?  
     No; the model scores are uncalibrated.  
     The cutoff is the existing operating threshold, not a probability of criminal activity.

### Workstream A3 — Sakshi: linker and honest limitations

- Slide topics: why link wallets across chains; verified funding, timing and shared-exchange signals; funding gate and composite score; real-data result; synthetic demonstration and limitations.
- Key files: `docs/CROSSCHAIN_DESIGN.md`, `docs/LIMITATIONS.md`, `docs/CROSSCHAIN_DEMO.md`, `docs/metrics/crosschain_eval.json`, `src/crosschain/`, `scripts/run_crosschain.py`.
- Reproduce command (documented; do not run for this presentation task): `python scripts/run_crosschain.py`.
- Verified figures: composite weights F/T/E are 0.60/0.25/0.15 (`docs/CROSSCHAIN_DESIGN.md`); required minimum score is 0.60 (`docs/CROSSCHAIN_DESIGN.md`); verified public bridge links 3, links involving a flagged wallet 0, exported matches 0 (`docs/metrics/crosschain_eval.json`).
- Limitation to state: only three verified public bridge links were available and none involved a flagged wallet; the synthetic demo illustrates behavior and measures no real-world accuracy.
- Viva questions:
  1. What is the funding gate?  
     It requires positive evidence that funds moved between the two candidate wallets.  
     Timing or a shared exchange alone cannot pass it.
  2. What do F, T and E mean?  
     They are funding, timing similarity and shared-exchange evidence.  
     The composite score weights them 0.60, 0.25 and 0.15.
  3. Why require two positive signals?  
     One clue by itself is too weak for this linker.  
     The rule asks for multiple clues as well as the minimum score and funding evidence.
  4. Why did the real export contain zero matches?  
     Three public bridge links were verified, but none involved a flagged wallet.  
     No qualifying pair was supported by the available evidence.
  5. What does the synthetic demo prove?  
     It shows how the linker behaves on clearly constructed examples.  
     It is not evidence of real-world accuracy.

## Team B — placeholders; confirm names before presenting

Team facts supplied by the project group: Team B comprises Hardik, Saurav and Vansh Chaudhary; all three contributed to the combined folder, which Hardik combined. The audit found no pre-import Git authorship history. It cannot assign an individual's workstream. The following balance uses the final audit grouping: B1 2,188 source lines / about 17 related tests; B2 2,381 lines / about 5; B3 2,482 lines / about 14. Counts are approximate mappings from the shared test file, not separate test suites (`docs/TEAMB_AUDIT.md`).

### Workstream B1 — Vansh Choudhary: NFT wash-trade detector (assign name after team confirms)

- Slide topics: collect and clean transfers; derive loop signals; detect wash patterns; validate candidate flags; communicate false-positive limits.
- Key files: `team_b/scripts/collect_raw_nft_data.py`, `team_b/scripts/clean_nft_data.py`, `team_b/scripts/extract_nft_signals.py`, `team_b/scripts/nft_wash_detector.py`, `team_b/scripts/validate_wash_detector.py` (paths and facts via `docs/TEAMB_AUDIT.md`; do not open the folder for A33).
- Reproduce command documented by Team B (do not run): `python scripts/run_full_pipeline.py`.
- Verified figures: 2,188 source lines and about 17 related tests (`docs/TEAMB_AUDIT.md`); 245 transfers, 9 flags, 6 flagged wallets, 66.67% calibrated precision, 6/9 verified (`docs/TEAMB_AUDIT.md`, source identified there as Team B's validation summary).
- Limitation to state: the small case-enriched validation has only 9 flags; 3 were not verified, so its precision is not a general accuracy estimate.
- Viva questions:
  1. What is an NFT wash trade?  
     It is a suspicious pattern where a token cycles among wallets.  
     A pattern is a review signal, not proof of intent.
  2. What is a ping-pong signal?  
     It is a token moving from one wallet to another and back in a short period.  
     The detector uses it as one pattern clue.
  3. Why clean the input first?  
     Cleaning standardizes transfer fields and removes unusable records.  
     It cannot repair missing information that was never collected.
  4. Why exclude marketplaces?  
     Known protocol activity can create ordinary high-volume patterns.  
     Excluding those addresses may reduce predictable false alerts.
  5. How strong is the validation?  
     The saved snapshot verified 6 of 9 flags.  
     That is a small sample and should not be generalized to all NFT activity.

### Workstream B2 — Hardik: P2P ads, red-flag scoring and demo (assign name after team confirms)

- Slide topics: public ad collection; rule-based language clues; text classifier; combined ad score; six-tab Streamlit demonstration.
- Key files: `team_b/scripts/p2p_ad_collector.py`, `team_b/scripts/p2p_red_flag_classifier.py`, `team_b/scripts/train_p2p_classifier.py`, `team_b/scripts/unified_redflag_scorer.py`, `team_b/demo/dashboard_app.py` (from `docs/TEAMB_AUDIT.md`; do not open the folder for A33).
- Reproduce command documented by Team B (do not run): `python scripts/run_full_pipeline.py`.
- Verified figures: 2,381 source lines and about 5 related tests (`docs/TEAMB_AUDIT.md`); 80 benchmark samples, vocabulary size 1,004, five-fold mean F1 0.8825, held-out precision 0.80, held-out recall 1.00 (`docs/TEAMB_AUDIT.md`, source identified there as `classifier_model_metrics.json`).
- Limitation to state: a small labeled text benchmark may not represent current ads, different languages or changing slang; a text score does not label a wallet as criminal.
- Viva questions:
  1. What does the text model classify?  
     It scores whether ad text contains red-flag language.  
     It does not decide whether a wallet is criminal.
  2. What is a rule-based clue?  
     It checks for selected words or patterns written in advance.  
     It is easy to explain but may miss new wording.
  3. Why combine rules and a text model?  
     The two can catch different warning patterns.  
     Their combined score remains a screening clue, not proof.
  4. What does recall 1.00 mean here?  
     All positive examples in that small held-out split were found.  
     It does not mean all real risky ads will be caught.
  5. What does the Streamlit demo show?  
     It displays saved NFT, P2P, cash-out and methodology views across six tabs.  
     A demo is not a deployed production service.

### Workstream B3 — Saurav Singh: cash-out matcher, contracts and integration (assign name after team confirms)

- Slide topics: compare ad and on-chain timing/size; apply strict match checks; consume Team A's cross-chain feed; explain API contract; show audit and integration result.
- Key files: `team_b/scripts/cashout_timing_matcher.py`, `team_b/scripts/cashout_size_matcher.py`, `team_b/scripts/cashout_production_packager.py`, `team_b/scripts/dashboard_api.py`, `team_b/scripts/data_contract_validator.py`, `team_b/data/api_contract_spec.json` (from `docs/TEAMB_AUDIT.md`; do not open the folder for A33).
- Reproduce command documented by Team B (do not run): `python scripts/run_full_pipeline.py`.
- Verified figures: 2,482 source lines and about 14 related tests (`docs/TEAMB_AUDIT.md`); 5,376 candidate pairs and 0 qualified matches in the stress benchmark; 20 candidate matches and 0 plausible in the audit; 50 control wallets and 0% baseline coincidence (`docs/TEAMB_AUDIT.md`, sources identified there as Team B benchmark and plausibility audit JSON files).
- Limitation to state: the saved candidate audit did not establish plausible matches; time and size coincidence is weak evidence, and an empty upstream feed means no cross-chain overlap can be checked.
- Viva questions:
  1. What is a cash-out match?  
     It is a candidate where a chain movement and an ad align in time and size.  
     This cannot prove that the same person made both actions.
  2. Why are there no qualified matches?  
     The strict saved run produced none under its current checks.  
     An empty result is a valid finding for that snapshot.
  3. What does the API provide?  
     It provides feed methods and contract fields for dashboard screens.  
     The audit found documented paths for NFT wash trades and cash-out matches.
  4. What is the cross-chain cross-check?  
     It compares Team A's supplied clusters with Team B's NFT flags.  
     It checks overlap and compatibility, not wallet identity.
  5. What is the main evidence weakness?  
     Time and amount can coincide by chance.  
     More verified linkage evidence is needed before treating a candidate as meaningful.

# Team B audit (read-only)

## Scope and method

This is a source and documentation audit of the current `team_b/` folder. No Team B program was run, and no data rows or secret values were read or reproduced. Source line counts below count physical lines, including comments and blank lines. Purposes come from opening docstrings/comments and the README. Inputs and outputs are stated only where named in source/docs; uncertain items are marked **UNSURE**. The checked tree has 21 scripts, one demo app, one test file, one protocol config and 43 data files. The tests file defines 36 `test_*` functions; that is a count, not a claim that the tests pass now.

## 1. Inventory

| Path | Lines | Purpose | Inputs → outputs (as named in code/docs) |
|---|---:|---|---|
| `team_b/README.md` | 53 | Scope, quick start, pipeline overview and snapshot claims | Documents scripts and artifacts; no output |
| `team_b/Crypto_Risk_Analytics_Dashboard_PRD.md` | 250 | Product requirements, data sources, goals and screen concepts | Planning document; no output |
| `team_b/config/protocols.json` | n/a | Protocol/exchange address-to-name exclusions; 4 entries | Read by NFT wash detector; no generated output |
| `team_b/data/api_contract_spec.json` | n/a | API schemas and backend endpoint descriptions | Used by contract validator; no generated output |
| `team_b/data/` | 43 files | Saved NFT, P2P, cash-out, audit, summary, contract and cross-check artifacts | Generated/consumed across scripts; raw row contents intentionally not inspected |
| `team_b/scripts/auto_data_sync.py` | 248 | Automated sync/orchestration | NFT and collection artifacts plus local scripts → refreshed NFT artifacts; exact external sources **UNSURE** |
| `team_b/scripts/benchmark_stress_test.py` | 210 | Stress and performance benchmarks | NFT transfers and cash-out/NFT modules → `data/week12_benchmark_report.json` |
| `team_b/scripts/cashout_production_packager.py` | 587 | Strict cash-out export and plausibility/control audit | Wash flags, unified ad scores, P2P corpus → production cash-out CSV/JSON and plausibility audit |
| `team_b/scripts/cashout_size_matcher.py` | 442 | Enhanced timing and size matching | NFT wash/features and P2P/red-flag data → `cashout_matches_v2.*`, sanity report |
| `team_b/scripts/cashout_timing_matcher.py` | 277 | Earlier timing matcher | Wash results and red-flag analysis → `cashout_matches.*` |
| `team_b/scripts/clean_nft_data.py` | 299 | Clean and profile NFT transfers | `raw_nft_transactions.*` → `cleaned_nft_transfers.*`, `data_profile_summary.json` |
| `team_b/scripts/collect_raw_nft_data.py` | 217 | Collect raw NFT transactions | Starter collections and HTTP client → raw NFT transaction files; remote source details are in code, not independently checked |
| `team_b/scripts/cross_chain_nft_crosscheck.py` | 161 | Compare Team B NFT flags with incoming Team A cross-chain clusters | `data/cross_chain_clusters.json`, wash results → cross-chain cross-check CSV/JSON |
| `team_b/scripts/cross_reference_checker.py` | 210 | Cross-reference flagged NFT results | Wash results and reference sources → cross-reference CSV/JSON; external source details **UNSURE** |
| `team_b/scripts/dashboard_api.py` | 235 | In-memory data service for NFT and cash-out dashboard screens | Wash results, production cash-out file, cross-check JSON (with cash-out fallbacks) → service methods for heatmap, patterns, timeline, highlighted remarks and overlap lists |
| `team_b/scripts/data_contract_validator.py` | 253 | Validate Screen 4/5 exports against contract | NFT wash and cash-out artifacts plus contract spec → validation status/report; exact report destination **UNSURE** |
| `team_b/scripts/extract_nft_signals.py` | 342 | Engineer loop and shared-funder signals | Cleaned Ethereum NFT transfers and protocol exclusions → `nft_features_table.*` |
| `team_b/scripts/http_client.py` | 87 | Shared HTTP retries/backoff and User-Agent | Request inputs → HTTP response; cache/output responsibility **UNSURE** |
| `team_b/scripts/nft_starter_pull.py` | 139 | Pull starter collection NFT data | Starter collection list and HTTP client → raw NFT transaction files |
| `team_b/scripts/nft_wash_detector.py` | 667 | Detect NFT wash-trade patterns | Cleaned transfers and protocol exclusions → wash trade result CSV/JSON |
| `team_b/scripts/p2p_ad_collector.py` | 310 | Collect public P2P ads and accumulate corpus | External ad source and HTTP client → latest and accumulated ad CSV/JSON |
| `team_b/scripts/p2p_red_flag_classifier.py` | 352 | Rule/keyword red-flag scoring for ads | Latest P2P ads → red-flag analysis CSV/JSON |
| `team_b/scripts/train_p2p_classifier.py` | 236 | Train/evaluate the P2P text model | Labeled P2P remarks benchmark → model and metrics artifacts; output filenames **UNSURE** from opening docs |
| `team_b/scripts/unified_redflag_scorer.py` | 372 | Fuse ML and rule-based ad risk scores | Ads, model output and rule scores → unified red-flag score files |
| `team_b/scripts/validate_wash_detector.py` | 314 | Validate wash flags and calibrate thresholds | Detector outputs and verified suspicious samples → validation summary |
| `team_b/scripts/run_full_pipeline.py` | 230 | Orchestrate all stages and summary generation | Runs stage scripts; consumes the NFT/P2P/cash-out/cross-check/contract/benchmark artifacts → executive summary and run manifest. **Do not run during this audit.** |
| `team_b/demo/dashboard_app.py` | 863 | Streamlit interactive demonstration | Saved NFT, P2P, cash-out, cross-reference and summary artifacts → six dashboard tabs |
| `team_b/tests/test_risk_pipeline.py` | 619 | Unit/integration and artifact regression tests | Synthetic cases and saved artifacts; defines 36 test functions; not run for this audit |

### Dashboard/API contract

`dashboard_api.py` exposes Python service methods, not an HTTP server with route decorators. The documented endpoint paths in `data/api_contract_spec.json` are `/api/v1/nft/wash-trades` and `/api/v1/cashout/matches`. Its named service methods are `get_screen_4_collection_heatmap`, `get_screen_4_trade_patterns`, `get_screen_5_timeline_events`, `get_screen_5_highlighted_remarks`, `get_cross_chain_overlaps`, and the backward-compatible `get_cross_chain_syndicates`.

Contract field names visible in the spec (deduplicated; types omitted): `Screen4_NFTWashTradeFlag`, `Screen5_CashOutMatchEvent`, `ad_remarks`, `advertiser_name`, `authors`, `collection_id`, `collection_name`, `composite_match_score`, `confidence`, `correlation_tier`, `date_locked`, `description`, `dominant_text_signal`, `endpoints_for_backend_team`, `errors`, `example`, `explanation`, `involved_wallets`, `loop_duration_hours`, `match_id`, `movement_amount_usdt`, `movement_timestamp`, `nft_collection`, `onchain_tx_hash`, `p2p_ad_amount_usdt`, `p2p_ad_id`, `p2p_price_inr`, `pattern`, `pattern_type`, `payment_methods`, `records_validated`, `response_schema`, `screen_4_nft_flags`, `screen_5_cashout_matches`, `severity`, `size_diff_pct`, `size_ratio`, `status`, `target_screen`, `timing_gap_hours`, `token_id`, `token_key`, `tx_hashes`, `unified_ad_risk_tier`, `unified_redflag_score`, `validation_audit`, `wallet_address`, `wallet_a`, `wallet_b`, `wallet_risk_score`, `wallet_risk_tier`.

The Streamlit demo's six tabs are NFT Wash Trading Engine; P2P Ad Text Intelligence; Cash-Out Timing Matcher; Unified ML Scorer; Size Matcher & Sanity; Methodology, Sanctions & Audit.

## 2. Finished and unfinished status

The README describes an active prototype under audit review, not a production compliance product. It documents a working sequence for NFT cleaning, feature extraction, wash detection and validation; P2P collection, classification and scoring; cash-out matching; cross-chain cross-check; contract validation; API service; stress benchmark; and executive summary. Those artifacts and scripts are present in the audited tree. Presence does not prove the full pipeline currently runs successfully.

The README reports strict production cash-out matches as zero for the stated snapshot, and the cross-check artifact is present. It also refers to a set of known limitations recorded in validation artifacts. There is no clear, maintained README TODO checklist. Unfinished/stubbed status beyond the explicitly described audit-review prototype is **UNSURE**; this audit did not run code or validate external APIs. The cross-chain interface depends on an upstream Team A feed, so current usefulness depends on the supplied clusters and should not be presented as a validated real-world linking result.

## 3. What Git history can establish

Before the A34 folder import, the last pre-import commit was `fa57b03950c49bc39a6cae9deabffc248c6ac9c8`; Team B files were not present in the tracked history inspected for this task. The A34 import commit (`4582602c36822e26c210d90e4782294ef02ba67e`) added the folder as a bulk import. Therefore the folder was never committed before that import, and no authorship history is available for its individual parts. Current Git commit metadata can identify only the person who committed the import, not who wrote a given component. The requested `git log --follow` and `git shortlog` attribution cannot establish individual ownership from this history.

## 4. Proposed presentation workstreams

The test file has 36 test functions across the combined system; tests are not divided into separately owned files. To make the comparison concrete, the approximate related test counts below are manual mappings of test names by subject, not isolated suite results. Source-line totals exclude tests and count only the listed production scripts. The demo and the integration layer make perfect equality impossible while keeping each story coherent.

| Placeholder workstream | Included source files | Source lines | Related tests in shared suite |
|---|---|---:|---:|
| **Workstream B1, B2, B3 (assign names after the team confirms): B1 — NFT detector** | `collect_raw_nft_data.py`, `nft_starter_pull.py`, `clean_nft_data.py`, `extract_nft_signals.py`, `nft_wash_detector.py`, `validate_wash_detector.py`, `cross_reference_checker.py` | 2,188 | about 17 |
| **Workstream B1, B2, B3 (assign names after the team confirms): B2 — P2P collection, risk scoring and demo** | `p2p_ad_collector.py`, `p2p_red_flag_classifier.py`, `train_p2p_classifier.py`, `unified_redflag_scorer.py`, `auto_data_sync.py`, `demo/dashboard_app.py` | 2,381 | about 5 |
| **Workstream B1, B2, B3 (assign names after the team confirms): B3 — cash-out, contracts and integration** | `cashout_timing_matcher.py`, `cashout_size_matcher.py`, `cashout_production_packager.py`, `cross_chain_nft_crosscheck.py`, `dashboard_api.py`, `data_contract_validator.py`, `benchmark_stress_test.py`, `http_client.py`, `run_full_pipeline.py` | 2,482 | about 14 |

The 36 test functions are mapped across those groups by their test names; the counts are estimates because all tests live in one shared suite. There is no distinct test function for the Streamlit demo itself, so B2's five tests cover its P2P scoring components, not the demo UI. Assignment of names to B1/B2/B3 must be confirmed by the team; Git does not settle it.

## 5. Presentation notes for each placeholder

### Workstream B1 — NFT wash-trade detector

- Slide topics: raw NFT collection and cleaning; graph/feature construction; ping-pong and ring patterns; protocol exclusion; validation and known limitations.
- Key files: `scripts/collect_raw_nft_data.py`, `scripts/clean_nft_data.py`, `scripts/extract_nft_signals.py`, `scripts/nft_wash_detector.py`, `scripts/validate_wash_detector.py`, `data/nft/week5_validation_summary.json`.
- Reproduce command documented in README (not run): `python scripts/run_full_pipeline.py`.
- Saved numbers: 245 transfers, 9 flags and 6 flagged wallets; calibrated precision 66.67%; 6 verified flags out of 9. Source: `data/nft/week5_validation_summary.json`.
- Viva questions and short answers:
  1. What is a wash trade? A token is passed around in a pattern that can make trading look more genuine or active than it is. The detector searches for repeated ownership loops.
  2. What does a ping-pong pattern mean? A token moves A→B→A within the configured time window. The detector treats that repeated loop as a suspicious signal, not proof of intent.
  3. Why exclude protocol addresses? Exchanges and marketplaces can create ordinary high-volume cycles. Excluding known protocol addresses reduces these predictable false alarms.
  4. How were flags checked? The validation summary compares flagged cases with a verified suspicious-sample ledger. Only 6 of the 9 flags were verified in that snapshot.
  5. Does a flag prove fraud? No. It marks a transaction pattern for review; the sample and verification coverage are limited.
- Honest limitation: small case-enriched validation set; 3 of 9 flags were not verified in the saved audit, so the reported calibrated precision is not a general real-world accuracy estimate.

### Workstream B2 — P2P collector and red-flag classifier

- Slide topics: public ad collection; text cleanup and rule signals; labeled remarks and classifier; combining model and rule scores; the six-tab demo; privacy and sample limits.
- Key files: `scripts/p2p_ad_collector.py`, `scripts/train_p2p_classifier.py`, `scripts/p2p_red_flag_classifier.py`, `scripts/unified_redflag_scorer.py`, `demo/dashboard_app.py`, `data/p2p_ads/classifier_model_metrics.json`.
- Reproduce command documented in README (not run): `python scripts/run_full_pipeline.py`.
- Saved numbers: 80 benchmark samples, vocabulary size 1,004, five-fold mean F1 0.8825; held-out precision 0.80 and recall 1.00. Source: `data/p2p_ads/classifier_model_metrics.json`.
- Viva questions and short answers:
  1. What does this model classify? It estimates whether collected ad text contains red-flag language. It does not label a wallet as criminal.
  2. What is a rule-based signal? A human-written pattern checks for selected words or phrases. It is understandable but can miss new wording or flag harmless context.
  3. Why combine rules and a model? The model can learn combinations of words while rules explicitly cover known warning phrases. Their combined score is still only a screening clue.
  4. What does recall 1.00 mean here? The saved held-out split found all positive examples in that small test split. It does not mean all real-world risky ads will be caught.
  5. Is the classifier's score a probability of crime? No. It is a text-risk score derived from this labeled sample, not a criminality probability.
- Honest limitation: the labeled benchmark is small (80 samples) and may not represent real ads or language changes; the metrics should not be generalized without a larger independent test.

### Workstream B3 — cash-out matcher, API and demo integration

- Slide topics: matching on-chain movement to ad time/size; production thresholds and audit; Team A cross-chain feed check; Team C endpoint contract; integration limitations.
- Key files: `scripts/cashout_timing_matcher.py`, `scripts/cashout_size_matcher.py`, `scripts/cashout_production_packager.py`, `scripts/dashboard_api.py`, `scripts/data_contract_validator.py`, `data/p2p_ads/week9_plausibility_audit.json`, `data/api_contract_spec.json`.
- Reproduce command documented in README (not run): `python scripts/run_full_pipeline.py`.
- Saved numbers: 5,376 candidate pairs evaluated and 0 qualified matches in the stress benchmark; 20 candidate matches in the plausibility audit, 0 plausible; 50 control wallets, 0% baseline coincidence. Sources: `data/week12_benchmark_report.json` and `data/p2p_ads/week9_plausibility_audit.json`.
- Viva questions and short answers:
  1. What is a cash-out match? It is a candidate where on-chain movement and a public ad align by time and size. It does not prove the same person made both actions.
  2. Why were there zero production matches? The saved snapshot had a strict time window and data-date mismatch described in the README. Zero is a valid result, not evidence that the matcher found successful cash-outs.
  3. What does the API provide? Python feed methods for NFT collection/pattern information, cash-out timelines/highlights, and cross-chain overlaps. The contract file names two backend paths for NFT flags and cash-out matches.
  4. What is the cross-chain cross-check? It compares Team A's supplied clusters with Team B's NFT flags. It is a compatibility/overlap check, not a wallet identity model.
  5. How does the integration serve the dashboard? The Python service methods prepare NFT and cash-out feed data against the documented contract. The code does not itself provide a deployed production HTTP service.
- Honest limitation: the saved candidate audit did not establish plausible matches; timing/size coincidence is weak evidence and the feed can be empty when upstream verified links are absent.

## 6. Cross-check note for A33

For A33 workstreams 4–6, use these B1–B3 groupings and the evidence in this audit instead of “CONFIRM WITH TEAM” for technical details. Keep the author names as placeholders until the team confirms assignments. Required statement: “Repository uploaded by Mehtab; each member developed and presents their own part.” That statement is supplied by the project team; Git history does not independently verify individual contributions.

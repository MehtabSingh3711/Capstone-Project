# Team A transfer notes

## Current flagged-wallet output

The saved scoring run covers 108,286 observed TRON wallets and 157 observed Ethereum wallets. The TRON rule frame flags 99,036/108,286 (91.46%). For Ethereum, 55/157 observed wallets are eligible for the native-transfer model; 25/55 eligible wallets are flagged (45.45%), equivalent to 25/157 observed wallets (15.92%). The other 102 observed wallets are excluded from native-transfer model scoring, including token/NFT-only activity and self-transfers. These denominators describe the saved cached coverage, not chain-wide prevalence. The TRON graph is centered on seed wallets and their collected transfer neighborhoods, so anchor-connected evidence tiers explain its high rule-flag rate. ETH's model eligibility and thresholded output are a separate scoring process, so its rates should not be compared as if they measured the same rule or evidence.

The current known-bad list contains 272 TRON and 123 Ethereum wallets. Among observed/scored wallets, the export overlaps 271 current TRON entries and no Ethereum entries; there are no observed historical-only overlaps. The 271 TRON matches are direct anchors. The remaining entries in each list were not observed in this scored coverage. A match is context for review, not proof that a wallet is active or that its owner did anything wrong.

For a review queue, go to [Top 20 wallet review](#top-20-wallet-review). Scores use a 0–100 display scale and are not probabilities. TRON scores are deterministic evidence tiers: direct known-bad anchor 100, observed direct transfer 90, historical-only anchor 75, graph distance tiers 55/30, and contextual FIFO timing can add points up to 65; fast-only evidence scores 20. Historical-only anchors retain the 75-point tier and meet the 75-point export threshold; FIFO timing does not lower that tier. Partial histories can hide hops or timing, so low scores and missing connections do not establish safety.

### Top 20 wallet review

Use the [flagged wallet CSV](../data/exports/flagged_wallets.csv), sort `risk_score` descending, and review the first 20 rows. The export contains the wallet, chain, score, and reason for each flagged wallet.

## Ethereum model and evaluation

Ethereum's score is the XBlock phishing-trained relational GNN (RGCN) sigmoid output scaled to 0–100, with a validation cutoff of 0.3798. It is an uncalibrated phishing signal, not a general fraud classifier or probability. Etherscan account-role labels adapt source-role/target-role edge types; only 1,059 graph nodes have role tags (0.0356% role coverage), and unmatched wallets remain untyped. Evaluation applies time cutoffs to train, validation, and test edges to preserve temporal ordering. The saved balanced test reports precision 0.751, recall 0.800, and F1 0.775 over 400 labeled/unknown-proxy examples. The separate pressure test reports precision 0.073 and recall 0.800 over 200 positives and 10,000 unknowns. In that evaluation, unflagged/unknown examples are a proxy negative, not verified clean wallets. Those labeled-cohort results are separate from the current 157-observed-wallet scoring output, which has no ground-truth labels; only 55 native-transfer wallets are model-eligible, and 25 are flagged.

## Bitcoin model and scope

The separate GraphSAGE model was trained/evaluated experimentally on Bitcoin Elliptic data. It was not applied to the TRON or Ethereum exports, and Bitcoin-to-TRON/Ethereum transfer accuracy has not been measured. Differences in chain features, graph construction, labels, and coverage prevent treating Bitcoin evaluation as cross-chain validation.

## Handoff status

The current export is a wallet-review input. Cross-chain matches and dashboard/API delivery are pending; do not infer a cross-chain identity from these wallet scores alone.

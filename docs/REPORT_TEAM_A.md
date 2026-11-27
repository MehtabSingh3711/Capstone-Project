# Team A report: wallet risk scoring and cross-chain linking

## What the system does

Team A produces wallet risk scores for Ethereum and TRON, then checks whether a flagged wallet on each chain has documented evidence connecting it to a wallet on the other chain. Its inputs are cached normalized transactions and known-bad records. The shared transaction fields are `chain`, `tx_hash`, `ts_utc`, `from_addr`, `to_addr`, `asset`, `amount`, `token_contract`, `kind`, `nft_token_id`, and `block`.

Ethereum scoring uses the original frozen RGCN checkpoint trained for XBlock Ethereum phishing data. It builds graph context from observed native ETH transfers, so token/NFT-only activity and self-transfers are outside its inference graph. Its saved validation cutoff is 0.379798 on the model score, or about 37.98 on the exported 0–100 scale. A current known-bad anchor is assigned 100 separately from the RGCN output. These scores are uncalibrated and are not general fraud probabilities.

TRON scoring is rule-based. The saved rule tiers assign 100 to current direct list anchors, 90 to observed direct transfers involving a current listed wallet, 75 to historical-only matches, 55 to one-hop context, 30 to up-to-three-hop context, and 20 to fast FIFO context. Fast FIFO context can add 10 up to 65. The export cutoff is 75. A rule score describes matching evidence and is not a learned probability.

The saved wallet-scoring run observed 157 Ethereum wallets, of which 55 were eligible for native-ETH model inference, and 108,286 TRON wallets. It exported 25 Ethereum wallets and 99,036 TRON wallets at the current cutoffs. These are run counts, not estimates of fraud prevalence or model quality. ([wallet_scoring.json](metrics/wallet_scoring.json))

## Ethereum evaluation

The balanced test contains 200 phishing labels and 200 unflagged/unknown proxy negatives. At the saved cutoff, precision was 75.1% and recall was 80%. On the 1:50 pressure test, with 200 phishing labels and 10,000 proxy negatives, precision was 7.3% at the same 80% recall. The different precision reflects the test class balance. The 1:50 result is the more relevant of these two for seeing how alert precision changes under a larger negative set. ([xblock_rgcn_eval.json](metrics/xblock_rgcn_eval.json))

On the 10,200-wallet pressure set, ROC AUC was 0.859 (95% CI 0.823–0.893). The ranking evaluation sorts by score and uses address order to break ties.

| Review budget | Precision | Precision 95% CI | Recall | Recall 95% CI |
|---:|---:|---:|---:|---:|
| 20 | 80.0% | 65.0%–100.0% | 8.0% | 6.5%–10.2% |
| 100 | 70.0% | 57.0%–79.0% | 35.0% | 29.5%–39.2% |
| 500 | 23.4% | 19.6%–27.2% | 58.5% | 51.8%–64.5% |
| 2,180 | 7.3% | 6.2%–8.5% | 80.0% | 74.2%–85.6% |

The separate A30 paired bootstrap compared 418 positives plus 2,090 negatives against the 200+200 high-cap baseline on the same wallets. ROC AUC delta +0.0371 (95% CI +0.0215 to +0.0564), which excludes zero. Its P@100 delta was +0.0367 (95% CI -0.0134 to +0.0833), which includes zero. This supports an AUC difference for that specific paired experiment, but not a reliable top-100 precision change. The A28 six-config RGCN sweep uses the main 20-config RGCN as reference; all paired ROC AUC intervals include zero. P@100 differences are noisy. ([`scale_eval.json`](metrics/scale_eval.json), [`baselines_eval.json`](metrics/baselines_eval.json))

## Ten-model comparison

A28 tried 10 primary models with 20 configurations each and 3 seeds, plus 6 six-configuration RGCN cohort, edge-cap, and role conditions. MLflow recorded 708 config-seed runs, 10 model-parent runs, and 1 registry run (719 total).

| Model | Pressure ROC AUC | Pressure AP | Pressure P@100 | Configs tried |
|---|---:|---:|---:|---:|
| degree-only | 0.8523 | 0.3885 | 76.0% | 20 |
| logistic-regression | 0.8665 | 0.4790 | 77.0% | 20 |
| LightGBM | 0.7911 | 0.5080 | 76.0% | 20 |
| Random-Forest | 0.7857 | 0.5060 | 76.0% | 20 |
| XGBoost | 0.8723 | 0.5410 | 74.0% | 20 |
| RBF-SVM | 0.8637 | 0.4697 | 75.0% | 20 |
| MLP-tabular | 0.8646 | 0.4823 | 75.0% | 20 |
| GraphSAGE | 0.8881 | 0.4244 | 55.0% | 20 |
| GAT | 0.7972 | 0.2137 | 49.0% | 20 |
| RGCN | 0.8761 | 0.4036 | 59.0% | 20 |

No model leads every measure. GraphSAGE led pressure ROC AUC; XGBoost led pressure AP. Logistic regression had the highest P@100 (77.0%); tree-model P@100 ranged from 74.0% to 76.0%. LightGBM won validation AP but ranked low on pressure ROC AUC. It is the registered validation-selected model, not the test-best model. The saved evidence does not establish a reliable roles-on/off effect; a direct paired CI was not saved.

The test is retrospective and case-enriched. Unflagged or unknown wallets are proxy negatives, not confirmed safe wallets. Metrics therefore describe these saved cohorts and do not establish real-world accuracy. Results from Bitcoin Elliptic++ experiments do not establish transfer to Ethereum or TRON. The deployed Ethereum model was trained for XBlock Ethereum phishing, which also does not establish general fraud detection or current-wallet performance.

## Cross-chain evidence and result

The linker considers an Ethereum/TRON pair only when it has verified positive funding evidence. Its fixed composite is `C = 0.60F + 0.25T + 0.15E`, where F is funding, T is timing similarity, and E is shared-exchange evidence. Acceptance additionally requires at least two positive signals and `C >= 0.60`. Proximity, shared infrastructure, or timing alone cannot satisfy the funding gate.

Three verified public bridge links were recorded. None involved a currently flagged wallet, so the real linker run had zero funding-available pairs and exported zero matches. This describes the available documented evidence and does not show that no cross-chain links exist. ([crosschain_eval.json](metrics/crosschain_eval.json))

Future work: prepare an XGBoost top-100 review list; it was not exported because that would change what Team C receives. The original exported Ethereum model and 0.38 cutoff remain in use. Scores are uncalibrated. Validation is balanced, so only balanced AP is directly comparable to validation AP.

The synthetic demonstration uses invented wallet addresses and constructed bridge, transaction, and pair records to show linker behavior when verified bridge evidence is supplied. It is not a real-world accuracy test. Its disclaimer is: “Synthetic demo. The real run found only 3 verified public bridge links, none involving a flagged wallet, and exported 0 matches. This demo shows linker behavior when verified bridge evidence exists. It does not measure real-world accuracy.” ([CROSSCHAIN_DEMO.md](CROSSCHAIN_DEMO.md))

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
| 20 | 80.0% | 65.0–100.0% | 8.0% | 6.5–10.2% |
| 100 | 70.0% | 57.0–79.0% | 35.0% | 29.5–39.2% |
| 500 | 23.4% | 19.6–27.2% | 58.5% | 51.8–64.5% |
| 2,180 | 7.3% | 6.2–8.5% | 80.0% | 74.2–85.6% |

The training-size experiment kept the validation and pressure-test wallets fixed. In a paired bootstrap over saved predictions, the 418-positive/2,090-negative training variant improved mean ROC AUC by 0.0371 over the 200+200 high-edge-cap baseline (95% CI 0.0215–0.0564). The mean precision-at-100 difference was +3.7 percentage points, with a 95% CI from −1.3 to +8.3 points. Because that interval includes zero, this experiment does not show a clear top-100 precision change. The larger training variant is not the deployed checkpoint. ([rank_eval.json](metrics/rank_eval.json), [scale_eval.json](metrics/scale_eval.json))

The test is retrospective and case-enriched. Unflagged or unknown wallets are proxy negatives, not confirmed safe wallets. Metrics therefore describe these saved cohorts and do not establish real-world accuracy. Results from Bitcoin Elliptic++ experiments do not establish transfer to Ethereum or TRON. The deployed Ethereum model was trained for XBlock Ethereum phishing, which also does not establish general fraud detection or current-wallet performance.

## Cross-chain evidence and result

The linker considers an Ethereum/TRON pair only when it has verified positive funding evidence. Its fixed composite is `C = 0.60F + 0.25T + 0.15E`, where F is funding, T is timing similarity, and E is shared-exchange evidence. Acceptance additionally requires at least two positive signals and `C >= 0.60`. Proximity, shared infrastructure, or timing alone cannot satisfy the funding gate.

Three verified public bridge links were recorded. None involved a currently flagged wallet, so the real linker run had zero funding-available pairs and exported zero matches. This describes the available documented evidence and does not show that no cross-chain links exist. ([crosschain_eval.json](metrics/crosschain_eval.json))

The synthetic demonstration uses invented wallet addresses and constructed bridge, transaction, and pair records to show linker behavior when verified bridge evidence is supplied. It is not a real-world accuracy test. Its disclaimer is: “Synthetic demo. The real run found only 3 verified public bridge links, none involving a flagged wallet, and exported 0 matches. This demo shows linker behavior when verified bridge evidence exists. It does not measure real-world accuracy.” ([CROSSCHAIN_DEMO.md](CROSSCHAIN_DEMO.md))

No saved A28 baseline evaluation results are available, so no performance comparison against degree-only, logistic regression, LightGBM, GraphSAGE, or role variants is reported.

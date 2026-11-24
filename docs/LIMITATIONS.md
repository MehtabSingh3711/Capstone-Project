# Pipeline and model limitations

## What the pipeline runs

`python scripts/run_pipeline.py` runs cached transaction signals, the existing frozen-wallet scorer, then the production cross-chain linker. It does not train a model or fetch data. `--data-dir` selects the cached inputs and model assets; `--output-dir` selects the feature and export destination. The runner stops at the first failed or timed-out stage and records stage status and elapsed time in `logs/pipeline.log` under the output directory. The model stage retains the checkpoint validation cutoff (about 37.98/100 for Ethereum) and the existing 75/100 TRON rule cutoff. Ethereum scores are uncalibrated checkpoint sigmoid outputs scaled to 0–100; TRON scores are evidence tiers.

## Evaluation evidence

The saved XBlock RGCN evaluation reports 75.1% precision and 80% recall on a balanced test cohort. On its pressure cohort, with 200 positives and 10,000 unflagged/unknown proxy negatives, precision is 7.3% at 80% recall. These figures describe the saved evaluation, not production prevalence or expected deployment performance ([`xblock_rgcn_eval.json`](metrics/xblock_rgcn_eval.json)).

The pressure-set ranking evaluation has ROC AUC 0.859 (95% CI 0.823–0.893). At review budgets of 20, 100, 500, and 2,180 alerts, precision is 80%, 70%, 23.4%, and 7.3%, respectively; the corresponding recall is 8%, 35%, 58.5%, and 80%. The saved bootstrap intervals are broad at the smaller review budgets, so these estimates should not be read as precise operating guarantees ([`rank_eval.json`](metrics/rank_eval.json)).

The scale experiment's high-cap baseline mean ROC AUC is 0.853 across three seeds, compared with approximately 0.89 for the 418-positive/2,090-negative candidate runs. Their paired seed-average ROC AUC difference is 0.037 (95% CI 0.021–0.056). The paired precision-at-100 difference is 0.037 (95% CI −0.013–0.083), which crosses zero. This is evidence of an AUC improvement in this frozen cohort, while the top-100 precision comparison remains inconclusive ([`scale_eval.json`](metrics/scale_eval.json)).

| Review budget | Precision | 95% CI | Recall | 95% CI |
|---:|---:|---:|---:|---:|
| 20 | 80.0% | 65.0–100.0% | 8.0% | 6.5–10.2% |
| 100 | 70.0% | 57.0–79.0% | 35.0% | 29.5–39.2% |
| 500 | 23.4% | 19.6–27.2% | 58.5% | 51.8–64.5% |
| 2,180 | 7.3% | 6.2–8.5% | 80.0% | 74.2–85.6% |

## Deployment and label limits

The deployed artifact and pipeline use the original frozen checkpoint and its approximately 0.38 Ethereum sigmoid cutoff; the scale experiment is evaluation evidence and is not the deployed model. The cutoff is uncalibrated, the checkpoint is trained for XBlock phishing, and its score is not a generic fraud probability. The test labels come from a retrospective, case-enriched cohort; `isp=0` is an unflagged/unknown proxy negative, not a confirmed safe wallet. The pressure set has severe class imbalance (200 positives among 10,200 wallets), which explains why precision falls at broad alert coverage. Metrics from the Bitcoin Elliptic++ dataset do not establish transfer to Ethereum, TRON, or current wallets. The deployed Ethereum model is trained on Ethereum XBlock phishing data, so that is a separate, still bounded transfer claim. TRON scores are transparent rules, not learned probabilities. Address coverage depends on cached observed activity, and Ethereum model inference only includes observed native ETH transfer participants; token/NFT-only activity and self-transfers are excluded. Current sanctions-list overlap is an evidence match, not proof of wrongdoing.

The saved wallet-scoring run reports 108,286 observed/scored TRON wallets and 157 observed Ethereum wallets, of which 55 are eligible for native-ETH model inference. It flagged 99,036 TRON wallets under the current 75-point rule and 25 Ethereum wallets under the checkpoint cutoff. These are outputs of the saved run, not quality estimates or prevalence estimates ([`wallet_scoring.json`](metrics/wallet_scoring.json)).

The saved cross-chain evaluation found three verified public bridge links, none involving a flagged wallet, and exported zero accepted matches. This is a result of the available evidence and acceptance gate, not evidence that no wallets are linked ([`crosschain_eval.json`](metrics/crosschain_eval.json)). The synthetic demonstration is not an accuracy evaluation. The disclaimer from [`CROSSCHAIN_DEMO.md`](CROSSCHAIN_DEMO.md) is: “Synthetic demo. The real run found only 3 verified public bridge links, none involving a flagged wallet, and exported 0 matches. This demo shows linker behavior when verified bridge evidence exists. It does not measure real-world accuracy.”

No saved A28 evaluation results were available when these limitations were written; no A28 run or result is claimed.

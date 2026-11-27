# Pipeline and model limitations

## What the pipeline runs

`python scripts/run_pipeline.py` runs cached transaction signals, the existing frozen-wallet scorer, then the production cross-chain linker. It does not train a model or fetch data. `--data-dir` selects the cached inputs and model assets; `--output-dir` selects the feature and export destination. The runner stops at the first failed or timed-out stage and records stage status and elapsed time in `logs/pipeline.log` under the output directory. The model stage retains the checkpoint validation cutoff (about 37.98/100 for Ethereum) and the existing 75/100 TRON rule cutoff. Ethereum scores are uncalibrated checkpoint sigmoid outputs scaled to 0–100; TRON scores are evidence tiers.

## Evaluation evidence

The original frozen Ethereum RGCN reports 75.1% precision and 80% recall on the balanced test. On the 1:50 pressure cohort it reports 7.3% precision at 80% recall. These are results on saved cohorts, not expected live performance ([`xblock_rgcn_eval.json`](metrics/xblock_rgcn_eval.json)).

The pressure ranking evaluation reports ROC AUC 0.859 (95% CI 0.823–0.893). Review-budget precision/recall pairs are 20: 80.0% / 8.0%, 100: 70.0% / 35.0%, 500: 23.4% / 58.5%, 2,180: 7.3% / 80.0% ([`rank_eval.json`](metrics/rank_eval.json)).

A28 compared 10 primary models with 20 configurations each and 3 seeds, plus 6 six-configuration RGCN cohort, edge-cap, and role conditions. MLflow recorded 708 config-seed runs, 10 model-parent runs, and 1 registry run (719 total). Primary-model pressure-test metrics:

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

No model leads every measure. GraphSAGE had the highest pressure ROC AUC and XGBoost had the highest pressure average precision. Logistic regression had the highest P@100 (77.0%); tree-model P@100 ranged from 74.0% to 76.0%. LightGBM won validation AP but had low pressure ROC AUC. The registered model is the validation-selected LightGBM configuration, not the test-best model ([`baselines_eval.json`](metrics/baselines_eval.json)).

The six-configuration RGCN paired comparisons below use the main 20-configuration RGCN as reference. Every ROC AUC interval includes zero, so this sweep does not establish an AUC change from changing cohort size, edge cap, or roles:

| Six-config RGCN condition | Pressure ROC AUC | Paired delta vs main 20-config RGCN | Delta 95% CI |
|---|---:|---:|---:|
| RGCN \| 200+200 \| edge 80000 \| roles True | 0.8626 | -0.0135 | -0.0376–+0.0143 |
| RGCN \| 200+200 \| edge 400000 \| roles True | 0.8688 | -0.0073 | -0.0254–+0.0114 |
| RGCN \| 418+418 \| edge 400000 \| roles True | 0.8739 | -0.0022 | -0.0104–+0.0022 |
| RGCN \| 418+2,090 \| edge 400000 \| roles True | 0.8704 | -0.0057 | -0.0224–+0.0097 |
| RGCN \| 418+4,180 \| edge 400000 \| roles True | 0.8693 | -0.0068 | -0.0206–+0.0039 |
| RGCN \| 418+2,090 \| edge 400000 \| roles False | 0.8667 | -0.0095 | -0.0291–+0.0077 |

A direct paired role-on/off confidence interval was not saved.

A separate A30 paired comparison in `scale_eval.json` compared 418 positives plus 2,090 negatives against the 200+200 high-cap baseline: ROC AUC delta +0.0371 (95% CI +0.0215 to +0.0564), which excludes zero. Its P@100 delta was +0.0367 (95% CI -0.0134 to +0.0833), which includes zero. P@100 differences are noisy. The saved results do not establish a reliable role-on/off effect. ([`scale_eval.json`](metrics/scale_eval.json))

## Deployment and label limits

The deployed artifact and pipeline use the original frozen checkpoint and its approximately 0.38 Ethereum sigmoid cutoff; the scale experiment is evaluation evidence and is not the deployed model. The cutoff is uncalibrated, the checkpoint is trained for XBlock phishing, and its score is not a generic fraud probability. The test labels come from a retrospective, case-enriched cohort; `isp=0` is an unflagged/unknown proxy negative, not a confirmed safe wallet. The pressure set has severe class imbalance (200 positives among 10,200 wallets), which explains why precision falls at broad alert coverage. Metrics from the Bitcoin Elliptic++ dataset do not establish transfer to Ethereum, TRON, or current wallets. The deployed Ethereum model is trained on Ethereum XBlock phishing data, so that is a separate, still bounded transfer claim. TRON scores are transparent rules, not learned probabilities. Address coverage depends on cached observed activity, and Ethereum model inference only includes observed native ETH transfer participants; token/NFT-only activity and self-transfers are excluded. Current sanctions-list overlap is an evidence match, not proof of wrongdoing.

The A28 comparison did not replace the deployed Ethereum model: the original checkpoint and 0.38 cutoff remain in use. All scores are uncalibrated; the validation set is balanced, so only balanced-test AP is directly comparable to validation AP.

Future work: create an XGBoost top-100 review list for investigation. It was not exported because that would change what Team C receives.

The saved wallet-scoring run reports 108,286 observed/scored TRON wallets and 157 observed Ethereum wallets, of which 55 are eligible for native-ETH model inference. It flagged 99,036 TRON wallets under the current 75-point rule and 25 Ethereum wallets under the checkpoint cutoff. These are outputs of the saved run, not quality estimates or prevalence estimates ([`wallet_scoring.json`](metrics/wallet_scoring.json)).

The saved cross-chain evaluation found three verified public bridge links, none involving a flagged wallet, and exported zero accepted matches. This is a result of the available evidence and acceptance gate, not evidence that no wallets are linked ([`crosschain_eval.json`](metrics/crosschain_eval.json)). The synthetic demonstration is not an accuracy evaluation. The disclaimer from [`CROSSCHAIN_DEMO.md`](CROSSCHAIN_DEMO.md) is: “Synthetic demo. The real run found only 3 verified public bridge links, none involving a flagged wallet, and exported 0 matches. This demo shows linker behavior when verified bridge evidence exists. It does not measure real-world accuracy.”

# Scoring and cross-chain exports

## What the scoring means

`src/model/apply.py` loads the original XBlock phishing-trained Ethereum RGCN checkpoint at `data/processed/xblock-rgcn-final/xblock_phishing_results/xblock_rgcn_checkpoint.pt`. It reads its validation cutoff from the checkpoint metadata at run time; the exported Ethereum cutoff is that value multiplied by 100. The checkpoint's cutoff is therefore the source of truth, not a copied constant. Its sigmoid scores are uncalibrated and are not general fraud probabilities. The model covers observed native ETH transfer participants, excluding token/NFT-only activity and self-transfers. A current known-bad anchor in that graph is separately set to 100.

TRON uses transparent rules, not a trained model: current direct list anchors score 100, observed direct transfers to or from a current listed wallet score 90, historical-only list matches score 75, one-hop context scores 55, up to three-hop context scores 30, fast FIFO-only context scores 20, and no configured rule scores 0. Fast FIFO context can add 10 up to 65 where applicable. The export cutoff is 75. Context and list overlap alone do not prove activity or wrongdoing.

## Setup and cached inference

Use Python 3.11 and install the pinned project dependencies from the repository root:

```powershell
python -m pip install -r requirements.txt
```

Scoring uses cached normalized source data under `data/raw/`, the known-bad file `data/known_bad/known_bad.csv`, the account-role file `data/processed/kaggle-etherscan-types/etherscan_account_types.csv`, and the checkpoint above. It does not train a model or require an API key. The inference model is loaded on CPU; NumPy and Torch are seeded with 42 and deterministic Torch algorithms are enabled.

Run scoring:

```powershell
python -m src.model.apply
```

This direct scoring command writes `data/exports/flagged_wallets.csv` and `.parquet`, plus scoring diagnostics under `docs/metrics/`. Its reasons remain the original scoring explanations. It reads cached files; ingestion must be run separately if the cache is absent. Scoring fails when required cached transactions or checkpoint inputs are missing.

Run the cross-chain linker after scoring:

```powershell
python scripts/run_crosschain.py
```

The linker reads `flagged_wallets.csv`, cached normalized transactions, `data/known_bad/bridge_links.csv`, `data/known_bad/protocols.json`, and optional `data/known_bad/scoped_funding_links.csv`. It writes `crosschain_matches.csv` and `.parquet` plus `cross_chain_clusters.json` under `data/exports/`. Only verified bridge or scoped-funding candidates that pass the linker are included. There is no network API endpoint in these rerun steps.

## Full pipeline and output directory

Run all three cached-data stages (signals, model, linker) into a chosen artifact root:

```powershell
python scripts/run_pipeline.py --output-dir data/pipeline_run
```

Inputs still come from the default `data/` root unless `--data-dir` is supplied. The output layout is:

```text
data/pipeline_run/
  processed/wallet_features.parquet
  exports/flagged_wallets.csv
  exports/flagged_wallets.parquet
  exports/crosschain_matches.csv
  exports/crosschain_matches.parquet
  exports/cross_chain_clusters.json
  logs/pipeline.log
```

Pipeline model reasons use the plain-English formatter in `src/export/reasons.py`. The direct `python -m src.model.apply` option above writes to the standard `data/exports/` and `docs/metrics/` locations instead.

The transaction columns and units are documented in [DATA_SCHEMA.md](DATA_SCHEMA.md); exported fields and ranges are in [API_FIELDS.md](API_FIELDS.md). Earlier Bitcoin Elliptic++ experiments do not transfer directly to these operational chain scores: Ethereum scoring uses an XBlock-trained model on native ETH transfer graphs, while TRON scoring uses transparent rules. Neither establishes a generic fraud probability or equivalent cross-chain calibration.

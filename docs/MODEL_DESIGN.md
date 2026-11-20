# Wallet risk model design

## Scope and data

The model is a wallet-level GraphSAGE trained on Elliptic++ actors. It does not treat transaction rows as wallet nodes or use transaction features as a semantic shortcut. Inputs are `wallets_features.csv`, `wallets_classes.csv`, `AddrTx_edgelist.csv`, `TxAddr_edgelist.csv`, and `txs_features.csv` under `data/raw/elliptic/`. The public [Elliptic++ repository](https://github.com/git-disl/EllipticPlusPlus) documents the dataset; use its actors notebook for the actor interpretation.

Because `AddrAddr` has no time, reconstruct directed address flows by joining input-address → transaction → output-address with the transaction's published time step. Stream and deduplicate address-pair edges, drop self-loops, and enforce explicit expansion and memory caps; exceeding either cap must fail clearly rather than silently truncate the graph. Use the shared `compute_connectivity` implementation and fixed feature vector `x = log1p(in_degree, out_degree, unique_counterparties)`. Treat edges as undirected for GraphSAGE message passing.

## Temporal evaluation

Build one topology snapshot per published Bitcoin time step. A target-chain graph edge is a successful native-coin or token transfer in its declared UTC 14-day bin. This binning is provisional: published time steps may have unequal real-time coverage, and public transfer collection may be biased. Do not interpret the bins as uniform windows.

Use steps 1–34 for training, 35–41 for validation, and 42–49 for testing. Label discovery dates are unavailable, so this is retrospective evaluation under static labels; it does not guarantee prospective leakage-free evaluation. Define wallet cohorts by first observation. Evaluate each wallet first observed in validation or test once, at its first snapshot; earlier-observed wallets may contribute topology but are not evaluated again. Snapshot construction prevents future edges; it does not establish label-time isolation. No cross-snapshot message passing is allowed.

Labels `1` (illicit) and `2` (licit) are supervised; `3` (context) is masked. Reject missing or conflicting labels and unmatched joins rather than guessing. Fit feature scaling and class weights on training data only. Select checkpoints and the F1 threshold using validation only, then evaluate the test set once.

## Model, outputs, and limits

Use a two-layer mean-aggregation GraphSAGE with hidden size 32, seed 42, CPU by default, and optional CUDA. Expose training settings through a CLI. Save precision, recall, F1, and average precision (AUC-PR), with configuration and provenance in `docs/metrics/model_eval.json`; undefined metrics must be `null` with a reason. The sigmoid output maps to the shared 0–100 risk scale but is uncalibrated. A separately reasoned known-bad anchor override may set a score to 100. Preserve the agreed export columns.

FIFO speed and distance-to-known-bad signals are explanation-only; unknown status is not a negative label. Bitcoin-trained behavior does not establish target-chain accuracy: Ethereum and TRON differ in activity, address use, assets, and collection coverage. Report no target-chain accuracy claim without independently labeled target-chain evaluation.

Before A12 full training, fix and recheck all three confirmed audit defects: filter failed transactions, enforce label integrity, and prevent request exceptions from leaking secrets. Do not start full training until all three checks pass.

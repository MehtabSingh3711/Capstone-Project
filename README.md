<div align="center">

# Cross-Chain Crypto Risk Dashboard — Team A

Evidence-based wallet risk scoring and cross-chain link analysis for Ethereum and TRON.

![Python 3.11](https://img.shields.io/badge/Python-3.11-blue)
![Tests passing](https://img.shields.io/badge/tests-134%20passing-brightgreen)
![CPU only](https://img.shields.io/badge/compute-CPU--only-lightgrey)
![Status](https://img.shields.io/badge/status-end--term%20submission-blueviolet)

</div>

## Contents

- [What this project does](#what-this-project-does)
- [Results at a glance](#results-at-a-glance)
- [Quickstart (about 10 minutes)](#quickstart-about-10-minutes)
- [Reproduce the full pipeline](#reproduce-the-full-pipeline)
- [Repository map](#repository-map)
- [Model comparison report](#model-comparison-report)
- [Documentation index](#documentation-index)
- [Team](#team)
- [Limitations and future work](#limitations-and-future-work)

---

## What this project does

Team A turns observed Ethereum and TRON transfers into a shared transaction format, then builds wallet-level graph features. It applies an Ethereum RGCN trained for phishing detection and a separate rule-based TRON score. A cross-chain linker looks for documented evidence that an Ethereum wallet and a TRON wallet are connected. It exports wallet scores and accepted links for Team C and provides a narrowly scoped handoff to Team B. The model scores describe these saved inputs and evaluations; they are not calibrated fraud probabilities.

```mermaid
flowchart LR
    A[TRON ingestion] --> S[Shared transaction schema]
    B[Ethereum ingestion] --> S
    S --> G[Graph signals and features]
    G --> M[Ethereum RGCN]
    G --> R[TRON rules]
    M --> F[Flagged wallets export]
    R --> F
    F --> L[Cross-chain linker]
    L --> H[Team B handoff]
    L --> C[Team C dashboard]
```

---

## Results at a glance

### Frozen Ethereum RGCN

| Evaluation cohort | Precision at 80% recall | Source |
|---|---:|---|
| Balanced test | 75.1% | [`xblock_rgcn_eval.json`](docs/metrics/xblock_rgcn_eval.json) |
| 1:50 pressure test | 7.3% | [`xblock_rgcn_eval.json`](docs/metrics/xblock_rgcn_eval.json) |

The pressure-test review budget and ranking performance are:

| Wallets reviewed (k) | Precision | Recall |
|---:|---:|---:|
| 20 | 80.0% | 8.0% |
| 100 | 70.0% | 35.0% |
| 500 | 23.4% | 58.5% |
| 2,180 | 7.3% | 80.0% |

Pressure-test ROC AUC is **0.859** (95% CI 0.823–0.893). Source: [`rank_eval.json`](docs/metrics/rank_eval.json).

### Ten-model comparison

Pressure-test values; each primary model had 20 configurations in the comparison.

| Model | ROC AUC | Average precision (AP) | Precision@100 |
|---|---:|---:|---:|
| Degree-only | 0.8523 | 0.3885 | 76.0% |
| Logistic regression | 0.8665 | 0.4790 | 77.0% |
| LightGBM | 0.7911 | 0.5080 | 76.0% |
| Random Forest | 0.7857 | 0.5060 | 76.0% |
| XGBoost | 0.8723 | 0.5410 | 74.0% |
| RBF-SVM | 0.8637 | 0.4697 | 75.0% |
| MLP (tabular) | 0.8646 | 0.4823 | 75.0% |
| GraphSAGE | 0.8881 | 0.4244 | 55.0% |
| GAT | 0.7972 | 0.2137 | 49.0% |
| RGCN | 0.8761 | 0.4036 | 59.0% |

No model leads every measure: GraphSAGE has the highest ROC AUC, XGBoost the highest AP, and logistic regression the highest Precision@100. Source: [`baselines_eval.json`](docs/metrics/baselines_eval.json).

### Cross-chain evidence

The real run found **3 verified public bridge links** and exported **0 matches**. Source: [`crosschain_eval.json`](docs/metrics/crosschain_eval.json).

> Synthetic demo. The real run found only 3 verified public bridge links, none involving a flagged wallet, and exported 0 matches. This demo shows linker behavior when verified bridge evidence exists. It does not measure real-world accuracy.

<details>
<summary>How to read these numbers</summary>

The negative examples are unflagged or unknown wallets used as **proxy negatives**; they are not confirmed safe. The test is retrospective and case-enriched, so its mix of examples does not represent all wallets in the wild. Scores are uncalibrated ranking signals, not probabilities. These results do not establish real-world accuracy. Average precision (AP) summarizes precision across different recall levels; it is sensitive to how common positive examples are in the evaluated set.

</details>

---

## Quickstart (about 10 minutes)

Replace `REPOSITORY-URL-OR-LOCAL-PATH` with the repository URL or local clone source you were given. The commands create an isolated environment, install pinned dependencies, run Team A checks and the labeled synthetic linker demo, then open the saved comparison report. They do not fetch blockchain data or train a model.

### Windows PowerShell

```powershell
git clone "REPOSITORY-URL-OR-LOCAL-PATH" Capstone-Project
cd Capstone-Project
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest -q
ruff check src tests
python scripts/run_crosschain_demo.py
Start-Process reports/model_comparison.html
```

### macOS / Linux

```sh
git clone "REPOSITORY-URL-OR-LOCAL-PATH" Capstone-Project
cd Capstone-Project
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
ruff check src tests
python scripts/run_crosschain_demo.py
```

Open the report with `open reports/model_comparison.html` on macOS or `xdg-open reports/model_comparison.html` on Linux.

On a fresh Windows clone, virtual environment creation and activation succeeded. **Install step not re-verified on a clean machine.** The install timed out, so verification continued with an existing Python environment. On the cloned files, pytest reported **134 passed**, Ruff printed `All checks passed!`, and the demo reported **20 synthetic cases and 10 accepted**, writing labeled fixtures under `data/demo/`. The Windows command launched the local HTML report. The macOS and Linux commands were not run.

---

## Reproduce the full pipeline

The repository includes the frozen Ethereum checkpoint and the small known-bad input files. It does not include raw chain downloads and cached normalized transactions under `data/raw/`, the Etherscan account-role snapshot at `data/processed/kaggle-etherscan-types/etherscan_account_types.csv`, generated exports under `data/exports/`, or MLflow's local `mlruns/` store. These files are omitted because of size and are not needed for the Quickstart demo. The cached scorer also expects `data/known_bad/known_bad.csv`; the linker reads bridge and protocol evidence from `data/known_bad/`.

The API key names in `.env.example` are `TRONGRID_API_KEY` and `ETHERSCAN_API_KEY`. Keep their values private. Cached scoring reads local inputs and does not require API keys; keys are needed only when collecting data from those services. Once required cached data and role labels are available, run from the repository root:

```sh
python scripts/run_pipeline.py
```

The pipeline runs signals, scoring, and the linker and writes reports, exports, and a stage log under its output directory. It does not train the model or download missing data.

| Result | Fresh clone | Additional requirement |
|---|---|---|
| Tests | Yes | Python 3.11 and installed requirements |
| Synthetic cross-chain demo | Yes | Python 3.11 and installed requirements |
| Interactive model comparison HTML | Yes | Open `reports/model_comparison.html` locally |
| Full cached scoring and exports | No | Cached normalized chain data, known-bad files, role snapshot, and checkpoint |
| XBlock training and model comparison rerun | No | Kaggle GPU runtime and the matching XBlock plus Etherscan account-role datasets |

The training dataset is the XBlock Ethereum phishing transaction network. The additional private dataset supplies the Etherscan account-role snapshot used for `etherscan_account_types.csv`; its Kaggle slug is not documented in this repository. Attach both datasets to the Kaggle run. Team A does not claim that the Bitcoin Elliptic++ experiment transfers directly to Ethereum or TRON.

---

## Repository map

```text
.
├── data/                 small known-bad inputs, cached/processed data, and generated exports
├── docs/                 schemas, model notes, evaluations, limitations, and team reports
│   └── metrics/          saved evaluation and scoring results
├── notebooks/            Kaggle training and comparison notebooks
├── reports/              self-contained interactive model comparison report
├── scripts/              feature preparation, pipeline, demo, and handoff entry points
├── src/                  ingestion, schema, signals, model, cross-chain, and export modules
├── team_b/               Team B's finished work; read-only for Team A
└── tests/                Team A unit and integration tests
```

---

## Model comparison report

Open [`reports/model_comparison.html`](reports/model_comparison.html). It is a self-contained HTML file designed to work offline, including when downloaded. The MLflow UI is not available from this checkout because `mlruns/` is not included; a local rerun is required to inspect its run history.

![Offline model comparison leaderboard](docs/img/model_comparison.png)

---

## Documentation index

| Document | What it covers |
|---|---|
| [`LIMITATIONS.md`](docs/LIMITATIONS.md) | Evaluation caveats, comparison results, transfer limits, and future work |
| [`REPORT_TEAM_A.md`](docs/REPORT_TEAM_A.md) | Team A's wallet scoring and cross-chain findings |
| [`TEAM_SPLIT.md`](docs/TEAM_SPLIT.md) | Presentation workstreams and responsibilities |
| [`PRESENTATION_OUTLINE.md`](docs/PRESENTATION_OUTLINE.md) | 15-minute presentation sequence |
| [`API_FIELDS.md`](docs/API_FIELDS.md) | Export fields, meanings, and value ranges |
| [`CROSSCHAIN_DEMO.md`](docs/CROSSCHAIN_DEMO.md) | Synthetic linker fixtures, outcomes, and disclaimer |
| [`CROSSCHAIN_DESIGN.md`](docs/CROSSCHAIN_DESIGN.md) | Cross-chain linking signals and acceptance rules |
| [`CROSSCHAIN_TESTS.md`](docs/CROSSCHAIN_TESTS.md) | Hand-built linker scenarios and expected behavior |
| [`DATA_SCHEMA.md`](docs/DATA_SCHEMA.md) | Shared normalized transaction schema |
| [`MODEL_DESIGN.md`](docs/MODEL_DESIGN.md) | Wallet graph model design and dataset context |
| [`MODEL_README.md`](docs/MODEL_README.md) | Cached scoring and cross-chain export instructions |
| [`RISK_SPREADING.md`](docs/RISK_SPREADING.md) | Distance-to-known-bad feature explanation |
| [`TEAMB_AUDIT.md`](docs/TEAMB_AUDIT.md) | Read-only inventory and audit of Team B deliverables |
| [`TEAMB_CROSSCHECK.md`](docs/TEAMB_CROSSCHECK.md) | Team B handoff status and overlap result |
| [`TRANSFER_NOTES.md`](docs/TRANSFER_NOTES.md) | Data, role-label, and model-transfer notes |
| [`metrics/baselines_eval.json`](docs/metrics/baselines_eval.json) | Model comparison, saved metrics, and search records |
| [`metrics/crosschain_eval.json`](docs/metrics/crosschain_eval.json) | Real cross-chain evidence and export counts |
| [`metrics/distance_example.json`](docs/metrics/distance_example.json) | Saved distance-feature example |
| [`metrics/elliptic_labels.json`](docs/metrics/elliptic_labels.json) | Elliptic label summary |
| [`metrics/model_eval.json`](docs/metrics/model_eval.json) | Bitcoin/Elliptic model evaluation |
| [`metrics/rank_eval.json`](docs/metrics/rank_eval.json) | Pressure-set ranking and review-budget metrics |
| [`metrics/scale_eval.json`](docs/metrics/scale_eval.json) | RGCN training-size and paired comparison results |
| [`metrics/top20_review.md`](docs/metrics/top20_review.md) | Saved high-score wallet review list and caveats |
| [`metrics/wallet_scoring.json`](docs/metrics/wallet_scoring.json) | Saved wallet-scoring run counts and thresholds |
| [`img/model_comparison.png`](docs/img/model_comparison.png) | Offline comparison leaderboard preview |
| [`metrics/xblock_rgcn_eval.json`](docs/metrics/xblock_rgcn_eval.json) | Frozen Ethereum RGCN evaluation results |

---

## Team

| Team | Members | Workstream details |
|---|---|---|
| Team A | Rashmi, Mehtab, Sakshi | [`TEAM_SPLIT.md`](docs/TEAM_SPLIT.md) |
| Team B | Hardik, Saurav, Vansh Chaudhary | [`TEAM_SPLIT.md`](docs/TEAM_SPLIT.md) |

Repository uploaded by Mehtab; each member developed and presents their own part.

---

## Limitations and future work

- Unflagged wallets are proxy negatives, and the test is retrospective and case-enriched; neither establishes real-world accuracy.
- All model scores are uncalibrated. Ethereum's deployed checkpoint and 0.38 cutoff are the original exported version.
- Bitcoin Elliptic++ results do not establish transfer to Ethereum or TRON; TRON uses transparent rules rather than a trained model.
- Only 3 verified public bridge links were found and the real run exported 0 matches; the synthetic demo is not an accuracy estimate.
- Future work: create an XGBoost top-100 review list; it was not exported because that would change what Team C receives.

Source: [`LIMITATIONS.md`](docs/LIMITATIONS.md).

---

License: not specified.

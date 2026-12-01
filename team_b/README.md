# Cross-Chain Crypto Risk Analytics — Team B (Risk Analytics Engine)

**Scope:** NFT wash-trade graph detection, P2P red-flag text intelligence, and temporal cash-out correlation.  
**Status:** Active prototype under audit review — not a production compliance product.

---

## Quick start

```bash
pip install -r requirements.txt
cp .env.example .env   # optional: set P2P_SALT_KEY
python scripts/run_full_pipeline.py
streamlit run demo/dashboard_app.py
```

The dashboard has **six tabs** (NFT wash engine, P2P text intelligence, cash-out matcher, unified ML scorer, size matcher/sanity, methodology & sanctions).

---

## Repository layout (essentials)

```
demo/dashboard_app.py          # Streamlit UI
scripts/run_full_pipeline.py   # Weeks 4–13 orchestrator
scripts/http_client.py         # Shared HTTP retries + academic User-Agent
config/protocols.json          # Protocol exclusion list (shared, single source of truth)
data/nft/                      # Cleaned transfers, features, wash results, ground truth
data/p2p_ads/                  # P2P scores, cash-out v2 & production exports
tests/test_risk_pipeline.py    # Graph logic tests, artifact checks, regression suite
```

### Cash-out outputs

| File | Purpose |
|------|---------|
| `data/p2p_ads/cashout_matches_v2.*` | Week 8 exploratory timing/size matches |
| `data/p2p_ads/cashout_matches_production.*` | Strict-window production export (Screen 5 contract) |

With the current dataset (NFT transfers Sep 17–20, P2P book Oct 1), strict-window production matches are **0** — this is expected, not a pipeline failure.

---

## Pipeline stages (`run_full_pipeline.py`)

1. NFT feature engineering → wash detection → validation (ground-truth precision)  
2. P2P ML classifier, rule classifier, unified red-flag scorer  
3. Cash-out size matcher, OFAC cross-reference  
4. Production packager + plausibility audit  
5. Cross-chain cross-check, API contract validation, dashboard API, stress benchmark  
6. `data/executive_summary.json` + `data/run_manifest.json`

---

## Metrics (current snapshot)

Regenerate with the pipeline after code changes. Typical values on the frozen academic dataset:

- **245** cleaned NFT transfers, **9** wash trade flags (6 ping-pong loops + 3 closed rings), **6** flagged wallets  
- Calibrated precision: **66.67%** (6/9 verified against Etherscan ground-truth ledger; Wilson 95% CI: [35.42, 87.94]; 3 closed rings reported openly as unverified)  
- **84+** unified P2P ads scored (accumulated corpus)  
- **0** production cash-out matches under strict 72h window (expected due to 11-day delta between NFT transfers and P2P ad snapshot; control group coincidence: 0.0%)  
- **0** cross-chain bridge overlaps identified (interface ready for multi-chain ingest)  

*Note on parquet/CSV:* If `pyarrow` is not installed, the pipeline and test suite automatically fall back to `.csv` data twins.

Known limitations (B4, B16, B21, B8, B11, B22, B23, B15, B20) are documented in `data/nft/week5_validation_summary.json` and validation artifacts.

---

## Tests

```bash
pytest tests/test_risk_pipeline.py -v
```

Includes graph logic tests (ping-pong, rings, protocol exclusion, timing window) and artifact consistency checks.

---

## Academic references

Tošić et al. (2025) *Financial Innovation*; Wang et al. (2024) ACM WWW; Indriawan & Rakhmawati (2025) ECTI-CIT — detailed citations in validation JSON and dashboard methodology tab.

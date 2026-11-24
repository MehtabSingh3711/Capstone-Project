# Cross-chain linker synthetic demo

Synthetic demo. The real run found only 3 verified public bridge links, none involving a flagged wallet, and exported 0 matches. This demo shows linker behavior when verified bridge evidence exists. It does not measure real-world accuracy.

Run `python scripts/run_crosschain_demo.py` to regenerate labeled input and output fixtures under `data/demo/`. The runner uses the unchanged linker, current weights, acceptance gate, and scoring functions. It never writes to `data/exports/`; every generated pair and cluster is marked synthetic, and Ethereum addresses use the visibly fake `0xdemo` prefix while TRON addresses use `TDEMO`.

The fixture contains 10 expected linked pairs with verified synthetic bridge evidence and timing support, five timing-only decoys, and five popular-exchange decoys. `synthetic_pairs.csv` records every expected pair; `demo_matches.csv` contains accepted matches only; and `demo_clusters.json` contains only accepted synthetic pairs. The runner returns all 20 outcomes, including expected versus actual decisions, confidence, and component evidence.

| Case | Scenario | Expected | Actual | Confidence |
|---|---|---:|---:|---:|
| DEMO-01 | Verified bridge + timing | Match | Match | 85.0 |
| DEMO-02 | Verified bridge + timing | Match | Match | 85.0 |
| DEMO-03 | Verified bridge + timing | Match | Match | 85.0 |
| DEMO-04 | Verified bridge + timing | Match | Match | 85.0 |
| DEMO-05 | Verified bridge + timing | Match | Match | 85.0 |
| DEMO-06 | Verified bridge + timing | Match | Match | 85.0 |
| DEMO-07 | Verified bridge + timing | Match | Match | 85.0 |
| DEMO-08 | Verified bridge + timing | Match | Match | 85.0 |
| DEMO-09 | Verified bridge + timing | Match | Match | 85.0 |
| DEMO-10 | Verified bridge + timing | Match | Match | 85.0 |
| DEMO-11 | Timing-only decoy | No match | No match | 25.0 |
| DEMO-12 | Timing-only decoy | No match | No match | 25.0 |
| DEMO-13 | Timing-only decoy | No match | No match | 25.0 |
| DEMO-14 | Timing-only decoy | No match | No match | 25.0 |
| DEMO-15 | Timing-only decoy | No match | No match | 25.0 |
| DEMO-16 | Popular-exchange decoy | No match | No match | 15.0 |
| DEMO-17 | Popular-exchange decoy | No match | No match | 15.0 |
| DEMO-18 | Popular-exchange decoy | No match | No match | 15.0 |
| DEMO-19 | Popular-exchange decoy | No match | No match | 15.0 |
| DEMO-20 | Popular-exchange decoy | No match | No match | 15.0 |

The normalized transaction fixture has exactly the shared transaction schema columns. All hashes, counterparties, timestamps, assets, and addresses are hand-built synthetic values. The dataset is deliberately small and constructed to exercise linker gates, so its 20 cases are not an accuracy estimate or a representative sample.


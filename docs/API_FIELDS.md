# Export fields

Team A exports CSV and Parquet versions of `flagged_wallets` and `crosschain_matches`, plus `cross_chain_clusters.json`. These contracts are shared with Team C.

## `flagged_wallets.csv` and `.parquet`

| Field | Type | Range / format | Meaning |
|---|---|---|---|
| `wallet` | string | Ethereum is lowercase `0x` form; TRON uses Base58Check | Scored wallet address. |
| `chain` | string | `ethereum` or `tron` | Chain for this address. |
| `risk_score` | number | 0–100 inclusive | Ethereum: uncalibrated XBlock RGCN sigmoid output multiplied by 100, except a current listed anchor is set to 100. TRON: fixed evidence tiers, not a probability. |
| `reason` | string | Human-readable text | Explains the existing model or rule reason. It does not add evidence. |

Ethereum rows are emitted for participants in cached native ETH transfers; token/NFT-only activity and self-transfers are outside the RGCN graph. Its export cutoff is the validation threshold stored in the checkpoint, multiplied by 100. TRON's cutoff is 75, retaining direct observations and historical list matches. Lower-scored TRON context can appear in the scored frame but is not included in this flagged export.

## `crosschain_matches.csv` and `.parquet`

| Field | Type | Range / format | Meaning |
|---|---|---|---|
| `wallet_a` | string | Lowercase Ethereum address | Ethereum side of an accepted pair. |
| `chain_a` | string | `ethereum` | Chain for `wallet_a`. |
| `wallet_b` | string | TRON Base58Check address | TRON side of an accepted pair. |
| `chain_b` | string | `tron` | Chain for `wallet_b`. |
| `confidence` | number | 0–100 | Link confidence on the shared 0–100 scale. |
| `evidence` | JSON string | Serialized evidence object | Evidence and acceptance details used by the linker. |

The linker considers candidate pairs supported by verified bridge or scoped-funding records and exports only accepted pairs. It does not create an all-wallet Cartesian match list.

## `cross_chain_clusters.json`

This is a JSON list derived from accepted cross-chain matches. Each item has `cluster_id` (string), `eth_wallet` (lowercase Ethereum address), `tron_wallet` (TRON Base58Check address), and `confidence_score` (0–100). Verified bridge evidence may add `bridge_protocol`, `tx_hash`, and `source_url`; scoped common-funder evidence may add `evidence_type`, `scope_id`, and `funder_id`. Optional fields are omitted when unavailable.

## Transaction input fields

Scoring consumes the normalized transaction columns defined in [DATA_SCHEMA.md](DATA_SCHEMA.md): `chain`, `tx_hash`, `ts_utc`, `from_addr`, `to_addr`, `asset`, `amount`, `token_contract`, `kind`, `nft_token_id`, and `block`. Amount is a human-unit quantity and is nullable; it is not a USD value. Timestamp is UTC. This export does not infer missing fields or turn proximity into proof of wrongdoing.

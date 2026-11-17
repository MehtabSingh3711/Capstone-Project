# Shared transaction schema (A4)

Team A ingestion emits one row per normalized transfer or event, in this fixed column order:

| Column | Type / unit | Nullable | Meaning |
|---|---|---:|---|
| `chain` | string | no | `tron` or `ethereum` |
| `tx_hash` | string | no | Chain transaction hash or ID |
| `ts_utc` | UTC timestamp | no | Source Unix timestamp in seconds or milliseconds, converted to UTC |
| `from_addr` | string | no | Sender; Ethereum addresses are lowercase `0x` form, TRON hex addresses are converted to Base58Check |
| `to_addr` | string | yes | Recipient; absent for events without a recipient |
| `asset` | string | no | Native ticker, token symbol, or `NFT` fallback |
| `amount` | `Decimal` | yes | Human-unit transfer quantity; no currency conversion |
| `token_contract` | string | yes | Token or NFT contract; null for native transfers |
| `kind` | enum | no | `native`, `token`, or `nft` |
| `nft_token_id` | string | yes | Token ID preserved as text |
| `block` | nonnegative integer | conditional | Block number; nullable only for TRON token events when absent from both the TRC-20 row and matching cached native transaction |

## Units and amounts

ETH is converted from wei using 18 decimals; TRX from sun using 6 decimals. Token quantities are divided by the token's reported decimal count. NFT `amount` is quantity and is populated only from an explicit, valid `tokenValue`; missing, malformed, non-finite, or negative quantities become null. The cached Etherscan NFT array merges ERC-721 and ERC-1155 actions without preserving which action produced a row, so the normalizer does not infer a unit quantity for rows lacking `tokenValue`. Values are Python `Decimal` to preserve source precision; downstream storage should use a decimal/numeric type rather than binary float. Sale proceeds are not transfer quantities and do not belong in `amount`.

## Event multiplicity and duplicates

Normal transactions, token transfers, and NFT transfers are distinct event classes, so a transaction hash may appear in multiple rows. TRON native transfer contracts and TRC-20 events follow the same rule. Exact duplicate normalized rows are removed; rows with different token IDs, contracts, parties, or quantities remain distinct. Provider payloads do not consistently expose a log/event index. Separate events identical across every exported field therefore cannot be distinguished and collapse to one row. Retain a provider event index in a future schema revision if available.

## Validation and Team B NFT mapping

`src/schema.py` exposes a Pandera schema and `validate_transactions`. It enforces exact column order, non-null required fields, UTC timestamps, allowed chains and kinds, and nonnegative present blocks. A block is required for Ethereum records and TRON native records. Only TRON token records may omit it. `to_addr`, `amount`, `token_contract`, `nft_token_id`, and conditionally `block` are nullable.

Team B NFT fields map as follows: `tx_hash` to `tx_hash`, `block_number` to `block`, `contract_address` to `token_contract`, `token_id` to `nft_token_id`, `from_address` to `from_addr`, `to_address` to `to_addr`, and `timestamp_iso` to `ts_utc`. `value_eth` represents sale proceeds and is deliberately not mapped to `amount`; the shared field holds transferred quantity. If quantity is unavailable in a Team B row, quantity remains null rather than using sale proceeds or assuming one unit. `collection_id`, `marketplace`, and `is_mint` have no field in this transaction contract. No Team B code is imported.

## Real-cache validation snapshot

Existing caches under `data/raw/tron` and `data/raw/ethereum` were normalized without network calls: 1,649 TRON rows and 1,217 Ethereum rows, including 151 Ethereum NFT rows. There were zero nulls in core required columns (`chain`, `tx_hash`, `ts_utc`, `from_addr`, `asset`, `kind`). Block was present on every Ethereum row and absent on one TRON token row; that row had no block in its TRC-20 record or matching native transaction cache. TRON has no NFT rows. These are real cache-derived counts, not model metrics.

Reproduce from the repository root with Python 3.11 and existing A3 caches:

```powershell
./.venv/Scripts/python.exe -c "import json; from pathlib import Path; import pandas as pd; from src.ingest.normalize import normalize_ethereum, normalize_tron; [(lambda f: print(c, len(f), int((f.kind == 'nft').sum()), int(f[['chain','tx_hash','ts_utc','from_addr','asset','kind']].isna().sum().sum()), int(f.block.isna().sum())))(pd.concat([n(json.loads(p.read_text(encoding='utf-8'))) for p in sorted((Path('data/raw')/c).glob('*.json'))], ignore_index=True)) for c,n in [('tron',normalize_tron),('ethereum',normalize_ethereum)]]"
```

Team C schema sign-off is pending coordination. This document describes the proposed contract and implementation; it does not claim approval.

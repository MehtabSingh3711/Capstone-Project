# Cross-chain wallet linking

Evaluate a candidate Ethereum wallet and TRON wallet against the normalized transaction table in [DATA_SCHEMA.md](DATA_SCHEMA.md). Keep Ethereum addresses lowercase and preserve case in TRON addresses. Use native and fungible-token transfers involving the candidate wallets. Ignore NFTs, missing counterparties for exchange matching, and invalid timestamps for timing. Ethereum and TRON addresses cannot establish a shared owner by themselves.

Each signal returns a tuple `(score, evidence)` with a score in [0, 1] and a JSON-serializable evidence dictionary. A score of 0 means the available input produced no supporting evidence. An absent history or label must never increase confidence. All functions receive a normalized transaction DataFrame and the two candidate addresses.

## Funding evidence

`funding_score` gives **1.0** for a verified bridge record naming both candidates whose source transaction is corroborated by the normalized source-chain history. The optional `scoped_funding_links` table supplies `scope_id, funder_id, chain, tx_hash, funder, recipient, source_url, verified`. Each row requires a source and a matching directed funding transaction on its chain. Two candidates with records for the same independently supported scope and funder receive `0.5 / log2(2 + n_other)`, where `n_other` counts distinct other chain-scoped recipients there. A verified exact bridge takes precedence. Missing verified funding evidence gives 0 and fails the funding gate. Shared public exchange infrastructure provides context only. A funding link supports a relationship between transfers without establishing common ownership.

## Shared exchange evidence

`exchange_score(transactions, eth_wallet, tron_wallet, protocols)` uses the copied address-to-name mapping. Collect recognized exchange names from direct counterparties in either direction. Use weighted Jaccard similarity: the sum of weights for the shared exchanges divided by the sum for the union, or 0 when the denominator is zero. For exchange `e`, `w = log((N + 1) / (n_e + 1))`, with `N` the distinct chain-scoped wallets observed using a recognized exchange and `n_e` the distinct users of that exchange in the same reference data.

## Timing evidence

`timing_score` compares valid outgoing UTC timestamps and deduplicates by chain and transaction hash. Require at least 24 hours of overlapping observation and at least three outgoing events per wallet in the overlap. Match events one-to-one within 30 minutes. Multiply `2 × matches / (Ethereum event count + TRON event count)` by `q`, where `q = 1` for confirmed complete coverage and `q = 0.5` for partial coverage. Cached history defaults to partial unless completeness is established.

Use `C = 0.60F + 0.25T + 0.15E`. Accept a pair only with available, positive funding evidence, at least two positive signals, and `C >= 0.60`. A21 checks the fixed rule against documented hand-built cases and reports observed export counts. Multiply confidence by 100 only at export.

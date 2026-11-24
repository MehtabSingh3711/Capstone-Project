# Cross-chain wallet linking

Evaluate a candidate Ethereum wallet and TRON wallet against the normalized transaction table in [DATA_SCHEMA.md](DATA_SCHEMA.md). Keep Ethereum addresses lowercase and preserve case in TRON addresses. Use native and fungible-token transfers involving the candidate wallets. Ignore NFTs, missing counterparties for exchange matching, and invalid timestamps for timing. Ethereum and TRON addresses cannot establish a shared owner by themselves.

Each signal returns a tuple `(score, evidence)` with a score in [0, 1] and a JSON-serializable evidence dictionary. A score of 0 means the available input produced no supporting evidence. An absent history or label must never increase confidence. All functions receive a normalized transaction DataFrame and the two candidate addresses.

## Funding evidence

`funding_score(transactions, eth_wallet, tron_wallet, bridge_links, protocols)` uses a bridge-link DataFrame and an address-to-name mapping. Score **1.0** when a verified public bridge record names the two wallets as counterparts on the correct chains and its transaction hash appears in normalized history on the record's source chain involving the source wallet. Accept either chain as the source. Preserve the verified protocol, hash, and source URL in evidence. An exchange-branded sender can be recorded as context when found in incoming wallet history, but shared public exchange infrastructure alone contributes **0** toward funding. Without a matching verified bridge record, return 0. Even verified bridge activity supports a transfer link and does not prove common ownership.

## Shared exchange evidence

`exchange_score(transactions, eth_wallet, tron_wallet, protocols)` uses the copied address-to-name mapping. For each candidate, collect labeled exchange names of direct counterparties in either direction and normalize names with trim and case folding. Use only labels explicitly identifying an exchange, excluding unclassified protocol, bridge, and router labels. Score `0.25 × |intersection| / |union|` of the two sets, or 0 for an empty union. Include sorted shared names and set sizes in evidence. The cap reflects that shared infrastructure is common.

## Timing evidence

`timing_score(transactions, eth_wallet, tron_wallet)` compares valid UTC timestamps of outgoing transfers. Deduplicate activity by transaction hash per chain. Sort both sets and match one-to-one timestamps within one hour, greedily pairing the earliest compatible events and dropping events that are too early to match. Require at least two matches, then score `2 × matches / (Ethereum event count + TRON event count)`. Otherwise return 0. Evidence includes both event counts, matches, and window length. A time match does not require equivalent raw amounts because the transaction schema does not convert currencies.

For A19, use the initial weighted sum `0.60 × funding + 0.20 × exchange + 0.20 × timing`. A21 evaluates the alert threshold on documented hand-built cases. Multiply confidence by 100 only at export.

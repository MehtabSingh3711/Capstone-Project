# Distance to known-bad wallets

`src.signals.distance.compute_distance(transactions, known_bad)` builds an
undirected graph separately for each chain from non-null transaction endpoints.
Each returned row is indexed by `(wallet, chain)` and includes both endpoints,
including wallets that appear only as recipients. Null recipients are omitted.
Ethereum addresses are lowercased before matching; TRON addresses retain their
case. Duplicate transfers do not change shortest-hop distance. No bridge or
cross-chain edge is inferred.

Known-bad wallets present in the graph are distance-zero seeds. The default
search cap is six hops (`DEFAULT_MAX_HOPS`). For a reachable wallet within the
cap, `distance_risk = exp(-distance_to_known_bad)`, so risk is 1 at a seed and
falls exponentially with each hop. If no seed is reachable within the cap,
the distance is the sentinel `max_hops + 1` (7 by default) and risk is 0. This
sentinel intentionally groups disconnected wallets with paths longer than the
search cap; it does not claim that no longer path exists. A zero-hop cap is
valid. Empty input yields an empty table with the same index and feature
columns.

## Example

The saved executable example in [`docs/metrics/distance_example.json`](metrics/distance_example.json)
uses a hand-built Ethereum chain `0xa — 0xb — 0xc — 0xd`, with `0xd` as the
known-bad seed, plus a disconnected `0xe — 0xf` component. It reports distances
3, 2, 1, and 0 along the path with corresponding exponential risks, while the
disconnected component receives sentinel distance 7 and risk 0. These are
synthetic worked-example values, not measurements from real transaction data.

## Interpretation and provenance

The feature measures graph proximity, not proof of control, intent, or direct
payment to a bad actor. Links are undirected, so a wallet can be close through
either incoming or outgoing transfers. The feature does not use timestamps,
amounts, or transaction frequency; money movement speed belongs to a separate
signal. The risk value is a bounded feature in `[0, 1]`, not the exported
wallet risk score on the 0–100 scale.

Known-bad seed lists should retain their source and retrieval/effective dates
alongside the `wallet`, `chain`, and `source` fields. A sourced address is
evidence that an authority or public source attributed that address at a given
time; historical provenance should be preserved because labels can be revised
and graph relationships can change. This function consumes the wallet and
chain fields only: it does not assess source credibility, validate the source,
or apply label dates. Consumers should record list versions and avoid treating
historical attribution as a timeless finding.

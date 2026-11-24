# Cross-chain synthetic linker cases

These are hand-built synthetic fixtures, not observed wallet data. The tests call
`link_pair` with its real funding, timing, and exchange scorers. They do not tune
or modify the production threshold.

The acceptance rule uses the fixed weighted score `0.60*funding + 0.25*timing +
0.15*exchange`, threshold **0.60**, plus two gates: funding must be positive and
explicitly available, and at least two of the three scores must be positive.
Funding availability is therefore required even when other evidence produces a
high score.

| Hand-built scenario | Construction | Expected | Actual from scorer | Reason |
| --- | --- | --- | --- | --- |
| Verified bridge, complete histories | Candidate ETH/TRON transfer rows with a verified bridge record; three paired outgoing events across three days | Link | Link, score 0.85; funding 1.0, timing 1.0 | Funding and timing are positive; score clears 0.60. |
| Verified bridge, partial histories | Same synthetic events and bridge evidence, but `history_complete=False` | Link | Link, score 0.725; funding 1.0, timing 0.5 | The partial-history quality factor halves timing, while funding plus timing remain positive. |
| Funding only | Verified bridge record and matching source transaction; no timing events | Reject | Reject, score 0.60; one positive signal | Exact threshold alone is insufficient because two positive signals are required. |
| Timing without bridge funding | Three paired outgoing events but no bridge record | Reject | Reject, score 0.25; funding unavailable | Timing is positive, but the funding availability gate fails. |
| Unverified bridge | Matching bridge-shaped record is marked unverified; paired outgoing events exist | Reject | Reject, score 0.25; funding unavailable | The record is not accepted as funding evidence, so the funding gate fails. |

The timing fixture uses three unique events per wallet, spanning 48 hours, with
each pair at the same timestamp. The scorer requires at least three events per
wallet and a shared span of at least 24 hours; it matches event timestamps within
30 minutes. Those requirements are exercised here as constructed values, not as
claims about real-world histories.

The implementation has limited observation context: without explicit observation
bounds it infers the shared interval from candidate event timestamps, so missing
history can make apparent overlap misleading. Exchange labels are optional
context and are not independently validated by these cases. A bridge link is
trusted only when supplied as verified with a matching transaction in normalized
history; the test does not establish that an external bridge source is reliable.

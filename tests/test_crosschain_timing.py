import pandas as pd
import pytest

from src.crosschain.timing import timing_score


def transactions(rows):
    return pd.DataFrame(
        rows,
        columns=["chain", "tx_hash", "ts_utc", "from_addr", "to_addr", "kind"],
    )


def test_timing_score_deduplicates_hashes_and_matches_one_to_one():
    frame = transactions(
        [
            ("ethereum", "e1", "2024-01-01T00:00:00Z", "eth", "x", "native"),
            ("ethereum", "e1", "2024-01-01T00:00:00Z", "eth", "y", "token"),
            ("ethereum", "e2", "2024-01-01T01:00:00Z", "eth", "x", "native"),
            ("ethereum", "e3", "2024-01-01T05:00:00Z", "eth", "x", "native"),
            ("tron", "t1", "2024-01-01T00:30:00Z", "tron", "x", "native"),
            ("tron", "t2", "2024-01-01T01:30:00Z", "tron", "x", "native"),
            ("tron", "t3", "2024-01-01T07:00:00Z", "tron", "x", "native"),
        ]
    )

    score, evidence = timing_score(frame, "eth", "tron")

    assert score == pytest.approx(4 / 6)
    assert evidence["ethereum_events"] == 3
    assert evidence["tron_events"] == 3
    assert evidence["matches"] == 2
    assert evidence["window_seconds"] == 3600


def test_timing_score_accepts_exact_window_boundary_and_timezone_offsets():
    frame = transactions(
        [
            ("ethereum", "e1", "2024-01-01T00:00:00+00:00", "eth", "x", "native"),
            ("ethereum", "e2", "2024-01-01T02:00:00Z", "eth", "x", "native"),
            ("tron", "t1", "2024-01-01T01:00:00+01:00", "tron", "x", "native"),
            ("tron", "t2", "2024-01-01T03:00:00Z", "tron", "x", "native"),
        ]
    )

    score, evidence = timing_score(frame, "eth", "tron")

    assert score == 1.0
    assert evidence["matches"] == 2


def test_timing_score_normalizes_ethereum_but_preserves_tron_address_case():
    frame = transactions(
        [
            ("ethereum", "e1", "2024-01-01T00:00:00Z", "0xAbC", "x", "native"),
            ("ethereum", "e2", "2024-01-01T01:00:00Z", "0xAbC", "x", "native"),
            ("tron", "t1", "2024-01-01T00:00:00Z", "TAddress", "x", "native"),
            ("tron", "t2", "2024-01-01T01:00:00Z", "TAddress", "x", "native"),
        ]
    )

    unmatched_score, unmatched_evidence = timing_score(frame, "0xabc", "taddress")
    matched_score, matched_evidence = timing_score(frame, "0xabc", "TAddress")

    assert unmatched_score == 0
    assert unmatched_evidence["ethereum_events"] == 2
    assert unmatched_evidence["tron_events"] == 0
    assert matched_score == 1.0
    assert matched_evidence["matches"] == 2


@pytest.mark.parametrize(
    "times",
    [
        [("not-a-time", "2024-01-01T00:00:00Z")],
        [("2024-01-01T00:00:00Z", "bad"), ("2024-01-01T01:00:00Z", "2024-01-01T00:00:00Z")],
    ],
)
def test_timing_score_ignores_malformed_times_and_requires_two_matches(times):
    rows = []
    for i, (eth_time, tron_time) in enumerate(times):
        rows.extend(
            [
                ("ethereum", f"e{i}", eth_time, "eth", "x", "native"),
                ("tron", f"t{i}", tron_time, "tron", "x", "native"),
            ]
        )
    score, evidence = timing_score(transactions(rows), "eth", "tron")

    assert score == 0
    assert evidence["matches"] < 2


def test_timing_score_returns_zero_for_missing_histories_and_ignores_nfts():
    frame = transactions(
        [
            ("ethereum", "e1", "2024-01-01T00:00:00Z", "eth", "x", "nft"),
            ("ethereum", "e2", "2024-01-01T01:00:00Z", "eth", "x", "native"),
        ]
    )

    score, evidence = timing_score(frame, "eth", "tron")

    assert score == 0
    assert evidence["ethereum_events"] == 1
    assert evidence["tron_events"] == 0


def test_timing_score_handles_empty_dataframe():
    score, evidence = timing_score(transactions([]), "eth", "tron")

    assert score == 0
    assert evidence["matches"] == 0

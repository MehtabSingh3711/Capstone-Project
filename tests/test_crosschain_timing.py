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
            ("ethereum", "e2", "2024-01-01T12:00:00Z", "eth", "x", "native"),
            ("ethereum", "e3", "2024-01-02T00:00:00Z", "eth", "x", "native"),
            ("tron", "t1", "2024-01-01T00:00:00Z", "tron", "x", "native"),
            ("tron", "t2", "2024-01-01T12:00:00Z", "tron", "x", "native"),
            ("tron", "t3", "2024-01-02T00:00:00Z", "tron", "x", "native"),
        ]
    )

    score, evidence = timing_score(frame, "eth", "tron", history_complete=True)

    assert score == pytest.approx(1.0)
    assert evidence["ethereum_events"] == 3
    assert evidence["tron_events"] == 3
    assert evidence["matches"] == 3
    assert evidence["window_seconds"] == 1800


def test_timing_score_accepts_30_minute_boundary_and_timezone_offsets():
    frame = transactions(
        [
            ("ethereum", "e0", "2024-01-01T00:00:00+00:00", "eth", "x", "native"),
            ("ethereum", "e1", "2024-01-01T01:00:00Z", "eth", "x", "native"),
            ("ethereum", "e2", "2024-01-01T12:00:00Z", "eth", "x", "native"),
            ("ethereum", "e3", "2024-01-02T00:00:00Z", "eth", "x", "native"),
            ("tron", "t0", "2024-01-01T00:00:00+00:00", "tron", "x", "native"),
            ("tron", "t1", "2024-01-01T01:30:00Z", "tron", "x", "native"),
            ("tron", "t2", "2024-01-01T12:00:00Z", "tron", "x", "native"),
            ("tron", "t3", "2024-01-02T00:00:00Z", "tron", "x", "native"),
        ]
    )

    score, evidence = timing_score(frame, "eth", "tron", history_complete=True)

    assert score == pytest.approx(1.0)
    assert evidence["shared_window_seconds"] == 24 * 60 * 60
    assert evidence["matches"] == 4
    assert evidence["ethereum_shared_events"] == 4
    assert evidence["tron_shared_events"] == 4


def test_timing_score_requires_24_hour_shared_window_three_events_and_applies_partial_quality():
    frame = transactions(
        [
            ("ethereum", "e1", "2024-01-01T00:00:00Z", "eth", "x", "native"),
            ("ethereum", "e2", "2024-01-01T12:00:00Z", "eth", "x", "native"),
            ("ethereum", "e3", "2024-01-02T00:00:00Z", "eth", "x", "native"),
            ("tron", "t1", "2024-01-01T00:00:00Z", "tron", "x", "native"),
            ("tron", "t2", "2024-01-01T12:00:00Z", "tron", "x", "native"),
            ("tron", "t3", "2024-01-02T00:00:00Z", "tron", "x", "native"),
        ]
    )

    partial_score, evidence = timing_score(frame, "eth", "tron")
    complete_score, complete_evidence = timing_score(
        frame, "eth", "tron", history_complete=True
    )

    assert partial_score == pytest.approx(0.5)
    assert complete_score == pytest.approx(1.0)
    assert evidence["ethereum_events"] == 3
    assert evidence["tron_events"] == 3
    assert evidence["shared_window_seconds"] == 24 * 60 * 60
    assert evidence["quality_factor"] == 0.5
    assert complete_evidence["quality_factor"] == 1.0
    assert evidence["matches"] == 3


def test_timing_score_rejects_two_events_and_normalizes_epoch_seconds_and_milliseconds():
    start = pd.Timestamp("2024-01-01T00:00:00Z")
    offsets = [0, 12 * 60 * 60, 24 * 60 * 60]
    rows = []
    for index, offset in enumerate(offsets):
        eth_time = start.timestamp() + offset
        tron_time = (start.timestamp() + offset) * 1000
        rows.extend(
            [
                ("ethereum", f"e{index}", eth_time, "eth", "x", "native"),
                ("tron", f"t{index}", tron_time, "tron", "x", "native"),
            ]
        )
    score, evidence = timing_score(transactions(rows), "eth", "tron", history_complete=True)

    assert score == 1.0
    assert evidence["shared_window_seconds"] == 24 * 60 * 60

    two_event_frame = transactions(
        [
            ("ethereum", "e1", "2024-01-01T00:00:00Z", "eth", "x", "native"),
            ("ethereum", "e2", "2024-01-02T00:00:00Z", "eth", "x", "native"),
            ("tron", "t1", "2024-01-01T00:00:00Z", "tron", "x", "native"),
            ("tron", "t2", "2024-01-02T00:00:00Z", "tron", "x", "native"),
        ]
    )
    assert timing_score(two_event_frame, "eth", "tron")[0] == 0.0


def test_timing_score_normalizes_ethereum_but_preserves_tron_address_case():
    frame = transactions(
        [
            ("ethereum", "e1", "2024-01-01T00:00:00Z", "0xAbC", "x", "native"),
            ("ethereum", "e2", "2024-01-01T12:00:00Z", "0xAbC", "x", "native"),
            ("ethereum", "e3", "2024-01-02T00:00:00Z", "0xAbC", "x", "native"),
            ("tron", "t1", "2024-01-01T00:00:00Z", "TAddress", "x", "native"),
            ("tron", "t2", "2024-01-01T12:00:00Z", "TAddress", "x", "native"),
            ("tron", "t3", "2024-01-02T00:00:00Z", "TAddress", "x", "native"),
        ]
    )

    unmatched_score, unmatched_evidence = timing_score(frame, "0xabc", "taddress")
    matched_score, matched_evidence = timing_score(frame, "0xabc", "TAddress")

    assert unmatched_score == 0
    assert unmatched_evidence["ethereum_events"] == 3
    assert unmatched_evidence["tron_events"] == 0
    assert matched_score == 0.5
    assert matched_evidence["matches"] == 3


@pytest.mark.parametrize(
    "times",
    [
        [("not-a-time", "2024-01-01T00:00:00Z")],
        [("2024-01-01T00:00:00Z", "bad"), ("2024-01-01T01:00:00Z", "2024-01-01T00:00:00Z")],
    ],
)
def test_timing_score_ignores_malformed_times_and_requires_qualified_window(times):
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

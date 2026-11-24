import math

import pandas as pd
import pytest

import src.crosschain.linker as linker


@pytest.fixture
def inputs():
    return pd.DataFrame(), "0xeth", "Ttron", pd.DataFrame(), {}


def set_components(monkeypatch, *, funding, timing, exchange, available=True):
    monkeypatch.setattr(
        linker,
        "funding_score",
        lambda *args, **kwargs: (funding, {"funding_available": available}),
    )
    monkeypatch.setattr(
        linker, "timing_score", lambda *args, **kwargs: (timing, {"matches": 2})
    )
    monkeypatch.setattr(
        linker,
        "exchange_score",
        lambda *args, **kwargs: (exchange, {"shared_names": []}),
    )


def test_fixed_composite_and_acceptance_at_threshold(monkeypatch, inputs):
    set_components(monkeypatch, funding=0.75, timing=0.6, exchange=0.0)

    score, evidence = linker.link_pair(*inputs)

    assert score == pytest.approx(0.60)
    assert evidence["accepted"] is True
    assert evidence["positive_signal_count"] == 2
    assert evidence["funding_available"] is True
    assert evidence["weights"] == {"funding": 0.60, "timing": 0.25, "exchange": 0.15}


@pytest.mark.parametrize(
    "funding,available,timing,exchange",
    [
        (0.0, True, 1.0, 1.0),  # Funding must be positive.
        (1.0, False, 1.0, 0.0),  # Funding must be explicitly available.
        (1.0, True, 0.0, 0.0),  # Two positive signals are required.
        (0.5, True, 0.0, 0.0),  # Composite is below threshold.
    ],
)
def test_each_acceptance_gate_is_required(
    monkeypatch, inputs, funding, available, timing, exchange
):
    set_components(
        monkeypatch,
        funding=funding,
        timing=timing,
        exchange=exchange,
        available=available,
    )

    _, evidence = linker.link_pair(*inputs)

    assert evidence["accepted"] is False


def test_optional_inputs_are_forwarded_to_component_scorers(monkeypatch, inputs):
    calls = {}

    def funding(*args, **kwargs):
        calls["funding"] = kwargs
        return 1.0, {"funding_available": True}

    def timing(*args, **kwargs):
        calls["timing"] = kwargs
        return 0.0, {}

    monkeypatch.setattr(linker, "funding_score", funding)
    monkeypatch.setattr(linker, "timing_score", timing)
    monkeypatch.setattr(linker, "exchange_score", lambda *a, **k: (0.0, {}))
    scoped_links = pd.DataFrame([{"scope_id": "case-1"}])

    linker.link_pair(*inputs, scoped_funding_links=scoped_links, history_complete=True)

    assert calls["funding"]["scoped_funding_links"] is scoped_links
    assert calls["timing"] == {"history_complete": True}


def test_nonfinite_and_out_of_range_components_are_bounded(monkeypatch, inputs):
    set_components(monkeypatch, funding=math.inf, timing=-2.0, exchange=4.0)

    score, evidence = linker.link_pair(*inputs)

    assert score == pytest.approx(0.15)
    assert 0.0 <= score <= 1.0
    assert evidence["funding_score"] == 0.0
    assert evidence["timing_score"] == 0.0
    assert evidence["exchange_score"] == 1.0
    assert evidence["accepted"] is False

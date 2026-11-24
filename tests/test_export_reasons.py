from src.export.reasons import format_reason


def test_eth_reason_is_plain_english_without_model_probability_claim():
    rendered = format_reason(
        "ethereum",
        "XBlock Ethereum RGCN uncalibrated score; current role labels and cached-transfer graph context; not generic fraud detection",
    )
    assert "uncalibrated" in rendered
    assert "role labels" in rendered
    assert "not a general fraud verdict" in rendered


def test_tron_transfer_reason_preserves_observed_transaction_and_direction():
    rendered = format_reason(
        "tron",
        "Direct observed transfer to/from current listed wallet; tx abc123; direction incoming",
    )
    assert rendered == "An observed transfer was from a currently listed wallet (transaction abc123)."


def test_tron_proximity_reason_keeps_context_caveat():
    rendered = format_reason(
        "tron", "Within 3 undirected transfer hops of a current listed wallet; proximity is context, not proof"
    )
    assert "3 transfer hops" in rendered
    assert "not proof of wrongdoing" in rendered

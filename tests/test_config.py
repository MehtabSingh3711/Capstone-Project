from src.config import (
    DOCS_DIR,
    EXPORTS_DIR,
    METRICS_DIR,
    RANDOM_SEED,
    RAW_DATA_DIR,
    ROOT_DIR,
    get_api_key,
)


def test_config_paths_and_seed_are_rooted_in_project():
    assert ROOT_DIR.name == "Capstone-Project"
    assert RAW_DATA_DIR == ROOT_DIR / "data" / "raw"
    assert EXPORTS_DIR == ROOT_DIR / "data" / "exports"
    assert DOCS_DIR == ROOT_DIR / "docs"
    assert METRICS_DIR == DOCS_DIR / "metrics"
    assert RANDOM_SEED == 42


def test_api_key_interface(monkeypatch):
    monkeypatch.setenv("TRONGRID_API_KEY", "test-value")
    monkeypatch.delenv("ETHERSCAN_API_KEY", raising=False)
    assert get_api_key("TRONGRID_API_KEY") == "test-value"
    assert get_api_key("ETHERSCAN_API_KEY") is None


def test_api_key_rejects_unknown_names():
    try:
        get_api_key("P2P_SALT_KEY")
    except ValueError:
        pass
    else:
        raise AssertionError("unsupported keys should be rejected")

from pathlib import Path
import os

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data"
RAW_DATA_DIR = DATA_DIR / "raw"
PROCESSED_DATA_DIR = DATA_DIR / "processed"
KNOWN_BAD_DATA_DIR = DATA_DIR / "known_bad"
EXPORTS_DIR = DATA_DIR / "exports"
DOCS_DIR = ROOT_DIR / "docs"
METRICS_DIR = DOCS_DIR / "metrics"
RANDOM_SEED = 42

load_dotenv(ROOT_DIR / ".env", override=False)


def get_api_key(name: str) -> str | None:
    """Return a configured API key, or None when the integration is disabled."""
    if name not in {"TRONGRID_API_KEY", "ETHERSCAN_API_KEY"}:
        raise ValueError(f"Unsupported API key: {name}")
    return os.getenv(name) or None

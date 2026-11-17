"""Build a provenance-preserving known-bad address table from official sources."""

from __future__ import annotations
import re
import time
import warnings
import json
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
import pandas as pd
import requests
from src.config import KNOWN_BAD_DATA_DIR, RAW_DATA_DIR

SOURCES = {
    "ofac_sdn": "https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/SDN.XML",
    "hydra_garantex_2022": "https://ofac.treasury.gov/recent-actions/20220405",
    "garantex_grinex_2025": "https://ofac.treasury.gov/recent-actions/20250814",
    "cryptoscamdb": "https://api.cryptoscamdb.org/v1/addresses",
}
COLUMNS = ["chain", "wallet", "source"]
ADDR = re.compile(
    r"(?i)(?<![0-9a-z])(?:0x[0-9a-f]{40}|T[1-9A-HJ-NP-Za-km-z]{33}|[13][a-km-zA-HJ-NP-Z1-9]{25,34}|bc1[ac-hj-np-z02-9]{11,71})"
)
ALIAS = {
    "eth": "ethereum",
    "ethereum": "ethereum",
    "trx": "tron",
    "tron": "tron",
    "xbt": "bitcoin",
    "btc": "bitcoin",
    "bitcoin": "bitcoin",
}
NOTICE_DATES = {
    "hydra_garantex_2022": "2022-04-05",
    "garantex_grinex_2025": "2025-08-14",
}
REMOVAL_CONTEXT = re.compile(
    r"\b(?:removed|removal|delisted|de-listed|revoked|terminated|rescinded|"
    r"no longer designated|previously designated)\b",
    re.IGNORECASE,
)


def _fetch(name, url, directory):
    ext = "xml" if name == "ofac_sdn" else "json" if name == "cryptoscamdb" else "html"
    path = directory / f"{name}.{ext}"
    if path.exists():
        return path
    attempts = 2 if name == "cryptoscamdb" else 3
    timeout = 10 if name == "cryptoscamdb" else 20
    for attempt in range(attempts):
        try:
            r = requests.get(url, timeout=timeout)
            r.raise_for_status()
            _validate_mandatory_payload(name, r.content)
            directory.mkdir(parents=True, exist_ok=True)
            temp = path.with_suffix(path.suffix + ".tmp")
            temp.write_bytes(r.content)
            temp.replace(path)
            return path
        except (requests.RequestException, ET.ParseError, ValueError):
            if attempt < attempts - 1:
                time.sleep(2**attempt)
    return None


def _local(element):
    return element.tag.rsplit("}", 1)[-1]


def _ofac_payload(content):
    root = ET.fromstring(content)
    if _local(root) != "sdnList":
        raise ValueError("OFAC XML root is not sdnList")
    rows = []
    for entry in root.iter():
        if _local(entry) != "sdnEntry":
            continue
        for item in entry.iter():
            if _local(item) != "id":
                continue
            typ = num = ""
            for child in item.iter():
                if _local(child) == "idType":
                    typ = (child.text or "").strip().lower()
                if _local(child) == "idNumber":
                    num = (child.text or "").strip()
            chain = next((v for k, v in ALIAS.items() if k in typ), None)
            if chain and ADDR.fullmatch(num):
                rows.append((chain, _normalize_address(chain, num), "OFAC SDN current"))
    return rows


def _ofac(path):
    return _ofac_payload(path.read_bytes())


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.blocks = []
        self.block = None

    def handle_starttag(self, tag, attrs):
        self.stack.append(tag)
        if (
            tag in {"p", "li", "td"}
            and "article" in self.stack
            and not {"script", "style"}.intersection(self.stack)
        ):
            self.block = []

    def handle_endtag(self, tag):
        if tag in {"p", "li", "td"} and self.block is not None:
            self.blocks.append(" ".join(self.block))
            self.block = None
        if tag in self.stack:
            index = len(self.stack) - 1 - self.stack[::-1].index(tag)
            self.stack = self.stack[:index]

    def handle_data(self, data):
        if self.block is not None and not {"script", "style"}.intersection(self.stack):
            self.block.append(data)


def _notice_payload(content):
    parser = _Text()
    parser.feed(content.decode("utf-8", errors="ignore"))
    if "article" not in parser.stack and not parser.blocks:
        raise ValueError("notice body has no article content")
    addresses = {
        address
        for block in parser.blocks
        if not REMOVAL_CONTEXT.search(block)
        for address in ADDR.findall(block)
    }
    if not addresses:
        raise ValueError("notice body contains no supported crypto addresses")
    return sorted(addresses)


def _notice(path):
    return _notice_payload(path.read_bytes())


def _validate_mandatory_payload(name, content):
    if name == "ofac_sdn":
        if not _ofac_payload(content):
            raise ValueError("OFAC XML has no supported cryptocurrency addresses")
    elif name in NOTICE_DATES:
        _notice_payload(content)


def _normalize_address(chain, address):
    return address.lower() if chain == "ethereum" else address


def _cryptoscamdb(path):
    """Parse wrapper getAllScamsByAddress response: result maps ETH address to entries."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    result = payload.get("result") if isinstance(payload, dict) else None
    if (
        not isinstance(payload, dict)
        or payload.get("success") is not True
        or not isinstance(result, dict)
    ):
        raise ValueError("unexpected CryptoScamDB response shape")
    rows = []
    for address, entries in result.items():
        if (
            isinstance(address, str)
            and address.lower().startswith("0x")
            and ADDR.fullmatch(address)
            and isinstance(entries, list)
            and entries
        ):
            rows.append(("ethereum", address.lower(), "CryptoScamDB"))
    return rows


def build_known_bad(
    *, raw_dir: Path = RAW_DATA_DIR, output_dir: Path = KNOWN_BAD_DATA_DIR
):
    cache = raw_dir / "known_bad"
    ofac = _fetch("ofac_sdn", SOURCES["ofac_sdn"], cache)
    if ofac is None:
        raise RuntimeError("Mandatory source unavailable: official OFAC SDN XML")
    try:
        records = _ofac(ofac)
    except (ET.ParseError, ValueError) as exc:
        raise ValueError(f"Mandatory OFAC SDN XML invalid: {exc}") from exc
    if not records:
        raise ValueError(
            "Mandatory OFAC SDN XML contained no supported cryptocurrency addresses"
        )
    current = {(c, w) for c, w, _ in records}
    for name in ("hydra_garantex_2022", "garantex_grinex_2025"):
        path = _fetch(name, SOURCES[name], cache)
        if path is None:
            raise RuntimeError(f"Mandatory source unavailable: {SOURCES[name]}")
        addresses = _notice(path)
        if not addresses:
            raise ValueError(
                f"Mandatory notice did not parse labeled crypto addresses: {SOURCES[name]}"
            )
        notice_label = f"OFAC notice {NOTICE_DATES[name]}"
        for address in addresses:
            chain = (
                "ethereum"
                if address.lower().startswith("0x")
                else "tron"
                if address.startswith("T")
                else "bitcoin"
            )
            normalized = _normalize_address(chain, address)
            if (chain, normalized) in current:
                records.append((chain, normalized, notice_label))
            else:
                historical_label = (
                    f"{notice_label} (historical notice only; absent from current SDN)"
                )
                records.append((chain, normalized, historical_label))
    api = _fetch("cryptoscamdb", SOURCES["cryptoscamdb"], cache)
    if api is None:
        warnings.warn(
            "Optional source skipped: CryptoScamDB unavailable", RuntimeWarning
        )
    else:
        try:
            records.extend(_cryptoscamdb(api))
        except (ValueError, TypeError):
            warnings.warn(
                "Optional source skipped: invalid CryptoScamDB response", RuntimeWarning
            )
    grouped = {}
    for chain, wallet, source in records:
        grouped.setdefault((chain, wallet), set()).add(source)
    rows = [(c, w, "; ".join(sorted(src))) for (c, w), src in sorted(grouped.items())]
    result = pd.DataFrame(rows, columns=COLUMNS)
    output_dir.mkdir(parents=True, exist_ok=True)
    target = output_dir / "known_bad.csv"
    temp = target.with_suffix(".tmp")
    result.to_csv(temp, index=False)
    temp.replace(target)
    return result


if __name__ == "__main__":
    frame = build_known_bad()
    print(frame.groupby("chain").wallet.nunique().to_dict())

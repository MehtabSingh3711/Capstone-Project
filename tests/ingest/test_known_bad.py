import json

from src.ingest import known_bad
from src.ingest.known_bad import build_known_bad
import pytest

ETH = "0x" + "a" * 40


def setup(tmp):
    c = tmp / "raw" / "known_bad"
    c.mkdir(parents=True)
    (c / "ofac_sdn.xml").write_text(
        f'<sdnList xmlns="urn:x"><sdnEntry><id><idType>Digital Currency Address - ETH</idType><idNumber>{ETH}</idNumber></id></sdnEntry></sdnList>'
    )
    (c / "hydra_garantex_2022.html").write_text(
        f"<html><article><p>Ethereum address {ETH}</p></article></html>"
    )
    (c / "garantex_grinex_2025.html").write_text(
        "<html><article><p>Garantex address 0x" + "b" * 40 + "</p></article></html>"
    )
    (c / "cryptoscamdb.json").write_text('{"success":true,"result":{}}')
    return c


def test_provenance_and_stale_filter(tmp_path):
    setup(tmp_path)
    d = build_known_bad(raw_dir=tmp_path / "raw", output_dir=tmp_path / "out")
    current = d.loc[d.wallet == ETH, "source"].item()
    historical_wallet = "0x" + "b" * 40
    historical = d.loc[d.wallet == historical_wallet, "source"].item()

    assert len(d) == 2
    assert current == "OFAC SDN current; OFAC notice 2022-04-05"
    assert historical == (
        "OFAC notice 2025-08-14 (historical notice only; absent from current SDN)"
    )
    assert "OFAC SDN current" not in historical


def test_notice_parser_excludes_address_in_removal_paragraph(tmp_path):
    notice = tmp_path / "notice.html"
    notice.write_text(
        "<html><article><p>Designated address 0x"
        + "c" * 40
        + "</p><p>Removed address 0x"
        + "d" * 40
        + "</p></article></html>"
    )

    assert known_bad._notice(notice) == ["0x" + "c" * 40]


def test_invalid_xml_keeps_prior_output(tmp_path):
    c = setup(tmp_path)
    (c / "ofac_sdn.xml").write_text("<bad/>")
    o = tmp_path / "out"
    o.mkdir()
    f = o / "known_bad.csv"
    f.write_text("prior")
    with pytest.raises(ValueError, match="Mandatory OFAC"):
        build_known_bad(raw_dir=tmp_path / "raw", output_dir=o)
    assert f.read_text() == "prior"


def test_invalid_http_200_sdn_xml_is_not_cached(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    output = tmp_path / "out"
    output.mkdir()
    target = output / "known_bad.csv"
    target.write_text("previous output")

    class Response:
        content = b"<html>not an SDN document</html>"

        def raise_for_status(self):
            return None

    monkeypatch.setattr(known_bad.requests, "get", lambda *args, **kwargs: Response())
    with pytest.raises(RuntimeError, match="Mandatory source unavailable"):
        build_known_bad(raw_dir=raw, output_dir=output)

    assert not (raw / "known_bad" / "ofac_sdn.xml").exists()
    assert target.read_text() == "previous output"


def test_cryptoscamdb_wrapper_address_map_is_loaded(tmp_path):
    cache = setup(tmp_path)
    address = "0x" + "c" * 40
    (cache / "cryptoscamdb.json").write_text(
        json.dumps({"success": True, "result": {address: [{"category": "scam"}]}})
    )

    result = build_known_bad(raw_dir=tmp_path / "raw", output_dir=tmp_path / "out")

    assert ((result.chain == "ethereum") & (result.wallet == address)).any()
    assert result.loc[result.wallet == address, "source"].item() == "CryptoScamDB"


def test_invalid_http_200_notice_is_not_cached_or_overwriting_output(
    tmp_path, monkeypatch
):
    cache = setup(tmp_path)
    notice_path = cache / "hydra_garantex_2022.html"
    notice_path.unlink()
    output = tmp_path / "out"
    output.mkdir()
    target = output / "known_bad.csv"
    target.write_text("previous output")

    class Response:
        def __init__(self, content):
            self.content = content

        def raise_for_status(self):
            return None

    invalid = Response(
        b"<html><article><p>No supported address here</p></article></html>"
    )
    monkeypatch.setattr(known_bad.requests, "get", lambda *args, **kwargs: invalid)
    with pytest.raises(RuntimeError, match="Mandatory source unavailable"):
        build_known_bad(raw_dir=tmp_path / "raw", output_dir=output)

    assert not notice_path.exists()
    assert target.read_text() == "previous output"

    valid_content = (
        "<html><article><p>Designated address 0x" + "e" * 40 + "</p></article></html>"
    ).encode()
    monkeypatch.setattr(
        known_bad.requests, "get", lambda *args, **kwargs: Response(valid_content)
    )
    result = build_known_bad(raw_dir=tmp_path / "raw", output_dir=output)

    assert notice_path.exists()
    assert (
        result.loc[result.wallet == "0x" + "e" * 40, "source"]
        .item()
        .endswith("historical notice only; absent from current SDN)")
    )

from pathlib import Path

import pytest

from src.ingest import tron


class Response:
    def __init__(self, status, payload=None):
        self.status_code = status
        self.payload = payload or {}
        self.headers = {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self.payload


class FakeSession:
    def __init__(self):
        self.calls = []
        self.failed_once = False

    def get(self, url, *, params, headers, timeout):
        self.calls.append((url, dict(params), dict(headers), timeout))
        if "/trc20" not in url and not self.failed_once:
            self.failed_once = True
            return Response(429)
        fingerprint = params.get("fingerprint")
        if fingerprint:
            return Response(200, {"data": [{"page": 2}], "meta": {}})
        if "/trc20" in url:
            return Response(200, {"data": [{"page": 1}], "meta": {}})
        return Response(200, {"data": [{"page": 1}], "meta": {"fingerprint": "next"}})


def test_paginates_retries_and_uses_complete_wallet_cache(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(tron.time, "sleep", lambda _: None)
    monkeypatch.setattr(tron, "get_api_key", lambda _: None)
    session = FakeSession()

    first = tron.ingest_wallet("TWallet123", cache_dir=tmp_path, session=session)
    call_count = len(session.calls)
    second = tron.ingest_wallet("TWallet123", cache_dir=tmp_path, session=session)

    assert first == second
    assert len(session.calls) == call_count == 4
    assert [call[1].get("fingerprint") for call in session.calls if "/trc20" not in call[0]] == [
        None,
        None,
        "next",
    ]
    assert (tmp_path / "TWallet123.json").is_file()


@pytest.mark.parametrize(
    "payload",
    [
        {"Error": "provider error"},
        {"data": [], "meta": {}, "success": False},
        {"data": [], "meta": {}, "success": "true"},
        {"data": {}, "meta": {}},
        {"data": []},
    ],
)
def test_rejects_invalid_provider_payloads_before_caching(tmp_path: Path, monkeypatch, payload):
    monkeypatch.setattr(tron, "get_api_key", lambda _: None)

    class InvalidSession:
        def get(self, *_args, **_kwargs):
            return Response(200, payload)

    with pytest.raises(ValueError):
        tron.ingest_wallet("TInvalid", cache_dir=tmp_path, session=InvalidSession())
    assert not (tmp_path / "TInvalid.json").exists()


def test_repeated_fingerprint_fails_without_caching(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(tron, "get_api_key", lambda _: None)

    class RepeatingSession:
        def get(self, *_args, **_kwargs):
            return Response(200, {"data": [], "meta": {"fingerprint": "repeat"}})

    with pytest.raises(ValueError, match="repeated"):
        tron.ingest_wallet("TRepeating", cache_dir=tmp_path, session=RepeatingSession())
    assert not (tmp_path / "TRepeating.json").exists()


def test_non_string_fingerprint_fails_without_caching(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(tron, "get_api_key", lambda _: None)

    class InvalidFingerprintSession:
        def get(self, *_args, **_kwargs):
            return Response(200, {"data": [], "meta": {"fingerprint": ["invalid"]}})

    with pytest.raises(ValueError, match="must be a string"):
        tron.ingest_wallet("TBadCursor", cache_dir=tmp_path, session=InvalidFingerprintSession())
    assert not (tmp_path / "TBadCursor.json").exists()

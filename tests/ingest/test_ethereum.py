import json
import traceback

import pytest

from src.ingest import ethereum

WALLET = "0x" + "a" * 40


class Response:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class Session:
    def __init__(self, payloads):
        self.payloads = list(payloads)
        self.calls = []

    def get(self, url, *, params, timeout):
        self.calls.append(params)
        payload = self.payloads.pop(0)
        if isinstance(payload, Exception):
            raise payload
        return Response(payload)


def test_paginates_each_action_and_caches_complete_result(tmp_path, monkeypatch):
    monkeypatch.setattr(ethereum.time, "sleep", lambda _: None)
    full_page = [{"hash": str(i)} for i in range(ethereum.PAGE_SIZE)]
    session = Session(
        [{"status": "1", "result": full_page}, {"status": "1", "result": [{"hash": "last"}]}]
        + [{"status": "0", "message": "No transactions found", "result": "No transactions found"}] * 5
    )
    data = ethereum.ingest_wallet(WALLET.upper().replace("0X", "0x"), api_key="secret", cache_dir=tmp_path, session=session)
    assert len(data["normal"]) == ethereum.PAGE_SIZE + 1
    assert [call["action"] for call in session.calls[:2]] == ["txlist", "txlist"]
    assert session.calls[1]["page"] == "2"
    assert {call["chainid"] for call in session.calls} == {"1"}
    assert json.loads((tmp_path / f"{WALLET}.json").read_text()) == data
    assert ethereum.ingest_wallet(WALLET, api_key="ignored", cache_dir=tmp_path, session=Session([])) == data


def test_retries_rate_limit_and_handles_empty_wallet(tmp_path, monkeypatch):
    monkeypatch.setattr(ethereum.time, "sleep", lambda _: None)
    session = Session(
        [{"status": "0", "message": "NOTOK", "result": "rate limit"},
         {"status": "0", "message": "No transactions found", "result": "No transactions found"}] * 4
    )
    result = ethereum.ingest_wallet(WALLET, api_key="secret", cache_dir=tmp_path, session=session)
    assert result == {"normal": [], "token": [], "nft": []}
    assert len(session.calls) == 8


def test_does_not_cache_partial_failure_and_does_not_leak_key(tmp_path, monkeypatch):
    monkeypatch.setattr(ethereum.time, "sleep", lambda _: None)
    api_key = "secret"
    session = Session([{"status": "1", "result": []}] + [{"status": "0", "message": "NOTOK", "result": "bad key=secret"}] * 5)
    with pytest.raises(ethereum.EtherscanError) as error:
        ethereum.ingest_wallet(WALLET, api_key=api_key, cache_dir=tmp_path, session=session)
    assert "secret" not in str(error.value)
    assert "secret" not in "".join(traceback.format_exception(error.value))
    assert not list(tmp_path.glob("*.json"))


def test_request_error_traceback_does_not_expose_api_key(monkeypatch):
    monkeypatch.setattr(ethereum.time, "sleep", lambda _: None)
    api_key = "dummy-key"
    session = Session([ethereum.requests.ConnectionError(api_key)] * ethereum.MAX_ATTEMPTS)
    with pytest.raises(ethereum.EtherscanError) as error:
        ethereum._request_page({"apikey": api_key}, session=session)
    assert "dummy-key" not in "".join(traceback.format_exception(error.value))


def test_cached_wallet_reruns_without_api_key_or_network(tmp_path, monkeypatch):
    cached = {"normal": [{"hash": "cached"}], "token": [], "nft": []}
    (tmp_path / f"{WALLET}.json").write_text(json.dumps(cached), encoding="utf-8")
    monkeypatch.setattr(ethereum, "get_api_key", lambda _: None)

    class NoNetwork:
        def get(self, *args, **kwargs):
            pytest.fail("cached wallet must not make a network request")

    assert ethereum.ingest_wallet(WALLET, cache_dir=tmp_path, session=NoNetwork()) == cached


def test_request_pacing_stays_under_free_tier_limit(monkeypatch):
    now = [0.0]
    waits = []

    def sleep(seconds):
        waits.append(seconds)
        now[0] += seconds

    monkeypatch.setattr(ethereum.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(ethereum.time, "sleep", sleep)
    monkeypatch.setattr(ethereum, "_last_request_at", None)

    ethereum._pace_request()
    ethereum._pace_request()

    assert waits == [ethereum.REQUEST_INTERVAL]

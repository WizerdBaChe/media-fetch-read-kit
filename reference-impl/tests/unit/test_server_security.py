"""Tests for the loopback guard (O-3, PSM Batch 2 GUI §4.1).

Each of the three attacks that succeeded against the unguarded app is
reproduced here as a regression test, so a future refactor that removes the
guard fails loudly instead of quietly reopening the hole.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from mfp.config import AppConfig
from mfp.queue import TaskQueue
from mfp.server.app import ERROR_STATUS, create_app
from mfp.server.security import LOOPBACK_HOSTS, _hostname_of, check_request

IG = "https://www.instagram.com/p/DemoPostA01/"


#: TestClient defaults to `http://testserver`, which the guard correctly
#: rejects. Real deployments are reached at 127.0.0.1, so pinning the base
#: URL makes the tests faithful to production rather than working around
#: the guard.
BASE_URL = "http://127.0.0.1:47821"


@pytest.fixture
def client(tmp_path) -> TestClient:
    app = create_app(
        queue=TaskQueue(tmp_path / "queue.json"),
        config=AppConfig(output_root=str(tmp_path / "out")),
    )
    return TestClient(app, base_url=BASE_URL)


def test_the_test_clients_own_default_host_would_be_rejected(tmp_path) -> None:
    # Documents why BASE_URL exists: "testserver" is not loopback, and the
    # guard is right to refuse it.
    app = create_app(
        queue=TaskQueue(tmp_path / "queue.json"), config=AppConfig(output_root=str(tmp_path))
    )
    with TestClient(app) as bare:
        assert bare.get("/v1/health").status_code == 403


# --- the three measured attacks, as regressions ------------------------------


def test_csrf_clear_all_from_a_hostile_page_is_refused(client) -> None:
    # MEASURED before the guard: 200, and the queue went from 1 task to 0.
    client.post("/v1/queue", json={"text": IG})
    response = client.post(
        "/v1/queue:clearAll", headers={"Origin": "https://evil.example"}
    )
    assert response.status_code == 403
    assert response.json()["errorCode"] == "cross_origin_denied"
    assert len(client.get("/v1/queue").json()) == 1  # untouched


def test_dns_rebinding_with_a_foreign_host_header_is_refused(client) -> None:
    # MEASURED before the guard: 200, disclosing outputRoot.
    response = client.get("/v1/config", headers={"Host": "totally-not-localhost.example"})
    assert response.status_code == 403
    assert response.json()["errorCode"] == "forbidden_host"


def test_simple_request_content_type_does_not_bypass_the_guard(client) -> None:
    # MEASURED before the guard: 200. text/plain avoids a CORS preflight, so
    # "the browser will preflight it" was never a defence.
    response = client.post(
        "/v1/queue:clearCompleted",
        headers={"Origin": "https://evil.example", "Content-Type": "text/plain"},
    )
    assert response.status_code == 403


def test_cross_site_fetch_metadata_is_refused(client) -> None:
    response = client.post("/v1/queue:clearAll", headers={"Sec-Fetch-Site": "cross-site"})
    assert response.status_code == 403
    assert response.json()["errorCode"] == "cross_origin_denied"


# --- legitimate callers still pass -------------------------------------------


def test_the_default_test_client_request_passes(client) -> None:
    assert client.get("/v1/health").status_code == 200


@pytest.mark.parametrize("host", ["127.0.0.1", "127.0.0.1:47821", "localhost:8000", "[::1]:47821"])
def test_loopback_hosts_are_accepted(client, host: str) -> None:
    assert client.get("/v1/health", headers={"Host": host}).status_code == 200


@pytest.mark.parametrize("origin", ["http://127.0.0.1:5173", "http://localhost:5173", "null"])
def test_same_machine_and_opaque_origins_are_accepted(client, origin: str) -> None:
    # http://localhost:5173 is the Vite dev server; "null" is a file:// or
    # sandboxed document, which is not a cross-site attacker origin.
    assert client.get("/v1/health", headers={"Origin": origin}).status_code == 200


@pytest.mark.parametrize("site", ["same-origin", "same-site", "none"])
def test_first_party_fetch_metadata_is_accepted(client, site: str) -> None:
    assert client.get("/v1/health", headers={"Sec-Fetch-Site": site}).status_code == 200


def test_a_programmatic_caller_sending_neither_header_passes(client) -> None:
    # The Agent-facing Skill and curl send no Origin and no Sec-Fetch-Site.
    # This is why the guard is header validation rather than a shared token:
    # it costs the legitimate programmatic consumer nothing.
    response = client.post("/v1/queue", json={"text": IG})
    assert response.status_code == 201


# --- the policy as a pure function -------------------------------------------


def test_check_request_allows_an_empty_header_set() -> None:
    assert check_request({}) is None


def test_check_request_denies_a_foreign_host() -> None:
    denial = check_request({"host": "evil.example"})
    assert denial is not None and denial.status_code == 403


def test_check_request_denies_a_foreign_origin() -> None:
    assert check_request({"origin": "https://evil.example"}) is not None


def test_check_request_is_case_insensitive_on_fetch_site() -> None:
    assert check_request({"sec-fetch-site": "CROSS-SITE"}) is not None
    assert check_request({"sec-fetch-site": "Same-Origin"}) is None


HOSTNAME_CASES = [
    pytest.param("127.0.0.1", "127.0.0.1", id="bare-ipv4"),
    pytest.param("127.0.0.1:47821", "127.0.0.1", id="ipv4-with-port"),
    pytest.param("LOCALHOST", "localhost", id="uppercase"),
    pytest.param("[::1]", "[::1]", id="ipv6-literal"),
    pytest.param("[::1]:47821", "[::1]", id="ipv6-literal-with-port"),
    pytest.param("[bad-ipv6", "[bad-ipv6", id="unterminated-bracket"),
    pytest.param("http://127.0.0.1:5173", "127.0.0.1", id="origin-url"),
    pytest.param("https://evil.example", "evil.example", id="origin-url-foreign"),
    pytest.param("  localhost  ", "localhost", id="whitespace-trimmed"),
]


@pytest.mark.parametrize("raw, expected", HOSTNAME_CASES)
def test_hostname_extraction(raw: str, expected: str) -> None:
    assert _hostname_of(raw) == expected


def test_every_loopback_spelling_is_recognized() -> None:
    assert all(_hostname_of(h) in LOOPBACK_HOSTS for h in LOOPBACK_HOSTS)


def test_guard_error_codes_are_in_the_status_table() -> None:
    assert ERROR_STATUS["forbidden_host"] == 403
    assert ERROR_STATUS["cross_origin_denied"] == 403

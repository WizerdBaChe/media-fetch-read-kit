"""NO_PROXY entries httpx cannot parse (encode/httpx#2659).

httpx refuses to build ANY client when NO_PROXY holds a bracketed IPv6 such
as `[::1]`; before `download.new_http_client` the fetch died on a bare
`InvalidURL: Invalid port: ':1]'`. Each test pairs the bad environment with
a control that must still build a client, so a fix that merely swallows the
error (or a check that always fires) fails one side.
"""

from __future__ import annotations

import httpx
import pytest

from mfp import download, errors
from mfp.adapters import bilibili_api
from mfp.toolchain import _Fetcher

BAD = "localhost,[::1]"
GOOD = "localhost,127.0.0.1"


@pytest.fixture(autouse=True)
def _clean_proxy_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("NO_PROXY", "no_proxy", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY",
                 "http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.delenv(name, raising=False)


def test_httpx_itself_still_refuses_the_entry(monkeypatch: pytest.MonkeyPatch) -> None:
    """Positive control on the premise: if httpx ever accepts `[::1]`, the
    named error below stops being reachable and this file should be revisited."""
    monkeypatch.setenv("NO_PROXY", BAD)
    with pytest.raises(httpx.InvalidURL):
        httpx.Client()


@pytest.mark.parametrize(
    "build",
    [
        pytest.param(lambda: download.build_client(), id="download.build_client"),
        pytest.param(lambda: _Fetcher(), id="toolchain._Fetcher"),
    ],
)
def test_bad_no_proxy_is_named(monkeypatch: pytest.MonkeyPatch, build) -> None:
    monkeypatch.setenv("NO_PROXY", BAD)
    with pytest.raises(errors.ProxyEnvInvalid) as info:
        build()
    assert info.value.context["entries"] == ["[::1]"]
    assert "NO_PROXY" in str(info.value)
    assert info.value.exit_code == 6


@pytest.mark.parametrize(
    "build",
    [
        pytest.param(lambda: download.build_client(), id="download.build_client"),
        pytest.param(lambda: _Fetcher(), id="toolchain._Fetcher"),
    ],
)
def test_parsable_no_proxy_builds(monkeypatch: pytest.MonkeyPatch, build) -> None:
    monkeypatch.setenv("NO_PROXY", GOOD)
    obj = build()
    client = obj if isinstance(obj, httpx.Client) else obj._client
    client.close()


def test_lowercase_variable_is_read(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("no_proxy", BAD)
    with pytest.raises(errors.ProxyEnvInvalid):
        download.build_client()


def test_bilibili_fallback_names_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NO_PROXY", BAD)
    with pytest.raises(errors.ProxyEnvInvalid):
        bilibili_api.fetch_payload("https://www.bilibili.com/video/BV1DemoZ8eH4")


@pytest.mark.parametrize("entry", ["::1", "127.0.0.1", "localhost", ".example.com"])
def test_parsable_entry_is_not_blamed_for_a_broken_proxy(
    monkeypatch: pytest.MonkeyPatch, entry: str
) -> None:
    """Known-false side of the attribution: httpx keys a bare `::1` as
    `all://[::1]` (valid). A re-spelled `all://*::1` failed to parse and
    blamed it for an unrelated HTTP_PROXY fault (review 2026-12-11). The
    raw InvalidURL must stand."""
    monkeypatch.setenv("NO_PROXY", f"localhost,{entry}")
    monkeypatch.setenv("HTTP_PROXY", "http://proxy:abc")
    with pytest.raises(httpx.InvalidURL) as info:
        download.build_client()
    assert not isinstance(info.value, errors.ProxyEnvInvalid)


@pytest.mark.parametrize("bad", ["[::1]", "fd00::/8"])
def test_bad_entry_is_still_named_beside_a_broken_proxy(
    monkeypatch: pytest.MonkeyPatch, bad: str
) -> None:
    """An IPv6 CIDR is refused by httpx itself (its key `all://[fd00::/8]`
    fails `URLPattern`), so naming it is correct, not a misattribution.
    httpx raises the PROXY's error first, so the message must name the
    proxy too rather than pass its text off as the NO_PROXY explanation,
    and the entry is shown as typed, not in httpx's bracketed key form."""
    monkeypatch.setenv("NO_PROXY", f"::1,{bad}")
    monkeypatch.setenv("HTTP_PROXY", "http://proxy:abc")
    with pytest.raises(errors.ProxyEnvInvalid) as info:
        download.build_client()
    assert info.value.context["entries"] == [bad]
    assert info.value.context["proxies"] == ["HTTP_PROXY"]
    assert "HTTP_PROXY" in str(info.value)


def test_proxy_named_only_when_broken(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NO_PROXY", BAD)
    monkeypatch.setenv("HTTP_PROXY", "http://proxy.example:8080")
    with pytest.raises(errors.ProxyEnvInvalid) as info:
        download.build_client()
    assert info.value.context["proxies"] == []
    assert "HTTP_PROXY" not in str(info.value)


def test_cdp_http_get_names_it(monkeypatch: pytest.MonkeyPatch) -> None:
    """`cdp.http_get` used `httpx.get`, whose throwaway client escaped the
    helper and its `HTTPError` handler alike."""
    from mfp.adapters.instagram import cdp

    monkeypatch.setenv("NO_PROXY", BAD)
    with pytest.raises(errors.ProxyEnvInvalid):
        cdp.http_get("http://127.0.0.1:9/json/version")


def test_other_invalid_url_is_not_blamed_on_no_proxy(monkeypatch: pytest.MonkeyPatch) -> None:
    """A malformed client argument with a clean NO_PROXY stays a raw InvalidURL."""
    monkeypatch.setenv("NO_PROXY", GOOD)
    with pytest.raises(httpx.InvalidURL) as info:
        download.new_http_client(base_url="http://host:notaport")
    assert not isinstance(info.value, errors.ProxyEnvInvalid)

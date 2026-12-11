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


@pytest.mark.parametrize("var", ["HTTPS_PROXY", "ALL_PROXY"])
def test_each_broken_proxy_variable_is_named(monkeypatch: pytest.MonkeyPatch, var: str) -> None:
    monkeypatch.setenv("NO_PROXY", BAD)
    monkeypatch.setenv(var, "http://proxy:abc")
    with pytest.raises(errors.ProxyEnvInvalid) as info:
        download.build_client()
    assert info.value.context["proxies"] == [var]


@pytest.mark.parametrize(
    ("os_name", "proxy_shown", "no_shown"),
    [("posix", "http_proxy", "no_proxy"), ("nt", "HTTP_PROXY", "NO_PROXY")],
)
def test_the_spelling_the_user_set_is_named(
    monkeypatch: pytest.MonkeyPatch, os_name: str, proxy_shown: str, no_shown: str
) -> None:
    """urllib reads the lowercase name first; on a case-sensitive system the
    message must send the user to the variable that decides, and Windows
    (case-insensitive) keeps the conventional upper-case name (review
    2026-12-11: lowercase `http_proxy` was reported as `HTTP_PROXY`)."""
    monkeypatch.setenv("no_proxy", BAD)
    monkeypatch.setenv("http_proxy", "http://proxy:abc")
    monkeypatch.setattr(download, "_ENV_CASE_INSENSITIVE", os_name == "nt")
    monkeypatch.setattr(download, "_environ", {"no_proxy": BAD, "http_proxy": "http://proxy:abc"})
    with pytest.raises(errors.ProxyEnvInvalid) as info:
        download.build_client()
    assert info.value.context["proxies"] == [proxy_shown]
    assert f"環境變數 {no_shown} " in str(info.value)


@pytest.mark.parametrize(
    ("environ", "shown"),
    [
        ({"HTTP_PROXY": "x"}, "HTTP_PROXY"),          # only upper-case set
        ({"http_proxy": "x", "HTTP_PROXY": "y"}, "http_proxy"),  # urllib: lowercase wins
        ({"http_proxy": "", "HTTP_PROXY": "y"}, "HTTP_PROXY"),   # empty lowercase is not set
        ({"Http_Proxy": "x"}, "Http_Proxy"),          # urllib lower-cases every name
        ({}, "HTTP_PROXY"),                           # registry or nothing: conventional name
    ],
)
def test_env_name_on_a_case_sensitive_system(
    monkeypatch: pytest.MonkeyPatch, environ: dict[str, str], shown: str
) -> None:
    monkeypatch.setattr(download, "_ENV_CASE_INSENSITIVE", False)
    monkeypatch.setattr(download, "_environ", environ)
    assert download._env_name("http_proxy") == shown


def test_a_changed_httpx_internal_api_claims_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    """The probe leans on private httpx names; if their shape changes, the
    raw InvalidURL must stand instead of an unrelated traceback."""
    import httpx._utils as hu

    def broken() -> dict[str, str | None]:
        raise TypeError("shape changed")

    monkeypatch.setattr(hu, "get_environment_proxies", broken)
    monkeypatch.setenv("NO_PROXY", BAD)
    with pytest.raises(httpx.InvalidURL) as info:
        download.build_client()
    assert not isinstance(info.value, errors.ProxyEnvInvalid)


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

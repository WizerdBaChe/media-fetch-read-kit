"""`mfp analyzed --cases`: case-library lookup (D-169).

Evidence rung 0/1: example tests plus an enumerated variant table for
`url_key`. Not rung 2 -- Hypothesis is not installed in this project's venv,
so "every spelling of an address keys the same" is claimed only for the rows
below.

The known-true case is a frozen copy of the URL-bearing fields of the real
miss: look-mode-lab case K02 (`sprite-stacking`), which was analysed a second
time on 2026-12-07 because `analyzed` could not see case libraries. Only the
fields the lookup reads are copied; titles and notes text are not.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mfp import caselib, cli
from mfp.config import AppConfig, save_config

K02_REPO = "https://github.com/demo-owner-f/demo-repo-f"


@pytest.fixture(autouse=True)
def _isolated_config(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    yield


def _library(root: Path, cases: dict[str, dict]) -> Path:
    for folder, body in cases.items():
        (root / folder).mkdir(parents=True)
        (root / folder / "case.json").write_text(
            json.dumps(body, ensure_ascii=False), encoding="utf-8"
        )
    return root


def look_mode_lab(tmp_path: Path) -> Path:
    """Two cases: K02 as it really is, and an unrelated neighbour."""
    return _library(tmp_path / "look-mode-lab" / "cases", {
        "K02-sprite-stacking-skill": {
            "id": "K02",
            "source_url": K02_REPO,
            "related": ["D:/elsewhere/papercraft-borrow.md"],
            "notes": "2026-12-07 re-read (gh api HEAD 9cdad39).",
        },
        "K05-unrelated": {
            "id": "K05",
            "source_url": "https://www.instagram.com/reel/DemoUnrel01/",
            "notes": "see https://github.com/someone/other-repo。",
        },
    })


# --- url_key ---------------------------------------------------------------

SAME = [
    # (as written in a case, as pasted by somebody else)
    (K02_REPO, "http://www.github.com/demo-owner-f/demo-repo-f/"),
    (K02_REPO, "https://github.com/demo-owner-f/demo-repo-f.git"),
    (K02_REPO, "https://github.com/Demo-Owner-F/Demo-Repo-F"),
    (K02_REPO, "https://github.com/demo-owner-f/demo-repo-f/tree/main/tools"),
    (K02_REPO, "https://github.com/demo-owner-f/demo-repo-f/blob/main/README.md#lessons"),
    (K02_REPO, "https://github.com/demo-owner-f/demo-repo-f?tab=readme-ov-file"),
    ("https://www.instagram.com/reel/DemoPostT19/",
     "https://instagram.com/p/DemoPostT19?igsh=ZGVtbw"),
    ("https://www.instagram.com/reel/DemoPostT19/",
     "https://www.instagram.com/someuser/reel/DemoPostT19/"),
    ("https://www.youtube.com/watch?v=abc123XYZ_-",
     "https://youtu.be/abc123XYZ_-?si=tracking"),
    ("https://x.com/someone/status/1234567890",
     "https://twitter.com/someone/status/1234567890?s=20"),
    ("https://www.bilibili.com/video/BV1DemoY6eG3/",
     "https://m.bilibili.com/video/BV1DemoY6eG3?spm_id_from=333.1007"),
    ("https://huggingface.co/org/model-name",
     "https://huggingface.co/org/model-name/tree/main"),
    ("https://huggingface.co/datasets/org/set",
     "https://huggingface.co/datasets/org/set/blob/main/README.md"),
    ("https://docs.example.org/guide/start",
     "http://www.docs.example.org/guide/start/?utm_source=threads#install"),
    ("https://example.org/a?b=2&a=1", "https://example.org/a?a=1&b=2"),
    ("https://www.threads.com/", "https://www.threads.com/ (see oneshot-lab notes)"),
]

DIFFERENT = [
    (K02_REPO, "https://github.com/demo-owner-f/demo-repo-f-viewer"),
    (K02_REPO, "https://github.com/someone/sprite-stacking"),
    # A hash route is a page on a single-page site (two real web cases).
    ("https://thebrowser.com/", "https://thebrowser.com/#/portal/signup"),
    # Outside GitHub repositories, path case is not assumed to be ignored.
    ("https://docs.example.org/Guide", "https://docs.example.org/guide"),
    ("https://huggingface.co/Org/Model", "https://huggingface.co/org/model"),
    # A query that is not tracking is part of the address.
    ("https://example.org/page?id=1", "https://example.org/page?id=2"),
    ("https://www.youtube.com/watch?v=aaa", "https://www.youtube.com/watch?v=bbb"),
]


@pytest.mark.parametrize(("written", "pasted"), SAME)
def test_variants_of_one_address_share_a_key(written: str, pasted: str) -> None:
    assert caselib.url_key(written) is not None
    assert caselib.url_key(written) == caselib.url_key(pasted)


@pytest.mark.parametrize(("left", "right"), DIFFERENT)
def test_different_addresses_keep_different_keys(left: str, right: str) -> None:
    assert caselib.url_key(left) != caselib.url_key(right)


@pytest.mark.parametrize(
    "text", ["", "   ", "D:/WORK/some-folder", "not a url", "ftp://host.org/x",
             "https://localhost/x", "https://host.org:notaport/x"]
)
def test_what_is_not_a_web_url_has_no_key(text: str) -> None:
    assert caselib.url_key(text) is None


def test_a_url_in_cjk_prose_stops_at_the_full_stop() -> None:
    assert caselib.urls_in("見 https://github.com/a/b。另見（https://x.org/y）") == [
        "https://github.com/a/b", "https://x.org/y",
    ]


# --- scan ------------------------------------------------------------------


def test_k02_is_found_from_its_repo_url(tmp_path) -> None:
    """Known-true: the real miss of 2026-12-07."""
    root = look_mode_lab(tmp_path)

    hits, _ = caselib.scan([str(root)], ["https://github.com/demo-owner-f/demo-repo-f.git"])

    assert [(h.case_id, h.field) for h in hits] == [("K02", ".source_url")]
    assert hits[0].path.endswith("K02-sprite-stacking-skill\\case.json") or hits[0].path.endswith(
        "K02-sprite-stacking-skill/case.json"
    )


def test_an_unrelated_url_finds_nothing(tmp_path) -> None:
    """Known-false: a URL no case names."""
    root = look_mode_lab(tmp_path)

    hits, reports = caselib.scan([str(root)], ["https://github.com/unrelated/project"])

    assert hits == []
    assert reports[0].case_files == 2  # it did read both, so the empty list means something


def test_a_url_named_only_in_notes_is_found(tmp_path) -> None:
    root = look_mode_lab(tmp_path)

    hits, _ = caselib.scan([str(root)], ["https://github.com/someone/other-repo"])

    assert [(h.case_id, h.field) for h in hits] == [("K05", ".notes")]


def test_the_variant_table_needs_the_normaliser(tmp_path, monkeypatch) -> None:
    """Positive control for `url_key`, run in the same invocation as the real
    check: with keys compared as raw strings, a pasted variant of K02's URL
    must MISS. Asserted value: number of hits, 1 with the normaliser and 0
    without it."""
    root = look_mode_lab(tmp_path)
    variant = "http://www.github.com/Demo-Owner-F/demo-repo-f.git"

    real, _ = caselib.scan([str(root)], [variant])
    monkeypatch.setattr(caselib, "url_key", lambda url: url.strip() or None)
    raw, _ = caselib.scan([str(root)], [variant])

    assert (len(real), len(raw)) == (1, 0)


def test_a_hit_carries_routing_and_never_content(tmp_path) -> None:
    """Ruling R2 / INV-P6, applied to cases: no title, notes or tags."""
    root = look_mode_lab(tmp_path)

    hits, _ = caselib.scan([str(root)], [K02_REPO])

    assert set(hits[0].as_row()) == {"library", "caseId", "path", "field", "matched", "query"}
    assert "re-read" not in json.dumps(hits[0].as_row())


def test_a_missing_library_and_a_broken_case_are_reported(tmp_path) -> None:
    """「沒有命中」 and 「問不到」 are different answers."""
    root = look_mode_lab(tmp_path)
    (root / "K99-broken").mkdir()
    (root / "K99-broken" / "case.json").write_text("{not json", encoding="utf-8")

    _, reports = caselib.scan([str(root), str(tmp_path / "gone")], [K02_REPO])

    assert [(r.exists, r.case_files, len(r.unreadable)) for r in reports] == [
        (True, 2, 1), (False, 0, 0),
    ]


def test_a_case_without_an_id_is_named_by_its_folder(tmp_path) -> None:
    root = _library(tmp_path / "lib", {"C07-no-id": {"source_url": K02_REPO}})

    hits, _ = caselib.scan([str(root)], [K02_REPO])

    assert [h.case_id for h in hits] == ["C07-no-id"]


# --- the CLI ---------------------------------------------------------------


def _analyzed(argv: list[str], capsys) -> tuple[int, str, str]:
    code = cli.main(["analyzed", *argv])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_cli_cases_json_is_an_object_with_runs_cases_and_libraries(tmp_path, capsys) -> None:
    root = look_mode_lab(tmp_path)

    code, out, _ = _analyzed(
        ["https://www.threads.com/@x/post/ABC", "--link", K02_REPO + ".git",
         "--case-root", str(root), "--out", str(tmp_path / "out"), "--json"],
        capsys,
    )
    payload = json.loads(out)

    assert code == 0
    assert set(payload) == {"runs", "cases", "libraries"}
    assert [c["caseId"] for c in payload["cases"]] == ["K02"]
    assert payload["libraries"][0]["caseFiles"] == 2


def test_cli_without_cases_still_prints_a_list(tmp_path, capsys) -> None:
    """The contract `pb.py` reads (`analyzed --json` is a LIST) is unchanged
    when the new options are not given (user ruling 2026-12-07)."""
    code, out, _ = _analyzed(
        [K02_REPO, "--out", str(tmp_path / "out"), "--json"], capsys
    )

    assert code == 0
    assert json.loads(out) == []


def test_cli_reads_case_libraries_from_the_config(tmp_path, capsys) -> None:
    root = look_mode_lab(tmp_path)
    save_config(AppConfig(case_libraries=[str(root)]))

    code, out, _ = _analyzed(
        [K02_REPO, "--cases", "--out", str(tmp_path / "out")], capsys
    )

    assert code == 0
    assert out.splitlines()[-1].startswith("case K02\t")


def test_cli_refuses_when_no_library_is_configured(tmp_path, capsys) -> None:
    code, out, err = _analyzed(
        [K02_REPO, "--cases", "--out", str(tmp_path / "out")], capsys
    )

    assert code == 2
    assert out == ""
    assert "caseLibraries" in err


def test_cli_refuses_when_there_is_no_url_to_look_up(tmp_path, capsys) -> None:
    root = look_mode_lab(tmp_path)

    code, _, err = _analyzed(
        [str(tmp_path / "local.mp4"), "--case-root", str(root),
         "--out", str(tmp_path / "out")],
        capsys,
    )

    assert code == 2
    assert "--link" in err


def test_cli_says_which_library_it_could_not_read(tmp_path, capsys) -> None:
    code, _, err = _analyzed(
        [K02_REPO, "--case-root", str(tmp_path / "gone"), "--out", str(tmp_path / "out")],
        capsys,
    )

    assert code == 0
    assert "case library not found" in err

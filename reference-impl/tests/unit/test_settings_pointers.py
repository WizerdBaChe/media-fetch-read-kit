"""Every 「設定 → X」 in the product names a category that exists.

UX walkthrough 2026-09-07, F3. Seven sentences sent people to 「設定 → 相依
工具」 and 「設定 → 語音辨識」. Neither is a category: the panel offers 一般,
語音辨識與翻譯, 校正詞庫, 紀錄 and 診斷, and the tools panel those sentences
meant lives under 診斷. The worst of them was `blocked.ts` -- the ONLY recovery
instruction a person gets when a link is refused for a stale yt-dlp, pointing
at a place they cannot find.

This is a property of the assets rather than a reminder to whoever edits them:
a pointer is only useful if its destination exists, and nothing about the
category list makes a stale pointer fail to compile. The check reads both
languages because the pointers are in both -- a server route can write one
of these sentences itself, same as a CLI handler can.

Only the FIRST segment is checked. 「設定 → 診斷 → 需要的程式」 names a
category and then a heading inside it, and headings are not enumerated
anywhere this test could read them; the categories are, in one place.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

SETTINGS_PANEL = ROOT / "gui" / "src" / "widgets" / "settings-panel" / "ui" / "SettingsPanel.tsx"

#: Where product text lives. Tests are excluded deliberately: this file
#: itself has to hold a wrong pointer as its negative control, and a scan
#: that read its own control would fail on it.
SEARCH_ROOTS = (
    ROOT / "src" / "mfp",
    ROOT / "gui" / "src",
    ROOT / "electron" / "src",
    ROOT / "skill",
)

SUFFIXES = {".py", ".ts", ".tsx", ".md"}

#: The QUOTED form, which is the one the product shows a reader:
#: 「設定 → 診斷」. The closing 」 is what makes this a pointer rather than
#: prose -- a code comment saying "設定 → 診斷 holds the same panel" is a
#: sentence about the app, not an instruction inside it, and a check that
#: could not tell them apart would have to be loosened until it saw nothing.
#: Stated here because a gate must say what it cannot see.
POINTER = re.compile(r"「設定\s*→\s*([^」\n]+)」")


def category_labels() -> set[str]:
    """The labels the settings panel actually renders.

    Read out of the renderer's source, the way `test_wire_enums.py` reads a
    switch: the panel is TypeScript and this is Python, and a hand-copied
    list here would be a third place for the truth to drift to.
    """
    text = SETTINGS_PANEL.read_text(encoding="utf-8")
    block = text.split("const CATEGORIES")[1].split("] as const")[0]
    return set(re.findall(r'label: "([^"]+)"', block))


def pointers() -> list[tuple[Path, str]]:
    """`(file, category named)` for every 「設定 → X」 in the product."""
    found: list[tuple[Path, str]] = []
    for root in SEARCH_ROOTS:
        if not root.is_dir():
            continue
        for path in root.rglob("*"):
            if path.suffix not in SUFFIXES or ".test." in path.name:
                continue
            for match in POINTER.finditer(path.read_text(encoding="utf-8")):
                # First segment only: 「設定 → 診斷 → 需要的程式」 names a
                # category and then a heading inside it.
                named = match.group(1).split("→")[0]
                found.append((path.relative_to(ROOT), named.strip()))
    return found


class TestTheInstrument:
    """Checked before the reading. Every assertion below is a set membership
    test, and a scan that matched nothing would pass all of them (P-4)."""

    def test_the_category_list_is_where_we_think_it_is(self) -> None:
        assert SETTINGS_PANEL.is_file(), f"missing {SETTINGS_PANEL}"
        labels = category_labels()
        # Three since 2026-09-16: 語音辨識與翻譯 and 詞彙表 left with the
        # transcript family (D-162). A floor, not an exact count.
        assert len(labels) >= 3, labels
        assert "一般" in labels and "診斷" in labels

    def test_the_scan_finds_the_pointers_that_are_there(self) -> None:
        found = pointers()
        # 7 on 2026-09-16, after the transcript family's pointers were removed.
        assert len(found) >= 7, f"the scan found only {len(found)} pointers"
        assert {path.suffix for path, _ in found} >= {".ts"}, (
            "the renderer's pointers are invisible to this scan"
        )

    def test_a_python_pointer_is_visible_to_the_scan(self, tmp_path, monkeypatch) -> None:
        """Known-true positive for the Python side.

        Until 2026-09-16 real product files proved the scan reads `.py`; every
        Python pointer left with the transcript/ASR routes (D-162), so a
        planted file proves it instead. Without this, a scan that stopped
        reading Python would pass over the server's future sentences unseen.
        """
        import sys

        src = tmp_path / "src"
        src.mkdir()
        (src / "handler.py").write_text('MSG = "先到「設定 → 診斷」看"\n', encoding="utf-8")
        module = sys.modules[__name__]
        monkeypatch.setattr(module, "ROOT", tmp_path)
        monkeypatch.setattr(module, "SEARCH_ROOTS", (src,))

        assert pointers() == [(Path("src/handler.py"), "診斷")]

    def test_a_wrong_pointer_is_actually_caught(self) -> None:
        """The known-true positive: the exact string this finding was about.

        Without it, a regex that stopped matching would leave every test in
        this file passing over an empty list.
        """
        named = POINTER.findall("先到「設定 → 相依工具」確認 yt-dlp 版本")
        assert named == ["相依工具"]  # the exact sentence F3 was measured on
        assert "相依工具" not in category_labels()


def test_every_pointer_names_a_category_that_exists() -> None:
    labels = category_labels()
    wrong = sorted({(str(path), named) for path, named in pointers() if named not in labels})
    assert wrong == [], (
        "these send the reader to a settings category that does not exist "
        f"(the real ones are {sorted(labels)}): {wrong}"
    )


@pytest.mark.parametrize("stale", ["相依工具", "語音辨識」"])
def test_the_two_names_this_finding_was_about_are_gone(stale: str) -> None:
    """Named on purpose rather than left to the general rule above.

    「語音辨識」 is a PREFIX of the real category 「語音辨識與翻譯」, so it is
    the one wrong pointer the general check could not have caught if the
    labels were ever compared loosely -- and it is what three of the seven
    sentences said.
    """
    hits = [str(path) for path, named in pointers() if (named + "」").startswith(stale)]
    assert hits == [], f"「設定 → {stale.rstrip('」')}」 is back in: {hits}"

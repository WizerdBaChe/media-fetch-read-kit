"""Table-driven tests for `mfp.naming` (PSM Batch 1 core §8, §11).

Covers every hostile case named in §11: `../`, `CON.jpg`, control
characters, 300-char alt text, CJK, emoji, trailing dot/space, and
empty-after-sanitise -- plus the containment check and the 240-char
path-length hash fallback.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from mfp.errors import PathEscape, PathTooLong
from mfp.naming import (
    _ensure_within_root,
    _sanitize_filename,
    info_filename,
    manifest_filename,
    media_filename,
    path_degradation,
    resolve_output_path,
    sanitize_component,
)


# --- media_filename() (PSM Batch 2 §10) --------------------------------------

MEDIA_FILENAME_CASES = [
    pytest.param("DemoPostA01", 0, "jpg", None, "DemoPostA01_00.jpg", id="image-first"),
    pytest.param("DemoPostA01", 12, "jpg", None, "DemoPostA01_12.jpg", id="image-two-digit"),
    pytest.param("DemoPostA01", 3, "jpg", None, "DemoPostA01_03.jpg", id="image-zero-padded"),
    pytest.param("DemoPostJ09", 0, "mp4", 1080, "DemoPostJ09_00_1080p.mp4", id="video-1080"),
    pytest.param("DemoPostJ09", 0, "mp4", 720, "DemoPostJ09_00_720p.mp4", id="video-720"),
    pytest.param("DemoPostJ09", 0, "mp4", None, "DemoPostJ09_00.mp4", id="video-height-unknown"),
    pytest.param("DemoPostJ09", 0, "mp4", 0, "DemoPostJ09_00.mp4", id="video-height-zero"),
    pytest.param("x", 0, "exe", None, "x_00.bin", id="extension-allowlist-still-applies"),
    # "../etc": separators are stripped first (step 1), then the leading
    # dots (step 3), leaving "etc" -- no traversal sequence survives.
    pytest.param("../etc", 0, "jpg", None, "etc_00.jpg", id="hostile-post-id-sanitized"),
    pytest.param("CON", 0, "jpg", None, "_CON_00.jpg", id="reserved-device-name-prefixed"),
]


@pytest.mark.parametrize("post_id, index, ext, rung, expected", MEDIA_FILENAME_CASES)
def test_media_filename(post_id, index, ext, rung, expected) -> None:
    assert media_filename(post_id, index, ext, rung=rung) == expected


def test_media_filename_never_emits_a_none_or_zero_height_suffix() -> None:
    for rung in (None, 0):
        assert "p." not in media_filename("ABC", 0, "mp4", rung=rung).replace(".mp4", "")


def test_media_filename_caps_a_pathological_post_id() -> None:
    name = media_filename("Z" * 200, 0, "jpg")
    assert name.startswith("Z" * 32 + "_00")
    assert len(name.split("_")[0]) == 32


def test_media_filename_falls_back_when_the_post_id_sanitizes_to_nothing() -> None:
    assert media_filename("///", 0, "jpg") == "file_00.jpg"


def test_different_quality_rungs_produce_distinct_files() -> None:
    # The whole point of the height suffix: re-fetching at a higher rung must
    # not overwrite the copy already on disk.
    assert media_filename("ABC", 0, "mp4", rung=720) != media_filename(
        "ABC", 0, "mp4", rung=1080
    )


def test_sidecar_filenames_are_fixed() -> None:
    assert manifest_filename() == "manifest.json"
    assert info_filename() == "_info.txt"

# --- sanitize_component() ---------------------------------------------------

SANITIZE_CASES = [
    pytest.param("../../../etc/passwd", "x", "etcpasswd", id="path-traversal-unix-style"),
    pytest.param("..\\..\\windows\\system32", "x", "windowssystem32", id="path-traversal-windows-style"),
    pytest.param("/absolute/path", "x", "absolutepath", id="leading-slash"),
    pytest.param("CON.jpg", "x", "_CON.jpg", id="reserved-name-with-extension"),
    pytest.param("CON", "x", "_CON", id="reserved-name-bare"),
    pytest.param("con", "x", "_con", id="reserved-name-lowercase"),
    pytest.param("Nul", "x", "_Nul", id="reserved-name-mixed-case"),
    pytest.param("COM1.txt", "x", "_COM1.txt", id="reserved-name-com1"),
    pytest.param("LPT9", "x", "_LPT9", id="reserved-name-lpt9"),
    pytest.param("COM10", "x", "COM10", id="not-reserved-com10-out-of-range"),
    pytest.param("MyCON.txt", "x", "MyCON.txt", id="reserved-substring-not-rejected"),
    pytest.param("a\x00\x01\x02b", "x", "ab", id="c0-control-chars-stripped"),
    pytest.param("a\x7fb", "x", "ab", id="del-control-char-stripped"),
    pytest.param("a\x80\x9fb", "x", "ab", id="c1-control-chars-stripped"),
    pytest.param("a" * 300, "x", "a" * 80, id="300-char-alt-text-truncated-to-80"),
    pytest.param("測試相片＿作者", "x", "測試相片_作者", id="cjk-preserved-fullwidth-underscore-mapped"),
    pytest.param("日本語のキャプション", "x", "日本語のキャプション", id="cjk-japanese-preserved"),
    pytest.param("😀🎉📸", "x", "_", id="emoji-collapsed-to-single-underscore"),
    pytest.param("caption 😀 with emoji", "x", "caption _ with emoji", id="emoji-inline-collapsed"),
    pytest.param("trailing dot.", "x", "trailing dot", id="trailing-dot-stripped"),
    pytest.param("trailing space ", "x", "trailing space", id="trailing-space-stripped"),
    pytest.param(" .leading dot and space", "x", "leading dot and space", id="leading-dot-space-stripped"),
    pytest.param("...", "fallback-used", "fallback-used", id="all-dots-empty-after-sanitize"),
    pytest.param("   ", "fallback-used", "fallback-used", id="all-spaces-empty-after-sanitize"),
    pytest.param("", "fallback-used", "fallback-used", id="empty-string-input"),
    pytest.param(None, "fallback-used", "fallback-used", id="none-input"),
    pytest.param("///\\\\\\", "fallback-used", "fallback-used", id="only-separators-empty-after-sanitize"),
    pytest.param("a___b   c", "x", "a_b c", id="collapse-runs-of-underscore-and-space"),
    pytest.param("normal-file_name (v2)[final].jpg", "x", "normal-file_name (v2)[final].jpg", id="allowed-punctuation-preserved"),
    pytest.param("café résumé", "x", "café résumé", id="accented-latin-preserved"),
    pytest.param("100% done!", "x", "100_ done_", id="percent-and-bang-replaced"),
]


@pytest.mark.parametrize("raw, fallback, expected", SANITIZE_CASES)
def test_sanitize_component_table(raw: str | None, fallback: str, expected: str) -> None:
    assert sanitize_component(raw, fallback=fallback) == expected


def test_sanitize_component_allowed_punctuation_exact() -> None:
    # Exercise the full allowlisted punctuation set explicitly, independent
    # of the table above's escaping quirks.
    assert sanitize_component("a-b_c.d(e)f[g]", fallback="x") == "a-b_c.d(e)f[g]"


def test_sanitize_component_max_length_is_80() -> None:
    result = sanitize_component("x" * 500, fallback="fallback")
    assert len(result) == 80


def test_sanitize_component_reserved_name_check_is_case_insensitive_for_all_names() -> None:
    for name in ("CON", "PRN", "AUX", "NUL", "COM1", "COM9", "LPT1", "LPT9"):
        assert sanitize_component(name.lower(), fallback="x") == f"_{name.lower()}"
        assert sanitize_component(name.upper(), fallback="x") == f"_{name.upper()}"


def test_sanitize_component_does_not_reject_non_device_names() -> None:
    assert sanitize_component("COM0", fallback="x") == "COM0"
    assert sanitize_component("LPT0", fallback="x") == "LPT0"
    assert sanitize_component("CONTROL", fallback="x") == "CONTROL"


# --- step 5b: re-strip after truncation --------------------------------------


def test_sanitize_component_strips_dot_exposed_exactly_at_truncation_boundary() -> None:
    # 85 chars: 79 'a's + '.' + 5 'b's. Step 3 does not touch the '.' (it is
    # not at the true leading/trailing edge of the 85-char string -- the
    # 'b's are). Step 5 truncates to the first 80 chars, which is exactly
    # "a"*79 + "." -- the truncated string now DOES end in '.'. Step 5b
    # must strip it.
    raw = "a" * 79 + "." + "b" * 5
    assert len(raw) == 85
    result = sanitize_component(raw, fallback="x")
    assert not result.endswith(".")
    assert not result.endswith(" ")
    assert result == "a" * 79


def test_sanitize_component_strips_space_exposed_exactly_at_truncation_boundary() -> None:
    raw = "a" * 79 + " " + "b" * 5
    assert len(raw) == 85
    result = sanitize_component(raw, fallback="x")
    assert not result.endswith(" ")
    assert not result.endswith(".")
    assert result == "a" * 79


def test_sanitize_component_truncation_reveal_cannot_produce_empty_bypassing_fallback() -> None:
    # Step 3 guarantees the pre-truncation string (if non-empty) starts and
    # ends with a non-dot/space character. Truncation only removes from the
    # tail, so that leading character always survives step 5, and step 5b's
    # strip can never reach past it to produce "". Exercise this directly
    # with a string whose only non-dot/space content is that single leading
    # anchor character, so if the invariant were violated this would be the
    # case to expose it.
    raw = "a" + "." * 79 + "b" * 10  # 90 chars; truncation keeps "a" + "."*79
    result = sanitize_component(raw, fallback="FALLBACK_SHOULD_NOT_APPEAR")
    assert result != ""
    assert result == "a"
    assert result != "FALLBACK_SHOULD_NOT_APPEAR"


def test_sanitize_component_genuinely_all_dots_still_falls_back() -> None:
    # Sanity check that step 6's fallback still fires for the case that was
    # already handled before step 5b existed (all-dots collapses to "" at
    # step 3, well before truncation is even reached).
    assert sanitize_component("." * 200, fallback="fallback-used") == "fallback-used"


# --- _sanitize_filename() ----------------------------------------------------


FILENAME_CASES = [
    pytest.param("manifest.json", "manifest.json", id="manifest-json-unchanged"),
    pytest.param("00.jpg", "00.jpg", id="normal-indexed-jpg-unchanged"),
    pytest.param("CON.jpg", "_CON.jpg", id="reserved-name-stem-sanitized"),
    pytest.param("..", "file.bin", id="dots-only-stem-falls-back-ext-falls-back"),
    pytest.param("x.exe", "x.bin", id="disallowed-extension-falls-back"),
    pytest.param("x.", "x.bin", id="empty-extension-falls-back"),
    pytest.param("x." + "e" * 200, "x.bin", id="pathological-200-char-extension-falls-back"),
    pytest.param("photo.JPG", "photo.jpg", id="mixed-case-extension-normalized-not-rejected"),
    pytest.param("photo.JPEG", "photo.jpeg", id="mixed-case-jpeg-normalized"),
    pytest.param("clip.MP4", "clip.mp4", id="mixed-case-mp4-normalized"),
    pytest.param("noext", "noext.bin", id="no-dot-at-all-falls-back-to-bin"),
    pytest.param("../../../etc/passwd.jpg", "etcpasswd.jpg", id="traversal-in-stem-neutralized"),
]


@pytest.mark.parametrize("raw, expected", FILENAME_CASES)
def test_sanitize_filename_table(raw: str, expected: str) -> None:
    assert _sanitize_filename(raw) == expected


def test_sanitize_filename_allowed_extensions_all_pass_through_lowercase() -> None:
    for ext in ("jpg", "jpeg", "png", "webp", "heic", "mp4", "m4a", "mp3", "json"):
        assert _sanitize_filename(f"item.{ext}") == f"item.{ext}"
        assert _sanitize_filename(f"item.{ext.upper()}") == f"item.{ext}"


# --- _ensure_within_root() ---------------------------------------------------


def test_ensure_within_root_accepts_path_inside_root(tmp_path) -> None:
    candidate = tmp_path / "a" / "b" / "c.jpg"
    assert _ensure_within_root(candidate, tmp_path) == candidate


def test_ensure_within_root_raises_for_actual_escape(tmp_path) -> None:
    root = tmp_path / "root"
    outside = tmp_path / "outside" / "evil.txt"
    with pytest.raises(PathEscape):
        _ensure_within_root(outside, root)


def test_ensure_within_root_accepts_root_itself() -> None:
    root = Path("D:/Media")
    assert _ensure_within_root(root, root) == root


@pytest.mark.parametrize(
    "root",
    [
        pytest.param("{tmp}", id="plain"),
        pytest.param("{tmp}/", id="trailing-separator"),
        pytest.param("{tmp_lower_drive}", id="lowercase-drive-letter"),
    ],
)
def test_ensure_within_root_accepts_equivalent_spellings_of_the_same_root(
    tmp_path, root: str
) -> None:
    # realpath() normalizes Windows drive-letter case and strips a trailing
    # separator, so all three spellings must accept the same candidate.
    tmp = str(tmp_path)
    spelled = root.format(tmp=tmp, tmp_lower_drive=tmp[0].lower() + tmp[1:])
    candidate = tmp_path / "instagram" / "alice" / "00.jpg"
    assert _ensure_within_root(candidate, Path(spelled)) == candidate


def test_ensure_within_root_accepts_a_bare_drive_as_root() -> None:
    # A drive root realpaths to "D:\\", which is already separator-
    # terminated. Appending os.sep would build the prefix "D:\\\\" and
    # reject every legitimate path under it -- a fail-closed false positive,
    # not a security hole, but it would make a drive-root outputRoot unusable.
    root = Path("D:/")
    candidate = Path("D:/instagram/alice/2026-08-12_abc123/00.jpg")
    assert _ensure_within_root(candidate, root) == candidate


def test_ensure_within_root_still_rejects_a_sibling_with_a_shared_prefix(tmp_path) -> None:
    # "…/media_evil" must not pass merely because it starts with "…/media".
    # This is what the trailing separator in the prefix is for -- the
    # drive-root fix must not weaken it.
    root = tmp_path / "media"
    sibling = tmp_path / "media_evil" / "00.jpg"
    with pytest.raises(PathEscape):
        _ensure_within_root(sibling, root)


# --- resolve_output_path() --------------------------------------------------


def test_resolve_output_path_normal_case(tmp_path) -> None:
    result = resolve_output_path(
        tmp_path,
        platform="instagram",
        author="alice",
        date="2026-08-12",
        post_id="abc123",
        filename="00.jpg",
    )
    expected = tmp_path / "instagram" / "alice" / "2026-08-12_abc123" / "00.jpg"
    assert result == expected


def test_resolve_output_path_sanitizes_untrusted_author(tmp_path) -> None:
    result = resolve_output_path(
        tmp_path,
        platform="instagram",
        author="../../../etc/passwd",
        date="2026-08-12",
        post_id="abc123",
        filename="00.jpg",
    )
    # The traversal sequence must not survive into the resolved path, and
    # the result must still land under tmp_path.
    real_root = os.path.realpath(tmp_path)
    real_result = os.path.realpath(result)
    assert real_result == real_root or real_result.startswith(real_root + os.sep)
    assert ".." not in result.parts


def test_resolve_output_path_empty_author_uses_fallback(tmp_path) -> None:
    result = resolve_output_path(
        tmp_path,
        platform="instagram",
        author=None,
        date="2026-08-12",
        post_id="abc123",
        filename="manifest.json",
    )
    assert result.parent.name == "2026-08-12_abc123"
    assert "unknown_author" in result.parts


def test_resolve_output_path_sanitizes_filename_traversal_attempt(tmp_path) -> None:
    # filename is untrusted too (its extension is remote-derived, PSM §5.4
    # TRAP-2) and is now routed through _sanitize_filename() before this
    # function ever builds a candidate path -- so a traversal sequence
    # reaching `filename` is neutralized long before the containment check
    # would need to catch it. See test_ensure_within_root_raises_for_actual_escape
    # for direct coverage of that check as a backstop.
    result = resolve_output_path(
        tmp_path,
        platform="instagram",
        author="alice",
        date="2026-08-12",
        post_id="abc123",
        filename="../../../../../../evil.exe",
    )
    real_root = os.path.realpath(tmp_path)
    real_result = os.path.realpath(result)
    assert real_result.startswith(real_root + os.sep)
    assert ".." not in result.parts
    assert result.name == "evil.bin"  # disallowed "exe" extension falls back to "bin"


def test_resolve_output_path_rejects_reserved_device_name_filename(tmp_path) -> None:
    result = resolve_output_path(
        tmp_path,
        platform="instagram",
        author="alice",
        date="2026-08-12",
        post_id="abc123",
        filename="CON.jpg",
    )
    assert result.name == "_CON.jpg"


def test_resolve_output_path_hashes_post_dir_when_full_path_exceeds_240_chars(tmp_path) -> None:
    long_author = "a" * 80
    long_post_id = "p" * 80
    result = resolve_output_path(
        tmp_path,
        platform="instagram",
        author=long_author,
        date="2026-08-12",
        post_id=long_post_id,
        filename="00.jpg",
    )
    post_dir_name = result.parent.name
    # Hash fallback is exactly 12 hex characters, not the ~91-char
    # "<date>_<sanitized-post-id>" that would otherwise appear.
    assert len(post_dir_name) == 12
    assert all(c in "0123456789abcdef" for c in post_dir_name)


# --- L0/L1 ladder and its hard stop (PSM Batch 1 §8.1, revised 2026-08-12) ---


def test_path_degradation_reports_l0_for_ordinary_inputs(tmp_path) -> None:
    assert (
        path_degradation(
            tmp_path,
            platform="instagram",
            author="demo_travel_office",
            date="2026-08-01",
            post_id="DemoPostA01",
            filename=media_filename("DemoPostA01", 0, "jpg"),
        )
        == "L0"
    )


def test_path_degradation_reports_l1_when_the_post_dir_must_be_hashed(tmp_path) -> None:
    assert (
        path_degradation(
            tmp_path,
            platform="instagram",
            author="a" * 80,
            date="2026-08-12",
            post_id="p" * 80,
            filename=media_filename("p" * 80, 0, "jpg"),
        )
        == "L1"
    )


def test_the_ruled_filename_shape_stays_at_l0_in_the_real_layout() -> None:
    # The concrete case from PSM Batch 2 §10 with the real output root: the
    # concise filename is what let rungs L2/L3 be withdrawn, so if this ever
    # degrades, that withdrawal needs revisiting.
    result = resolve_output_path(
        "D:/output/MediaGrabbed",
        platform="instagram",
        author="demo_travel_office",
        date="2026-08-01",
        post_id="DemoPostA01",
        filename=media_filename("DemoPostA01", 0, "jpg"),
    )
    assert str(result).endswith("2026-08-01_DemoPostA01\\DemoPostA01_00.jpg")
    assert len(str(result)) < 120  # comfortably under the 240 cap


def test_path_too_long_is_raised_rather_than_truncating(tmp_path) -> None:
    # A root deep enough that even the hashed post directory overflows.
    deep_root = tmp_path / ("d" * 100) / ("e" * 100)
    with pytest.raises(PathTooLong) as excinfo:
        resolve_output_path(
            deep_root,
            platform="instagram",
            author="a" * 80,
            date="2026-08-12",
            post_id="p" * 80,
            filename=media_filename("p" * 80, 0, "jpg"),
        )
    # Truncating would risk two posts resolving to the same name, and one
    # download silently overwriting another is worse than a refusal.
    assert "output root" in str(excinfo.value)


def test_resolve_output_path_stays_under_root_for_normal_inputs(tmp_path) -> None:
    result = resolve_output_path(
        tmp_path,
        platform="youtube",
        author="Some Author 名前",
        date="2026-08-12",
        post_id="demoVideo01",
        filename="manifest.json",
    )
    real_root = os.path.realpath(tmp_path)
    real_result = os.path.realpath(result)
    assert real_result.startswith(real_root + os.sep)


# --- item D: drive-letter case / trailing separator regressions -------------
# See delivery report for the investigation. os.path.realpath() normalizes
# drive-letter case and collapses trailing/doubled separators consistently
# for both `root` and `candidate` (both derived from the same `root` Path
# object), so none of these should ever raise a spurious PathEscape -- even
# though `output_root` typically does not exist on disk yet at the time
# `resolve_output_path` is called.


def test_resolve_output_path_lowercase_drive_letter_does_not_escape() -> None:
    result = resolve_output_path(
        "d:/nonexistent-mfp-regression-root",
        platform="instagram",
        author="alice",
        date="2026-08-12",
        post_id="abc123",
        filename="00.jpg",
    )
    assert "instagram" in result.parts


def test_resolve_output_path_trailing_separator_in_root_does_not_escape() -> None:
    result = resolve_output_path(
        "D:/nonexistent-mfp-regression-root/",
        platform="instagram",
        author="alice",
        date="2026-08-12",
        post_id="abc123",
        filename="00.jpg",
    )
    assert "instagram" in result.parts


def test_resolve_output_path_double_slash_in_root_does_not_escape() -> None:
    result = resolve_output_path(
        "D:/nonexistent-mfp-regression-root//sub//",
        platform="instagram",
        author="alice",
        date="2026-08-12",
        post_id="abc123",
        filename="00.jpg",
    )
    assert "instagram" in result.parts


def test_resolve_output_path_nonexistent_root_does_not_escape(tmp_path) -> None:
    # output_root frequently won't exist on disk yet (directories are
    # created lazily by the -- out of scope for this milestone --
    # download engine), so realpath must behave sanely even then.
    nonexistent_root = tmp_path / "does" / "not" / "exist" / "yet"
    result = resolve_output_path(
        nonexistent_root,
        platform="instagram",
        author="alice",
        date="2026-08-12",
        post_id="abc123",
        filename="00.jpg",
    )
    real_root = os.path.realpath(nonexistent_root)
    real_result = os.path.realpath(result)
    assert real_result.startswith(real_root + os.sep)

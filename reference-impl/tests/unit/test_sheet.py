"""`mfp sheet`: the arithmetic (no programs) and one synthetic end-to-end run.

Evidence rung: 0 (example tests) plus seeded random sweeps over the pure
functions -- Hypothesis is not installed in this venv, so the sweeps are
generated examples, not a property-based search. The end-to-end class runs
ffmpeg on clips it synthesises, with a known cut list as the positive and a
static clip as the negative, and records the asserted values of both.
"""

from __future__ import annotations

import random
import subprocess
from pathlib import Path

import pytest

from mfp import sheet
from mfp.sheet import (
    Cell, allocate_cells, attach_text, auto_cell_count, cap_text, candidate_times,
    cut_threshold, density_curve, detect_cuts, drop_hallucinations,
    effective_min_gap, fmt_time, grid_shape,
)


# ---------------------------------------------------------------------------
# Pure arithmetic
# ---------------------------------------------------------------------------
def test_fmt_time() -> None:
    assert fmt_time(0) == "00:00.0"
    assert fmt_time(75.34) == "01:15.3"
    assert fmt_time(3725) == "1:02:05.0"


def test_threshold_follows_rate_not_a_multiple() -> None:
    """Fast-cut material (high p95) must still yield cuts; the 3 x p95 rule gave zero."""
    rng = random.Random(1)
    fast = [rng.uniform(30, 50) for _ in range(300)]
    for i in range(0, 300, 10):
        fast[i] = 120.0
    thr = cut_threshold(fast, 30.0)
    assert thr <= 120.0
    cuts = detect_cuts(fast, 10.0, thr, 0.2)
    assert len(cuts) >= 20
    # the rejected rule, for the record: 3 x p95 sits above every peak
    p95 = sorted(fast)[int(0.95 * len(fast))]
    assert 3 * p95 > 120.0


def test_threshold_has_a_floor_on_static_material() -> None:
    assert cut_threshold([0.5] * 200, 20.0) == sheet.CUT_SCORE_FLOOR
    assert detect_cuts([0.5] * 200, 10.0, sheet.CUT_SCORE_FLOOR, 0.2) == []


def test_detect_cuts_suppresses_a_whip_pan_into_one_event() -> None:
    scores = [0.0] * 50
    for i, v in zip(range(20, 26), (40, 60, 90, 70, 50, 40)):
        scores[i] = v
    cuts = detect_cuts(scores, 10.0, 30.0, 1.0)
    assert [round(t, 1) for t, _ in cuts] == [2.2]


def test_min_gap_never_exceeds_the_material_grain() -> None:
    one_second_shots = [float(t) for t in range(1, 6)]
    assert effective_min_gap(one_second_shots, 0.0, 6.0) == pytest.approx(0.9)
    assert effective_min_gap([5.0, 10.0], 0.0, 15.0) == sheet.MIN_GAP_BASE


@pytest.mark.parametrize("cuts,dur,want", [(0, 10, 6), (3, 10, 6), (11, 30, 12),
                                            (40, 60, 16), (0, 600, 16), (0, 150, 15),
                                            (0, 50, 6)])
def test_auto_cell_count(cuts: int, dur: float, want: int) -> None:
    assert auto_cell_count(cuts, dur) == want


def test_cells_crowd_where_the_cutting_is() -> None:
    """20 cuts in 6 s then 20 s of nothing: most cells must land in the burst."""
    burst = [0.3 * k for k in range(1, 21)]
    dens = density_curve(0.0, 26.0, burst)
    cells = allocate_cells(0.0, 26.0, 8, dens, burst)
    in_burst = sum(1 for a, b in cells if (a + b) / 2 < 6.0)
    assert in_burst >= 4, cells
    uniform_in_burst = sum(1 for k in range(8) if (k + 0.5) * 26 / 8 < 6.0)
    assert uniform_in_burst == 2  # what a fixed rate would have given


def test_speech_density_shortens_cells_where_people_talk() -> None:
    speech = [(10.0, 20.0, 200)]
    cells = allocate_cells(0.0, 30.0, 6, density_curve(0.0, 30.0, [], speech), [])
    lens = {round((a + b) / 2): b - a for a, b in cells}
    talk = [l for m, l in lens.items() if 10 <= m <= 20]
    quiet = [l for m, l in lens.items() if m < 10 or m > 20]
    assert max(talk) < min(quiet)


def test_allocation_sweep() -> None:
    """Seeded sweep: cells tile the window exactly, in order, none degenerate."""
    rng = random.Random(7)
    for _ in range(300):
        start = rng.uniform(0, 100)
        end = start + rng.uniform(1, 600)
        cuts = sorted(rng.uniform(start, end) for _ in range(rng.randint(0, 80)))
        speech = [(s, s + rng.uniform(0.5, 6), rng.randint(0, 60))
                  for s in (rng.uniform(start, end) for _ in range(rng.randint(0, 30)))]
        n = rng.randint(1, 36)
        cells = allocate_cells(start, end, n, density_curve(start, end, cuts, speech), cuts)
        assert len(cells) == n
        assert cells[0][0] == start and cells[-1][1] == pytest.approx(end)
        for (a, b), (c, _d) in zip(cells, cells[1:]):
            assert b == c
        assert all(b > a for a, b in cells), (start, end, n, cells)


def test_snap_moves_a_boundary_onto_a_nearby_cut_only() -> None:
    flat = [1.0] * 100  # 10 s at 0.1 s bins
    near = allocate_cells(0.0, 10.0, 2, flat, [5.4])
    far = allocate_cells(0.0, 10.0, 2, flat, [7.0])
    assert near[0][1] == 5.4
    assert far[0][1] == pytest.approx(5.0)


def test_candidates_keep_clear_of_cuts() -> None:
    times = candidate_times((0.0, 2.0), [1.0])
    assert all(abs(t - 1.0) >= sheet.CUT_AVOID_S - 1e-9 for t in times)
    assert all(0.0 <= t < 2.0 for t in times)


@pytest.mark.parametrize("dur,want", [(30, 1), (160, 1), (177, 2), (1200, 8)])
def test_auto_sheet_count(dur: float, want: int) -> None:
    assert sheet.auto_sheet_count(dur) == want


def test_the_whole_sheet_fits_the_long_edge() -> None:
    """Portrait grids were sized by width alone and came out 2138 px tall."""
    for n in range(1, 37):
        for fw, fh in ((1280, 720), (716, 1280), (1080, 1080)):
            cols, rows = grid_shape(n, fw, fh)
            w, h = sheet.cell_size(cols, rows, fw, fh, 1568)
            assert cols * w <= 1568
            assert rows * (h + 28) + sheet.STRIP_H <= 1568 + rows, (n, fw, fh, w, h)


def test_grid_shape_suits_the_frame() -> None:
    assert grid_shape(16, 1920, 1080) == (4, 4)
    cols, rows = grid_shape(12, 1080, 1920)  # portrait: wide grid
    assert cols > rows
    for n in range(1, 37):
        c, r = grid_shape(n, 1280, 720)
        assert c * r >= n and c * r - n < c


def test_cap_text_ends_at_a_sentence() -> None:
    text = "第一句話在這裡。第二句話比較長一點，會超過上限。"
    out, cut = cap_text(text, 20)
    assert cut and out == "第一句話在這裡。"
    out, cut = cap_text("沒有句號的一長串文字" * 5, 20)
    assert cut and out.endswith("…")
    assert cap_text("短", 20) == ("短", False)


def test_a_cue_across_two_cells_belongs_to_both() -> None:
    cells = [Cell(1, 0.0, 5.0), Cell(2, 5.0, 10.0), Cell(3, 10.0, 15.0)]
    attach_text(cells, [(4.0, 6.0, "跨格"), (11.0, 12.0, "第三格")], 120)
    assert [c.text for c in cells] == ["跨格", "跨格", "第三格"]


def test_hallucinated_music_cues_are_dropped_and_counted() -> None:
    cues = [(0.0, 29.0, "嗯嗯嗯九個字的假句子"), (30.0, 33.0, "這是一句正常的台詞")]
    kept, dropped = drop_hallucinations(cues)
    assert dropped == 1 and kept == [cues[1]]


def test_manifest_stops_at_a_cell_boundary_and_says_how_to_continue() -> None:
    cells = [Cell(i, i * 10.0, i * 10.0 + 10, text="字" * 300) for i in range(1, 65)]
    result = sheet.SheetResult(
        video="x.mp4", start=10.0, end=650.0, images=[], manifest="", cells=cells,
        cuts=[], audio=True, subs="x.srt", dropped_cues=0, text_stopped_at=None,
        scan_fps=1.0, cached=False,
    )
    text, stopped = sheet.render_manifest(result, None, budget=3000)
    assert stopped is not None and stopped < 64
    assert f"--cell-range {stopped + 1}:64 --text-only" in text
    assert f"## cell {stopped + 1} " not in text
    paged, again = sheet.render_manifest(result, (stopped + 1, stopped + 3), budget=3000)
    assert again is None and f"## cell {stopped + 1} " in paged


# ---------------------------------------------------------------------------
# End to end, on synthesised clips
# ---------------------------------------------------------------------------
def _ffmpeg_ok() -> bool:
    try:
        from mfp.mediatool import resolved_command
        cmd = resolved_command(["ffmpeg", "-version"])
        return subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL).returncode == 0
    except Exception:
        return False


needs_ffmpeg = pytest.mark.skipif(not _ffmpeg_ok(), reason="ffmpeg not available")


def _make(tmp: Path, name: str, colours: list[str], seg: float, blur_tail: bool = False) -> Path:
    """Equal-length solid-colour shots with a moving box, plus a tone track."""
    from mfp.mediatool import resolved_command
    out = tmp / name
    inputs, parts = [], []
    for i, c in enumerate(colours):
        inputs += ["-f", "lavfi", "-i", f"color=c={c}:s=320x180:r=25:d={seg}"]
        parts.append(f"[{i}:v]drawbox=x=40+{i * 20}:y=60:w=80:h=60:color=white:t=fill[v{i}]")
    chain = ";".join(parts) + ";" + "".join(f"[v{i}]" for i in range(len(colours))) \
        + f"concat=n={len(colours)}:v=1:a=0[v]"
    dur = seg * len(colours)
    cmd = ["ffmpeg", "-v", "error", "-y", *inputs,
           "-f", "lavfi", "-i", f"sine=frequency=440:duration={dur}",
           "-filter_complex", chain, "-map", "[v]", "-map", f"{len(colours)}:a",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(out)]
    subprocess.run(resolved_command(cmd), check=True, stdin=subprocess.DEVNULL)
    return out


@needs_ffmpeg
class TestEndToEnd:
    def test_known_cuts_are_found_and_cells_follow_them(self, tmp_path: Path) -> None:
        # red->blue at equal-ish brightness is the case luma-only detection misses
        colours = ["red", "blue", "green", "yellow", "purple", "orange", "cyan", "gray"]
        video = _make(tmp_path, "cuts.mp4", colours, 2.0)
        srt = tmp_path / "cuts.srt"
        srt.write_text("1\n00:00:01,000 --> 00:00:03,000\n第一句。\n\n"
                       "2\n00:00:09,000 --> 00:00:10,000\n第二句。\n", encoding="utf-8")
        res = sheet.run_sheet(video=video, out=tmp_path / "cuts-sheet.png", subs=srt,
                              start=0.0, end=None, cells=None, sheets=1, detail="med",
                              cell_range=None, text_only=False, min_gap=None)
        found = sorted(round(t) for t in res.cuts)
        assert found == [2, 4, 6, 8, 10, 12, 14], res.cuts   # positive: 7 of 7
        assert len(res.cells) == 8
        assert all(abs(c.start - round(c.start / 2) * 2) < 0.25 for c in res.cells)
        assert [c.cuts for c in res.cells] == [0] * 8   # every cut IS a cell edge
        assert Path(res.images[0]).is_file() and res.audio
        md = Path(res.manifest).read_text(encoding="utf-8")
        assert "## cell 1 " in md and "第一句。" in md
        # text-only re-run hits the cache and writes a separate page
        again = sheet.run_sheet(video=video, out=tmp_path / "cuts-sheet.png", subs=srt,
                                start=0.0, end=None, cells=None, sheets=1, detail="med",
                                cell_range=(2, 4), text_only=True, min_gap=None)
        assert again.cached and again.images == []
        assert again.manifest != res.manifest

    def test_a_static_clip_has_no_cuts(self, tmp_path: Path) -> None:
        video = _make(tmp_path, "static.mp4", ["gray"], 12.0)
        res = sheet.run_sheet(video=video, out=tmp_path / "s.png", subs=None,
                              start=0.0, end=None, cells=None, sheets=1, detail="med",
                              cell_range=None, text_only=True, min_gap=None)
        assert res.cuts == []                                   # negative: 0
        assert len(res.cells) == sheet.CELLS_MIN

    def test_sharpness_prefers_the_sharp_frame(self) -> None:
        from PIL import Image, ImageDraw, ImageFilter
        im = Image.new("RGB", (320, 180), "white")
        d = ImageDraw.Draw(im)
        for x in range(0, 320, 16):
            d.line([x, 0, x, 180], fill="black", width=2)
        sharp, blurred = sheet.sharpness(im), sheet.sharpness(im.filter(ImageFilter.GaussianBlur(4)))
        assert sharp > 5 * blurred, (sharp, blurred)

    def test_an_existing_output_is_never_overwritten(self, tmp_path: Path) -> None:
        video = _make(tmp_path, "o.mp4", ["red", "blue"], 2.0)
        first = sheet.run_sheet(video=video, out=tmp_path / "o-sheet.png", subs=None,
                                start=0.0, end=None, cells=4, sheets=1, detail="med",
                                cell_range=None, text_only=False, min_gap=None)
        second = sheet.run_sheet(video=video, out=tmp_path / "o-sheet.png", subs=None,
                                 start=0.0, end=None, cells=4, sheets=1, detail="med",
                                 cell_range=None, text_only=False, min_gap=None)
        assert first.images != second.images and Path(first.images[0]).is_file()

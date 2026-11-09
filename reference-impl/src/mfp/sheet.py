"""`mfp sheet` -- a video as one addressable contact sheet, for a reader that sees.

Before this verb existed, every session that analysed a video wrote its own
ffmpeg one-liner (`fps=1/4,scale=..,tile=6x2`, `fps=1,..,tile=8x4`, ...):
the same idea every time, different numbers every time, and no record of
which. This module is that idea fixed, with the parts a fixed-rate sampler
gets wrong replaced:

* **Cells follow the cutting, not the clock.** A fixed rate gives a 20 s
  static shot and a 6 s burst of twenty cuts the same number of cells, and
  most of the burst never appears. Cut density (and, given a caption file,
  speech density) is integrated over the window and the integral is divided
  equally, then each boundary snaps to a real cut if one is close.
* **Each cell shows its sharpest frame.** Three candidates per cell, ranked
  by Laplacian variance. A midpoint lands on dissolves; a histogram picker
  (`ffmpeg thumbnail`) cannot see blur, because blur does not change the
  histogram.
* **Every cell is addressable three ways.** A large number burned into the
  pixels (a model miscounts grid positions but reads a digit reliably), a
  time range under it, and the same rows in the text manifest.
* **Sound and picture share one time axis.** A loudness strip with cut ticks
  and cell boundaries runs under the grid, inside the same image.
* **Words are attached to cells.** Caption lines are assigned by time
  overlap, capped per cell at a sentence end, and the manifest pages by cell
  range so a long film's text never overflows a tool result.

Prior art: the cell-allocation, sharpest-frame and audio-strip ideas are
borrowed (as ideas, re-implemented here) from SAOS-3624/dsh-video-storyboard
(MIT); per-cell timestamps and window zoom are this machine's own practice.

**What this module is NOT.** It does no OCR and no speech recognition -- it
reads a caption file someone else produced, and burned-in subtitles stay
`mfp stack`'s job. It judges nothing (D-88): every number here is a
measurement of bytes; what a cell MEANS is the reader's.
"""

from __future__ import annotations

import json
import math
import re
import subprocess
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable, Sequence

from mfp import logs
from mfp.cues import caption_cues, is_rolling
from mfp.errors import MfpError, StackError, UsageError
from mfp.mediatool import missing_tool, resolved_command, with_evidence
from mfp.errors import MediaToolFailed

try:  # pragma: no cover - import guard, exercised only on a broken install
    from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageStat
except ModuleNotFoundError as exc:  # pragma: no cover
    raise MfpError("Pillow is required for `mfp sheet`; reinstall the package") from exc


# ---------------------------------------------------------------------------
# Numbers. One block, so a behaviour change is a number change.
# ---------------------------------------------------------------------------
SCAN_W, SCAN_H = 64, 36          # decode size for cut detection
SCAN_MAX_FRAMES = 6000           # caps the scan rate on long windows
SCAN_FPS_MAX = 10.0
CUT_GAP_TARGET = 1.5             # aim for about one cut candidate per 1.5 s
CUT_GAP_TARGET_SHORT = 0.5       # ... tighter on clips under SHORT_CLIP_S
SHORT_CLIP_S = 20.0
CUT_SHARE_MAX = 0.25             # never call more than a quarter of frames cuts
CUT_SCORE_FLOOR = 12.0           # 0-255 HSV mean difference
MIN_GAP_BASE = 1.2               # seconds between kept cuts ...
MIN_GAP_MEDIAN_SHARE = 0.9       # ... but never above 0.9 x the median shot
DENSITY_BIN = 0.1                # seconds
DENSITY_SMOOTH_S = 3.0           # box window for the local cut rate
# Each signal's weight is relative to its own window mean, then capped. Without
# the cap, two short caption lines in a 16 s clip weighed 5x the rest (their
# mean is tiny) and dragged cell edges off seven evenly spaced cuts; speech is
# the secondary signal, so it gets the lower cap.
CUT_WEIGHT_CAP = 3.0
SPEECH_WEIGHT_CAP = 1.0
SNAP_SHARE = 0.30                # snap a boundary to a cut within 30 % of a cell
CELLS_MIN, CELLS_MAX = 6, 16
# Auto cell count: at least one cell per 10 s. 20 s left a 177 s slide-driven
# explainer with 13 cells, where the hand-written sheets of earlier sessions
# had used one frame per 4 s; 10 s, with sheets added past 160 s, is between.
SECONDS_PER_CELL_HINT = 10.0
CANDIDATE_POS = (0.3, 0.5, 0.7)  # where in a cell the three candidates sit
CUT_AVOID_S = 0.12               # keep candidates this far from a cut
EDGE_S = 0.05                    # a cut this close to a cell edge IS the edge
SHEET_WIDTH = 1568               # long edge most vision inputs keep unscaled
STRIP_H = 72                     # audio strip height, px
TEXT_CAP = {"low": 60, "med": 120, "high": 400}
MANIFEST_CHAR_BUDGET = 12000     # text manifest stops at a cell boundary past this
HALLUCINATION_MIN_S = 8.0        # a caption this long ...
HALLUCINATION_MAX_CPS = 0.8      # ... with fewer chars/s than this is dropped
SENTENCE_END = "。！？!?.…"


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------
@dataclass
class Cell:
    index: int                    # 1-based, global across sheets
    start: float
    end: float
    sheet: int = 1                # 1-based
    row: int = 0
    col: int = 0
    frame: float | None = None    # time of the chosen frame
    sharpness: float | None = None
    # Cuts INSIDE the cell. A cut a boundary snapped onto is the edge between
    # two cells, not content of either; counting it made every snapped cell
    # read "1 cut" on the first real run.
    cuts: int = 0
    text: str = ""
    text_truncated: bool = False


@dataclass
class SheetResult:
    video: str
    start: float
    end: float
    images: list[str]
    manifest: str
    cells: list[Cell]
    cuts: list[float]
    audio: bool
    subs: str | None
    dropped_cues: int
    text_stopped_at: int | None
    scan_fps: float
    cached: bool
    warnings: list[str] = field(default_factory=list)

    def to_payload(self) -> dict:
        d = asdict(self)
        d["cells"] = [asdict(c) for c in self.cells]
        return {
            "video": d["video"], "window": [d["start"], d["end"]],
            "images": d["images"], "manifest": d["manifest"],
            "cuts": len(self.cuts), "cutTimes": [round(t, 2) for t in self.cuts],
            "audio": d["audio"], "subs": d["subs"],
            "droppedCues": d["dropped_cues"],
            "textStoppedAt": d["text_stopped_at"],
            "scanFps": d["scan_fps"], "cached": d["cached"],
            "warnings": d["warnings"],
            "cells": [
                {"index": c.index, "sheet": c.sheet, "row": c.row, "col": c.col,
                 "start": round(c.start, 2), "end": round(c.end, 2),
                 "frame": None if c.frame is None else round(c.frame, 2),
                 "cuts": c.cuts, "text": c.text, "textTruncated": c.text_truncated}
                for c in self.cells
            ],
        }


# ---------------------------------------------------------------------------
# Pure arithmetic -- no programs run below this line until "Programs".
# ---------------------------------------------------------------------------
def fmt_time(t: float) -> str:
    """`75.3` -> `01:15.3`; hours appear only when needed."""
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    if h >= 1:
        return f"{int(h)}:{int(m):02d}:{s:04.1f}"
    return f"{int(m):02d}:{s:04.1f}"


def scan_fps_for(duration: float) -> float:
    if duration <= 0:
        return SCAN_FPS_MAX
    return max(1.0, min(SCAN_FPS_MAX, SCAN_MAX_FRAMES / duration))


def cut_threshold(scores: Sequence[float], duration: float) -> float:
    """Threshold from a target RATE of cuts, never from a multiple of a statistic.

    A multiple of p95 works on B-roll and returns zero cuts on fast-cut
    animation, where p95 is already high -- dead on exactly the material that
    needs the most cells. Asking "which score gives about one candidate per
    1.5 s" adapts to both.
    """
    n = len(scores)
    if n == 0:
        return CUT_SCORE_FLOOR
    gap = CUT_GAP_TARGET_SHORT if duration < SHORT_CLIP_S else CUT_GAP_TARGET
    target = int(min(n * CUT_SHARE_MAX, duration / gap if gap else n))
    target = max(1, min(n - 1, target)) if n > 1 else 1
    ranked = sorted(scores)
    thr = ranked[max(0, n - target)]
    return max(CUT_SCORE_FLOOR, float(math.floor(thr)))


def detect_cuts(scores: Sequence[float], fps: float, threshold: float,
                min_gap: float) -> list[tuple[float, float]]:
    """`(time, score)` of local peaks above `threshold`, at least `min_gap` apart.

    `scores[i]` is the difference between frame i-1 and frame i, so a peak at
    i is a cut at `i / fps`. Non-maximum suppression keeps the strongest peak
    of any cluster: a camera whip-pan scores high for many frames and is one
    event, not ten.
    """
    peaks = [
        (i / fps, s) for i, s in enumerate(scores)
        if s >= threshold
        and s >= (scores[i - 1] if i > 0 else 0)
        and s >= (scores[i + 1] if i + 1 < len(scores) else 0)
    ]
    kept: list[tuple[float, float]] = []
    for t, s in sorted(peaks, key=lambda p: -p[1]):
        if all(abs(t - k) >= min_gap for k, _ in kept):
            kept.append((t, s))
    return sorted(kept)


def effective_min_gap(cut_times: Sequence[float], start: float, end: float,
                      base: float = MIN_GAP_BASE) -> float:
    """`min(base, 0.9 x median shot)` -- a fixed 1.2 s merges six 1 s shots into three."""
    edges = [start, *sorted(cut_times), end]
    shots = sorted(b - a for a, b in zip(edges, edges[1:]) if b > a)
    if not shots:
        return base
    median = shots[len(shots) // 2]
    return max(0.2, min(base, median * MIN_GAP_MEDIAN_SHARE))


def auto_cell_count(cut_count: int, duration: float) -> int:
    """Shots, or one per 20 s on long uncut material, clamped to 6..16 per sheet."""
    want = max(cut_count + 1, math.ceil(duration / SECONDS_PER_CELL_HINT))
    return max(CELLS_MIN, min(CELLS_MAX, want))


def auto_sheet_count(duration: float) -> int:
    """One image per `CELLS_MAX x SECONDS_PER_CELL_HINT` (160 s) of window."""
    return max(1, math.ceil(duration / (CELLS_MAX * SECONDS_PER_CELL_HINT)))


def density_curve(start: float, end: float, cut_times: Sequence[float],
                  speech: Sequence[tuple[float, float, int]] = ()) -> list[float]:
    """Weight per `DENSITY_BIN`: 1 + relative cut rate + relative speech rate.

    The cut rate is box-smoothed over `DENSITY_SMOOTH_S`; without that a
    steadily-cut film bulges around every cut and reads as a string of fake
    bursts. Both rates are divided by their own window mean, so neither signal
    dominates by unit.
    """
    nbins = max(1, int(math.ceil((end - start) / DENSITY_BIN)))
    cuts = [0.0] * nbins
    for t in cut_times:
        i = int((t - start) / DENSITY_BIN)
        if 0 <= i < nbins:
            cuts[i] += 1
    half = max(1, int(DENSITY_SMOOTH_S / DENSITY_BIN / 2))
    prefix = [0.0]
    for v in cuts:
        prefix.append(prefix[-1] + v)
    rate = [
        (prefix[min(nbins, i + half + 1)] - prefix[max(0, i - half)])
        / ((min(nbins, i + half + 1) - max(0, i - half)) * DENSITY_BIN)
        for i in range(nbins)
    ]
    talk = [0.0] * nbins
    for s, e, chars in speech:
        lo, hi = max(s, start), min(e, end)
        if hi <= lo or chars <= 0:
            continue
        cps = chars / max(e - s, 1e-6)
        for i in range(int((lo - start) / DENSITY_BIN),
                       min(nbins, int(math.ceil((hi - start) / DENSITY_BIN)))):
            talk[i] += cps
    out = [1.0] * nbins
    for series, cap in ((rate, CUT_WEIGHT_CAP), (talk, SPEECH_WEIGHT_CAP)):
        mean = sum(series) / nbins
        if mean > 0:
            out = [o + min(cap, v / mean) for o, v in zip(out, series)]
    return out


def allocate_cells(start: float, end: float, n: int, density: Sequence[float],
                   cut_times: Sequence[float]) -> list[tuple[float, float]]:
    """Divide the density integral into `n` equal parts, snapping to nearby cuts.

    A snap moves a boundary at most `SNAP_SHARE` of the ideal cell length;
    an unlimited snap pulls every boundary onto a cut and undoes the
    weighting it was meant to refine.
    """
    if n <= 1 or end <= start:
        return [(start, end)]
    total = sum(density)
    ideal = (end - start) / n
    bounds = [start]
    acc, i = 0.0, 0
    for k in range(1, n):
        goal = total * k / n
        while i < len(density) and acc + density[i] < goal:
            acc += density[i]
            i += 1
        frac = (goal - acc) / density[i] if i < len(density) and density[i] else 0.0
        t = start + (i + frac) * DENSITY_BIN
        near = min(cut_times, key=lambda c: abs(c - t), default=None)
        if near is not None and abs(near - t) <= SNAP_SHARE * ideal:
            t = near
        bounds.append(min(end, max(bounds[-1], t)))
    bounds.append(end)
    # A snap can make two boundaries equal; spread degenerate cells evenly
    # rather than emit a zero-length cell nobody can show a frame for.
    floor = ideal * 0.15
    for j in range(1, len(bounds)):
        if bounds[j] - bounds[j - 1] < floor:
            bounds[j] = min(end, bounds[j - 1] + floor)
    for j in range(len(bounds) - 2, 0, -1):
        if bounds[j + 1] - bounds[j] < floor:
            bounds[j] = max(bounds[j - 1], bounds[j + 1] - floor)
    return [(a, b) for a, b in zip(bounds, bounds[1:])]


def candidate_times(cell: tuple[float, float], cut_times: Sequence[float]) -> list[float]:
    """Three times inside the cell, each nudged away from any cut."""
    a, b = cell
    span = b - a
    out: list[float] = []
    for p in CANDIDATE_POS:
        t = a + span * p
        for c in cut_times:
            if abs(t - c) < CUT_AVOID_S:
                t = c + CUT_AVOID_S if t >= c else c - CUT_AVOID_S
        out.append(min(b - 0.01, max(a, t)))
    return out


def grid_shape(n: int, frame_w: int, frame_h: int) -> tuple[int, int]:
    """(cols, rows) whose sheet aspect is closest to 3:2, wasting few slots."""
    best = (n, 1)
    best_cost = float("inf")
    for cols in range(1, n + 1):
        rows = math.ceil(n / cols)
        aspect = (cols * frame_w) / (rows * frame_h)
        cost = abs(math.log(aspect / 1.5)) + 0.15 * (cols * rows - n)
        if cost < best_cost:
            best, best_cost = (cols, rows), cost
    return best


def cell_size(cols: int, rows: int, frame_w: int, frame_h: int,
              long_edge: int) -> tuple[int, int]:
    """Cell pixels such that the WHOLE sheet fits `long_edge` on both sides.

    Width alone is not enough: a portrait grid sized by width came out 2138 px
    tall, and a vision input scales that down, shrinking every cell with it.
    """
    lab = 28  # upper bound of label_h in `compose`
    by_w = long_edge // cols
    by_h = (long_edge - STRIP_H - rows * lab) / rows * frame_w / frame_h
    w = max(80, int(min(by_w, by_h)))
    return w, max(45, round(w * frame_h / frame_w))


def drop_hallucinations(cues: list[tuple[float, float, str]]
                        ) -> tuple[list[tuple[float, float, str]], int]:
    """Drop long, nearly empty cues -- what a recogniser emits over music.

    Measured on dsh's material: a pure-music stretch came back as a 29 s cue
    of 9 characters and was then pasted onto five cells. The count is
    reported, never silently absorbed.
    """
    kept, dropped = [], 0
    for s, e, text in cues:
        dur = e - s
        chars = len(re.sub(r"\s", "", text))
        if dur > HALLUCINATION_MIN_S and chars / dur < HALLUCINATION_MAX_CPS:
            dropped += 1
            continue
        kept.append((s, e, text))
    return kept, dropped


def read_caption_file(path: Path) -> list[tuple[float, float, str]]:
    """`(start, end, text)` per cue; a rolling file collapses to its new lines."""
    raw = path.read_text(encoding="utf-8-sig", errors="replace")
    if not raw.strip():
        # Seen on a real run folder: a 0-byte `_transcript_0.srt` left by a
        # recogniser that found no speech. "Empty" and "unparseable" are
        # different facts and the reader acts differently on each.
        raise UsageError(f"{path.name} is empty -- no speech was transcribed into it")
    cues = caption_cues(raw)
    if not cues:
        raise UsageError(f"{path.name} has no timed cues (SRT or WebVTT expected)")
    if not is_rolling(cues):
        return [(s, e, " ".join(lines)) for s, e, lines in cues]
    out: list[tuple[float, float, str]] = []
    seen: set[str] = set()
    for s, e, lines in cues:
        for line in lines:
            if line not in seen:
                seen.add(line)
                out.append((s, e, line))
    return out


def cap_text(text: str, limit: int) -> tuple[str, bool]:
    """Cut at the last sentence end inside `limit`; mid-sentence only if none."""
    if len(text) <= limit:
        return text, False
    window = text[:limit]
    cut = max(window.rfind(ch) for ch in SENTENCE_END)
    if cut >= limit // 3:
        return window[:cut + 1], True
    return window.rstrip() + "…", True


def attach_text(cells: list[Cell], cues: Sequence[tuple[float, float, str]],
                limit: int) -> None:
    """Every cue overlapping a cell is that cell's; a cue across two cells is both's."""
    for cell in cells:
        parts = [t for s, e, t in cues if not (e <= cell.start or s >= cell.end)]
        cell.text, cell.text_truncated = cap_text(" ".join(parts), limit)


def render_manifest(result: SheetResult, cell_range: tuple[int, int] | None,
                    budget: int = MANIFEST_CHAR_BUDGET) -> tuple[str, int | None]:
    """The text half. Stops at a cell boundary past `budget` and says how to continue."""
    head = [
        f"# contact sheet -- {Path(result.video).name}",
        "",
        f"- window: {fmt_time(result.start)}-{fmt_time(result.end)} "
        f"({result.end - result.start:.1f} s)",
        f"- cuts: {len(result.cuts)}"
        + (f" (avg shot {(result.end - result.start) / (len(result.cuts) + 1):.1f} s)"
           if result.cuts else ""),
        f"- cells: {len(result.cells)} on {len(result.images)} image(s)",
        f"- audio strip: {'yes' if result.audio else 'no audio stream'}",
        f"- words: {result.subs or 'none given -- speech NOT covered'}"
        + (f"; {result.dropped_cues} long near-empty cue(s) dropped as likely "
           "recogniser noise over music" if result.dropped_cues else ""),
        "- cells are chosen by cut and speech density, not at a fixed rate; "
        "the frame is the sharpest of three candidates",
        "- burned-in subtitles are not read here: use `mfp stack --roi` for them",
        "",
    ]
    lines = list(head)
    used = sum(len(x) for x in lines)
    lo, hi = cell_range or (1, len(result.cells))
    stopped: int | None = None
    for c in result.cells:
        if c.index < lo or c.index > hi:
            continue
        block = [
            f"## cell {c.index}  (image {c.sheet}, r{c.row + 1}c{c.col + 1})  "
            f"{fmt_time(c.start)}-{fmt_time(c.end)}"
            + (f"  frame@{fmt_time(c.frame)}" if c.frame is not None else "")
            + f"  cuts {c.cuts}",
        ]
        if c.text:
            block.append(c.text + (" [cut]" if c.text_truncated else ""))
        block.append("")
        size = sum(len(x) for x in block)
        if used + size > budget and c.index > lo:
            stopped = c.index - 1
            lines.append(
                f"[text stopped at cell {stopped} of {len(result.cells)} -- run again "
                f"with --cell-range {c.index}:{hi} --text-only to read the rest]"
            )
            break
        lines.extend(block)
        used += size
    return "\n".join(lines) + "\n", stopped


# ---------------------------------------------------------------------------
# Programs
# ---------------------------------------------------------------------------
def _run_bytes(cmd: list[str]) -> bytes:
    """`run_tool` for binary stdout: same resolution, logging and failure shape."""
    cmd = resolved_command(cmd)
    started = time.monotonic()
    try:
        proc = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL)
    except FileNotFoundError as exc:
        logs.ran(cmd[0], args=cmd[1:], code=None, ms=0)
        raise missing_tool(cmd[0]) from exc
    logs.ran(cmd[0], args=cmd[1:], code=proc.returncode,
             ms=int((time.monotonic() - started) * 1000))
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", "replace")
        tail = err.strip().splitlines()[-3:]
        raise with_evidence(
            MediaToolFailed(f"{Path(cmd[0]).stem} failed: {' / '.join(tail)}"),
            command=cmd, stderr=err,
        )
    return proc.stdout


def probe(video: Path) -> tuple[int, int, float, bool]:
    """(display width, display height, duration, has_audio)."""
    out = _run_bytes([
        "ffprobe", "-v", "error", "-show_entries",
        "stream=codec_type,width,height:stream_side_data=rotation:stream_tags=rotate"
        ":format=duration", "-of", "json", str(video),
    ]).decode("utf-8", "replace")
    data = json.loads(out or "{}")
    streams = data.get("streams") or []
    vids = [s for s in streams if s.get("codec_type") == "video"]
    if not vids:
        raise StackError(f"{video.name} has no video stream -- nothing to take frames from")
    v = vids[0]
    w, h = int(v.get("width") or 0), int(v.get("height") or 0)
    rot = 0
    for sd in v.get("side_data_list") or []:
        if "rotation" in sd:
            rot = int(float(sd["rotation"]))
    rot = rot or int(float((v.get("tags") or {}).get("rotate", 0) or 0))
    if abs(rot) % 180 == 90:  # phone footage: display size is rotated
        w, h = h, w
    dur = float((data.get("format") or {}).get("duration") or 0.0)
    if not (w and h):
        raise StackError(f"{video.name} reports no frame size")
    return w, h, dur, any(s.get("codec_type") == "audio" for s in streams)


def _window(start: float, end: float) -> list[str]:
    return ["-ss", f"{start:.3f}", "-t", f"{max(0.05, end - start):.3f}"]


def scan_scores(video: Path, start: float, end: float, fps: float) -> list[float]:
    """HSV mean absolute difference between consecutive 64x36 frames, 0-255.

    HSV rather than luma: a red-to-blue cut at equal brightness scores near
    zero in luma (dsh measured `scdet` at 4/9 cuts on such a clip). Hue
    wrap-around is ignored; it costs little at this resolution.
    """
    raw = _run_bytes([
        "ffmpeg", "-v", "error", *_window(start, end), "-i", str(video),
        "-vf", f"fps={fps:.4f},scale={SCAN_W}:{SCAN_H}:flags=area",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ])
    size = SCAN_W * SCAN_H * 3
    scores: list[float] = []
    prev = None
    for off in range(0, len(raw) - size + 1, size):
        cur = Image.frombytes("RGB", (SCAN_W, SCAN_H), raw[off:off + size]).convert("HSV")
        if prev is None:
            scores.append(0.0)
        else:
            mean = ImageStat.Stat(ImageChops.difference(cur, prev)).mean
            scores.append(sum(mean) / 3)
        prev = cur
    return scores


def loudness(video: Path, start: float, end: float) -> list[float]:
    """RMS level in dB per 100 ms, from ffmpeg's own meter (no Python sample loop)."""
    out = _run_bytes([
        "ffmpeg", "-v", "error", *_window(start, end), "-i", str(video), "-vn",
        "-ac", "1", "-ar", "8000",
        "-af", "asetnsamples=n=800:p=0,astats=metadata=1:reset=1,"
               "ametadata=print:key=lavfi.astats.Overall.RMS_level:file=-",
        "-f", "null", "-",
    ]).decode("utf-8", "replace")
    levels: list[float] = []
    for line in out.splitlines():
        if "RMS_level=" in line:
            v = line.split("=", 1)[1].strip()
            try:
                levels.append(max(-90.0, float(v)))
            except ValueError:
                levels.append(-90.0)  # "-inf" on digital silence
    return levels


def grab(video: Path, t: float, width: int) -> Image.Image:
    raw = _run_bytes([
        "ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(video),
        "-frames:v", "1", "-vf", f"scale={width}:-2", "-f", "image2pipe",
        "-vcodec", "png", "-",
    ])
    if not raw:
        raise StackError(f"no frame at {t:.2f} s")
    from io import BytesIO
    with Image.open(BytesIO(raw)) as im:
        return im.convert("RGB")


_LAPLACE = ImageFilter.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0], scale=1, offset=128)


def sharpness(im: Image.Image) -> float:
    """Variance of the Laplacian -- low on blur, crossfades and motion smear."""
    g = im.convert("L")
    if g.width > 480:
        g = g.resize((480, max(1, round(g.height * 480 / g.width))))
    return ImageStat.Stat(g.filter(_LAPLACE)).var[0]


# ---------------------------------------------------------------------------
# Drawing
# ---------------------------------------------------------------------------
def _font(size: int) -> ImageFont.ImageFont:
    for name in ("arialbd.ttf", "arial.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def compose(frames: Sequence[Image.Image], cells: Sequence[Cell], cols: int,
            rows: int, cell_w: int, cell_h: int, start: float, end: float,
            cut_times: Sequence[float], levels: Sequence[float] | None) -> Image.Image:
    # Sizes follow the SHORT side of a cell: on portrait footage the long side
    # is nearly twice the width, and text sized from it overran its cell
    # (seen on the first real run, a 716x1280 clip).
    short = min(cell_w, cell_h)
    lab_px = max(11, min(22, cell_w // 18))
    label_h = lab_px + 6
    W = cols * cell_w
    H = rows * (cell_h + label_h) + (STRIP_H if levels is not None else 0)
    sheet = Image.new("RGB", (W, H), (18, 18, 18))
    d = ImageDraw.Draw(sheet)
    num_font = _font(max(14, int(short * 0.15)))
    lab_font = _font(lab_px)
    strip_font = _font(12)
    for im, c in zip(frames, cells):
        x, y = c.col * cell_w, c.row * (cell_h + label_h)
        fitted = im.copy()
        fitted.thumbnail((cell_w, cell_h))
        sheet.paste(fitted, (x + (cell_w - fitted.width) // 2, y + (cell_h - fitted.height) // 2))
        tag = str(c.index)
        bx = d.textbbox((0, 0), tag, font=num_font)
        pad = max(3, short // 60)
        d.rectangle([x, y, x + bx[2] + 2 * pad, y + bx[3] + 2 * pad], fill=(0, 0, 0))
        d.text((x + pad, y + pad), tag, fill=(255, 220, 0), font=num_font)
        cap = f"{fmt_time(c.start)}-{fmt_time(c.end)}"
        if c.cuts:
            cap += f" | {c.cuts} cut" + ("s" if c.cuts > 1 else "")
        while d.textlength(cap, font=lab_font) > cell_w - 8 and " | " in cap:
            cap = cap.split(" | ")[0]  # drop the cut count before the time
        d.text((x + 4, y + cell_h + 3), cap, fill=(230, 230, 230), font=lab_font)
        d.rectangle([x, y, x + cell_w - 1, y + cell_h + label_h - 1], outline=(60, 60, 60))
    if levels is not None:
        top = rows * (cell_h + label_h)
        span = max(1e-6, end - start)
        d.rectangle([0, top, W, H], fill=(28, 28, 32))
        if levels:
            n = len(levels)
            for i, db in enumerate(levels):
                x0 = int(i / n * W)
                x1 = max(x0 + 1, int((i + 1) / n * W))
                hgt = int((max(-60.0, db) + 60) / 60 * (STRIP_H - 8))
                colour = (0, 190, 210) if db > -50 else (70, 70, 78)
                d.rectangle([x0, top + STRIP_H - 2 - hgt, x1 - 1, top + STRIP_H - 2], fill=colour)
        for t in cut_times:
            x = int((t - start) / span * W)
            d.line([x, top, x, top + 10], fill=(255, 210, 0), width=2)
        for c in cells:
            x = int((c.start - start) / span * W)
            d.line([x, top, x, H], fill=(200, 200, 200), width=1)
            d.text((x + 3, top + 12), str(c.index), fill=(200, 200, 200), font=strip_font)
    return sheet


# ---------------------------------------------------------------------------
# The run
# ---------------------------------------------------------------------------
def _unused(path: Path) -> Path:
    """A finished file is the user's: never overwrite it, take the next name."""
    if not path.exists():
        return path
    k = 2
    while True:
        cand = path.with_name(f"{path.stem}-{k}{path.suffix}")
        if not cand.exists():
            return cand
        k += 1


def _scan_cached(video: Path, start: float, end: float, cache: Path,
                 say: Callable[[str], None]) -> tuple[list[float], float, bool]:
    st = video.stat()
    key = {"v": 1, "name": video.name, "size": st.st_size, "mtime": st.st_mtime_ns,
           "start": round(start, 3), "end": round(end, 3)}
    if cache.is_file():
        try:
            data = json.loads(cache.read_text(encoding="utf-8"))
            if data.get("key") == key:
                return data["scores"], data["fps"], True
        except (OSError, ValueError, KeyError):
            pass
    fps = scan_fps_for(end - start)
    say(f"scanning {end - start:.0f} s for cuts at {fps:.1f} fps ...")
    scores = scan_scores(video, start, end, fps)
    try:
        cache.write_text(json.dumps({"key": key, "fps": fps, "scores": scores}),
                         encoding="utf-8")
    except OSError:
        pass  # a cache that cannot be written only costs the next run time
    return scores, fps, False


def run_sheet(*, video: Path, out: Path, subs: Path | None, start: float,
              end: float | None, cells: int | None, sheets: int | None, detail: str,
              cell_range: tuple[int, int] | None, text_only: bool, min_gap: float | None,
              width: int = SHEET_WIDTH,
              say: Callable[[str], None] = lambda _m: None) -> SheetResult:
    if detail not in TEXT_CAP:
        raise UsageError(f"--detail must be one of {', '.join(TEXT_CAP)}")
    if sheets is not None and sheets < 1:
        raise UsageError("--sheets must be at least 1")
    fw, fh, duration, has_audio = probe(video)
    stop = duration if end is None else min(end, duration)
    if duration and start >= stop:
        raise UsageError(f"--from {start:.1f} s is past the end ({duration:.1f} s)")
    if sheets is None:
        sheets = auto_sheet_count(stop - start)
    warnings: list[str] = []

    cache = out.with_name(f".{out.stem}.scan.json")
    scores, fps, cached = _scan_cached(video, start, stop, cache, say)
    thr = cut_threshold(scores, stop - start)
    rough = detect_cuts(scores, fps, thr, 0.2)
    gap = min_gap if min_gap is not None else effective_min_gap(
        [start + t for t, _ in rough], start, stop)
    cut_times = [start + t for t, _ in detect_cuts(scores, fps, thr, gap)]

    cues: list[tuple[float, float, str]] = []
    dropped = 0
    if subs is not None:
        cues, dropped = drop_hallucinations(read_caption_file(subs))
    speech = [(s, e, len(re.sub(r"\s", "", t))) for s, e, t in cues]

    # Split the window into `sheets` consecutive windows of similar density,
    # each snapped to a cut, then fill each with its own cells.
    density = density_curve(start, stop, cut_times, speech)
    windows = allocate_cells(start, stop, sheets, density, cut_times)
    all_cells: list[Cell] = []
    for si, (ws, we) in enumerate(windows, 1):
        wcuts = [t for t in cut_times if ws < t <= we]
        n = cells or auto_cell_count(len(wcuts), we - ws)
        wd = density_curve(ws, we, wcuts, speech)
        cols, rows = grid_shape(n, fw, fh)
        for k, (a, b) in enumerate(allocate_cells(ws, we, n, wd, wcuts)):
            all_cells.append(Cell(index=len(all_cells) + 1, start=a, end=b, sheet=si,
                                  row=k // cols, col=k % cols,
                                  cuts=sum(1 for t in wcuts
                                           if a + EDGE_S < t < b - EDGE_S)))
    attach_text(all_cells, cues, TEXT_CAP[detail])

    images: list[str] = []
    levels_all: list[float] | None = None
    if not text_only:
        if has_audio:
            try:
                levels_all = loudness(video, start, stop)
            except MediaToolFailed as exc:
                warnings.append(f"audio strip skipped: {exc}")
        for si, (ws, we) in enumerate(windows, 1):
            group = [c for c in all_cells if c.sheet == si]
            cols, rows = grid_shape(len(group), fw, fh)
            cell_w, cell_h = cell_size(cols, rows, fw, fh, width)
            frames = []
            for c in group:
                best = None
                for t in candidate_times((c.start, c.end), cut_times):
                    try:
                        im = grab(video, t, cell_w)
                    except (MediaToolFailed, StackError):
                        continue
                    s = sharpness(im)
                    if best is None or s > best[0]:
                        best = (s, t, im)
                if best is None:
                    warnings.append(f"cell {c.index}: no decodable frame")
                    frames.append(Image.new("RGB", (cell_w, cell_h), (40, 0, 0)))
                    continue
                c.sharpness, c.frame = round(best[0], 1), best[1]
                frames.append(best[2])
            lv = None
            if levels_all is not None:
                n = len(levels_all)
                a = int((ws - start) / max(1e-6, stop - start) * n)
                b = int((we - start) / max(1e-6, stop - start) * n)
                lv = levels_all[a:max(a + 1, b)]
            img = compose(frames, group, cols, rows, cell_w, cell_h, ws, we,
                          [t for t in cut_times if ws < t <= we], lv)
            name = out if len(windows) == 1 else out.with_name(f"{out.stem}-{si}{out.suffix}")
            dest = _unused(name)
            img.save(dest)
            images.append(str(dest))
            say(f"wrote {dest} ({img.width}x{img.height}, {len(group)} cells)")

    result = SheetResult(
        video=str(video), start=start, end=stop, images=images, manifest="",
        cells=all_cells, cuts=cut_times, audio=has_audio, subs=str(subs) if subs else None,
        dropped_cues=dropped, text_stopped_at=None, scan_fps=round(fps, 3),
        cached=cached, warnings=warnings,
    )
    text, stopped = render_manifest(result, cell_range)
    result.text_stopped_at = stopped
    if cell_range:
        md = _unused(out.with_name(f"{out.stem}.cells-{cell_range[0]}-{cell_range[1]}.md"))
    else:
        md = _unused(out.with_suffix(".md"))
    md.write_text(text, encoding="utf-8")
    result.manifest = str(md)
    return result

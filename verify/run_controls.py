"""Machine acceptance controls for media-fetch-read-kit (docs/BUILD-SPEC.md section 7).

Usage (from the repo root):  python -X utf8 verify/run_controls.py <new-scratch-dir> [--node]

<new-scratch-dir> must not exist or must be empty; reference-impl/ is copied there, mutated and
left for inspection. The controls K1b, K2c, K2d, K3b and K4 are two-sided (they print the asserted value for
the shipped input AND for a defective one, K2a/K2b pair with K2d); K1a, K2 precondition, K2e and K5 print one value.
Offline: nothing here touches the network and no AI model is called.
Needs: Python 3.12+, ffmpeg + ffprobe on PATH, the packages in verify/requirements.txt.
--node additionally runs `npm ci` + `npm run check` for gui/ and electron/ (needs Node, tested with v24.22.1, and a network).
Evidence rung: 0 (example controls; the two-sided ones named above print both asserted values).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
args = [a for a in sys.argv[1:] if not a.startswith("--")]
RUN_NODE = "--node" in sys.argv
if len(args) != 1:
    sys.exit(__doc__)
work = Path(args[0]).resolve()
if work.exists() and any(work.iterdir()):
    sys.exit(f"refusing: {work} exists and is not empty")
if work == REPO or REPO in work.parents or work in REPO.parents:
    sys.exit(f"refusing: {work} overlaps the repo {REPO}")
work.mkdir(parents=True, exist_ok=True)

RI = work / "reference-impl"
shutil.copytree(REPO / "reference-impl", RI,
                ignore=shutil.ignore_patterns("node_modules", "dist", "dist-electron", "__pycache__"))
ENV = dict(os.environ, PYTHONPATH=str(RI / "src"), PYTHONIOENCODING="utf-8",
           HOME=str(work / "home"), USERPROFILE=str(work / "home"),
           APPDATA=str(work / "home" / "AppData"), LOCALAPPDATA=str(work / "home" / "Local"),
           CLAUDE_CONFIG_DIR=str(work / "home" / "claude"))
(work / "home").mkdir()

results: list[tuple[str, bool]] = []


def _versions() -> str:
    from importlib import metadata
    out = []
    for pkg in ("pydantic", "httpx", "websockets", "fastapi", "uvicorn", "pillow", "pytest"):
        try:
            out.append(f"{pkg} {metadata.version(pkg)}")
        except metadata.PackageNotFoundError:
            out.append(f"{pkg} (not installed)")
    return ", ".join(out)


print(f"ENV  python packages: {_versions()}", flush=True)


def check(name: str, ok: bool, detail: str) -> None:
    results.append((name, ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}", flush=True)


def run(cmd: list[str], cwd: Path = RI, timeout: int = 900) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, env=ENV, text=True, encoding="utf-8", errors="replace",
                          capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)


def tally(text: str) -> dict[str, int]:
    out = {"passed": 0, "failed": 0, "skipped": 0, "error": 0}
    for n, k in re.findall(r"(\d+) (passed|failed|skipped|errors?)\b", text.splitlines()[-1] if text else ""):
        out["error" if k.startswith("error") else k] = int(n)
    return out


# the hygiene tests read `git ls-files`; the scratch copy is not a clone, so index it (scratch only)
run(["git", "init", "-q"])
run(["git", "add", "-A"])

# ---------------------------------------------------------------- K1 shipped unit tests
r = run([sys.executable, "-X", "utf8", "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"])
t = tally(r.stdout)
check("K1a shipped pytest suite (shipped tree)", r.returncode == 0 and t["failed"] == 0 and t["error"] == 0,
      f"passed={t['passed']} failed={t['failed']} errors={t['error']} skipped={t['skipped']}"
      " (skipped = tests that need real captured posts, which are not shipped)")
if r.returncode != 0:
    print(r.stdout[-3000:])

# K1b mutant: core download.py imports an extension -> the layering test must fail
mut = work / "mutant-layering"
shutil.copytree(RI / "src", mut / "src")
shutil.copytree(RI / "tests", mut / "tests")
shutil.copy(RI / "pyproject.toml", mut / "pyproject.toml")
dl = mut / "src" / "mfp" / "download.py"
dl.write_text(dl.read_text(encoding="utf-8") + "\nimport mfp.sheet  # mutant: core knows an extension\n",
              encoding="utf-8")
env2 = dict(ENV, PYTHONPATH=str(mut / "src"))
good = subprocess.run([sys.executable, "-X", "utf8", "-m", "pytest", "-q", "-p", "no:cacheprovider",
                       "tests/unit/test_layering.py"], cwd=RI, env=ENV, text=True, encoding="utf-8",
                      errors="replace", capture_output=True)
bad = subprocess.run([sys.executable, "-X", "utf8", "-m", "pytest", "-q", "-p", "no:cacheprovider",
                      "tests/unit/test_layering.py"], cwd=mut, env=env2, text=True, encoding="utf-8",
                     errors="replace", capture_output=True)
tg, tb = tally(good.stdout), tally(bad.stdout)
check("K1b layering test is two-sided", good.returncode == 0 and bad.returncode != 0 and tb["failed"] > 0,
      f"shipped: failed={tg['failed']} passed={tg['passed']} | mutant (core imports mfp.sheet): "
      f"failed={tb['failed']} passed={tb['passed']}")

# ---------------------------------------------------------------- K2 mfp sheet on a synthetic clip
ffmpeg = shutil.which("ffmpeg")
check("K2 precondition: ffmpeg on PATH", ffmpeg is not None, str(ffmpeg))
if ffmpeg:
    def make(name: str, colours: list[str], seg: float) -> Path:
        out = work / name
        ins, parts = [], []
        for i, c in enumerate(colours):
            ins += ["-f", "lavfi", "-i", f"color=c={c}:s=320x180:r=25:d={seg}"]
            parts.append(f"[{i}:v]drawbox=x=40+{i * 20}:y=60:w=80:h=60:color=white:t=fill[v{i}]")
        chain = ";".join(parts) + ";" + "".join(f"[v{i}]" for i in range(len(colours))) \
            + f"concat=n={len(colours)}:v=1:a=0[v]"
        subprocess.run([ffmpeg, "-v", "error", "-y", *ins, "-f", "lavfi", "-i",
                        f"sine=frequency=440:duration={seg * len(colours)}", "-filter_complex", chain,
                        "-map", "[v]", "-map", f"{len(colours)}:a", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-shortest", str(out)], check=True, stdin=subprocess.DEVNULL)
        return out

    def sheet(video: Path, subs: Path | None, src: Path = RI / "src") -> tuple[dict, str]:
        cmd = [sys.executable, "-X", "utf8", "-m", "mfp", "sheet", str(video), "--json",
               "--out", str(video.with_suffix("")) + "-sheet.png", "--sheets", "1"]
        if subs:
            cmd += ["--subs", str(subs)]
        p = subprocess.run(cmd, cwd=work, env=dict(ENV, PYTHONPATH=str(src)), text=True, encoding="utf-8",
                           errors="replace", capture_output=True, stdin=subprocess.DEVNULL)
        lines = p.stdout.strip().splitlines()
        if not lines:
            # No JSON at all: mfp failed before it could answer (an Ubuntu cold run on 2026-12-11 hit an
            # import error here). Name that cause instead of crashing, and hand back an empty result that
            # every K2 check below fails on, so K3-K5 still run.
            tail = (p.stderr.strip().splitlines() or ["(no stderr)"])[-1]
            check(f"K2 mfp sheet answered on stdout ({video.name})", False,
                  f"exit {p.returncode}, no JSON on stdout; last stderr line: {tail}")
            return {"cutTimes": [], "cells": [], "cuts": None, "manifest": None}, ""
        data = json.loads(lines[-1])
        manifest = Path(data["manifest"]).read_text(encoding="utf-8") if data.get("manifest") else ""
        return data, manifest

    cuts_v = make("cuts.mp4", ["red", "blue", "green", "yellow", "purple", "orange", "cyan", "gray"], 2.0)
    static_v = make("static.mp4", ["gray"], 12.0)
    srt = work / "cuts.srt"
    srt.write_text("1\n00:00:01,000 --> 00:00:03,000\nfirst line.\n\n2\n00:00:09,000 --> 00:00:10,000\n"
                   "second line.\n", encoding="utf-8")
    d1, m1 = sheet(cuts_v, srt)
    found = sorted(round(x) for x in d1["cutTimes"])
    check("K2a known cuts are found (positive)", found == [2, 4, 6, 8, 10, 12, 14],
          f"cutTimes rounded = {found} (expected 7 cuts at 2..14); cells={len(d1['cells'])}")
    d2, _ = sheet(static_v, None)
    check("K2b static clip has no cuts (negative)", d2["cuts"] == 0, f"cuts = {d2['cuts']} (expected 0)")
    has_lines = "first line." in m1 and "second line." in m1
    d3, m3 = sheet(cuts_v, None)
    check("K2c caption lines attach only when words are given",
          has_lines and "first line." not in m3 and "speech NOT covered" in m3,
          f"with --subs: lines in manifest={has_lines}; without: lines={'first line.' in m3}, "
          f"'speech NOT covered' flagged={'speech NOT covered' in m3}")
    # mutant: raise the cut-score floor so no cut can pass -> the positive control must stop firing
    msrc = work / "mutant-sheet-src"
    shutil.copytree(RI / "src", msrc)
    sp = msrc / "mfp" / "sheet.py"
    sp.write_text(sp.read_text(encoding="utf-8").replace("CUT_SCORE_FLOOR = 12.0", "CUT_SCORE_FLOOR = 250.0"),
                  encoding="utf-8")
    dm, _ = sheet(cuts_v, srt, src=msrc)
    check("K2d positive control is live (mutant floor=250)", d1["cuts"] == 7 and dm["cuts"] != 7,
          f"shipped cuts = {d1['cuts']} | mutant cuts = {dm['cuts']} (the shipped value must differ)")
    img = Path(str(cuts_v.with_suffix("")) + "-sheet.png")
    check("K2e sheet image is written", img.is_file() and img.stat().st_size > 5000,
          f"{img.name} = {img.stat().st_size if img.is_file() else 0} bytes")

# ---------------------------------------------------------------- K3 kit file set
kit = RI / "kits" / "post-brief"
declared = set(json.loads((kit / "kit.json").read_text(encoding="utf-8"))["files"])
actual = {p.name for p in kit.iterdir() if p.is_file()}
check("K3a kit.json files == files on disk (shipped)", declared == actual,
      f"declared={len(declared)} actual={len(actual)} diff={sorted(declared ^ actual)}")
(kit / "stray.txt").write_text("x", encoding="utf-8")
actual2 = {p.name for p in kit.iterdir() if p.is_file()}
check("K3b a stray file is detected (mutant)", declared != actual2,
      f"declared={len(declared)} actual={len(actual2)} diff={sorted(declared ^ actual2)}")
(kit / "stray.txt").unlink()

# ---------------------------------------------------------------- K4 mfp runs no model
SDK = re.compile(r"^\s*(?:import|from)\s+(anthropic|openai|google\.generativeai|google\.genai|mistralai|cohere|"
                 r"ollama|litellm|langchain\w*|transformers|torch)\b", re.M)


def sdk_hits(root: Path) -> list[str]:
    return [f"{p.relative_to(root)}:{m.group(1)}" for p in root.rglob("*.py")
            for m in SDK.finditer(p.read_text(encoding="utf-8", errors="replace"))]


h = sdk_hits(RI / "src")
plant = work / "plant"
plant.mkdir()
(plant / "x.py").write_text("import anthropic\n", encoding="utf-8")
hp = sdk_hits(plant)
n_py = sum(1 for _ in (RI / "src").rglob("*.py"))
check("K4 no model SDK is imported by src (two-sided)", h == [] and len(hp) == 1,
      f"src ({n_py} .py files) hits = {len(h)} | planted `import anthropic` hits = {len(hp)}")

# ---------------------------------------------------------------- K5 node checks (optional)
if RUN_NODE:
    npm = shutil.which("npm")
    for sub in ("gui", "electron"):
        d = RI / sub
        a = run([npm or "npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=d, timeout=900)
        c = run([npm or "npm", "run", "check"], cwd=d, timeout=900)
        plain = re.sub(r"\x1b\[[0-9;]*m", "", c.stdout)
        files = re.search(r"Test Files\s+(\d+) passed", plain)
        tests = re.search(r"Tests\s+(\d+) passed", plain)
        check(f"K5 {sub}: npm ci + npm run check",
              a.returncode == 0 and c.returncode == 0 and bool(tests),
              f"vitest test files passed = {files.group(1) if files else 'n/a'}, tests passed = "
              f"{tests.group(1) if tests else 'n/a'}")
else:
    print("SKIP  K5 node checks (pass --node to run npm ci + npm run check in gui/ and electron/)")

bad_n = [n for n, ok in results if not ok]
print(f"\nSUMMARY: {len(results) - len(bad_n)}/{len(results)} controls pass" + (f"; FAILED: {bad_n}" if bad_n else ""))
sys.exit(1 if bad_n else 0)

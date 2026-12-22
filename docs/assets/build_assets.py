"""Regenerate every README image from the shipped program's real output (no hand-made picture).

Usage (from the repo root):  python -X utf8 docs/assets/build_assets.py [--only flow|hero|gui]

flow  renders flow.zh-TW.png / flow.en.png: runs `node docs/assets/flow.build.mjs --selftest` for both
      languages, builds the SVGs, checks in the browser that every text sits inside its node (with a
      known-bad copy that must fail), then screenshots them @2x.
hero  runs the shipped `mfp sheet` (reference-impl/src, no install) on docs/assets/demo/fanout-demo.mp4 with
      its demo caption file, then composes hero.png from the real poster frame and the real sheet.
gui   starts `mfp serve` (loopback API) and the shipped GUI's vite dev server against an ISOLATED APPDATA
      seeded by reference-impl/scripts/seed_demo.py, screenshots four views with playwright chromium, and
      stops both servers. These are BROWSER renders of the React app, not Electron window captures.
No argument = all three. Offline: nothing touches the network except `npm ci` for gui/ (cached in _scratch/).

Outputs (docs/assets/): flow.zh-TW.png, flow.en.png, hero.png, gui-queue.png, gui-first-run.png,
gui-explain.png, gui-diagnostics.png.
Needs: Python 3.12+ and the packages of verify/requirements.txt, playwright + chromium
(python -m playwright install chromium), Node.js on PATH (tested with v24.22.1), ffmpeg + ffprobe on PATH, ports 47821 and 5173 free.
The pages use local fonts only; without a CJK serif font installed the type differs, the content does not.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parents[2]
ASSETS = REPO / "docs" / "assets"
SRC = ASSETS / "src"
RI = REPO / "reference-impl"
DEMO = ASSETS / "demo"

FIT_JS = """() => {
  const box = (e) => e.getBoundingClientRect(), bad = [];
  for (const t of document.querySelectorAll('[data-name],[data-role]')) {
    const id = t.dataset.name || t.dataset.role, n = document.querySelector(`[data-node="${id}"]`);
    const a = box(t), b = box(n);
    const dia = n.tagName === 'path', cx = (b.left + b.right) / 2, cy = (b.top + b.bottom) / 2;
    const dy = Math.max(Math.abs(a.top - cy), Math.abs(a.bottom - cy));
    const half = dia ? (b.width / 2) * (1 - dy / (b.height / 2)) : b.width / 2;
    const l = cx - half, r = cx + half;
    if (a.left < l + 4 || a.right > r - 4 || a.top < b.top || a.bottom > b.bottom) bad.push(`text of ${id} outside its node`);
  }
  for (const g of document.querySelectorAll('[data-chip]')) {
    const r = box(g.querySelector('rect'));
    for (const t of g.querySelectorAll('text')) { const a = box(t);
      if (a.left < r.left || a.right > r.right + 0.5) bad.push(`chip ${g.dataset.chip} text overflows`); }
  }
  for (const g of document.querySelectorAll('[data-label]')) {
    const a = box(g), r = box(document.querySelector(`[data-group="${g.dataset.label}"]`));
    if (a.right > r.right - 8) bad.push(`group label ${g.dataset.label} overflows`);
  }
  return bad;
}"""


def build_flow() -> None:
    for lang in ("zh-TW", "en"):  # each language has its own geometry, so each runs its own controls
        st = subprocess.run(["node", str(ASSETS / "flow.build.mjs"), "--selftest", "--lang", lang],
                            capture_output=True, text=True, encoding="utf-8")
        print(f"selftest {lang}:\n{st.stdout.strip()}")
        if st.returncode:
            sys.exit(f"flow.build.mjs --selftest --lang {lang} failed")
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(device_scale_factor=2)
        for lang in ("zh-TW", "en"):
            b = subprocess.run(["node", str(ASSETS / "flow.build.mjs"), "--lang", lang],
                               capture_output=True, text=True, encoding="utf-8")
            print(b.stdout.strip())
            if b.returncode:
                sys.exit(f"flow {lang}: model asserts failed")
            svg = (ASSETS / f"flow.{lang}.svg").read_text(encoding="utf-8")
            w, h = (int(float(x)) for x in re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg).groups())
            page.set_viewport_size({"width": w, "height": h})
            page.set_content(f"<html><body style='margin:0'>{svg}</body></html>")
            bad = page.evaluate(FIT_JS)
            shrunk = re.sub(r'(<rect data-node="LOC" x=")([\d.]+)(" y="[\d.]+" width=")([\d.]+)',
                            lambda m: f"{m[1]}{float(m[2]) + float(m[4]) / 2 - 20}{m[3]}40", svg, count=1)
            page.set_content(f"<html><body style='margin:0'>{shrunk}</body></html>")
            ctl = page.evaluate(FIT_JS)
            print(f"text-fit {lang}: real {len(bad)} problem(s); known-bad (LOC shrunk to 40 px) "
                  f"{len(ctl)} problem(s) -> {'ok' if not bad and ctl else 'FAIL'}")
            if bad or not ctl:
                sys.exit(f"flow {lang}: text-fit {bad or 'control silent'}")
            page.set_content(f"<html><body style='margin:0'>{svg}</body></html>")
            page.screenshot(path=str(ASSETS / f"flow.{lang}.png"), clip={"x": 0, "y": 0, "width": w, "height": h})
            print(f"wrote docs/assets/flow.{lang}.png ({w}x{h} css px, @2x)")
        browser.close()


def build_hero() -> None:
    work = Path(tempfile.mkdtemp(prefix="mfrk-hero-"))
    try:
        for f in ("fanout-demo.mp4", "fanout-demo.srt"):
            shutil.copy(DEMO / f, work / f)
        env = dict(os.environ, PYTHONPATH=str(RI / "src"), PYTHONIOENCODING="utf-8",
                   APPDATA=str(work / "appdata"), LOCALAPPDATA=str(work / "local"), HOME=str(work),
                   USERPROFILE=str(work))
        p = subprocess.run([sys.executable, "-X", "utf8", "-m", "mfp", "sheet", "fanout-demo.mp4", "--subs",
                            "fanout-demo.srt", "--out", "fanout-demo-sheet.png", "--json"], cwd=work, env=env,
                           capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL)
        if p.returncode:
            sys.exit(f"mfp sheet failed: {p.stderr[-800:]}")
        data = json.loads(p.stdout.strip().splitlines()[-1])
        n_cells = len(data["cells"])
        print(f"mfp sheet: {n_cells} cells, {data['cuts']} cuts, audio={bool(data.get('audio'))}")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "4", "-i", str(work / "fanout-demo.mp4"), "-frames:v", "1",
                        str(work / "poster.png")], check=True, stdin=subprocess.DEVNULL)
        pr = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height:format=duration",
                             "-of", "json", str(work / "fanout-demo.mp4")], capture_output=True, text=True, check=True)
        j = json.loads(pr.stdout)
        v = next(s for s in j["streams"] if "width" in s)
        meta = (f"fanout-demo.mp4<br>{float(j['format']['duration']):.0f} s · {v['width']}x{v['height']}<br>"
                f"fanout-demo.srt · 6 lines (written for this demo)")
        pages = work / "_pages"
        pages.mkdir()
        shutil.copy(SRC / "base.css", pages / "base.css")
        shutil.copy(work / "poster.png", pages / "poster.png")
        shutil.copy(work / "fanout-demo-sheet.png", pages / "sheet.png")
        text = (SRC / "hero.html").read_text(encoding="utf-8")
        cues = re.findall(r"(\d\d:\d\d:\d\d),\d+ --> \d\d:\d\d:\d\d,\d+\n(.+)", (DEMO / "fanout-demo.srt").read_text(encoding="utf-8"))
        srt_html = "".join(f"<i>{t[3:]}</i>{x}" for t, x in cues[:4])
        for k, val in {"SRT": srt_html, "POSTER": "poster.png", "SHEET": "sheet.png", "META": meta, "CELLS": str(n_cells),
                       "CMD": "$ mfp sheet fanout-demo.mp4 --subs fanout-demo.srt"}.items():
            text = text.replace("{{" + k + "}}", val)
        left = re.findall(r"\{\{(\w+)\}\}", text)
        if left:
            sys.exit(f"hero: unfilled slots {left}")
        (pages / "hero.html").write_text(text, encoding="utf-8")
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": 1200, "height": 1000}, device_scale_factor=1.5)
            page.goto((pages / "hero.html").as_uri())
            page.wait_for_load_state("networkidle")
            geo = page.evaluate("""() => { const b = document.body.getBoundingClientRect();
              const over = [...document.querySelectorAll('body *')].filter(e => e.getBoundingClientRect().right > b.right + 0.5)
                .map(e => e.tagName + '.' + e.className);
              return {h: Math.ceil(b.height), over}; }""")
            if geo["over"]:
                sys.exit(f"hero: elements overflow the canvas: {geo['over'][:5]}")
            page.screenshot(path=str(ASSETS / "hero.png"), clip={"x": 0, "y": 0, "width": 1200, "height": geo["h"]})
            print(f"wrote docs/assets/hero.png (1200x{geo['h']} css px, @1.5x)")
            browser.close()
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _port_free(port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def _wait(url: str, secs: int = 60) -> None:
    end = time.time() + secs
    while time.time() < end:
        try:
            urllib.request.urlopen(url, timeout=2).read()
            return
        except Exception:
            time.sleep(0.5)
    sys.exit(f"timeout waiting for {url}")


def _kill(p: subprocess.Popen) -> None:
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)


def build_gui() -> None:
    for port in (47821, 5173):
        if not _port_free(port):
            sys.exit(f"port {port} is in use; stop whatever listens there and rerun")
    scratch = REPO / "_scratch" / "gui"
    # Only node_modules is cached. The source is copied every time: a cached copy kept photographing the first
    # release's sentences.
    lock = scratch / "package-lock.json"
    installed = (scratch / "node_modules").exists() and lock.exists() \
        and lock.read_bytes() == (RI / "gui" / "package-lock.json").read_bytes()
    shutil.rmtree(scratch / "src", ignore_errors=True)
    shutil.copytree(RI / "gui", scratch, ignore=shutil.ignore_patterns("node_modules", "dist"), dirs_exist_ok=True)
    if not installed:
        subprocess.run("npm ci --no-audit --no-fund", cwd=scratch, shell=True, check=True)
    work = Path(tempfile.mkdtemp(prefix="mfrk-gui-"))
    appdata = work / "appdata"
    qpath = appdata / "media-fetch-pipeline" / "queue.json"
    env = dict(os.environ, PYTHONPATH=str(RI / "src"), PYTHONIOENCODING="utf-8", APPDATA=str(appdata),
               LOCALAPPDATA=str(work / "local"), HOME=str(work), USERPROFILE=str(work))
    procs: list[subprocess.Popen] = []
    try:
        subprocess.run([sys.executable, "-X", "utf8", str(RI / "scripts" / "seed_demo.py"), "--path", str(qpath)],
                       env=env, check=True, capture_output=True)
        api = subprocess.Popen([sys.executable, "-X", "utf8", "-m", "mfp", "serve"], env=env, cwd=work,
                               stdout=open(work / "api.log", "w"), stderr=subprocess.STDOUT)
        procs.append(api)
        _wait("http://127.0.0.1:47821/v1/health")
        vite = subprocess.Popen("npm run dev", cwd=scratch, shell=True, env=env,
                                stdout=open(work / "vite.log", "w"), stderr=subprocess.STDOUT)
        procs.append(vite)
        _wait("http://localhost:5173/")
        # the bottom status bar names the machine's output folder: every shot is cropped above it
        clip = {"x": 0, "y": 0, "width": 1280, "height": 764}
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            p = b.new_page(viewport={"width": 1280, "height": 800}, device_scale_factor=1)
            p.goto("http://localhost:5173/")
            p.wait_for_timeout(1800)
            start = p.get_by_role("button", name="開始使用")
            if start.count():
                # the tool check has no fixed length: wait for its result, not for a number of seconds
                p.get_by_text("Chrome 瀏覽器").wait_for(timeout=60000)
                p.screenshot(path=str(ASSETS / "gui-first-run.png"), clip=clip)
                start.click()
                p.wait_for_timeout(600)
            p.screenshot(path=str(ASSETS / "gui-queue.png"), clip=clip)
            p.get_by_role("button", name="設定").click()
            p.wait_for_timeout(500)
            p.get_by_text("這台機器現在的狀況").click()
            p.get_by_text("Chrome 瀏覽器").first.wait_for(timeout=60000)
            p.get_by_text("檢查中…").first.wait_for(state="hidden", timeout=60000)
            p.wait_for_timeout(300)
            p.screenshot(path=str(ASSETS / "gui-diagnostics.png"), clip=clip)
            p.get_by_role("button", name="關閉設定").click()
            p.wait_for_timeout(400)
            p.get_by_role("button", name="延伸工具").click()
            p.get_by_text("貼文解說").first.click()
            p.wait_for_timeout(1000)
            ok = p.get_by_role("button", name="知道了，開始使用")
            if ok.count():
                ok.click()
                p.wait_for_timeout(500)
            p.screenshot(path=str(ASSETS / "gui-explain.png"), clip={**clip, "height": 345})
            b.close()
        for n in ("gui-first-run", "gui-queue", "gui-diagnostics", "gui-explain"):
            print(f"wrote docs/assets/{n}.png (1280x{345 if n.endswith('explain') else 764} css px)")
    finally:
        for pr in procs:
            _kill(pr)
        shutil.rmtree(work, ignore_errors=True)


def main() -> int:
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
    if only not in (None, "flow", "hero", "gui"):
        sys.exit("usage: build_assets.py [--only flow|hero|gui]")
    if only in (None, "flow"):
        build_flow()
    if only in (None, "hero"):
        build_hero()
    if only in (None, "gui"):
        build_gui()
    return 0


if __name__ == "__main__":
    sys.exit(main())

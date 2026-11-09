# PSM Batch 2 / G6 — Electron shell, Python sidecar, portable build

Date: 2026-08-12
Status: build-ready spec. Implementation NOT started (deferred to a separate session).
Upstream: `psm-batch2-gui.md` (§2 stack, §3 layout, §4.1 API, §16 degradation), `psm-batch1-core.md` (§4.6 config).
Prior art: `<WORKSPACE>/KnowYourSing` — the user's own working Electron + Python sidecar + PyInstaller pipeline. Read before implementing; this spec deliberately mirrors its shape.

> **Scope note.** G5 (Settings + Doctor panels) is a separate milestone and is
> not required by anything here. G6 can land before or after it.

---

## 0. Measured basis (2026-08-12)

Everything below rests on these, checked locally rather than recalled:

| Fact | Value | How checked |
|---|---|---|
| electron latest | 43.4.0 | `npm view electron version` |
| electron-builder latest | 26.15.3 | `npm view electron-builder version` |
| PyInstaller latest | 6.22.0 | `pip index versions pyinstaller` |
| PyInstaller installed here | **no** | `python -m PyInstaller --version` → no module |
| concurrently / wait-on / cross-env | 10.0.4 / 9.1.0 / 10.1.0 | `npm view` |
| Working reference pipeline | electron 43.2.0 + electron-builder 26.15.3 + PyInstaller onefile | `KnowYourSing/apps/desktop/package.json`, `KnowYourSing/scripts/build-sidecar.ps1` |
| GUI build output | 219.77 kB JS / 7.00 kB CSS, 60 modules | `npm run build` in `gui/`, this session |

Node 24.14.1 / npm 11.11.0, Python 3.12.7. **Re-verify the version rows before
starting: they rot.**

---

## 1. Scope & Non-Goals

**Deliverable**: a double-clickable Windows application that runs the whole
product with no Python installed on the target machine.

**In scope**
- Electron main process, preload, sidecar supervisor
- `mfp serve` extensions the shell needs: ephemeral port, ready handshake, parent-death exit, static SPA hosting
- PyInstaller packaging of the Python core into one executable
- electron-builder `portable` target (nsis ruled out, O-9)
- Single-instance and single-queue-writer enforcement
- `開啟資料夾` — the capability G4 could not provide from a browser
- Reusable dev/build/test/watch scripts (already delivered, §12)

**Non-goals**
- Auto-update (no signing identity, no update server; explicitly out)
- Code signing — the build is unsigned and SmartScreen will warn (§10.3)
- macOS / Linux targets. Windows-only, per batch 1.
- Bundling Chrome, yt-dlp, gallery-dl or ffmpeg. These stay external and are
  reported by `mfp doctor`; see §9.3 for why.
- Any change to the `/v1` contract. G6 adds a transport host, not endpoints.

---

## 2. The one architectural decision

**The sidecar serves the SPA. Electron loads `http://127.0.0.1:<port>/`.**

The obvious alternative — `loadFile()` on the built `index.html` — is rejected,
and the reason is the O-3 loopback guard:

| Renderer origin | `Origin` sent | `Sec-Fetch-Site` sent | Guard verdict |
|---|---|---|---|
| `file://…/index.html` | `null` | `cross-site` | **403 `cross_origin_denied`** |
| `app://…` custom scheme | `app://…` | `cross-site` | **403 `forbidden_host`** |
| `http://127.0.0.1:<port>/` | `http://127.0.0.1:<port>` | `same-origin` | **pass** |

The `file://` and `app://` rows are *predicted* from `server/security.py`'s
rules, not measured — but the chosen design removes any dependence on that
prediction being right, which is the point. Serving the SPA from the sidecar
makes renderer and API the same origin, so:

- the guard needs no exception, no `file://` allowlist, no token;
- dev and production use the same security model;
- the §16 fallback ("run `mfp serve` and open a browser") is not a separate
  code path — it is literally the same server, so it cannot rot unnoticed.

**Consequence**: `create_app()` grows an optional static mount. That is the
only backend change this decision forces.

---

## 3. Repository layout (additions)

```
electron/
  package.json              <- separate from gui/package.json; see §3.1
  tsconfig.json
  main.ts                   §5
  preload.cts               §6   (.cts: preload must be CommonJS)
  sidecar.ts                §4
  contracts.ts              §6.1 (the IPC surface, shared with the renderer)
  build/
    icon.png                1024x1024 source; electron-builder derives .ico
build/
  pyinstaller/              PyInstaller work dir (gitignored)
release/
  sidecar/                  mfp-sidecar.exe lands here (gitignored)
  windows/                  installer + portable exe (gitignored)
scripts/                    §12 — already delivered
src/mfp/
  serve.py                  extended per §7
  server/app.py             static mount per §7.4
```

### 3.1 Why `electron/` has its own `package.json`

`gui/` is a browser bundle; `electron/` is a Node program. Merging them means
one `node_modules` where a renderer file can `import { app } from "electron"`
and only fail at runtime. Separate manifests make that a resolution error at
build time.

electron-builder runs from `electron/` and pulls the renderer in as a build
input (`gui/dist`), not as a dependency.

---

## 4. Sidecar supervisor (`electron/sidecar.ts`)

### 4.1 Lifecycle contract

```
spawn ──► [stdout: one JSON line] ──► ready(port) ──► window.loadURL
   │                                                        │
   │ exit before ready ──► startup failure dialog (§8.1)     │
   │                                                        ▼
   └──────────────── app quit ──► stdin closed ──► sidecar exits
```

**Readiness is a handshake, not a poll.** The sidecar prints exactly one line
to stdout and nothing else ever:

```json
{"event":"ready","port":51877,"apiVersion":1,"pid":24188}
```

Polling `/health` in a loop would have to guess a port it does not know and a
timeout it cannot justify. The handshake gives the port *and* the readiness
signal in one event. (Same mechanism as `KnowYourSing/apps/desktop/electron/sidecar.ts`.)

**Port is ephemeral (`--port 0`)**, chosen by the OS. Three things this buys:

1. No collision with a standalone `mfp serve` already on 47821.
2. No collision with anything else on the machine — a fixed port is a bug
   report waiting to happen.
3. A local attacker must find the port, where a fixed 47821 is free. This does
   **not** change the O-3 ruling (no token): it is strictly additive, and a
   hostile local process remains outside the threat model.

**Shutdown is parent-death-driven.** The sidecar is spawned with
`stdio: ["pipe", "pipe", "pipe"]` and reads stdin. When Electron dies —
cleanly, by crash, or by Task Manager — the pipe closes, the sidecar sees EOF
and exits. `app.on("before-quit")` also kills it explicitly; the EOF path is
the backstop for the case where `before-quit` never runs.

An abrupt kill is already safe: every mutating endpoint persists before
responding (G3), and INV-4 demotes `PROBING`/`DOWNLOADING` to `PAUSED` on
load. **Do not add a graceful-shutdown drain** — it would add a failure mode
to protect state that is already protected.

### 4.2 Class surface

```ts
class Sidecar {
  get baseUrl(): string;          // throws if not ready
  get ready(): boolean;
  get lastError(): string | null;
  start(): Promise<void>;         // idempotent
  stop(): void;
  readonly diagnostics: string;   // last 4000 chars of stderr, for §8.1
}
```

`diagnostics` exists because a sidecar that dies at startup prints its reason
to stderr and then is gone. Without capturing it the user gets "啟動失敗" and
nothing else, which is unactionable.

### 4.3 Executable resolution

| Mode | Executable | Args |
|---|---|---|
| packaged | `process.resourcesPath/sidecar/mfp-sidecar.exe` | `serve --port 0 --ready-json --exit-on-stdin-eof --gui-dist <resources>/gui` |
| dev | `<repo>/.venv/Scripts/python.exe` | `-m mfp serve --port 0 --ready-json --exit-on-stdin-eof` |

Dev mode omits `--gui-dist`: the renderer comes from the Vite dev server, so
the sidecar serves API only. This is the one place dev and production differ,
and it is deliberate — hot reload is worth it. §11 acceptance covers the
packaged path separately for exactly this reason.

Missing `.venv` in dev, or missing `mfp-sidecar.exe` when packaged, must
produce the §8.1 dialog naming the expected path — not a stack trace.

### 4.4 Startup timeout

20 s dev, 60 s packaged. The packaged figure is larger because a onefile
PyInstaller binary unpacks to `%TEMP%` on first run, and on a cold disk with
real-time AV scanning that is slow. **Do not tune this down without measuring
on a cold machine** — a timeout that fires on a slow first launch turns a
working build into a broken one.

---

## 5. Main process (`electron/main.ts`)

```ts
app.requestSingleInstanceLock()      // second launch focuses the first window
app.whenReady()
  → acquireQueueLock()               // §5.1
  → sidecar.start()                  // failure → §8.1 dialog, app still opens
  → createWindow()
  → window.loadURL(sidecar.baseUrl)
app.on("before-quit", () => { sidecar.stop(); releaseQueueLock(); })
```

**Window**: 1180×760, min 900×560, `autoHideMenuBar: true`,
`backgroundColor: "#f7f5f2"` (the `--surface` token, so the first paint is not
a white flash against a warm-paper UI), `show: false` until `ready-to-show`.

**webPreferences are non-negotiable**: `contextIsolation: true`,
`nodeIntegration: false`, `sandbox: true`. The renderer is loaded over HTTP;
anything less would give a compromised page Node privileges.

**Navigation lockdown.** `will-navigate` and `setWindowOpenHandler` must reject
every URL whose origin is not the sidecar's, and route external links to
`shell.openExternal`. Without this, one bad link in a caption turns the app
window into an uncontrolled browser holding Electron privileges.

### 5.1 Single-queue-writer lock

Single-instance covers two Electron windows. It does **not** cover Electron
running while the user also has a standalone `mfp serve` open — and both write
the same `%APPDATA%/media-fetch-pipeline/queue.json`. Two writers on one JSON
file is corruption.

`serve.py` acquires an exclusive lock file `queue.lock` beside `queue.json`
(`O_CREAT|O_EXCL`, PID + start time inside) and releases it on exit. A stale
lock whose PID is gone is reclaimed. If the lock is held by a live process,
`mfp serve` exits with a new `queue_locked` error naming the holding PID, and
the Electron shell shows the §8.1 dialog with that message.

This is the only new error the milestone introduces. Add it to the taxonomy
with exit code 1 and HTTP 409.

---

## 6. Preload & IPC (`electron/preload.cts`)

The renderer already talks to `/v1` directly over HTTP, and that stays. IPC
carries **only what a web page cannot do**:

```ts
window.mfpDesktop = {
  readonly isDesktop: true,
  openPath(absolutePath: string): Promise<{ ok: boolean; error?: string }>,
  showInFolder(absolutePath: string): Promise<void>,
  getVersions(): Promise<{ app: string; electron: string; chrome: string }>,
}
```

`window.mfpDesktop` is **absent** in browser mode. This is the swappable
interface the GUI already anticipates: `RowActions.tsx` renders 複製路徑 today
and must switch to 開啟資料夾 when `window.mfpDesktop?.openPath` exists.
Feature-detect the capability; never sniff the user agent.

### 6.1 Path safety — the one real security rule here

`openPath` receives a path from the renderer. It **must** verify the path is
inside the configured `outputRoot` before handing it to `shell.openPath`, and
reject otherwise. `shell.openPath` on an arbitrary path executes it if it is
executable. Reuse the containment logic already proven in `naming.py`
(`realpath` + separator-terminated prefix, including the bare-drive-root case
fixed in batch 1).

Implement the check in the **main** process. A check in the renderer is not a
check.

### 6.2 GUI-side change (small, in `gui/`)

Add `shared/lib/desktop.ts` exposing a typed, feature-detected accessor, and
one new `features/open-output/` slice. `entities/task/ui/TaskRow.tsx` stays
untouched — it already takes `actions` as a slot, which is exactly what that
slot was for.

---

## 7. `mfp serve` extensions

### 7.1 New flags

| Flag | Meaning |
|---|---|
| `--port 0` | Bind an OS-assigned port (already accepted; must actually work — see 7.2) |
| `--ready-json` | Print one `{"event":"ready",…}` line to stdout when listening |
| `--exit-on-stdin-eof` | Exit when stdin closes (parent died) |
| `--gui-dist <dir>` | Serve this directory as the SPA at `/` |

Every one is opt-in. A bare `mfp serve` behaves exactly as it does today.

### 7.2 Getting the bound port

`uvicorn.run()` binds internally and never reports the chosen port, so
`--port 0` cannot be implemented through it. Create the socket first and hand
it over:

```python
sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
sock.bind((host, port))
bound_port = sock.getsockname()[1]
emit_ready(bound_port)                      # BEFORE serving, after binding
uvicorn.Server(config).run(sockets=[sock])
```

The ready line is emitted **after bind and before serve**. Emitting after
`run()` is impossible (it blocks) and emitting before bind would announce a
port that might fail to bind.

**Do not set `SO_REUSEADDR` on Windows expecting Unix semantics** — on Windows
it permits hijacking a live listener. Prefer `SO_EXCLUSIVEADDRUSE`, or omit the
option entirely; with `--port 0` it buys nothing anyway.

### 7.3 stdin EOF watcher

A daemon thread doing a blocking `sys.stdin.buffer.read(1)`; on EOF or error it
calls `os._exit(0)`. `os._exit`, not `sys.exit`: the parent is already gone,
there is nothing to unwind gracefully for, and a hung atexit handler would
leave exactly the orphan this mechanism exists to prevent.

### 7.4 Static SPA mount

```python
if gui_dist is not None:
    app.mount("/", StaticFiles(directory=gui_dist, html=True), name="gui")
```

Mounted **last**, after both `/v1` routers, so an API path can never be
shadowed by a file of the same name. Add a test asserting `/v1/health` still
returns JSON with a `gui_dist` present — that ordering is exactly the kind of
thing a later refactor silently breaks.

A missing or empty `gui_dist` is a hard startup error, not a silent skip: an
Electron window pointed at a server with no SPA renders a blank page, which is
the failure mode batch 1 §14.1 forbids.

---

## 8. Failure modes — every one must announce itself

### 8.1 Startup failures (dialog, before or instead of the window)

| Failure | Detection | What the user sees |
|---|---|---|
| Sidecar exe missing | `existsSync` | 「找不到核心程式」＋ the expected path |
| `.venv` missing (dev) | `existsSync` | 「找不到專案 Python 環境」＋ setup command |
| Sidecar exits before ready | `exit` before ready line | 「核心程式提前結束（code）」＋ last stderr |
| Ready timeout | timer | 「核心程式啟動逾時」＋ how to retry, ＋ stderr |
| Queue locked (§5.1) | `queue_locked` on stderr | 「另一個 media-fetch-pipeline 正在執行（PID n）」 |
| Port bind refused | bind error | 「無法在本機開啟連接埠」＋ the OS error |

Each dialog offers **重試** and **結束**. A dialog with only 確定 on a startup
failure leaves the user with a dead app and no next step.

### 8.2 Runtime failures

- **Sidecar dies while running** → the SPA's existing SSE status indicator goes
  to 已中斷 (already built in G4), and main shows a non-modal banner offering
  restart. Do not silently respawn: a crash loop that reconnects invisibly is
  how a reproducible bug becomes unreproducible.
- **Renderer fails to load** → `did-fail-load` shows a diagnostic page, never a
  blank window.
- **Unhandled main-process exception** → log to
  `%APPDATA%/media-fetch-pipeline/logs/main.log`, show a dialog with the log
  path. A silent crash is the worst outcome available.

---

## 9. Packaging

### 9.1 PyInstaller

```
--onefile --name mfp-sidecar
--distpath release/sidecar  --workpath build/pyinstaller  --specpath build/pyinstaller
--paths src  --hidden-import mfp.server.app  --hidden-import mfp.server.routes_queue
--hidden-import mfp.server.routes_config  --hidden-import uvicorn.logging
--hidden-import uvicorn.loops.auto --hidden-import uvicorn.protocols.http.auto
--hidden-import uvicorn.lifespan.on
--exclude-module pytest --exclude-module _pytest
--noconfirm --clean
```

uvicorn resolves its loop and protocol implementations **by string at runtime**,
so PyInstaller's static analysis cannot see them. Omitting those hidden imports
produces a binary that builds cleanly and dies on first run. This is the single
most likely way this milestone fails; the smoke test in §11.2 exists for it.

`--onefile` matches the proven pipeline. Cost: unpack-to-`%TEMP%` on every
launch, which is why §4.4's timeout is 60 s. If cold start proves unacceptable,
switching to `--onedir` is a contained change — sidecar path and
`extraResources` only.

**Known carry-over that becomes live here**: `default_deps_lock_path()` walks
up from `src/mfp/` and only resolves in a dev layout, so a packaged build finds
no `deps.lock.json`. It degrades to `null` rather than failing (batch 1), so
this is a Doctor-accuracy defect, not a crash. Fix it in this milestone or
record it as accepted.

### 9.2 electron-builder

```jsonc
{
  "appId": "io.github.wizerdbache.mediafetchpipeline",
  "productName": "媒體擷取",
  "asar": true,
  "directories": { "output": "../release/windows" },
  "files": ["dist-electron/**/*", "package.json"],
  "extraResources": [
    { "from": "../release/sidecar/mfp-sidecar.exe", "to": "sidecar/mfp-sidecar.exe" },
    { "from": "../gui/dist", "to": "gui" }
  ],
  "win": { "icon": "build/icon.png", "target": ["portable"] },
  "portable":  { "artifactName": "media-fetch-pipeline-${version}-portable.${ext}" }
}
```

**`portable` only — `nsis` is ruled out (O-9, 2026-08-12).** An installer would
buy a Start-menu shortcut and an uninstall entry; a single portable exe better
matches "copy it to a USB stick and it works", which was the original goal.

**Consequence to state in the delivery note**: with no uninstaller, nothing ever
cleans `%APPDATA%/media-fetch-pipeline`. That directory holds the queue and
config — deliberately, since discarding a user's task history is data loss — but
deleting the portable exe leaves it behind, and the user has to remove it by
hand. An orphan directory nobody was told about is a small defect; one that was
declared is a documented tradeoff.

The renderer ships as `extraResources`, not inside the asar, because the
sidecar reads it from disk as a directory.

### 9.3 Why external tools are not bundled

yt-dlp, gallery-dl, ffmpeg and Chrome stay external:

- yt-dlp needs frequent updates to keep working; freezing it into a build makes
  the build stale on a schedule nobody controls.
- ffmpeg's LGPL/GPL redistribution obligations are not worth taking on for a
  personal tool.
- Chrome must be the user's real Chrome — that is the entire premise of the
  acquisition design (spike 01).

`mfp doctor` already reports all four. The packaged app surfaces that report in
G5's Doctor panel; until G5 lands, a missing dependency surfaces as the §11
`dependency_missing` row.

---

## 10. Security posture

1. **Binding stays loopback-only.** `check_bind()` already refuses anything
   else, and G6 does not relax it. EXT-6 remains blocked on real auth.
2. **No token**, unchanged from O-3 — plus the ephemeral port is strictly more
   obscure than a fixed 47821, so the posture improves rather than degrades.
3. **Unsigned build.** SmartScreen will show "Windows protected your PC" on
   first run of both the portable exe and the installer. This is expected, must
   be stated in the delivery note, and is not a defect to chase. Signing needs a
   certificate the project does not have.
4. `contextIsolation`/`sandbox` on, `nodeIntegration` off, navigation locked to
   the sidecar origin, `openPath` containment-checked in main (§6.1).

---

## 11. Acceptance

### 11.1 Automated

| Area | Test |
|---|---|
| `--port 0` | binds, reports a nonzero port, and the port actually accepts a connection |
| `--ready-json` | emits exactly one JSON line on stdout, after bind |
| `--exit-on-stdin-eof` | closing stdin terminates the process within 2 s |
| `--gui-dist` | `/` serves index.html; **`/v1/health` still returns JSON**; missing dir is a startup error |
| queue lock | second `serve` on the same queue exits with `queue_locked` naming the PID |
| `openPath` containment | a path outside `outputRoot` is refused (mirror the `naming.py` escape cases, including the bare drive root) |
| coverage | `serve.py` stays at 100% |

### 11.2 Packaged smoke test (scripted, `scripts/smoke-package.ps1`)

Runs the built portable exe headless-ish and asserts:

1. Process starts and prints a ready line within 60 s.
2. `GET /v1/health` returns `{"ok":true}`.
3. `GET /` returns HTML containing `<div id="root">`.
4. Killing the parent leaves **no orphan** `mfp-sidecar.exe` after 5 s.

Item 4 is the one that cannot be checked by eye and is the most likely silent
defect.

### 11.3 人工驗收（非作者盲測；壓力路徑多於 happy path）

1. 在**沒有安裝 Python** 的機器上執行 portable exe → 應正常開啟並顯示佇列。
2. 先手動跑 `mfp serve`，再開桌面版 → 應明確說明「另一個實例正在執行」，
   **不可**兩邊同時寫 `queue.json`。
3. 開著程式時用工作管理員直接結束 Electron → 5 秒後 `mfp-sidecar.exe`
   **必須消失**，不可殘留。
4. 把 `release/sidecar/mfp-sidecar.exe` 改名後啟動 → 應出現「找不到核心程式」
   並附上預期路徑，不可白畫面。
5. 貼上網址、關掉程式、重開 → 任務仍在，狀態為已暫停。
6. 對一筆已完成任務按「開啟資料夾」→ 應開啟 Explorer 到正確位置。
7. 手動把某列的 `outputDir` 改成 `C:\Windows\System32` 再按「開啟資料夾」
   → **必須拒絕**（§6.1）。
8. 第一次執行時的 SmartScreen 警告 → 確認可以「仍要執行」，並確認這是預期行為。
9. 拔掉網路後啟動 → 應正常開啟（本機服務不需網路），只有下載會失敗。
10. 雙擊第二次 → 應聚焦既有視窗，不可開出第二個。

---

## 12. Dev / build / test scripts

Delivered ahead of implementation (2026-08-12) so the G6 session plugs into an
existing harness rather than inventing one. All live in `scripts/`, all are
double-clickable, all are safe to re-run.

| Script | Does |
|---|---|
| `dev-start.bat` | Launches `mfp serve` and the Vite dev server in two labelled windows |
| `dev-stop.bat` | Stops both, by port, without touching unrelated processes |
| `test-all.bat` | pytest + `npm run check`, one summary line each |
| `watch-tests.bat` | FileSystemWatcher on `src/` and `gui/src/`; re-runs only the suite whose tree changed |
| `build-all.bat` | Full pipeline with stage gating — see below |
| `doctor.bat` | `mfp doctor` |

`build-all` runs four stages and **skips forward rather than failing** when a
later stage's inputs do not exist yet:

```
1 gui      npm run check && npm run build        -> gui/dist        [works today]
2 sidecar  PyInstaller                           -> release/sidecar [needs G6 + pip install pyinstaller]
3 shell    tsc + electron-builder                -> release/windows [needs G6]
4 report   what was built, what was skipped, why
```

Stage 4 is not decoration. A build script that silently produces less than
expected is how a half-built release ships.

---

## 13. Milestone breakdown

| Step | Deliverable | Gate |
|---|---|---|
| G6.1 | `serve.py` flags (§7.1–7.3) + queue lock (§5.1) | §11.1 rows green, `serve.py` 100% |
| G6.2 | Static SPA mount (§7.4) | `/` serves the SPA, `/v1` unshadowed |
| G6.3 | `electron/` main + preload + sidecar (§4–§6) | app opens against a dev sidecar |
| G6.4 | `openPath` + GUI feature-detect (§6.1–6.2) | containment test green; 開啟資料夾 replaces 複製路徑 |
| G6.5 | PyInstaller build (§9.1) | `scripts/build-all.bat` stage 2 green; smoke test §11.2 |
| G6.6 | electron-builder portable (§9.2; nsis ruled out by O-9) | §11.3 item 1 on a Python-free machine |

G6.1 and G6.2 are pure backend and testable without Electron installed — start
there.

---

## 14. 降級宣告

**放棄順序：** 圖示與品牌 → 開啟資料夾 (G6.4) → portable 打包 (G6.6)
（原本排第一的 nsis 已由 O-9 直接裁掉，不在降級順序內）

**保證核心：** `mfp serve` 能以 ephemeral port 啟動、回報 ready、隨父行程結束而結束，
並且把 SPA 服務出來。**這一層一旦成立，即使 Electron 完全不做，
「跑一個指令 → 瀏覽器開起來就能用」也已經成立**，也就是 §16 原本宣告的退化交付。

理由：Electron 殼帶來的是「雙擊即用」與「開啟資料夾」，不是功能本身。
先把 G6.1–G6.2 做完，退化路徑就有了保障，後面每一步都是純增益。

**若整個 G6 被砍**，交付物退化為：`scripts/dev-start.bat` 雙擊 → 瀏覽器開
`http://localhost:5173`。功能完全相同，少的是打包與資料夾整合。

---

## 15. 待決問題

- **O-8（開放，等實測）**：`--onefile` 的冷啟動時間。**基準已量**：解譯執行的
  `python -m mfp serve` 從啟動到 port 開始 listen，三次為 1.23 / 1.20 / 1.16 秒，
  中位數 **1.2 秒**（2026-08-12，這台機器，暖快取）。凍結後的 binary 每次都要解壓到
  `%TEMP%`，所以一定比這個慢；問題只是慢多少。

  **量測程序（G6.5 完成後跑）**：
  1. `Restart-Computer` 或至少關掉再開，確保是冷快取——暖快取的數字沒有意義。
  2. 用 `scripts/measure-coldstart.ps1`（G6.5 時一併補），量從 `Start-Process`
     到 stdout 出現 ready 那行為止，跑 3 次取中位數。
  3. 判準：**中位數 > 10 秒就改 `--onedir`**。這個門檻是「雙擊後還算即時」的
     體感邊界；低於它不值得為了啟動速度犧牲 portable 的單檔體驗。
  4. 同時記錄第二次以後的啟動時間——`%TEMP%` 有快取後通常快很多，如果只有第一次
     慢，那是可以接受的。

- **O-9 已裁決（2026-08-12）：不做 `nsis`，只出 `portable`。**
  使用者裁決。§9.2 的 `win.target` 因此為 `["portable"]`，`nsis` 區塊整段移除。
  理由：個人單機工具，安裝檔換來的只有開始功能表捷徑與解除安裝項，而 portable
  單檔反而更符合「丟到隨身碟就能用」的原始目標。
  **後果**：`deleteAppDataOnUninstall` 這條設定沒有意義了（沒有解除安裝流程），
  但 `%APPDATA%` 仍然是佇列與設定的家，portable 版移除時使用者要自己清。
  這一點必須寫進交付說明，否則會留下孤兒資料夾。
- **O-3 剩餘部分不變**：遠端存取仍需真正的認證；非 loopback 綁定仍禁止動工。
- **M7 carry-over 在此milestone變成可見缺陷**：`default_deps_lock_path()` 在打包後
  找不到 lock 檔（§9.1）。修或接受，二選一，不要默默留著。

# PSM Batch 1 — Core Engine, Instagram Adapter, Skill

Project: `media-fetch-pipeline`
Date: 2026-08-11
Upstream (binding): `phase1-prior-art-sweep.md`, `phase2-architecture.md`, `spike-01-instagram-feasibility.md`
Status: **BUILD-READY** — not a skeleton. Every item below carries files, contracts, error paths, tests, and acceptance.

Batch 1 scope: core CLI (dual mode), Instagram adapter, quality policy, fetch budget governor, naming/organizer, Skill contract.
Batch 2 (deferred, awaiting nothing further — style reference now received): GUI shell, Electron packaging. Style tokens recorded in Appendix A.

---

## 1. Scope & Non-Goals

**In scope (batch 1)**
- `mfp` CLI: `probe`, `fetch`, `doctor`, `serve`
- Instagram adapter with 3-strategy chain (`ytdlp` → `cdp-chrome` → `og-fallback`)
- **Threads adapter as a *variant* of the Instagram adapter, not a separate one** (added to v1 scope 2026-08-12). Spike 02 §5 measured 8/8 Threads posts succeeding through the unmodified Instagram path; the only platform-specific parts are URL normalization (`/share/<code>/` 302s to `/@user/post/<id>`; record `finalUrl`) and the JSON field paths. Implement as a subclass overriding those two seams — do NOT fork the acquisition chain.
- yt-dlp adapter (YouTube / X / Bilibili), gallery-dl adapter (image-first sites)
- Quality policy engine, fetch budget governor, filename sanitizer / organizer
- Agent-facing Skill

**Non-goals (batch 1)**
- GUI, Electron shell, PyInstaller packaging → batch 2
- Auto-paginating account crawler → **not implemented at all** (see §14 degradation)
- Any authenticated / private content, Stories, CAPTCHA handling

---

## 2. Stack & 選型理由

**Stack (normative)**

| Layer | Choice | Version floor |
|---|---|---|
| Language | Python | 3.12 |
| CLI | `argparse` (stdlib) | — |
| Schema/validation | `pydantic` | 2.x |
| HTTP | `httpx` | 0.27+ |
| CDP transport | `websockets` + stdlib `http.client` (raw CDP, no Playwright) | 13+ |
| Local service (`serve` mode) | `fastapi` + `uvicorn` | — |
| External binaries | `yt-dlp`, `gallery-dl`, `ffmpeg` | pinned in `deps.lock.json` |

**選型理由（使用者裁決面）**

- **Python 而非 Rust/Node**：使用者已用 Python + Electron sidecar + PyInstaller 跑通過可攜打包（前案：Electron 43 + FastAPI + PyInstaller）。沿用已驗證的管線，避免為了較小的安裝檔引進 Rust 工具鏈——那會新增一整類使用者無法自行排除的故障。且 yt-dlp / gallery-dl / Instaloader 全是 Python 生態，CDP 亦有成熟綁定。
- **raw CDP 而非 Playwright**：Playwright 會拉進瀏覽器下載與大量相依，對 PyInstaller 單檔打包是負擔。本專案只需要「導航 + 取 HTML」兩個動作，raw CDP 足夠且輕。
- **外部工具用子行程呼叫，不用 library import**：符合 Phase 1 D-1 裁決。子行程邊界讓版本升級不會污染本專案的 Python 環境，且 `--dump-json` 是穩定契約。
- **argparse 而非 typer**：主要呼叫方是 Agent 與 GUI，不需要人體工學糖衣；少一個相依。

---

## 3. Repository Layout

```
media-fetch-pipeline/
  pyproject.toml
  deps.lock.json                     # pinned external binary versions
  .gitattributes                     # * text eol=crlf
  src/mfp/
    __main__.py                      # entry: python -m mfp
    cli.py                           # argparse wiring, exit codes
    config.py                        # AppConfig load/save (JSON)
    errors.py                        # error taxonomy, MfpError hierarchy
    models.py                        # pydantic: Manifest, MediaItem, Variant, FetchResult
    router.py                        # URL -> platform resolution (allowlist)
    policy.py                        # quality policy engine
    budget.py                        # FetchBudgetGovernor (persisted)
    naming.py                        # filename sanitizer + path organizer
    download.py                      # media transfer, atomic write, resume
    doctor.py                        # environment checks
    serve.py                         # FastAPI app (serve mode)
    adapters/
      base.py                        # PlatformAdapter ABC
      instagram/
        adapter.py                   # strategy chain
        chrome.py                    # launch + CDP session
        extract.py                   # script-JSON extraction & parsing
        og.py                        # Open Graph fallback parser
      ytdlp.py
      gallerydl.py
  tests/
    fixtures/instagram/*.html        # saved DOM snapshots (offline)
    fixtures/ytdlp/*.json
    unit/  sit/
  skill/
    SKILL.md                         # Agent entry point
```

Line endings: CRLF for all scripts and config (Windows target).

---

## 4. Runtime Contracts

### 4.1 CLI surface

```
mfp doctor [--json]
mfp probe  <url> [<url> ...] [--json] [--platform auto|instagram|ytdlp|gallerydl]
mfp fetch  <url> [<url> ...] [--policy best|max-height:<N>|smallest]
                             [--out <dir>] [--manifest <file.json>]
                             [--select <index-spec>] [--dry-run] [--json]
mfp serve  [--host 127.0.0.1] [--port 8756]
```

- `--manifest <file.json>`: skip probe, fetch straight from a previously produced Manifest (this is what makes "override one item's quality without re-probing" work — Phase 2 §2.2).
- `--select`: comma/range spec over `items[].index`, e.g. `0,2,5-7`. Omitted = all.
- `--json`: emit machine-readable result on **stdout**; all human/progress output goes to **stderr**. Non-negotiable — Agent parses stdout.
- `serve` binds `127.0.0.1` only. No auth in batch 1 because it is loopback-only and single-user; revisit if remote access (Cloudflare Tunnel extension) is ever built.

### 4.2 Exit codes

| Code | Meaning |
|---|---|
| 0 | All requested items succeeded |
| 1 | Partial success (≥1 item failed; successes retained) |
| 2 | Usage / argument error |
| 3 | Unsupported or unparseable URL |
| 4 | Blocked or rate-limited by upstream |
| 5 | Upstream structure change suspected (parse produced zero items on a page that loaded) |
| 6 | Missing dependency (yt-dlp / ffmpeg / Chrome not found) |
| 7 | Local fetch budget exhausted |

Exit code 5 is deliberately distinct: it is the signal that Meta changed the page shape and the adapter needs maintenance. **Silent empty results are forbidden** (Phase 2 §5).

### 4.3 Manifest schema v1 (normative)

As defined in `phase2-architecture.md` §2.2, with Instagram field mapping fixed by `spike-01` §4.2. `schemaVersion` is `1`; any consumer must reject unknown major versions.

### 4.4 FetchResult schema

```jsonc
{
  "schemaVersion": 1,
  "ok": boolean,                    // true iff every requested item succeeded
  "outputRoot": string,
  "items": [ {
    "index": number,
    "status": "ok" | "failed" | "skipped",
    "path": string | null,          // absolute, only when status == "ok"
    "bytes": number | null,
    "chosen": Variant | null,
    "errorCode": string | null,     // §10 taxonomy
    "errorDetail": string | null
  } ],
  "budget": {
    "platform": string,
    "requestsUsed": number,
    "requestsRemaining": number,
    "nextAllowedAt": string | null  // ISO-8601
  },
  "stopReason": string | null       // null | "budget_exhausted" | "blocked" | "user_cancelled"
}
```

### 4.5 PlatformAdapter ABC (`adapters/base.py`)

```python
class PlatformAdapter(ABC):
    name: str
    @abstractmethod
    def matches(self, url: str) -> bool: ...
    @abstractmethod
    def probe(self, url: str, ctx: FetchContext) -> Manifest: ...
    @abstractmethod
    def fetch(self, manifest: Manifest, policy: QualityPolicy,
              ctx: FetchContext) -> FetchResult: ...
```

`FetchContext` carries the budget governor, config, output root, and a `cancel` flag. Adapters MUST route every outbound network action through `ctx.budget.acquire(platform)` — a direct `httpx` call that bypasses the governor is a review-blocking defect.

> **Scope note added 2026-08-17 (M4).** "Every outbound network action" means **every request to a platform *page* endpoint** — instagram.com, threads.com — not CDN media transfers. This clause predates §5.6, which measured plain `httpx` against fbcdn and stated the transfer layer may parallelize and resume freely; the two cannot both be followed and §5.6 is later and measured, so it wins.
>
> The reason is not throughput. The governor's count is this build's estimate of *how hard it has poked Meta's page endpoints this hour* — the surface bot detection actually watches. Feeding file transfers into the same window does not merely slow downloads; it **corrupts the safety instrument**, making the pacing guard believe it had spent its hour while pulling one large carousel, and under-protecting exactly when traffic is heaviest. Under D-33 the governor is a pacing guard rather than a quota meter, which makes the accuracy of that count the only thing it is for.
>
> `download.py` therefore takes **no** budget slots and says so in its module docstring; `tests/unit/test_adapter_instagram.py::TestFetchDoesNotSpendProbeBudget` is the standing check, and exists because the next reader of the paragraph above will otherwise "fix" it back.

### 4.6 Config file

`%APPDATA%/media-fetch-pipeline/config.json`

```jsonc
{
  "outputRoot": "D:/output/MediaGrabbed",   // O-2 ruled 2026-08-12
  "policy": "best",
  "chrome": {
    "executablePath": null,          // null = auto-detect
    "profileDir": null,              // null = <appdata>/chrome-profile
    "windowPosition": [-32000, -32000],
    "visible": false                 // O-1 ruled 2026-08-12: keep hidden
  },
  "budget": {
    "instagram": { "maxRequestsPerHour": 120, "maxRequestsPerRun": 40,
                   "minIntervalMs": 4000, "jitterMs": 2500, "cooldownOnBlockMs": 1800000 },
    "threads":   { "maxRequestsPerHour": 120, "maxRequestsPerRun": 40,
                   "minIntervalMs": 4000, "jitterMs": 2500, "cooldownOnBlockMs": 1800000 },
    "default":   { "maxRequestsPerHour": 300, "maxRequestsPerRun": 100,
                   "minIntervalMs": 1000, "jitterMs": 500,  "cooldownOnBlockMs": 300000 }
  },
  "binaries": { "ytDlp": null, "galleryDl": null, "ffmpeg": null }
}
```

Instagram defaults are deliberately set well under the ~200 req/hr figure reported in Phase 1 §N4. Spike 02 §4 ran 17 consecutive posts at roughly 400/hr with no block, but that was a **2.5-minute burst** and is NOT evidence a sustained hour is safe — the defaults above stay as they are. Threads shares Instagram's budget profile because it shares Meta's infrastructure; the two platforms count against **separate** windows (they were not measured under combined load).

---

## 5. Instagram Adapter (the hard part)

### 5.1 Strategy chain

`adapters/instagram/adapter.py` tries in order, short-circuiting on success:

1. `ytdlp` — invoke `yt-dlp --dump-json --no-download <url>`. Cheap. Frequently fails today (Phase 1 H1) but costs one subprocess and no browser.
2. `cdp-chrome` — §5.2–5.4. The moat.
3. `og-fallback` — §5.5. Returns `degraded: true`.

Each attempt records `attempts[]` in the Manifest for diagnosability. If all three fail → exit 5 with `errorCode: "upstream_structure_change"` **unless** a block signal was seen, in which case exit 4.

### 5.2 Chrome launch (`chrome.py`)

Flags (normative):

```
--remote-debugging-port=0
--user-data-dir=<config.chrome.profileDir>
--no-first-run
--no-default-browser-check
--disable-background-networking
--disable-extensions
--window-position=<x>,<y>
--window-size=1280,900
```

**Prohibited flags:** `--headless` (any variant). Headless is the fingerprint Meta blocks (Phase 1 §N4). This is a hard constraint, not a preference.

**Port discovery:** `--remote-debugging-port=0` makes Chrome choose a free port and write it to the first line of `<user-data-dir>/DevToolsActivePort`. Poll that file (timeout 15 s) rather than assuming a port. This satisfies the random-port requirement of Phase 2 §4.1.

**Chrome 136+ constraint:** `--user-data-dir` MUST point at a non-default directory or the debugging switches are ignored entirely (Phase 1 H5). The adapter MUST refuse to run if the configured profile dir resolves to Chrome's default user data directory, and exit 6 with a message naming the constraint.

**Lifecycle:** launched per `probe`/`fetch` invocation, terminated in a `finally` block. Never left resident. On abnormal exit, the PID is recorded in `<appdata>/chrome.pid` and reaped on next start.

### 5.3 CDP session

1. `GET http://127.0.0.1:<port>/json/version` → `webSocketDebuggerUrl`
2. Browser WS: `Target.createTarget {url: "about:blank"}` → `targetId`
3. `Target.attachToTarget {targetId, flatten: true}` → `sessionId`
4. `Page.enable`, then `Page.navigate {url}`
5. Wait for `Page.loadEventFired` (timeout 30 s). **Do not wait for network idle and do not wait for render** — spike proved the payload is present at load (`<video>` count 0, data already in scripts).
6. `Runtime.evaluate {expression: "document.documentElement.outerHTML", returnByValue: true}`
7. `Target.closeTarget`, close browser

Every step has an explicit timeout; a timeout maps to `errorCode: "cdp_timeout"` and falls through to the next strategy.

### 5.4 Extraction (`extract.py`) — normative algorithm

```
1. Parse HTML, collect all <script> text contents. Concatenate.
2. UNESCAPE first: replace r'\/' with '/' before ANY url regex.
   [TRAP-1, spike-01 §4.3 — omitting this yields 0 matches and a false negative]
2b. NEVER take a media URL from a URL regex over raw HTML. Media URLs come
   ONLY from parsed JSON fields (video_versions[].url, image_versions2
   .candidates[].url, DASH <BaseURL>).
   [TRAP-4, spike-02 §3.2 — the SAME asset appears twice on the page: clean
    inside JSON, and HTML-entity-encoded in attributes. The latter yields
    "amp;oh=" instead of "oh=", which LOOKS like a valid URL and fails only
    at download time with 403 "Bad URL hash". Measured on one Reel: 6 regex-
    found video URLs, 1 downloadable; on one carousel: 149 image URLs, most
    broken. This is a silent-corruption trap, not a coverage trap.]
2c. Validity predicate: a downloadable media URL ALWAYS carries both `oh=`
   and `oe=`. A URL missing either MUST NOT enter `variants` — dropping it is
   correct; writing it to the manifest hands the user a 0-byte file later.
3. Locate media nodes by key presence, in this order:
   a. "carousel_media" / XIGPolarisCarouselMedia nodes  -> multi-item post
   b. "video_versions"                                  -> single video post
   c. "image_versions2"                                 -> single image post
4. Per media node, build MediaItem:
   - kind        <- media_type
   - variants    <- image_versions2.candidates[]  (images)
                 <- video_versions[] + representations parsed from
                    video_dash_manifest           (videos)
   - altText     <- accessibility_caption          (optional, may be absent)
   - index       <- position in carousel, else 0
5. Post-level: caption <- caption.text, fallback og:description
              author  <- node author field, fallback og:title
6. For each variant, derive a quality label:
   - decode the `efg` query param (base64) -> JSON -> venncode_tag
   - example tags observed: "...CLIPS.C3.720.dash_baseline_1_v1" (video, 720)
                            "CAROUSEL_ITEM.xpids.1440.sdr.regular_photo.C3" (image, 1440)
   - width/height from original_width / original_height when present
7. Reject non-post assets:
   - drop any URL on static.cdninstagram.com  [TRAP-3: site UI assets, not post media]
8. NEVER infer media type from file extension.
   [TRAP-2: images are served as ....heic?stp=dst-jpg_e35_tt6 — .heic extension,
    jpg output. Use media_type + venncode_tag.]
9. If steps 3-4 produce zero items but the page loaded and contains the
   post shortcode -> raise UpstreamStructureChange (exit 5). Never return empty
   silently.
```

### 5.5 OG fallback (`og.py`)

Parses `og:image`, `og:description`, `og:title`, `og:url`. Produces a Manifest with exactly one item, `degraded: true`, `degradedReason: "og_fallback_preview_only"`. Documented limitation: preview-grade, first carousel item only.

### 5.6 ✅ Resolved by Spike 02 (was: unverified risk carried into M2)

The open question was whether media CDN URLs are downloadable by a plain HTTP client or are TLS-fingerprint gated like the page itself. **Measured 2026-08-12 (`spike-02` §3): plain `httpx` works** — no User-Agent, no Referer, no cookies — returning `206` with a functioning `Range` header for both `video/mp4` and `image/jpeg`.

Consequences, all normative:

- **The download layer needs no browser.** Acquisition (Chrome/CDP) and transfer (plain HTTP) are separate concerns; the transfer layer may parallelize and resume freely.
- The in-browser transfer fallback previously pre-authorized here is **withdrawn** — do not build it. If downloads ever start failing, the first hypothesis is TRAP-4 (§5.4 step 2b) or an expired signature (§5.7), not fingerprinting.
- Signatures are **not single-use**: re-requesting the same URL succeeds, so retries and parallel range requests are safe.

### 5.7 Signature expiry (`expiresAt`) — added 2026-08-12

`spike-02` §7 measured the `oe=` query parameter to be a **hex unix expiry timestamp**, with a TTL of ≈ 32 hours on the sampled video URL.

- `extract.py` MUST decode `oe=` and record `expiresAt` (ISO-8601 UTC) on each `Variant`.
- `fetch` MUST compare `expiresAt` against the current time **before** starting a transfer and fail with a clear `link_expired` message naming the post — never let the user collect a folder of 403s.
- This is what makes U-1 (probe → user confirms → fetch) viable without re-probing. **If this assumption is ever falsified, U-1's design must be revisited, not patched.**
- Not verified: the TTL of *image* URLs specifically (only a video URL was sampled), and the expiry was inferred from a decoded timestamp rather than observed by waiting it out.

---

## 6. Quality Policy (`policy.py`)

```python
Policy = Literal["best"] | MaxHeight(int) | Literal["smallest"]
def choose(variants: list[Variant], policy: Policy) -> Variant | None
```

Selection rules:
- `best` — max by `(height or 0, bitrate or 0, width or 0)`
- `max-height:N` — best among `height <= N`; if none qualify, pick the smallest available and set `MediaItem.policyRelaxed = true` (never fail on policy alone)
- `smallest` — min by the same tuple

Bridging (Phase 2 §2.3): for `ytdlp` adapter the policy is translated to a format selector string, **not** re-implemented:

| Policy | yt-dlp selector |
|---|---|
| `best` | `bv*+ba/b` |
| `max-height:N` | `bv*[height<=N]+ba/b[height<=N]/b` |
| `smallest` | `wv*+wa/w` |

The semantic lives in one place; only the bridge differs per platform.

---

## 7. Fetch Budget Governor (`budget.py`)

State file: `%APPDATA%/media-fetch-pipeline/budget-state.json`. **Persisted across runs** — an in-memory-only governor resets on every launch and is therefore useless (Phase 2 §2.4).

```python
class FetchBudgetGovernor:
    def acquire(self, platform: str) -> None       # blocks or raises BudgetExhausted
    def report_block(self, platform: str) -> None  # enter cooldown, emit event
    def snapshot(self, platform: str) -> BudgetSnapshot
```

- Sliding 1-hour window of request timestamps per platform.
- `acquire` sleeps `minIntervalMs + rand(0, jitterMs)` since the last request. Jitter exists so the request cadence is not itself a fingerprint.
- At 80 % of `maxRequestsPerHour`: emit a `budget_warning` event and double `minIntervalMs` for the remainder of the window.
- On `report_block`: enter `cooldownOnBlockMs`, emit `budget_blocked`, abort the current run with `stopReason: "blocked"`. **Do not auto-retry within a run.**
- Exceeding `maxRequestsPerRun` or the hourly cap → `BudgetExhausted` → exit 7.

Block detection signals (Instagram): redirect to `/accounts/login`, presence of a login form, HTTP 429, or a loaded page whose script payload lacks the requested shortcode.

Events are written to stderr as one JSON object per line, and surfaced by `serve` mode over SSE for the GUI.

---

## 8. Naming & Organizer (`naming.py`) — security-critical

Layout (Phase 2 §7 U-2; filenames ruled self-describing 2026-08-12):

```
<outputRoot>/<platform>/<author>/<YYYY-MM-DD>_<id>/<STEM>_<NN>[_<H>p].<ext>
<outputRoot>/<platform>/<author>/<YYYY-MM-DD>_<id>/<STEM>_manifest.json

where  <STEM> = <YYYY-MM-DD>_<author>_<id>
```

Concretely:

```
D:/output/MediaGrabbed/instagram/demo_travel_office/2026-08-01_DemoPostA01/
    2026-08-01_demo_travel_office_DemoPostA01_00.jpg
    2026-08-01_demo_travel_office_DemoPostA01_01.jpg
    2026-08-01_demo_travel_office_DemoPostA01_manifest.json
D:/output/MediaGrabbed/threads/demo_threads_user/2026-08-09_DemoPostJ09/
    2026-08-09_demo_threads_user_DemoPostJ09_00_1080p.mp4
```

Rules for the filename fields:

- `<NN>` is the zero-padded media index within the post, preserving carousel order.
- `[_<H>p]` is appended **for video only**, from `chosen.height` (e.g. `_1080p`). Omit it entirely when the item is an image, or when the height is unknown — never emit `_Nonep` or `_0p`. Rationale: Spike 02 §2 measured four video rungs (360/540/720/1080) for one Reel, so re-fetching the same post at a different policy is expected; the suffix keeps those as distinct files instead of silently overwriting. Images have no equivalent ladder and are not tagged.
- `manifest.json` carries the same stem, for the same reason the media files do — a manifest dragged out of its folder must still identify its post.
- The stem's `<author>` and `<id>` are each capped at **32 characters** (narrower than the 80-char cap that applies to *directory* components), because they appear a second time inside an already-long path. Real Instagram/Threads handles are ≤30, so this cap should never bind in practice; it exists to bound the worst case.

`sanitize_component(s: str) -> str` — every path component derived from remote data MUST pass through this:

1. Unicode-normalize (NFC); strip control characters (`C0`/`C1`) and directory separators.
2. Allowlist: Unicode letters, digits, CJK, space, and `- _ . ( ) [ ]`. Everything else → `_`.
3. Collapse runs of `_`/space; strip leading/trailing dots and spaces (Windows silently trims these, which breaks path equality).
4. Reject Windows reserved device names case-insensitively, with or without extension: `CON PRN AUX NUL COM1..COM9 LPT1..LPT9` → prefix with `_`.
5. Truncate to 80 characters.
5b. **Re-strip trailing dots and spaces after truncation.** (Added 2026-08-11.) Step 3's strip happens before truncation, so a cut landing on a `.` or space reintroduces one. Windows silently trims trailing dots/spaces from names, so the path the code believes it created and the path on disk diverge — breaking path equality, dedup, and re-runs. Steps 3 and 5b are both required; neither replaces the other.
6. If empty after all of the above → `item_<index>` / `unknown_author`.

**`filename` is also untrusted.** (Added 2026-08-11.) `resolve_output_path()` MUST sanitize its `filename` argument, not just the directory components. Rationale: the extension is derived from `media_type` / `venncode_tag` (PSM §5.4 TRAP-2), which are remote data. The realpath containment check stops `../` but does not stop `CON.jpg`, a trailing-dot name, or a pathological extension.
- Split into stem + extension; run the stem through `sanitize_component()`.
- The extension MUST come from a **closed allowlist** mapped from our own media-type detection, never passed through from a remote string: `jpg jpeg png webp heic mp4 m4a mp3 json`. Anything else → `bin`.

`resolve_output_path()` MUST verify `os.path.realpath(candidate).startswith(os.path.realpath(outputRoot))` and raise `PathEscape` otherwise. This is the control for E2 in Phase 2 §4.2 — `altText`, `caption`, and author name are **untrusted remote input**.

### 8.1 Path-length degradation ladder (revised 2026-08-12)

Full path length is capped at 240 characters. **The self-describing filename ruling makes the previous single-lever fallback insufficient** — worst case is now:

```
  23  outputRoot "D:/output/MediaGrabbed/"
  10  platform   "instagram/"
  80  author dir (sanitizer cap)
  91  post dir   "YYYY-MM-DD_" + id(80)
  90  filename   10+1+32+1+32+1+2+6+1+4
 ---
 295  > 240, and hashing only the post dir gets it to 216 — but that margin
      vanishes if the user ever configures a deeper outputRoot.
```

So overflow is handled by a **deterministic, ordered ladder**; apply rungs in order and stop at the first one that fits. Every rung must be a pure function of the inputs — the same post must resolve to the same path on every run, or re-fetch and dedup break.

| Rung | Action | Cost |
|---|---|---|
| L0 | Full layout as specified above | — |
| L1 | Hash the post-directory name (`YYYY-MM-DD_<id>`) to 12 chars | folder no longer readable |
| L2 | Drop `_<author>` from the filename stem (it is still in the path) | filename less self-describing |
| L3 | Hash the whole stem to 12 chars, keeping `_<NN>[_<H>p].<ext>` | filename opaque |

If L3 still overflows, raise `path_too_long` — **do not silently write a truncated name.** A truncated path that collides with another post would make one download overwrite another, which is worse than refusing.

`manifest.json` records the rung applied (`pathDegradation: "L0"|"L1"|"L2"|"L3"`) so the GUI can explain why a folder looks hashed instead of leaving the user to guess.

Downloads write to `<name>.part` and are `os.replace`d on completion (atomic, same volume) so a partial file never masquerades as a finished one.

---

## 9. Skill contract (`skill/SKILL.md`)

The Skill is a thin wrapper — it teaches an Agent to call the CLI, nothing more.

- Trigger: user asks to download / archive media from a supported platform URL.
- Invocation: `mfp probe <url> --json` then `mfp fetch --manifest <file> --policy <p> --json`.
- The Skill MUST instruct the agent to parse **stdout only**, honour exit codes per §4.2, and surface `stopReason` and `budget` to the user verbatim rather than retrying.
- Explicit prohibition written into the Skill: do not loop-retry on exit 4 or 7.

---

## 10. Error taxonomy (`errors.py`)

| `errorCode` | Exit | Meaning |
|---|---|---|
| `usage_error` | 2 | Invalid arguments or unparseable policy string (added 2026-08-11 — §4.2 defined exit 2 with no matching row) |
| `unsupported_url` | 3 | No adapter matched, or URL failed allowlist |
| `dependency_missing` | 6 | yt-dlp / ffmpeg / Chrome absent |
| `chrome_default_profile` | 6 | Configured profile is Chrome's default dir (Chrome 136+ constraint) |
| `cdp_timeout` | — | Strategy-level; falls through to next strategy |
| `login_wall` | 4 | Redirect to login or login form present |
| `rate_limited` | 4 | HTTP 429 or block heuristic |
| `budget_exhausted` | 7 | Local governor cap reached |
| `upstream_structure_change` | 5 | Page loaded, parser produced zero items |
| `media_transfer_failed` | 1 | Per-item download failure |
| `path_escape` | 1 | Sanitizer rejected a resolved path |
| `link_expired` | 1 | Signed URL's `oe=` is in the past; refused **before** transferring (§5.7). Added to this table 2026-08-17 — §5.7 has mandated the code since 2026-08-12 and `errors.py` has carried the class, but the table never listed it |
| `path_too_long` | 1 | Still over the length cap after L1 hashing (§8.1). Same omission, same date |

**Fail closed:** every one of these denies the operation. No code path may "best-effort guess a URL" after a parse failure (Phase 2 §4.3).

---

## 11. Test plan

| Layer | Target | Method |
|---|---|---|
| UNIT | `extract.py` | Offline HTML fixtures in `tests/fixtures/instagram/`. **Must never hit the network.** Fixtures captured during M2 and committed. Cases: carousel (13 items), single video, single image, login-wall page, structurally-changed page (expect `upstream_structure_change`) |
| UNIT | `naming.py` | Table-driven: `../`, `CON.jpg`, control chars, 300-char alt text, CJK, emoji, trailing dot/space, empty result |
| UNIT | `policy.py` | Variant fixtures × 3 policies, including the "no variant satisfies max-height" relaxation path |
| UNIT | `budget.py` | Simulated clock; window rollover, 80 % warning, cooldown, persistence across instantiation |
| SIT | `ytdlp.py` | Real `yt-dlp --dump-json` against a stable public YouTube URL; assert selector translation |
| SIT | `chrome.py` | Launch → DevToolsActivePort discovery → navigate `about:blank` → outerHTML → teardown; assert no orphan process |
| SIT | full `fetch` | One Instagram carousel end-to-end, asserting file count, path shape, `manifest.json` presence |
| UAT | §15 | Manual, human-run |

Coverage gate: `extract.py` and `naming.py` ≥ 90 % line coverage. These two carry the correctness and the security risk respectively.

---

## 12. Milestones & acceptance

| ID | Deliverable | Machine-checkable acceptance |
|---|---|---|
| **M1** | `doctor` + config + models + errors | `mfp doctor --json` reports presence/version of yt-dlp, ~~gallery-dl,~~ ffmpeg, Chrome; exits 6 with `chrome_default_profile` when profile misconfigured. *(Corrected 2026-08-30: `doctor` stopped checking gallery-dl at all — D-138, because nothing in the product invokes it. The five checks are now `yt-dlp`, `ffmpeg`, `javascript-runtime`, `chrome` and `asr`; the first, second and fourth are required and the other two degrade. `doctor.py`'s module docstring cites this row as its authority, so verifying it as originally written would manufacture a failure against correct behaviour.)* |
| **M2** | `chrome.py` + live HTML acquisition + fixture capture; **resolve §5.6 risk** | Given the two spike URLs, saves `outerHTML` to fixtures; documented verdict on whether `httpx` can download an fbcdn media URL; zero orphan Chrome processes after run |
| **M3** | `extract.py` against M2 fixtures | Carousel fixture yields ~~13~~ **7** items each with ≥1 variant; video fixture yields `video_versions` URL; structurally-broken fixture raises `upstream_structure_change`. *(Corrected 2026-08-17: the "13" was the same units error as D-28 — spike-01 §2's table counts key OCCURRENCES. The captured carousel states `carousel_media_count: 7`.)* |
| **M4** | `naming.py` + `download.py` | All sanitizer table cases pass; `.part` → atomic rename verified; path-escape attempt raises. **Extended at delivery 2026-08-17**, because the original row cannot distinguish a working engine from one that writes plausible corrupt files: a truncated stream is refused rather than renamed; an unvouched `.part` is discarded rather than appended to; a Range the server ignores restarts rather than duplicating the prefix; an expired signature is refused before a byte moves; a `needsMux` variant with no audio track fails rather than writing a silent video; and one **live** post of each shape (Instagram Reel, 7-item carousel, Threads share link) transfers end-to-end with `ffprobe` confirming video+audio in the muxed output and no leftover intermediates |
| **M5** | `policy.py` + yt-dlp selector bridge | Policy table in §6 verified for both native and yt-dlp paths |
| **M6** | `budget.py` | Simulated-clock suite green; state survives process restart |
| **M7** | `ytdlp.py` + ~~`gallerydl.py`~~ adapters | One YouTube, one X, one Bilibili URL probe successfully. *(Corrected 2026-08-30: `gallerydl.py` was never built and will not be — §12 of this document put it FIRST in the abandonment order and it was in fact abandoned. `--platform gallerydl` parses and is then refused by name. The acceptance criterion itself is unaffected: all three URLs it names go through `ytdlp.py`, which is why this row passed without anyone noticing the missing file.)* |
| **M8** | `cli.py` wiring, batch, FetchResult, **and the queue's transfer worker** | Multi-URL batch produces valid FetchResult; exit codes match §4.2. **Extended at delivery 2026-08-17**, because the original row cannot tell a working batch from one that loses half of what happened: a post that fails before it has any items still appears in the result (`posts[]`, not by absence); items of different posts are distinguishable (`postId`, since `index` is the carousel slot and repeats); a failure that will repeat — `budget_exhausted`, `rate_limited`, `login_wall` — stops the batch instead of spending a cooldown on URLs that cannot succeed; a mixed-cause batch exits 1 rather than picking one cause; Ctrl-C produces `stopReason: user_cancelled` **and** the JSON, rather than a killed process. Worker half: one queue writer (mutations posted to the owning thread), a job that always re-probes before transferring, Pause reaching a transfer already in flight, an unexpected exception failing the task rather than the worker, and `/v1/health` reporting `download` from whether a worker exists rather than from a constant. Verified end to end through a running `mfp serve` against a live Reel and a live 7-item carousel |
| **M9** | `skill/SKILL.md` + `serve` mode | Agent completes probe→fetch from Skill alone; `serve` returns identical JSON to CLI. **Extended at delivery 2026-08-17**, because a Skill is documentation an agent executes without reading the source, so its claims rot silently: every `mfp` command in the file is parsed against the real argparse parser, every row of its exit table is checked against `errors.exit_code_for`, and both §9 MUSTs (stdout only; never loop-retry on 4 or 7) are asserted present. Mutation-checked — inventing a flag in SKILL.md fails the suite. The probe→fetch half is verified live: `mfp probe … --json > probe.json` then `mfp fetch --manifest probe.json`, 7 files written with **zero** second page read. The `serve` half is checked on `doctor`, the one payload both surfaces produce, including that both still alias to camelCase (see D-48 for why there is deliberately no HTTP probe/fetch to compare) |

M2 is the gate: if §5.6 resolves badly, M4's download design changes before it is written.

---

## 13. Rollback

- Each milestone is a separate commit on a feature branch; no direct commits to the default branch.
- No migrations, no external state beyond two JSON files (`config.json`, `budget-state.json`), both versioned with `schemaVersion` and recreated from defaults if unreadable.
- Rollback = `git revert` of the milestone commit. Corrupt budget state: delete the file; the governor rebuilds an empty window (fails safe toward *more* throttling, since an empty window starts the interval timer fresh).
- External binaries are pinned in `deps.lock.json`; a yt-dlp regression is rolled back by pinning the previous version, no code change.

---

## 14. 降級宣告（degradation declaration）

若本輪預算不足以完成全部項目，放棄順序如下：

**放棄順序：** `gallery-dl 配接器` → `serve 模式` → `X / Bilibili 配接器` → `yt-dlp 配接器`

**保證核心（無論如何都要交付）：** Instagram 配接器 **＋ Threads 變體** + 畫質政策 + 取用預算管理器 + 檔名清洗 + `probe`/`fetch` CLI + Skill。理由：Phase 1 §3 已認定 Instagram 配接器是本專案唯一的存在理由；其餘平台自架 cobalt 或直接用 yt-dlp 即可取代。Threads 併入核心是因為 `spike-02` §5 實測它**共用同一條取得路徑**，邊際成本只有 URL 正規化與欄位路徑，把它砍掉省不到工。

**已宣告不實作：** 帳號時間軸自動翻頁收集（Phase 1 D-2 降級 2）。人力節奏版的 URL 收集器亦不在批次一範圍。

### 14.1 ffmpeg 缺席時的畫質降級（新增 2026-08-12）

`spike-02` §2 實測：progressive `video_versions` 最高只到 **720p**，1080p 只存在於 DASH，且 DASH 是**影音分軌**。因此 **ffmpeg 是 `best` 政策的硬相依**，不再是可選項。

`doctor` 偵測不到 ffmpeg 時：

- `best` 降級為「progressive 可得的最高階」（實測案例為 720p）
- **必須明示告知**，不得靜默降級：CLI 印出警告、manifest 記
  `degraded: true` 與 `degradedReason: "ffmpeg_missing_progressive_only"`、GUI 於該項目顯示標記
- `smallest` 與 `max-height:720` 以下不受影響，本來就走 progressive

理由與 TRAP-4 一致：**失敗要出聲**。使用者以為拿到 1080p 卻默默收到 720p，比直接報錯更糟。

---

## 15. 人工驗收清單（manual UAT）

由非作者盲執行；每項含動作與預期觀察。壓力路徑項目不少於順利路徑項目。

**順利路徑**
1. 執行 `mfp doctor` → 應列出四項相依的路徑與版本，全部為 OK，離開碼 0。
2. 對一則公開多圖貼文執行 `mfp probe <url>` → 應列出正確項數，每項顯示可選畫質，離開碼 0，且**全程不需登入**。
3. 接著執行 `mfp fetch --manifest ...` → `<輸出根>/instagram/<作者>/<日期>_<id>/` 下應有對應數量的檔案 + 一份 `manifest.json`。
4. 對一則 Reel 執行同樣流程 → 應取得單一影片檔，可正常播放。

**壓力路徑**
5. 故意把設定裡的 Chrome profile 指向 Chrome 預設資料夾 → 應離開碼 6 並明說「不能使用預設 profile」，**不可**默默改用預設值。
6. 斷網後執行 `fetch` → 應離開碼非 0 並給出明確錯誤，**不可**產生 0 位元組檔案或半截檔案。
7. 找一則 caption 含大量表情符號／特殊符號／超長文字的貼文 → 檔名與資料夾名應可正常建立，Windows 檔案總管可開啟，無亂碼路徑。
8. 把 `maxRequestsPerRun` 設為 2，然後丟 10 個 URL → 應在第 2 次後停止，離開碼 7，且 `stopReason` 為 `budget_exhausted`，**已完成的項目必須保留**。
9. 連續執行兩次 `fetch` 同一則貼文 → 第二次不應覆寫或損毀第一次的檔案。
10. 在 `fetch` 進行中按 Ctrl+C → 應無殘留 Chrome 行程（用工作管理員確認），無 `.part` 檔遺留在輸出目錄。
11. 手動編輯 `budget-state.json` 成無效 JSON 後執行 → 應以預設值重建並繼續，不可崩潰。
12. 丟一個非支援平台的 URL（例如隨便一個新聞網址）→ 應離開碼 3，訊息明確，不可嘗試下載。

---

## 16. 待決問題（open questions）

### 已裁決（closed）

- **O-1 Chrome 視窗可見性 — 2026-08-12 裁決：完全隱藏。** 視窗移到畫面外
  （`--window-position=-32000,-32000`），`chrome.visible` 預設 `false`，設定可切換。
  `--headless` 仍為硬禁止（§5.2），兩者不可混淆：隱藏的是**視窗位置**，不是渲染模式。
- **O-2 輸出根目錄 — 2026-08-12 裁決：`D:/output/MediaGrabbed`。** 已寫入 §4.6。
- **O-4 是否重開 D-2（允許登入） — 2026-08-12 關閉，維持不登入。**
  依據 `spike-02` §4：17/17 登出成功、零 login wall。在既定範圍內登入態不提供額外能力。
  若日後範圍擴張到帳號時間軸或 Stories，才重開此議題。

### 仍未決（open）

- **O-3 `serve` 模式是否需要 token**：批次一設計為僅綁 loopback、無認證。若未來真的接 Cloudflare Tunnel 對外，這個決定必須翻案——現在先登記，不現在做。
- **O-5 `expiresAt` 過期後的 UX（新增 2026-08-12）**：`spike-02` §7 實測簽章 TTL 約 32 小時。
  manifest 會記錄 `expiresAt`，但「使用者隔兩天才按下載、連結已過期」時的行為屬互動語意：
  要自動重新 probe（吃 rate budget）、還是停下來明確詢問？**批次二 GUI 設計時一併裁決。**

---

## Appendix A — Style tokens for Batch 2 (from `IG-Image-Filler`)

```css
:root{
  --ink:#1a1a1a; --ink-muted:#6b6b6b; --ink-faint:#c4c4c4;
  --surface:#f7f5f2; --card-bg:#fff; --border:#e2e0dc;
  --accent:#d4621a; --accent-light:#fdf0e8;
  --radius:6px;
  --font-body:"DM Sans","Inter",system-ui,sans-serif;
  --font-mono:"DM Mono","Fira Mono",ui-monospace,monospace;
}
body{ background:var(--surface); color:var(--ink);
      font-family:var(--font-body); font-size:14px; line-height:1.5; }
```

Character of the reference: warm paper ground, single burnt-orange accent, tight 6px radii, no gradients, no large rounded cards. Semantic colors observed: success `#22c55e` / `#dcfce7` / `#166534`, danger `#dc2626` / `#fca5a5`. 使用者已表示顏色與排版可微調。

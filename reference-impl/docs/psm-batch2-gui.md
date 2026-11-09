# PSM Batch 2 — GUI Shell (`mfp-gui`)

Date: 2026-08-12
Status: build-ready spec. Supersedes nothing; extends `psm-batch1-core.md`.
Upstream: `phase2-architecture.md` (U-1/U-2/U-3), `spike-02-acquisition-measurements.md` (measured constraints), `psm-batch1-core.md` (core contracts).

> **Document note.** Batch 2 had no CIM/PIM rung of its own. Per the boundary contract agreed 2026-08-12, this PSM carries that content in §4 (state machine, invariants) and §5 (input semantics) rather than spawning separate upstream documents. §14 is the traceability table that stands in for the verification gate. Any section not meeting the content bar (files / contracts / error paths / acceptance) is explicitly labeled **SKELETON**.

---

## 1. Scope & Non-Goals

**Product form (ruled 2026-08-12).** A **persistent download-manager**, in the idiom of Baidu Netdisk / BitTorrent clients: a task list is the permanent centre of the app; tasks survive restart; each row shows progress, speed and ETA; global pause / resume / concurrency controls; state tabs.

**In scope**
- Task queue with persistence, pause / resume / retry / cancel
- Paste-anything input pipeline (§5) with an explicit "what I changed" report
- One-click global quality policy with per-item override (§7)
- Live progress (bytes, speed, ETA) per task and aggregate
- Settings surface for output root, policy, concurrency, budget
- `_info.txt` human sidecar + `manifest.json` machine sidecar (§10)
- Local HTTP API (§4) — the same interface the Agent-facing Skill uses

**Non-goals**
- Cloud sync, multi-user, mobile, remote access (see O-3)
- Account-timeline crawling, login, Stories — unchanged from batch 1 D-2
- In-app media playback or editing; "open in system viewer" only
- Torrent/magnet protocols. The *idiom* is borrowed, the protocol is not.

---

## 2. Stack & 選型理由

| Layer | Choice | Version floor |
|---|---|---|
| UI | React + TypeScript | 19 / 5.x |
| Build | Vite | 6+ |
| State | Zustand | 5+ |
| Transport | `fetch` + `EventSource` (SSE) | — |
| Desktop shell (later milestone) | Electron + electron-builder | 43 / 26 |
| Backend | the existing `mfp serve` (FastAPI) | — |

**為什麼沿用 React 19 + Vite + Electron：** 這是你已經跑通過一次的組合（Electron 桌面殼 + Python sidecar + PyInstaller）。這個專案的風險全部集中在取得層，殼層不該再引入新風險。Tauri/Rust 雖然打包更小，但你沒有既有經驗，且 Python sidecar 仍要另外處理，換不到好處。

**為什麼用 Zustand 而不是 Redux：** 這個 app 的狀態幾乎只有一個「任務清單」，Redux 的樣板成本換不到東西。

**為什麼 SSE 而不是 WebSocket：** 進度是單向廣播（後端 → 前端），SSE 是單向協定、自動重連、走一般 HTTP。WebSocket 的雙向能力在這裡用不到，卻要自己處理重連與心跳。指令走一般 POST 即可。

**為什麼 GUI 走 HTTP API 而不是包 CLI 子行程：** 三個理由。(1) 同一組 API 也是 Agent／Skill 的接口，一份介面兩個消費者，不必維護兩套。(2) 子行程模式拿不到細緻進度，只能解析 stdout。(3) 未來若要遠端使用（O-3），HTTP 是唯一走得通的路。代價是要處理 sidecar 生命週期，但 Electron 那套你已經做過。

---

## 3. Repository Layout

Layered per **Feature-Sliced Design v2.1** (`app / pages / widgets / features / entities / shared`, top→bottom; a layer imports only from layers below it).

```
gui/
  package.json
  vite.config.ts
  eslint.config.js          <- configures the import-boundary rule (§3.1)
  index.html
  src/
    app/          App.tsx, main.tsx, providers/useLiveUpdates.ts, theme.css
    pages/        main/                               (the single page in v2)
    widgets/      queue-table/, toolbar/, status-bar/, capability-notice/
    features/     add-urls/, set-policy/, control-transfer/, clear-completed/
    entities/     task/     (model/store, model/selectors, ui/TaskRow, ui/StateBadge)
                  config/   (model/store -- global policy + outputRoot)
                  session/  (model/store -- capabilities, stream status, notices)
    shared/       api/     (client.ts, events.ts, types.ts)
                  ui/      (Button, Tabs, ProgressBar, ConfirmDialog)
                  lib/     (format.ts, errors.ts)
electron/         main.ts, preload.ts, sidecar.ts     (milestone G6)
```

Two additions to the listing above, made during G4 and recorded rather than
silently absorbed:

- **`entities/session`** holds what the backend can do, whether the SSE stream
  is alive, and the transient signals it pushes. Folding this into
  `entities/config` would have been wrong — none of it is configuration and
  none of it persists.
- **`widgets/capability-notice`** exists because of §4.5a: the app has to say
  out loud that acquisition is not built yet, or its first click looks like a
  hang.
- **`widgets/parse-report` was removed** after the user reviewed the running UI.
  The inline strip is replaced by a confirmation dialog owned by
  `features/add-urls` — see §5. One mechanism, not two.

### 3.1 The one layering rule with teeth

**Slices within the same layer must never import each other.** `features/add-urls` may not import `features/set-policy`; `widgets/queue-table` may not import `widgets/toolbar`. Shared need moves *down* a layer (usually into `entities/task` or `shared/`).

This must be **mechanically enforced** by an import-boundary lint rule, not left to discipline — it is the one constraint that turns "decoupled" from a slogan into a checkable fact, and it is what keeps EXT-1 (new platform) and EXT-3 (carousel sub-selection) cheap later. A violation is a build failure, not a review comment.

**Implemented (G4)** with `eslint-plugin-boundaries` 5.4. Two findings worth carrying forward:

- **A configured rule is not an enforced rule.** The first working config passed on a deliberately planted cross-slice import, because without `eslint-import-resolver-typescript` the plugin cannot follow `@/…` aliases and *silently skips* every aliased import. Same failure shape as the vacuous route-enumeration test in G3: a green result that means nothing. `src/shared/lib/layering.test.ts` now runs ESLint programmatically over known-bad and known-good imports, including one case asserting the resolver actually resolved — so the rule going inert again fails the test suite.
- The `app` layer is a single slice, so intra-`app` imports are not lateral and are explicitly allowed. Every other layer permits only its own slice plus the layers strictly below it, with `shared` treated as segment-structured rather than slice-structured.

Backend additions to `src/mfp/`:

```
server/
  app.py            FastAPI app factory
  routes_queue.py   §4.1
  routes_config.py  §4.1
  events.py         SSE broadcaster
  queue.py          task store + state machine (§4.3)
  inputs.py         parse/normalize pipeline (§5) -- pure, no network
```

---

## 4. Core ↔ GUI Contract

### 4.1 HTTP surface (`mfp serve`, loopback only)

All paths are prefixed `/v1` — **the version prefix is the forward-compatibility seam**; a breaking change ships as `/v2` alongside `/v1` rather than mutating it.

| Method | Path | Purpose |
|---|---|---|
| POST | `/v1/input/parse` | Raw text → parsed tasks + change report (§5). **Pure, no network, no budget cost.** |
| POST | `/v1/queue` | Add parsed tasks to the queue |
| GET | `/v1/queue` | List tasks (filter: `?state=`) |
| GET | `/v1/queue/{id}` | One task, including `variants` |
| PATCH | `/v1/queue/{id}` | Set per-item policy / selected variant / selected indices |
| POST | `/v1/queue/{id}:probe` | Probe one task (budget-governed) |
| POST | `/v1/queue/{id}:start` \| `:pause` \| `:cancel` \| `:retry` | **Semantic actions** — the caller states intent, the server picks the transition (§4.2a) |
| POST | `/v1/queue/{id}:transition` | Primitive: name the target state directly. Escape hatch for tooling; ordinary callers use the semantic actions |
| POST | `/v1/queue:startAll` \| `:pauseAll` | Same actions over the **selected** rows; applies where applicable and reports what it skipped |
| DELETE | `/v1/queue/{id}?deleteFiles=bool` | Remove one; file deletion is opt-in and never the default |
| POST | `/v1/queue:remove` | Remove a caller-supplied id list (「刪除勾選」). Body `{ids, deleteFiles}` |
| POST | `/v1/queue:clearCompleted` | Remove all `COMPLETED` records |
| POST | `/v1/queue:clearAll` | Remove every record (「一鍵刪除紀錄」) |
| POST | `/v1/queue:sweep` | Run the O-6 age-based sweep now (also runs on start + hourly) |
| GET | `/v1/events` | SSE stream (§4.4) |
| GET/PUT | `/v1/config` | Read/write `config.json` (§4.6 batch 1) |
| GET | `/v1/doctor` | Existing `DoctorReport` |

Errors reuse the batch 1 taxonomy (`psm-batch1-core.md` §10) as `{"errorCode": …, "message": …, "detail": …}` with HTTP status mapped in §11.

**Binding**: `127.0.0.1` only, port from config (default `47821`), no token auth. A **loopback guard** (`server/security.py`) rejects any request whose `Host` is not a loopback address, or whose `Origin` / `Sec-Fetch-Site` marks it cross-site — see §18 O-3 for the three measured attacks this closes and why a token was not the right answer. Non-loopback binding remains prohibited.

### 4.2 Task state machine (normative)

```
          ┌──────────────── retry ──────────────┐
          │                                      │
NEW ──► PARSED ──► PROBING ──► READY ──► DOWNLOADING ──► COMPLETED
                      │           │  ▲         │  ▲
                      │           │  └─ probe ─┘  │
                      ▼           ▼               ▼
                   FAILED      EXPIRED         PAUSED ──┐
                                                   ▲    │
                                                   └────┘
                                              CANCELLED (terminal, from any non-terminal)
```

| State | Meaning |
|---|---|
| `PARSED` | URL normalized, platform identified, nothing fetched |
| `PROBING` | Page being read (Chrome/CDP) — **counts against the rate budget** |
| `READY` | `variants` known, `chosen` computed, `expiresAt` recorded |
| `DOWNLOADING` | Transferring from CDN — **does not count against the rate budget** (§8) |
| `PAUSED` | Transfer suspended, `.part` retained |
| `EXPIRED` | `expiresAt` passed while in `READY`/`PAUSED`; re-probe required |
| `COMPLETED` / `FAILED` / `CANCELLED` | Terminal |

**Invariants** (each must have a test in §13):

- **INV-1** Task identity is `(platform, postId)` after normalization. Adding a duplicate must merge into the existing task, never create a second.
- **INV-2** `PROBING` is budget-governed; `DOWNLOADING` is not. These are different hosts and different risk classes (§8).
- **INV-3** A `.part` file is never presented as complete; promotion is `os.replace` (atomic, same volume) — inherited from batch 1 §8.
- **INV-4** Queue state survives process restart; on load, any task in `PROBING` or `DOWNLOADING` is demoted to `PAUSED` (a live transfer cannot survive a crash) and never silently resumed.
- **INV-5** `COMPLETED` never re-enters `DOWNLOADING` without an explicit user `:retry`.
- **INV-6** Removing a task record never deletes **completed output files** unless `deleteFiles=true` was explicitly passed. Its `.part` file is always deleted, in every removal path — it is our artifact, not the user's, and an orphaned `.part` has no owner and no resumer.
- **INV-8** Removing a task in a non-terminal state cancels it first; a transfer must never outlive its own record.
- **INV-7** Every automatic modification to user input is reported (§5) — no silent rewrites.

### 4.2a Semantic actions vs the primitive (added 2026-08-12, audit A-1)

`queue.ACTIONS` maps **intent → transition, per current state**:

| Action | Applies in | Becomes |
|---|---|---|
| `probe` | PARSED, READY, EXPIRED, FAILED, CANCELLED, COMPLETED | PROBING |
| `start` | PARSED, EXPIRED → PROBING; READY, PAUSED → DOWNLOADING | (one step toward downloaded) |
| `pause` | DOWNLOADING | PAUSED |
| `cancel` | every non-terminal state | CANCELLED |
| `retry` | FAILED, CANCELLED, COMPLETED, EXPIRED | PROBING |

**Why this exists rather than only `:transition`.** A caller that must compute
"retry means PROBING" has to mirror `LEGAL_TRANSITIONS`, and then there are two
copies of the state machine to keep in step. The GUI had exactly that copy; it
is gone. EXT-4's Skill would have needed a third.

An action that does not apply answers **409 `illegal_transition`**, never a
silent no-op — a button reporting success without acting is worse than an error.
Bulk actions **skip** instead: "start everything" on a queue holding a
`COMPLETED` task is normal, and failing the whole call would be useless. The
response reports `changed` and `skipped`.

`:transition` remains as the primitive for tooling that genuinely wants to name
a state (`scripts/seed_demo.py --promote` does).

Cross-language drift is guarded: `tests/unit/test_error_registry.py` reads the
GUI's mirror of this table and fails if the two disagree. Verified by planting
a deliberate mismatch and watching it fail.

### 4.3 Task schema (wire, camelCase — matches batch 1 `CamelModel`)

```jsonc
Task {
  "id": string,               // uuid4
  "state": TaskState,
  "platform": "instagram" | "threads" | "youtube" | "x" | "bilibili" | "generic",
  "postId": string,
  "canonicalUrl": string,     // normalized; what we actually fetch
  "sourceUrl": string,        // exactly what the user pasted, never mutated
  "hintIndex": number | null, // e.g. img_index=3 -- recorded, not acted on in v2 (§12)
  "author": string | null,
  "title": string | null,
  "policy": Policy | null,    // null = inherit global
  "policyPinned": boolean,    // true once overridden by hand; §7.4
  "variants": [Variant],      // empty until READY
  "chosen": Variant | null,
  "selected": boolean,        // the row checkbox: what 全部開始 and 刪除勾選 act on
  "selectedIndices": [number] | null,  // null = all items in the post
  "expiresAt": string | null, // ISO-8601 UTC, decoded from oe= (spike-02 §7)
  "progress": {
    "bytesDone": number, "bytesTotal": number | null,
    "bytesPerSec": number, "etaSeconds": number | null,
    "itemsDone": number, "itemsTotal": number | null
  },
  "outputDir": string | null,
  "partPath": string | null,  // our artifact, deleted on every removal (INV-6)
  "pathDegradation": "L0" | "L1",   // batch 1 §8.1
  "errorCode": string | null,
  "createdAt": string, "updatedAt": string, "completedAt": string | null
}
```

### 4.4 SSE event stream (`GET /v1/events`)

```jsonc
event: task            data: Task                       // any field changed
event: queueStats      data: { active, queued, done, failed,
                               aggregateBytesPerSec, budgetRemainingThisHour }
event: budgetWait      data: { platform, resumesInMs, reason }
event: notice          data: { level, code, message }    // e.g. ffmpeg missing
```

**接線狀態（2026-08-12）**：目前只有 `task` 與 `notice` 會被發出。
`queueStats` 與 `budgetWait` 是**契約已定、尚未接線** —— 兩者都要等 M2 的
probe 排程器存在才有東西可報。後果是狀態列的「本小時配額剩」目前恆為 `—`，
每列的 `⏳ 等待配額` 倒數**不會出現**。GUI 兩邊的程式都寫好了，M2 落地時
只需開始 publish。**這一條必須在 M2 的驗收清單裡，否則會靜默漏掉。**

Progress events are **coalesced to at most 4 Hz per task** — a 60 fps stream of byte counts is pure waste and will jank the table at queue sizes this app is meant to handle.

### 4.5a Capability reporting (added G4)

`GET /v1/health` returns `capabilities: {probe, download}`. Both are `false`
while M2/M3 acquisition is frozen.

This exists because the queue will happily hold a task in `PROBING` or
`DOWNLOADING` while nothing advances it — there is no engine yet. Without the
flag, the first click on 分析 produces a row that sits there forever, which is
indistinguishable from a bug and is exactly the misdiagnosis §6 warns about for
budget waits. With it, the GUI disables those controls, explains why in a
banner, and leaves everything else (paste, queue management, policy, removal)
fully usable.

The flags are the M2/M3 milestone's flip switch: turning them on is what makes
the UI live, and the test asserting they are `false` is the reminder to do it.

### 4.5 Persistence

`%APPDATA%/media-fetch-pipeline/queue.json`, `schemaVersion: 1`, written **atomically** (temp + `os.replace`) and debounced to at most 1 Hz. Unreadable file → rebuild empty, emit a `notice`, never crash (same fail-safe rule as `config.json` / `budget-state.json` in batch 1).

---

## 5. Input pipeline (`inputs.py`) — normative algorithm

Ruled 2026-08-12: **aggressive cleanup, fully reported.** Pure function, no network, no budget cost — so the GUI can run it on every keystroke if it wants.

```
parse(raw: str) -> ParseResult

1. EXTRACT candidate URLs
   1a. Find all matches of  https?://[^\s]+
   1b. SPLIT GLUED URLS: within each match, re-split before every
       subsequent occurrence of "http://" | "https://".
       [Handles ".../p/ABC/?igsh=xxhttps://..." -- the user's example.
        A greedy \S+ swallows the second URL; without 1b it is lost silently.]
   1c. Strip trailing punctuation that cannot be part of a URL: ) ] } , . ; ! ? " '
       -- but ONLY if unbalanced, so ".../p/(x)/" survives.
2. IDENTIFY platform by host + path shape (table below).
   2a. A KNOWN host with an UNKNOWN path shape (a profile page, a feed) is
       NOT a post -> rejected. Routing instagram.com/<user>/ to yt-dlp would
       crawl a whole account, violating D-2.
   2b. An UNKNOWN host -> "generic", delegated to yt-dlp at probe time
       (O-10, ruled 2026-08-12). Its postId is provisional -- `url:<slug>-<hash6>`
       -- and rewritten from the id yt-dlp reports, the same pattern as the
       Threads `share:` case. The digest is required for identity: `a.com/x/watch`
       and `b.com/y/watch` share a last segment and would otherwise merge
       into one task under INV-1.
   2c. An unknown host with NO path (a bare domain) is rejected. It is far more
       likely a home page than a post, and handing yt-dlp a site root is how one
       paste turns into a crawl.
3. NORMALIZE
   3a. Lowercase scheme + host. Force https.
   3b. Drop tracking params: igsh, igshid, xmt, slof, si, feature, fbclid,
       gclid, ref, ref_src, ref_url, hl, s, t, spm_id_from, vd_source,
       plus the utm_* and _nc_* prefixes.
   3c. PRESERVE img_index as `hintIndex` (do not keep it in canonicalUrl).
       [It records which carousel image the user was looking at -- discarded
        for identity, retained as intent. See §12 EXT-3.]
   3d. Strip trailing "/" variance; keep the canonical per-platform shape.
4. DERIVE (platform, postId). For Threads /share/<code>/ the postId is NOT
   knowable without a redirect, so postId := "share:<code>" provisionally and
   is rewritten from `finalUrl` at probe time.
   [spike-02 §5: /share/ 302s to /@user/post/<id>.]
5. DEDUP against (a) the incoming batch, (b) the existing queue, on
   (platform, postId).  [INV-1]
6. REPORT every action taken (see ParseResult).
```

Platform identification table:

| Platform | Host | Path shape |
|---|---|---|
| `instagram` | `instagram.com`, `www.instagram.com` | `/p/<id>/`, `/reel/<id>/`, `/tv/<id>/` |
| `threads` | `threads.com`, `threads.net`, `www.*` | `/@<user>/post/<id>`, `/share/<code>/` |
| `youtube` | `youtube.com`, `youtu.be` | `/watch?v=`, `/shorts/`, short form |
| `x` | `x.com`, `twitter.com` | `/<user>/status/<id>` |
| `bilibili` | `bilibili.com`, `b23.tv` | `/video/<bv>` |
| `generic` | anything else | any path with at least one segment; bare domains rejected (O-10) |

`parse()` returns **`ParsedItem`s, not `Task`s** — it is a pure function and cannot mint queue identity, timestamps, or state. Milestone G2's queue lifts each `ParsedItem` into a `Task` with `state: PARSED`. (Corrected 2026-08-12: the first draft of this section said `tasks: [Task]`, which would have forced the pure layer to know about queue concerns.)

```jsonc
ParsedItem {
  "platform": string,          // §5 step 2
  "postId": string,            // §5 step 4; "share:<code>" when provisional
  "canonicalUrl": string,      // normalized; what we actually fetch
  "sourceUrl": string,         // exactly what the user pasted, never mutated
  "hintIndex": number | null   // §5 step 3c
}

ParseResult {
  "items": [ParsedItem],
  "report": {
    "glued":        number,           // URLs recovered by step 1b
    "extracted":    number,           // URLs pulled out of surrounding prose
    "trackingStripped": [string],     // param names actually removed
    "duplicatesInBatch": number,
    "alreadyInQueue":   number,
    "unrecognized": [string]          // kept verbatim for the user to see
  }
}
```

`parse()` takes an optional `known_ids: set[(platform, postId)]` so the caller (G2's queue) supplies existing identities. The pure layer must not reach into the queue itself.

**INV-7 in practice** (revised 2026-08-12 after the user reviewed the running UI):
a multi-result paste opens a **confirmation dialog** rather than growing the
input field and pushing the page down. The input is a fixed height with no drag
handle — a resizable box invites the user to fix a layout problem by hand, and a
box that grows while typing moves everything below it.

The fast path is preserved deliberately: a single clean result is added with one
click and its cosmetic cleanup (tracking params, prose extraction) is reported in
a **reserved-height** line under the input, so showing it shifts nothing. The
dialog appears when the user has something to decide or be surprised by — more
than one result, something unrecognized, something merged or already queued.
Popping a dialog for every pasted link would double the click count on the app's
most frequent action; the IG share button always appends `?igsh=`.

Either way every automatic modification is reported. Every number must be traceable to a specific input line — "移除追蹤參數" without saying *which* is not a report, it is a reassurance.

**Error paths**: `parse()` never raises on malformed input. Text with zero URLs returns `items: []` and the whole input in `unrecognized`; the GUI shows "沒有找到可用的網址" with the input echoed back, and does **not** clear the paste box.

---

## 6. Main window

```
┌─ 媒體擷取 ───────────────────────────────────────────────┐
│ [ 貼上網址（可多筆、可含文字）            ] [ 加入佇列 ]  │
├──────────────────────────────────────────────────────────┤
│ ⓘ 切開 2 個黏在一起的網址 · 從文字抽出 1 個 · 移除 igsh  │
├──────────────────────────────────────────────────────────┤
│ 全部 (12) │ 下載中 (2) │ 待處理 (7) │ 已完成 (2) │ 失敗 (1)│
├──────────────────────────────────────────────────────────┤
│ 畫質 [最佳 ▾]  ☑ 全選   [▶ 全部開始] [⏸ 全部暫停]        │
├──────────────────────────────────────────────────────────┤
│ ☑ IG  demo_travel_office  13 圖   ███████░░ 68%  4.2MB/s 8s│
│ ☑ IG  …Reel            1080p   ██░░░░░░░ 21%  1.8MB/s 42s│
│ ☑ TH  demo_threads_user     2 圖   ✓ 已完成      [開啟資料夾]│
│ ☐ IG  …                        ⚠ 連結過期    [重新分析]  │
│ ☐ IG  …                        ⏳ 等待配額 3:12           │
├──────────────────────────────────────────────────────────┤
│ 合計 6.0 MB/s · 本小時配額剩 84/120 · 輸出 D:\output\…   │
└──────────────────────────────────────────────────────────┘
```

- **State tabs** filter the same table; counts live-update from `queueStats`.
- **Row actions** (right-click / hover): 暫停、繼續、重試、開啟資料夾、複製原始連結、從佇列移除（不刪檔）、刪除並移除檔案。
- **Row click** opens the detail panel (§7).
- `⏳ 等待配額` rows render from the `budgetWait` event, with a live countdown. **A throttled task must look throttled, not stuck** — an app that appears frozen while silently waiting is the single most common way a rate limiter gets mistaken for a bug.
- Style tokens: `psm-batch1-core.md` Appendix A (warm neutral, `--accent:#d4621a`, `--radius:6px`, DM Sans / DM Mono). Monospace for byte/speed columns so digits do not jitter.

---

## 7. Quality policy: one-click global + per-item override

Ruled 2026-08-12 ("預覽後一鍵"):

1. On `POST /v1/queue`, every new task is **auto-probed** (subject to §8 budget) — the user does nothing.
2. Every task defaults to `selected = true` and `policy = null` (inherit global).
3. The toolbar's `畫質 [最佳 ▾]` writes the **global** policy; rows showing `policy = null` follow it live.
4. Overriding one row sets that row's `policy` and **pins it** — later global changes no longer move it. The row shows a "已自訂" marker with a reset affordance. Without pinning, a user who carefully sets one item to 720p and then changes the global would silently lose their edit.
5. `[↓ 開始下載]` starts every selected task. **Click count for the common case: 1.**

`chosen` is recomputed locally from `variants` on any policy change — **never by re-probing**, which would cost rate budget. This is exactly what the batch 1 `variants`/`chosen` split was designed to buy.

**Degradation notice**: when `doctor` reports no ffmpeg, rows whose `best` resolves to a DASH-only rung display `⚠ 無 ffmpeg，最高 720p` inline (batch 1 §14.1). Silent downgrade is prohibited.

---

## 8. Rate budget vs download concurrency — the central reconciliation

The download-manager idiom invites "start everything at once". Instagram's rate budget forbids it. **These are not in conflict, because they are different network paths** — established by measurement, not assumption:

| Phase | Talks to | Transport | Governed by |
|---|---|---|---|
| `PROBING` | `instagram.com` / `threads.com` | real Chrome via CDP | **budget governor** (4 s + jitter, 120/hr) |
| `DOWNLOADING` | `*.fbcdn.net` / `*.cdninstagram.com` | plain `httpx` | `maxConcurrentDownloads` (default **4**) |

Evidence: `spike-02` §3 — signed CDN URLs download with bare `httpx`, no UA/Referer/cookies, `206` with a working `Range`, and signatures are not single-use.

Therefore:
- `▶ 全部開始` may run 4 transfers concurrently without touching the budget.
- Probing stays serialized and paced. Adding 50 URLs at once enqueues 50 probes that drain at the governed rate, with `⏳ 等待配額` visible per row.
- `maxConcurrentDownloads` is user-settable 1–8. **It must not be wired to the budget governor** — doing so would be a plausible-looking change that destroys throughput for no safety gain.

**Resume is real, not aspirational**: `Range` works and signatures are reusable within TTL, so `PAUSED → DOWNLOADING` continues from `bytesDone`. This is the measured basis for offering pause/resume at all.

---

## 9. Settings panel

| Setting | Default | Notes |
|---|---|---|
| 輸出資料夾 | `D:/output/MediaGrabbed` | O-2 ruling |
| 預設畫質 | `best` | |
| 同時下載數 | 4 | 1–8; §8 |
| 下載完成後 | 不動作 | 不動作 / 開啟資料夾 / 系統通知 |
| 重複貼上時 | 合併到既有項目 | 合併 / 建立新項目（後者僅供刻意重抓） |
| 自動清除已完成 | 3 天 | O-6 ruling; `0` = 不自動清除。**只清紀錄，不刪檔** |
| Chrome 視窗 | 隱藏 | O-1 ruling; toggle exposes `chrome.visible` |
| 速率上限 | 依平台預設 | 顯示為唯讀＋「恢復預設」，避免誤放寬 |

A `Doctor` sub-panel renders `GET /v1/doctor` with a per-dependency row; a missing ffmpeg links to the §7 degradation explanation rather than just showing red.

---

## 10. File output

Per-post directory unchanged from batch 1 §8, filenames ruled 2026-08-12:

```
D:/output/MediaGrabbed/instagram/demo_travel_office/2026-08-01_DemoPostA01/
    DemoPostA01_00.jpg
    DemoPostA01_01.jpg
    DemoPostA01_00_1080p.mp4     ← height suffix on video only
    _info.txt
    manifest.json
```

**Consequence for `naming.py`**: the L0–L3 ladder specified in batch 1 §8.1 **collapses back to L0 + L1**. Worst-case path is now ~252 chars, and hashing the post directory alone brings it to ~173 against the 240 cap. Rungs L2/L3 are withdrawn. `naming.py` needs the filename-shape change and the ladder simplification; its 100% coverage bar is unchanged.

`_info.txt` (Traditional Chinese, human-read, UTF-8 with BOM so Notepad renders CJK correctly):

```
來源      https://www.instagram.com/p/DemoPostA01/
平台      Instagram
作者      demo_travel_office
發布日期  2026-08-01
擷取時間  2026-08-12 14:33
項目數    13（圖片 13）
畫質政策  最佳

說明文字
────────
（貼文 caption 全文）

各項目說明
────────
00.jpg  （accessibility_caption 內容）
01.jpg  （…）
```

Rationale for the sidecar: it is the answer to "檔名太長" — long text lives in a file made for text, not in a filename. `manifest.json` remains the machine contract; `_info.txt` is never parsed by us.

---

## 11. Error → UI mapping

| `errorCode` | HTTP | Row shows | Recovery offered |
|---|---|---|---|
| `unsupported_url` | 400 | 不支援的網址 | 移除 |
| `upstream_structure_change` | 502 | 頁面結構改變，無法解析 | 回報 / 重試 |
| `link_expired` | 410 | 連結過期 | **重新分析**（1 budget unit） |
| `budget_exhausted` | 429 | 等待配額 mm:ss | 自動，倒數可見 |
| `dependency_missing` | 503 | 缺少 ffmpeg / yt-dlp | 開啟 Doctor |
| `media_transfer_failed` | 502 | 下載失敗 | 重試（自 `bytesDone` 續傳） |
| `path_too_long` | 400 | 路徑過長 | 改輸出資料夾 |
| `chrome_default_profile` | 500 | Chrome 設定衝突 | 顯示批次一 §5.2 說明 |
| `forbidden_host` | 403 | （不會出現在正常 UI） | 表示有東西以非 loopback 的 `Host` 呼叫本服務 |
| `cross_origin_denied` | 403 | （不會出現在正常 UI） | 表示有網頁嘗試跨站呼叫本服務 |

**Rule**: no row may end in a state with neither a recovery action nor an explanation. A dead-end row is a defect (batch 1 §14.1's "失敗要出聲" applied to the UI layer).

---

## 12. Extension points (預留接口與未來對接格式)

Explicitly requested. Each is a **named seam**, not a promise to build.

| ID | Seam | Shape | Status |
|---|---|---|---|
| EXT-1 | New platform | Subclass `PlatformAdapter` (batch 1 §4.5); GUI needs only a row in the §5 identification table and an icon. Nothing else in the GUI is platform-aware. | seam exists |
| EXT-2 | Bulk import | `POST /v1/input/parse` already accepts arbitrary text, so `.txt` / clipboard / drag-drop are all the same call. `.csv` / `.json` import = a thin adapter to the same endpoint. | seam exists |
| EXT-3 | Carousel sub-selection | `hintIndex` and `selectedIndices` are already in the Task schema (§4.3) and persisted; the GUI ignores them in v2. Turning this on is UI-only work. | **SKELETON** — schema only, no UI, no tests |
| EXT-4 | Agent / Skill integration | The Skill calls the same `/v1` API. No second interface to maintain. | seam exists |
| EXT-5 | Export | `manifest.json` is already the export format. A CSV index across posts is a read-only walk of the output tree. | not designed |
| EXT-6 | Remote access | Blocked on O-3 (no auth). **Must not be built before that is ruled.** | blocked |
| EXT-7 | Post-processing hooks | e.g. auto-convert VP9→H.264 for compatibility (`spike-02` V-2). Natural place is a post-`COMPLETED` step. | not designed |

**API versioning is the master seam**: `/v1` is frozen once batch 2 ships. Breaking changes ship as `/v2` served alongside.

---

## 13. Test plan

| Area | Kind | Must cover |
|---|---|---|
| `inputs.py` | unit, table-driven | glued URLs (the user's exact example), URLs inside prose, trailing punctuation balanced/unbalanced, every tracking param, `img_index` → `hintIndex`, Threads `/share/`, unknown host → `generic`, empty input, input with zero URLs, 200-URL paste |
| state machine | unit | every transition in §4.2, plus every *illegal* transition rejected; §4.2a actions and their refusals; INV-1, INV-4…INV-8 one test each. **INV-2 (budget vs download) and INV-3 (`.part` atomic promote) are NOT testable until M2/M3 and have no test today** — recorded rather than glossed |
| persistence | unit | atomic write, corrupt file → empty rebuild + notice, `PROBING`/`DOWNLOADING` → `PAUSED` on load (INV-4) |
| budget vs download | unit | probes serialize under the governor; downloads do not (INV-2) |
| SSE | integration | coalescing ≤4 Hz, reconnect resumes without duplicate tasks |
| API | integration | every §4.1 endpoint, every §11 error mapping |
| GUI | component | queue table renders each state; report strip; policy pinning (§7.4) |

Coverage gate ≥90% on `inputs.py` and `queue.py`; **`inputs.py` is the new security-adjacent surface** (it is where untrusted pasted text first enters) and carries the same 100% bar as `naming.py`.

---

## 14. Traceability (verification gate substitute)

| Requirement (source) | Where satisfied |
|---|---|
| 一鍵設定跟下載，但也可單獨 (user, Phase 0) | §7 |
| 先出清單再抓 (U-1) | §7.1–7.2 — preserved as auto-probe + preview |
| 平台/作者/貼文 階層 (U-2) | §10 |
| 繁中單語 (U-3) | §6, §10 `_info.txt` |
| 兩個網址黏一起要自動分開 (user, this round) | §5 step 1b + §13 |
| 預留接口與擴充格式 (user, this round) | §12 |
| 基本 IO 預設 (user, this round) | §9 |
| 下載管理器形態 (user, this round) | §1, §4.2, §6 |
| 不登入 (D-2) | inherited; GUI exposes no login affordance |
| 檔名精簡 + TXT 說明 (user, this round) | §10 |

**Orphans**: none. **Waived**: none.

---

## 15. Milestones

| # | Deliverable | Acceptance |
|---|---|---|
| G1 | `inputs.py` + `POST /v1/input/parse` | §13 input table green, 100% coverage |
| G2 | `queue.py` state machine + persistence | INV-1, INV-4…INV-8 tests green (INV-2/INV-3 deferred to M2/M3) |
| G3 | Remaining `/v1` endpoints + SSE | API integration tests green |
| G4 | React app: paste → queue table → download | Manual UAT §17 items 1–5, 8, 12, 13 pass; 6, 7, 9(partial), 10, 11, 14 deferred to M2/M3 |
| G5 | Settings + Doctor panels | §9 table complete |
| G6 | Electron shell + PyInstaller sidecar + portable build | Runs on a machine with no Python installed |

G1–G3 are offline and testable without Instagram — **they can proceed while M2/M3 acquisition is still open.**

---

## 16. 降級宣告

**放棄順序：** Electron 打包 (G6) → 設定與 Doctor 面板 (G5) → 狀態分頁與右鍵選單 → 速度／ETA 顯示

**保證核心：** 貼上 → 自動分析 → 清單 → 一鍵套用畫質 → 下載 → 進度可見 → 關掉再開任務還在。

理由：這條鏈是你原始痛點（saveclip 不能統一選畫質、不能一鍵批次）的完整解。速度顯示、右鍵選單、打包都是體驗增益，砍掉不影響痛點是否被解決。

**若 G6 被砍**，交付物退化為「跑 `mfp serve` 後開瀏覽器」。
**注意：這條退化路徑要 G6.2（靜態 SPA mount）落地才成立** —— 在那之前
`mfp serve` 只提供 API，畫面仍需 Vite 開發伺服器（`scripts/dev-start.bat`）。
G6 規格 §14 說得更精確：G6.1+G6.2 兩步就交付這條保證核心，之後每一步都是純增益。

---

## 17. 人工驗收清單（manual UAT）

由非作者盲測執行。壓力路徑刻意多於happy path。

1. 貼上一個正常 IG 貼文網址 → 應自動分析並出現在清單，顯示圖片張數。
2. 貼上兩個**黏在一起**的網址（中間無空白）→ 應切成兩筆，報告列明說「切開 2 個」。
3. 貼上一段含網址的分享文字（前後都有中文）→ 應抽出網址，其餘文字不進佇列。
4. 貼上同一則貼文兩次（其中一次帶 `?igsh=`）→ 應只有一筆，報告說明「已在佇列中」。
5. 貼上 30 個網址 → 應全部進佇列，並看到部分列顯示「等待配額」倒數；**倒數必須在動**，不可看起來卡住。
6. 下載進行中按「全部暫停」→ 應立即停止，`.part` 檔保留；按「繼續」應**從斷點續傳**而非重頭。
7. 下載進行中直接關閉程式 → 重開後任務應還在，且狀態為「已暫停」，不可自動開始。
8. 手動把 `queue.json` 改成壞掉的 JSON → 重開應以空佇列啟動並提示，不可崩潰。
9. 把某一列的畫質改成 720p，再改全域畫質為「最小」→ 該列應**維持 720p** 並顯示「已自訂」。
10. 把 ffmpeg 從 PATH 移除後重開 → `best` 的影片列應顯示「無 ffmpeg，最高 720p」，且**確實只下 720p**。
11. 把輸出資料夾改成一個極深的路徑 → 應出現「路徑過長」而非寫出壞檔名。
12. 刪除一筆已完成任務（不勾選刪檔）→ 檔案必須仍在磁碟上。
13. 對一個非支援網址（例如新聞網站）→ 應標為不支援，不可嘗試下載。
14. 拔掉網路後按下載 → 應顯示可理解的失敗訊息並提供重試，不可無限轉圈。

### G4 交付時可執行的範圍（2026-08-12）

取得層（M2/M3）仍凍結，所以清單分成兩半。**沒有偷偷把做不到的項目算成通過。**

| # | 現在可驗 | 說明 |
|---|---|---|
| 1 | ⚠ 部分 | 網址會進清單，但「顯示圖片張數」要 probe 才知道，現階段顯示「—」 |
| 2、3、4 | ✅ | 純輸入管線，已用你提供的真實貼上字串實測 |
| 5 | ⚠ 部分 | 30 筆會全部進佇列；「等待配額倒數」要有 probe 排程才會出現 |
| 8 | ✅ | 壞掉的 `queue.json` → 空佇列啟動＋提示 |
| 12 | ✅ | 移除紀錄不刪檔（後端 140 個測試涵蓋，UI 從不傳 `deleteFiles`） |
| 13 | ✅ | 不支援的網址標為 `generic` 或直接落在「無法辨識」 |
| 9 | ⚠ 部分 | 「已自訂」標記與釘選邏輯可驗；「確實只下 720p」要下載引擎 |
| 6、7、10、11、14 | ❌ 待 M2/M3 | 需要真正的下載引擎才有意義 |

額外新增、原清單沒有的驗收項（G4 特有）：

15. 不啟動 `mfp serve` 就開介面 → 應顯示紅色橫幅說明要先執行 `mfp serve`，
    而不是空白畫面或無聲失敗。
16. 啟動 `mfp serve` 後開介面 → 應顯示黃色橫幅說明取得層尚未實作，且
    「分析」「下載」按鈕停用並附上停用原因（hover 可見）。
17. 勾選一筆進行中的任務按「刪除勾選」→ 確認框必須明講會取消幾筆進行中，
    並聲明已完成的檔案不會被刪。
18. 服務執行中把它關掉 → 底部狀態列的串流指示應由「即時更新中」變成警示色，
    不可仍然顯示綠色。

---

## 18. 待決問題

### 已裁決（2026-08-12）

- **O-5 已裁決：自動重新分析。** 暫停後簽章過期（`EXPIRED`）時，按「繼續」自動重新 probe 該筆
  （成本 1 個配額單位），該列顯示「已重新取得連結」後續傳。理由：下載管理器的語彙裡「繼續」就該繼續得了。
  **實作約束**：重新分析後必須比對 `postId` 一致才續用既有 `.part`；若 `variants` 內容已變（例如平台換了編碼），
  必須丟棄 `.part` 從頭下載，並在該列標示「來源已更新，重新下載」。沿用舊 `.part` 配新 URL 會產出壞檔。
- **O-6 已裁決：自動清除 3 天，＋兩個手動入口。** 三個清除動作，全部只清**紀錄**，
  **絕不觸碰已完成的媒體檔案**：

  | 動作 | 範圍 | 觸發 | 確認 |
  |---|---|---|---|
  | 自動清除 | `COMPLETED` 且完成滿 N 天（預設 3，設定可調，`0` = 關閉） | 啟動時與每小時 | 不需要 |
  | 清除已完成 | 所有 `COMPLETED` | 工具列按鈕 | 不需要 |
  | **刪除勾選** | 使用者勾選的列，**不限狀態** | 工具列按鈕 | 需要（見下） |
  | **一鍵刪除紀錄** | 佇列全部 | 工具列按鈕 | **必須確認** |

  **「刪除勾選」與「一鍵刪除紀錄」可命中進行中的任務**，所以與前兩者本質不同：
  它們會先 `cancel` 該任務再移除紀錄。因此凡是命中非終端狀態（`PROBING`／`DOWNLOADING`／`PAUSED`／`READY`）
  的操作**必須先確認**，並在確認框中明說會取消幾筆進行中的工作。純 `COMPLETED` 的勾選則不需確認。

  **`.part` 檔的歸屬（新規則）**：移除紀錄時，該任務的 `.part` 檔**必須一併刪除**。
  理由：`.part` 是我們自己的中繼產物，不是使用者的資料；紀錄沒了就沒人知道它屬於誰、也沒人會續傳它，
  留著只會在輸出目錄裡累積無主垃圾。**已完成的成品檔則永遠不動**（INV-6）。
  這條界線就是「誰的檔案」：`.part` 是我們的，成品是你的。
- **O-7 已裁決：不做。** 拖放匯入不實作。使用者裁決：「這只是單純網址下載的工具」。
  §12 EXT-2 的 UI 面維持未開發；`POST /v1/input/parse` 的接縫仍在，日後要做不必改後端。

- **O-3 已依實測結果處理（2026-08-12）。** 原本的假設是「只綁 loopback 就夠安全」。
  **實測推翻了這個假設** —— 對未加防護的 app 發動三個網頁做得到的攻擊，全部成功：

  | # | 攻擊 | 未防護時實測結果 |
  |---|---|---|
  | 1 | CSRF：`POST /v1/queue:clearAll` 不需 body、不需自訂標頭 | **200**，佇列由 1 筆變 0 筆，並中斷進行中工作 |
  | 2 | DNS rebinding：惡意網域解析到 127.0.0.1，`Host` 為外部網域 | **200**，洩漏 `outputRoot` |
  | 3 | 簡單請求繞過：`Content-Type: text/plain` 完全不觸發 CORS preflight | **200** |

  **loopback 擋得住別台機器，擋不住瀏覽器。** 攻擊 3 尤其重要：它證明「瀏覽器會先 preflight」
  從來就不是一道防線。

  **處置：加入 loopback guard（`server/security.py`），不加 token。**

  - `Host` 必須是 loopback 位址 → 擋住 rebinding（攻擊者控制得了 DNS，控制不了瀏覽器送出的標頭）
  - 跨來源的 `Origin`、或 `Sec-Fetch-Site: cross-site` → 直接拒絕
  - 三個攻擊重跑後全數 **403**，且各自留下回歸測試

  **為什麼不用 token：** 非瀏覽器呼叫端（Agent Skill、curl、Electron 殼）不會送 `Origin`
  或 `Sec-Fetch-Site`，所以標頭驗證對它們**零成本**；token 則要每個呼叫端從設定檔讀出來，
  而且本身擋不住 rebinding。

  **刻意排除在威脅模型外：** 惡意的**本機行程**。單人桌機上它本來就能直接讀 `config.json`
  與輸出目錄，在這個埠上加 token 並不會提高門檻。

  **仍未解的部分（範圍已縮小）：** EXT-6 遠端存取需要的是**真正的認證**，不是這道 guard。
  對外暴露（Cloudflare Tunnel、非 loopback 綁定）在那之前**仍然禁止動工**。

### 仍未決（open）

- **O-3 剩餘部分** 僅限遠端存取的認證機制（見上）。本機使用的部分已結案。

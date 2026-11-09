# PSM — output provenance separation, analysis store, brief split

- Date: 2026-09-01
- Upstream: `docs/concept-output-provenance-2026-09-01.md` (CIM), `docs/pim-output-provenance-2026-09-01.md` (PIM, verification gate PASSED)
- Tier: 全梯 Full-ladder. This document is the sole build contract for M1–M5.
- Executor: a later session. Everything normative is here; the archive is provenance, never spec.
- Invariant IDs (`INV-P1`..`INV-P10`) and glossary terms are quoted verbatim from the PIM.

---

## 0. Scope

In: the on-disk provenance split (A/B/C/D/F), the analysis store generalization,
the routing-only index, `brief` on the desktop, and the tiering boundary that lets
the standalone brief tool be extracted later.

Out (declared, not forgotten): class **E** (`_models/`, PIM V-4 — it touches the
junction hazard); the shape of the `reference store` contents (PIM §9-2); the
standalone tool's own repo location (PIM §9-3); D-122's inner run layout (ruling R7).

---

## M1 — Generalize `runs` from "the transcripts' home" into the analysis store

**Files**: `src/mfp/runs.py`, `src/mfp/correct.py`, `src/mfp/tidy.py`, `src/mfp/config.py`

**Contracts**

```python
STORE_DIR = "分析"                       # replaces TRANSCRIPTS_DIR = "逐字稿"
LEGACY_STORE_DIRS = ("逐字稿", "_captions")
INBOX_DIR = "_inbox"                      # class F
REFERENCE_DIR = "_reference"              # class D

def home(output_root) -> Path                      # -> <root>/分析
def legacy_roots(output_root) -> list[Path]        # existing dirs only, read-only
def inbox(output_root) -> Path
def reference_home(output_root) -> Path
def open_run(root, *, name, verb: str) -> Run      # `verb` is NEW and required
```

- `_source.json` gains a required `verb` field (the `producing verb`). Readers must
  treat a missing `verb` as `"transcript"` — that is the only verb that could have
  written a marker before today.
- `place()` keeps routing by extension **and its docstring is rewritten**: it routes
  *within* one run, and is not the provenance judge (PIM V-1). Leaving the current
  wording is a spec contradiction, not a style issue.
- `glossary_path()` / `fillers_path()` resolve under `reference_home()`; if the file
  is absent there and present at the old root, read the old one and write the new one
  on the next mutation. Never delete the old.

**Error paths**: `open_run` without `verb` → `TypeError` at import-time call sites
(no runtime default). A legacy root that is not a directory is skipped silently —
it is a cache input, not a contract.

**Rollback**: constants only; no file is moved by M1. Reverting the commit restores
the previous paths, and anything written under `分析/` stays readable as a legacy root
after the revert only if `LEGACY_STORE_DIRS` is amended — note this in the commit body.

**Test mapping**: `tests/test_runs.py` — new cases for `verb` round-trip, legacy-root
enumeration, reference-store fallback read, and a negative control asserting
`legacy_roots()` returns `[]` on a clean root.

**Machine acceptance**: `pytest -q tests/test_runs.py tests/test_correct.py
tests/test_tidy.py` green; `rg -n 'TRANSCRIPTS_DIR' src/` returns nothing.

---

## M2 — Enforce provenance at the write boundary

**Files**: `src/mfp/brief.py`, `src/mfp/cli.py` (stack + brief handlers), `src/mfp/naming.py`

**Contracts**

- `brief` opens an analysis run (`verb="brief"`) and fetches the post's images
  **into that run** (ruling R5). `analysis_path` changes signature:

```python
def analysis_path(run_root: Path, lane: str) -> Path   # <run>/_analysis.<lane>.md
```

- `brief-save --post` continues to accept the directory `brief` reported; the
  containment check now resolves against the analysis store instead of the
  download tree.
- `stack` fetches its video into an analysis run (`verb="stack"`), not
  `<platform>/<author>/…`. The existing comment "the video stays on disk
  afterwards" becomes true *inside the analysis run*, which is where a B-class
  intermediate belongs.
- `--out` is validated: a resolved analysis artifact outside every store root
  raises `OutsideStore` (new, registered in `errors.py` + `ERROR_STATUS` 422 +
  `gui/shared/lib/errors.ts`) — `INV-P3`.

**The gate that makes `INV-P1` a property of the tree, not a habit**: a new test
walks every module under `src/mfp/` for writes resolving under
`naming.resolve_output_path`, and fails if any caller outside `download.py`
appears. Calibrate it BOTH ways: it must go red when a `brief` write is pointed
back at the download tree, and green on the shipped code.

**Migration**: none automatic. Add `mfp store-report --json` (read-only) listing,
per legacy root and per stray root-level file, what provenance class it would be
assigned. It moves nothing. The 74 MB `.aac` at the output root appears in this
report as class F with `inbox` as its suggested home; the user moves it or does not.

**Error paths**: `OutsideStore` (422); an unwritable store root surfaces the
existing filesystem error unchanged — do not wrap it, the path is the useful part.

**Rollback**: M2 changes where NEW files land. Existing files are untouched, so a
revert leaves a period of artifacts in the analysis store that the old code will not
find. `store-report` is the recovery instrument; say so in the commit body.

**Test mapping**: `tests/test_brief.py` (run-scoped analysis path, containment),
`tests/test_stack_cli.py` (video lands in a run), `tests/test_provenance_gate.py`
(new, the two-way calibrated gate), `tests/test_errors_registry.py` (`OutsideStore`).

**Machine acceptance**: `pytest -q` green at or above 2429 passed; the provenance
gate demonstrated red-then-green in the commit message.

---

## M3 — Routing-only analysis index

**Files**: `src/mfp/index.py` (new, target ≤ 200 lines), `src/mfp/cli.py`

**Contract** — three columns and nothing else (`INV-P6`):

```python
@dataclass(frozen=True)
class IndexEntry:
    source_key: str            # same key `runs.key_for` already computes
    verb: str                  # producing verb
    pointer: str               # analysis run folder
    tier: str                  # "raw" | "asset"   (ruling R10 / D-148)
    promoted_to: str | None    # where a promoted run went; opaque to mfp

def rebuild(output_root) -> list[IndexEntry]     # walks store + legacy roots
def lookup(output_root, source_key) -> list[IndexEntry]
```

- `tier` defaults to `"raw"`; it is read from `_source.json` and never inferred.
  A first-pass analysis is `cleaned raw data`, a promoted one is an `asset`.
- `promoted_to` is an **opaque string**. mfp does not parse it, does not
  validate it, and must not name any asset store (`INV-P11`): AssetVault,
  domain packs and the concept vault have their own owners, and a copy of
  their governance here would go stale. Nothing in this milestone writes it;
  M3 only makes it expressible.

- The index is a **cache** (`INV-P7`): `lookup` rebuilds when the cache file is
  missing, unparseable, or older than the store's newest run marker. There is no
  repair path and no partial-write recovery — a cache that can be wrong in a way
  that needs repairing is the second source of truth D-136 refused.
- One new verb only: `mfp analyzed <source-or-url> [--json]`. It prints the three
  columns. It has no `--summary`, `--preview` or `--head` flag, and the absence is
  the contract: adding one would breach `INV-P6`. Record that in the parser help.

**Error paths**: an unreadable run marker is skipped and counted; the count is
printed to stderr so a silent partial index is impossible (a silent partial index
that reads as complete is exactly D-136's objection).

**Rollback**: delete the cache file; nothing else depends on it.

**Test mapping**: `tests/test_index.py` — rebuild over a fixture store with two runs
of one source, legacy-root inclusion, staleness detection, and a negative control
asserting no content field can round-trip through `IndexEntry`.

**Machine acceptance**: `pytest -q tests/test_index.py` green; `mfp analyzed` on the
real store lists at least the five existing `逐字稿/` runs via the legacy path.

---

## M4 — `brief` reaches the desktop (rulings R3 + R6)

**Files**: `gui/src/features/pick-extension/ui/ExtensionMenu.tsx`,
`gui/src/features/explain-post/` (new slice), `gui/src/widgets/post-workspace/` (new),
`src/mfp/server/routes_brief.py` (new), `src/mfp/server/app.py`,
`gui/src/shared/api/{client,types}.ts`

**What the door does** — ruling R6, and `INV-P8` is why: the desktop runs no model.

1. Takes a post URL from the header door (not from a queue row — a row hands a
   downloaded folder, which is the one input this verb cannot take; reuse D-137's
   per-instance `unavailable` map for the row case, with the reason shown).
2. Calls `/v1/brief`, then shows the fetched images.
3. Shows a **copyable block**: the analysis run path plus the question to hand an
   agent. This is the tool half of the seam.
4. Offers a paste-back textarea → `/v1/brief:save`, which appends (`INV-B4`,
   append-only, unchanged).

**Routes**: `POST /v1/brief` (fetch + open run), `POST /v1/brief:save` (append).
Placed in their own `routes_brief.py` rather than in `routes_transcript.py`: they
share no engine, no progress stream and no blocking-work reasoning with it.

**The docstring correction that must not be skipped**: `ExtensionMenu`'s header says
extensions are "things that DO something to a video". `逐字稿` already broke that
(it takes local audio) and `brief` breaks it further. Rewrite it to "things that act
on a source the user names" in the same commit that registers `brief` — a
classification whose stated reason contradicts its own registry is how the next
reader gets the tier wrong.

**Error paths**: platform/budget failures reuse `fetch`'s existing codes; a save
against a run that no longer exists → 404 with the path named.

**Rollback**: remove the `EXTENSIONS` entry — the slice becomes unreachable without
breaking anything else. The routes are additive.

**Test mapping**: `gui/src/features/explain-post/*.test.tsx` (door enabled/disabled,
copy block content, paste-back submit), `tests/test_brief_api.py`,
`e2e/explain-post.spec.ts` (one Playwright path: URL → images → save → reopen shows
the appended entry).

**Machine acceptance**: `npm run check` green; Playwright suite green at or above 29.

---

## M5 — Tiering: shrink mfp's agent surface, draw the extraction boundary

**Files**: `skill/SKILL.md`, `src/mfp/cli.py` (`agent-guide`), `docs/agent-surface-*.md`,
`tests/test_layering.py` (new)

- `skill/SKILL.md` splits into `skill/SKILL.md` (**core contract only**: `probe`,
  `fetch`, output layout, error codes, budget, the analysis store, `analyzed`) plus
  `skill/extensions/<name>.md` per extension family. The core file names each
  extension in one line and points at its file; it does not teach it.
- `mfp agent-guide` prints the core file. `--extension <name>` prints one extension
  file. Nothing prints all of them: the 658-line single contract is the symptom this
  milestone exists to remove.
- `skill/extensions/brief.md` is written as the **standalone tool's** contract
  (the product loop: fetch → look → explain → save), so extraction later is a file
  move plus a dependency declaration, not a rewrite. This is the R8 boundary.
  It carries one further section, unbuilt but named: a `promote` mode
  (ruling R10 / D-148) that takes a `raw` run to an `asset`. The section states
  the seam only — that promotion hands off to whichever store already owns the
  destination (`asset-vault`'s modes, a pack's `INTAKE.md`, the concept vault)
  and that mfp records `tier`/`promoted_to` and nothing else. Writing the seam
  now is what keeps the second pass out of mfp when someone builds it.
- `tests/test_layering.py` enforces `INV-P9` by import graph: modules in the core set
  (`naming`, `winpath`, `errors`, `budget`, `redact`, `runs`, `index`, `download`,
  `pipeline`, `policy`, `config`) may not import `brief`, `stack`, `transcript`,
  `correct`, `tidy`, `refine`, `translate`, `translate_doc`, `asr*`. Calibrate by
  adding a forbidden import and observing red.

**Rollback**: documentation and one test; revert is clean.

**Machine acceptance**: `pytest -q tests/test_layering.py` green and demonstrated red
against a planted import; `wc -l skill/SKILL.md` under 250.

---

## 驗收 — 人工驗收清單

**移出本文：`docs/uat-2026-09-01-output-provenance.md`。**

這份 PSM 寫作時列了 11 項；實作過程中新增的自動檢查涵蓋掉其中大半，
所以清單依 `<CLAUDE_HOME>/ops/references/uat.md` §4 Q1 重新推導過一次，
A 剩 5 項、B 剩 4 項。差額不是砍覆蓋率，是那些項目換了執行者——
每一項都在該檔的對照表裡指名它現在由哪個測試判定。

## 降級宣告（budget 不足時的放棄順序）

先放棄 **M5**（分級只是文件與一個 lint，晚一輪不會讓資料出錯）→
再放棄 **M3**（索引是快取，沒有它只是查不到，資料仍然正確）→
再放棄 **M4**（brief 退回 CLI，維持今天的狀態）。
**保證核心 = M1 + M2**：來源分流本身。這兩個不做，其餘每一個都建在錯的地基上。

---

## 決策登記與開放問題

| # | 項目 | 狀態 |
|---|---|---|
| 1 | R8 的解讀與隔離點（`brief-save` 單一 verb 翻面） | PIM §3.2，**已聲明，待實作時若不符再翻** |
| 2 | PIM V-2：被分析過的貼文要不要能「升格」進下載樹 | **本輪不做，不預留格式** |
| 3 | E 類 `_models/` 的分流 | 延後（junction hazard 另案） |
| 4 | 獨立 brief 工具的落地位置 | 待裁決；M5 只做到「可被抽出」 |
| 5 | `reference store` 內容的形狀 | 未設計；本輪只搬層不改格式 |

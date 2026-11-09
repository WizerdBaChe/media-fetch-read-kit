# media-fetch-pipeline

A local CLI (`mfp`) that reads a public post and saves its media, plus an
Electron + React GUI over the same core. Single machine, single user, no
login, no remote.

It does **not** turn speech into text. The transcript family (`transcript`,
`translate`, `translate-doc`, `correct`, `tidy`, `asr-*`, glossary, the GUI's
逐字稿 and 文件翻譯 workspaces) was removed on 2026-09-16 (D-162); the last
tree that had it is tag `pre-transcript-removal-2026-09-16`. The invariants
that existed only for that family went with it and live on in
`references/media-fetch-pipeline-decisions.md`.

## Operating level

`ops-relaxation: L1` (core relaxed) — standing ruling for an Opus-tier main
loop, recorded here 2026-08-25 so the gate stops asking. A cheap/mid-tier
main loop still runs L0.

## Read these before designing or changing anything non-trivial

Three files carry everything a session needs that the code does not say. They
are the project's memory; this file is only the index.

| File | What it holds |
|---|---|
| `references/media-fetch-pipeline-context.md` | Domain glossary. One definition per term, used verbatim in `docs/` and in code |
| `references/media-fetch-pipeline-decisions.md` | `D-nn` decisions and `P-nn` pitfalls, with the reasoning behind each. Newest last; read the tail first |
| `references/media-fetch-pipeline-phase-log.md` | Phase checkpoints, newest last. Open questions live at the end of each |

## Invariants that keep getting rediscovered the hard way

These are properties of the assets, not reminders about a workflow.

- **`stdout` is the machine's, `stderr` is the human's.** Every progress bar,
  warning and human-readable line goes to stderr. A parser that reads both
  succeeds on the wrong thing.
- **This tool never logs in** (D-2). No credentials are carried, stored, or
  requested — anywhere, for any platform. `Cookie` is excluded from the
  headers a `Variant` may carry for this reason.
- **`mfp` runs ENGINES and never a JUDGEMENT model** (D-88, restated by
  D-149). yt-dlp and ffmpeg run here, and both turn bytes into other bytes in
  a way that can be checked against the input. What never runs here is
  anything asked what something MEANS — no LLM, no vision call, no API key,
  no provider interface. Use this criterion to place a new verb: if the step
  returns an opinion, it belongs outside. (Speech recognition and translation
  were engines by this criterion and were removed for scope, not for
  crossing it — D-162.)
- **A probe costs rate budget; a transfer does not** (D-34). The governor
  applies to page endpoints only, never to CDN media. Wiring download
  concurrency to the rate limiter destroys throughput for no safety gain.
- **Which yt-dlp runs is `mfp.toolchain`'s answer, and it names the winner**
  (D-151). Resolution is configured → managed → PATH, so a bare `"ffmpeg"`
  in a command line is not a promise about PATH; `mediatool.run_tool`
  resolves it. Never re-derive that with `shutil.which` at a call site —
  `stack.py` did, in eight places, and ignored `binaries.ffmpeg` for a year
  because of it. Any status this product shows about an external program
  must carry the SOURCE: three copies can be present and one runs, so
  「已安裝」 alone cannot answer 「我更新了，為什麼還是舊版」.
- **The only place that fetches an executable and then runs it verifies it
  first** (D-151). Every redirect hop is checked against the host allowlist
  before the request leaves; every payload is compared against a digest the
  publisher published separately; a mismatch is deleted, never installed;
  and an install that cannot report a version is a FAILURE, because
  Defender quarantining the file otherwise turns the panel green about
  something already gone. `_place_zip` never calls `ZipFile.extract` —
  every destination is our directory plus a name from the spec.
- **A staleness check may not rest on a clock that ticks slower than the
  thing it watches** (P-73). Windows updates file times on the ~15.6 ms
  system tick, so "is anything NEWER than the cache" ties for anything
  written in the same tick — and ties silently, which is how a run that
  exists on disk stayed invisible to `mfp analyzed` for two days. The index
  cache carries a `fingerprint` instead: folder name, mtime and size of
  every marker, hashed. Two properties to keep, because both were violated
  at once: identity must be IN the comparison so a new item is seen whatever
  the clock says, and the check must see SUBTRACTION — "is anything newer"
  is blind to a deletion by construction.
- **A server response is shape-checked, never trusted for type-checking**
  (P-72, and the 2026-08-30 `AsrReadiness` case before it). An older
  sidecar answers `{}`, `undefined` is not `null`, and one `.includes` on
  it unmounts the whole window — that has now happened twice, the second
  time in a store written the same afternoon the first was being cited.
  A missing list is an ERROR, not an empty one: 「沒有缺任何程式」 and
  「問不到」 are different answers.
- **A hand-mirrored enum needs a gate wherever it is RENDERED, not only
  where it is typed** (P-74). `gui/src/shared/api/types.ts` is written by
  hand against the Python models on purpose and names the cost itself — a
  rename becomes a runtime `undefined`, not a compile error. That is a fine
  trade for a surface nobody touches, and it is the third most-changed file
  under `src/` + `gui/src/` + `electron/` since 2026-08-01 (30, behind
  `cli.py` at 50 and `theme.css` at 31). `ToolStatus.source` has four values;
  the GUI's switch knew three, and its `default:` rendered Chrome as
  「已安裝」 — the one sentence D-151 says a tool status may never be on its
  own. The TypeScript union was correct
  the whole time, because no type checker can see that a `default:` branch
  is a missing case. `tests/unit/test_wire_enums.py` reads the renderer's
  own source from Python for `TaskState`, `Platform` and `ToolStatus.source`.
- **Media is not identity, and "no media" is not a diagnosis** (P-88). The
  extractor anchored on the first node that had pictures, so "which post is
  this" was answered by "which one has media". Two failures fell out of the
  one conflation: a text-only Threads post came back as
  `upstream_structure_change` — exit 5, *needs a code fix* — for having
  nothing to download, and on a page that renders other people's posts as
  recommendations, `fetch` downloaded a STRANGER's video, filed it under the
  right author's name, and reported success. The committed fixture was that
  second case and its `meta.json` recorded the wrong answer as the
  expectation. Identity now comes from `<link rel="canonical">`, which is
  present on 4/4 real captures, never yields a media URL, and is what
  resolves a share code. A media node that names a DIFFERENT post is pruned,
  subtree and all — filtering the container alone leaves its unlabelled
  children reachable. And zero media is classified, not guessed: the
  candidate LIST (`{"candidates": []}` is a text post; a non-empty list that
  yields nothing is TRAP-4) separates `no_media_in_post` from a real
  structure change. All three, or none — the strategy chain's terminus was a
  fallthrough that reissued every failure as exit 5, so fixing the
  classifier alone would have changed nothing anyone could see.
- **A redacted fixture must keep every RELATION the extractor reads, and a
  check that runs once at write time is a signature, not a gate** (P-89,
  P-90). Two instances found the same week, both in `redact.py`, both
  invisible to a green suite. Every handle used to collapse onto one string,
  so "this reply's author IS the post's author" became true of everyone on
  the page and the committed `DemoShrA03` reported a **29**-post author
  chain where the raw page has 4 — a false positive, which is worse than the
  absence this project already warns redacted fixtures for (P-76). Identity
  is now kept as a relation and destroyed as a value: `[user-N]` per distinct
  handle, ordinal rather than a digest (a handle is a permanent public
  identifier, so a digest of one is confirmable by anyone holding a guess),
  bracketed because `user_1` is an account somebody may own, and substituted
  longest-first because `bob` is a prefix of `bobby`. Separately, `stp` was
  blanked to `x` — harmless on the day it was written, and later the only
  thing on that page that could tell a crop from a rendition, so the carousel
  fixture spent months reporting 13 variants per item for a page that yields
  6. `verify_redaction` could not catch it: it runs at CAPTURE time and
  nothing re-ran it. What compares the two copies AFTER the extractor moves
  is `test_a_committed_fixture_extracts_what_its_raw_page_extracts`, which
  skips without `tests/fixtures/_raw/` — it can only run on the machine that
  builds fixtures, which is the only machine where it means anything.
- **An error message may not name a cause the program did not determine**
  (D-155). `upstream_structure_change` was the `else` branch of a two-way
  switch, so 「頁面結構改變，無法解析」 — exit 5, which the agent surface
  documents as "needs a code fix" — was what a reader got for a rate limit,
  a DNS failure and a platform outage alike. A user changed how they copy
  Bilibili links to dodge a 412 that had nothing to do with the URL, because
  the message told them the URL was the problem. Third instance of P-74's
  shape. Classify on STRUCTURE, never prose: the forwarded HTTP status and
  the exception's name survive localisation, and the OS's own words do not
  (P-77 — Windows returns 「無法連線，因為目標電腦拒絕連線。」, so a table
  of English phrases matches nothing and passes review anyway).
- **A destructive path must have been RUN once, on purpose** (P-78).
  `publish-mirror.ps1` clears the target but keeps `.git`, and says at length
  why — an earlier version orphaned the clone the release points into. Ninety
  lines down, its REFUSAL branch deleted the target with no such exclusion, so
  the first publish that gate ever blocked would have destroyed the mirror's
  history. It had never refused, so that branch had never executed. A gate
  that always passes is a gate whose failure path is untested. And when you
  calibrate one: plant the needle where a real defect would ENTER, upstream of
  everything the instrument does — the first attempt planted it in the tree
  the script regenerates, so it was deleted before the gate looked, and the
  pass meant nothing.
- **A mechanism with a test and no producer is not shipped** (D-155).
  `Budget.report_block` was written for PSM §7, documented and unit-tested,
  and had zero callers in `src/` for the life of the product — so
  `cooldownOnBlockMs` never once elapsed, and a platform that had just
  refused us kept being polled at the ordinary pace. Blocks are reported at
  ONE choke point (`pipeline._stopper_reported`), not per adapter. When a
  fake in a test lacks a method the real class has, ask whether the fake is
  wrong or the production path never called it.
- **A gate may only rule on what it can observe, and only about the artifact
  that ships** (P-38, P-66). Before asking "did it pass", ask whether the check
  can see the property at all — and whether the thing it is pointed at is the
  thing people run. The geometry suite measured a browser, where the widest
  cell in the queue is 25px narrower than the Electron one, so 移除 hung
  outside the window through a round of tests written about exactly that. Five
  Phase S findings and both Phase R defects were this one shape.
- **A reader sees glyphs, not rectangles — and coverage has two axes.** The
  geometry gate measured `Range.getClientRects()`, which for a cell of
  controls returns their BORDER BOXES, so 「操作」 sitting 11px left of its
  buttons passed for a year: the offending button is a GHOST and paints no
  box. Same shape, same afternoon: an overlay 81px wide in a 1280px window
  passed a "does it cover the surface" assertion that only compared top and
  bottom. Measure the ink, and measure both directions.
- **A green suite is a statement about the inputs someone thought of** (P-42).
  Phase U's four review rounds found seven real defects against a suite that
  could not see a single one of them — because no test used a post id with an
  underscore, a `--post` directory with no manifest, or a real `run_fetch`.
  When reviewing, hunt for MISSING INPUT SHAPES before hunting for wrong logic.
- **A fix is a new surface.** Three Phase U defects existed only because an
  earlier repair opened them: the resume key needed `stp` only once `--policy`
  worked, the stray video download only mattered once something disclaimed
  video. Give a repair the same suspicion the original code got. **And the
  inverse, which is nastier** (P-76): a broken fixture does not merely fail to
  catch defects, it CONCEALS them. `test_worker_lanes.py` built an invalid
  `FetchResult`, so every transfer died before reaching the persist path — and
  the queue-file race two threads had there could not occur, so nothing ever
  raised. Repairing the fixture is what made it fail 3 runs in 10. A suite
  that goes green when a fixture is wrong was measuring the wrong thing.
- **Measurements run against `tests/fixtures/_raw/`, never the committed
  fixtures.** Redaction strips candidates to `url` and rewrites the query, so
  a measurement against the committed copy reports absence that is the
  instrument's, not the platform's (`docs/spike-05-image-ladder.md`).
- **A silent overwrite is worse than an error.** The path ladder raises
  `PathTooLong` rather than truncating; the rung suffix exists so a re-fetch
  at another quality cannot replace the earlier file; `runs.open_run` only
  ever CREATES, so a second analysis of the same post cannot land on output
  the user may already have edited by hand.
- **The create-only rule is about FILES, not just folders** (P-62). It was
  written one layer above the thing it protects, and every analysis verb
  silently replaced its own previous output inside a run folder — a
  hand-edited `.tidy.srt` measurably gone after a second `--apply`. Analysis
  outputs go through `runs.place_set`, which takes the whole SET of names and
  gives them ONE serial: a record filed under a different serial than the
  file it describes is worse than the overwrite it was avoiding.
- **`.part` files are ours; finished output files are the user's.** Removing a
  task record deletes its `.part` and never a finished file without an
  explicit opt-in.

## Verify

```
.venv/Scripts/python.exe -m pytest -q     # 2115 passed, 3 skipped @ 2026-09-16
cd gui && npm run check                   # lint + tsc --noEmit + vitest (490)
cd gui && npm run test:geometry           # Playwright (49); jsdom has no layout engine
cd electron && npm run check              # tsc + vitest (35)
```

Playwright is a second RUNNER rather than a second unit suite, and it is not
in the default `pytest -q` (D-84), because jsdom has no layout engine. Every
assertion in it is relative; an absolute pixel expectation teaches people to
update the number instead of reading the failure. Six specs: `queue-geometry`,
`design-system`, `settings-mode`, `navigation`, `explain-post` and
`first-run`. The last is the one a reader is likeliest to mis-scope: it
renders the machine that has NOTHING installed — the state every new user is
in and the one no other layer has ever drawn. Its guide sweep is driven off
the `EXTENSIONS` registry, so a new tool is covered the day it is registered
rather than the day someone remembers.

## Publish

```
powershell -File scripts\build-all.ps1
```

**A verified feature that is not in `release/` is not delivered** (D-100).
Every feature that is finished and verified is rebuilt before the round
closes — green tests describe the source tree, and `release/windows/` is the
only thing anyone can actually run. `build-all.ps1` stamps
`release/windows/BUILD.json` with the commit it built, so "is the release
current" is `git log <that commit>..HEAD --oneline` rather than a guess from
file dates. Nothing fails when the stamp is behind HEAD; during development
it always is.

### Order of a release (private first, public last)

1. Merge to `main`, run `build-all.ps1`, confirm `BUILD.json` names the commit.
2. Push `main` to `origin` (the PRIVATE repo, `media-fetch-pipeline-private`).
3. Only then regenerate the public mirror with `scripts\publish-mirror.ps1`
   (it exports `main`, so the private `main` must be final first) and push the
   sibling `media-fetch-pipeline-public` tree. Pushing public is outward-facing
   and asks every time; it is never implied by pushing private.

No script enforces this order; it was convention until 2026-10-14.

**The public mirror is regenerated and pushed only when the user names it**
(user ruling 2026-10-21, D-165). A finished release, a green gate or a pushed
private `main` is not that instruction, and "the mirror is behind" is not a
reason to offer it. `publish-mirror.ps1` stays, gate and all: it is how the
mirror is produced the day the user does name it.

## The post-brief kit

`kits/post-brief/` is a guided kit (human entry `00_先讀我.md`, agent entry
`START-HERE.md`, `SKILL.md`, `pb.py`, `回報表.md`, `kit.json`) and it is its own
home: no copy elsewhere is its source (D-165). It calls the `mfp` executable
and is imported by nothing under `src/`, so `INV-P9` and D-146's direction
hold. Its version is `kit.json` / `KIT_VERSION`, independent of the program's.
`tests/unit/test_post_brief_kit.py` checks the file set, both version numbers,
and that no kit file carries a path or name only this machine can read.

**This kit leads; the builder machine's installed skill follows** (user ruling
2026-10-29). `<CLAUDE_HOME>/skills/post-brief/` is the kit's `SKILL.md` and `pb.py`
synced after confirmation, plus one marked local-only section; nothing is
changed there first. A commit touching `kits/post-brief/` owes a write-back:
`<CLAUDE_HOME>/tools/lab-skill-sync` (pair `post-brief`) turns it into a
system-hmi warn until the skill is synced and its `lab-sync:` marker moved
(`python -X utf8 tools/lab-skill-sync/sync.py mark post-brief` from `~/.claude`).

It ships as a release asset too (D-166): `scripts/build_ai_kit.py` (build-all
stage 3b) writes `media-fetch-pipeline-<version>-ai-kit.zip` = the kit files +
the SETUP exe + `SHA256SUMS`, all at the zip root, so `START-HERE.md` is one
file in both places. The setup, never the portable: the portable shell has no
stable `mfp.exe`. A release with the kit is three assets, not two.

**The explaining rules live once, in `kits/post-brief/SKILL.md`.** The GUI
hand-off text and `skill/extensions/brief.md` carry a pointer to it, never a
copy of its rules.

## Windows notes

- Write file content with the Write/Edit tools, not heredocs or `>>` — Write
  emits LF, appends onto a CRLF file produce a mixed file, and `Out-File`
  prepends a BOM. Endings are pinned by the committed `.gitattributes`.
- Pass a commit message to git with `-F <file>`, never inline: PowerShell 5.1's
  native-argument encoder does not escape `"` or `[`, and the truncation is
  silent.

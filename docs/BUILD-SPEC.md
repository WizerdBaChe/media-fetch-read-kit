# BUILD SPEC - media-fetch-read-kit: a public-post media fetcher with a contact-sheet reader for AI

Audience: an agent (or a human) that will rebuild, adapt or verify this program. Machine-read: English.
Origin: the author's private repository, branch `main`, commit `18b34c4586eb0c7592b96354df97c326938013a4`
(2026-12-22), program version 2.5.0. The Release installers are built from the same commit, without the declared
edits of section 9.
This pack: tag `v2.5.1`, a documentation revision over program 2.5.0. Minor and major follow the program (from 2.4.0 on
they are equal); a patch may be a packaging revision. 2.3.1 was prepared and never published; its fixes are here. Earlier
versions (2.0.1 to 2.1.0) were published in the older repository `WizerdBaChe/media-fetch-pipeline`; this
repository starts a new history at 2.2.0.

## 0. What it is, in one paragraph

`mfp` is a single-machine, single-user Windows CLI plus an Electron + React desktop app over the same Python
core. It reads a PUBLIC post (Instagram, Threads, YouTube, X, Bilibili, most other yt-dlp hosts) and saves its
media. It never logs in. Its analysis side prepares material for a CALLER that can see: `mfp sheet` lays a
video out as one numbered contact sheet; `mfp brief` / `brief-save` / `analyzed` and the kit
`kits/post-brief/` organise "look, explain, file it, do not redo it". `mfp` runs engines (yt-dlp, ffmpeg)
and never a judgement model.

## 1. Components and who calls whom

| Component | Path (under `reference-impl/`) | Calls | Called by |
|---|---|---|---|
| Core (probe, download, naming, policy, budget, index, runs) | `src/mfp/{pipeline,download,naming,policy,budget,index,caselib,runs,inputs,config,models,errors,logs,redact,winpath,toolchain}.py` | adapters, yt-dlp, ffmpeg | CLI, server |
| Platform adapters | `src/mfp/adapters/` | page endpoints through `httpx`, a real Chrome (no login) for Instagram, Threads and X posts without a video | core |
| Extensions (analysis side) | `src/mfp/{sheet,stack,brief,captions,cues,agent,doctor,capture,sidecar}.py` | core, ffmpeg (sheet, stack) | CLI, server |
| CLI | `src/mfp/cli.py` (14 verbs) | everything | the user, an agent |
| Local API | `src/mfp/serve.py`, `src/mfp/server/` | core, extensions | the GUI |
| GUI | `gui/` (React 19, zustand, vite, feature-sliced layers) | the local API over loopback | Electron shell, browser |
| Desktop shell | `electron/` | spawns the PyInstaller sidecar of `mfp serve` | the user |
| Guided kit | `kits/post-brief/` | the `mfp` executable | an AI assistant |
| Agent contract | `skill/SKILL.md`, `skill/extensions/` | n/a (text) | `mfp agent-guide`, `mfp agent-register` |
| Build scripts | `scripts/` | npm, PyInstaller, electron-builder | the builder |

Direction rule (enforced by `tests/unit/test_layering.py`): an extension may use core; core never names an
extension. The 14 verbs are `doctor, tools, capture, serve, probe, fetch, stack, sheet, brief, brief-save,
agent-guide, agent-register, analyzed, install-path`.

## 2. Process contract (normative; source: `skill/SKILL.md`, `CLAUDE.md`)

- `stdout` is for machines and `stderr` for humans. Every progress line, warning and prose goes to stderr; with
  `--json`, stdout carries exactly one JSON document.
- The tool never logs in (D-2): no credential is carried, stored or requested; `Cookie` is excluded from the
  headers a variant may carry. A profile, feed or Stories URL is refused with exit 3.
- The tool runs ENGINES, never a JUDGEMENT model (D-88, D-149): no LLM, no vision call, no API key, no provider
  interface. A new verb is placed by this test: if the step returns an opinion, it belongs outside.
- Which yt-dlp/ffmpeg runs is `mfp.toolchain`'s answer: configured, then managed (`%APPDATA%/media-fetch-pipeline/tools`),
  then PATH (D-151). A bare `"ffmpeg"` in a command line is not a promise about PATH; use `mediatool.run_tool`.
- The only code that fetches an executable and then runs it compares the payload with a digest the publisher
  published, and deletes it on a mismatch (`src/mfp/toolchain.py`).
- Outputs the analysis side writes are create-only (P-62): an existing file a person may have annotated is never
  replaced.
- An item that is not the post's own carries `origin` (`relation`: `quoted`, `linked` or `reused`; `url`; `author`), and
  `null` means the post's own (P-102, D-171). It is fetched all the same; every surface that shows the file shows the
  origin, because the file name does not. For an X video the evidence is X's own answer, which yt-dlp saves with
  `--write-pages` (`src/mfp/adapters/x_response.py`); without it the item comes with a note that nobody checked.
- The server binds loopback only and refuses cross-site requests (O-3): a non-loopback `--host` is an error.
- Exit codes, flags and the machine-readable shapes are in `skill/SKILL.md`; do not restate them from memory.

## 3. `mfp sheet` contract (normative; source: `src/mfp/sheet.py`, D-167)

Input: a local video, optionally a caption file (`.srt`/`.vtt`). Output: one PNG per sheet and a Markdown manifest
of the same stem (`--json` adds a machine-readable result with `cells`, `cuts`, `cutTimes`, `manifest`, `images`).

1. Scan the window once for scene-change scores (HSV mean difference), cached in `.<stem>.scan.json` so a re-run
   or a `--text-only` page costs nothing.
2. Cut threshold follows the material's own rate with a floor (`CUT_SCORE_FLOOR`), never a fixed multiple of the
   p95; cuts closer than `effective_min_gap` collapse into one event.
3. Cell count is `auto_cell_count(cuts, duration)` clamped to `[CELLS_MIN, CELLS_MAX]` = 6..16; `--cells` overrides.
4. Cell edges come from the integral of a weight curve (`1 + relative cut rate + relative speech rate`, bins of
   `DENSITY_BIN`), so cells crowd where cutting or speaking is dense and every cut lands on a cell edge.
5. Each cell shows the sharpest of three candidate frames (`sharpness`), a big burned-in number, its time range;
   an audio-level strip with cut ticks runs under the grid.
6. Caption cues attach to the cells they overlap by time; text is capped per cell by `--detail` (`TEXT_CAP`: 60 /
   120 / 400 characters, cut at a sentence end); rolling-caption duplicates and hallucinated cues are dropped.
7. Without `--subs` the manifest says `speech NOT covered`. The module does no OCR and no speech recognition and
   reads only local files; burned-in subtitles are not read (use `mfp stack --roi`).
8. `--from/--to`, `--sheets`, `--cell-range A:B` with `--text-only` let a caller look closer or page a long
   film's words.

## 4. Analysis files contract (source: `src/mfp/brief.py`, `skill/extensions/brief.md`)

`mfp brief <url>` fetches pictures and prints where the explanation file belongs; `mfp brief-save` appends a body
(`--body-file`) to the post's analysis file; `mfp analyzed` answers whether and where, never what was said;
`mfp analyzed --cases` (D-169, `src/mfp/caselib.py`) also looks the URL up, normalised, in the case libraries named by the config field `caseLibraries`
or `--case-root`, and refuses with exit 2 when none is configured. Config caution: a build older than that field
resets the whole config file (the model forbids unknown keys). The
kit `kits/post-brief/` (`kit.json`) lists its own files; its entry for a human is `00_先讀我.md`, for an agent
`START-HERE.md`; `pb.py` is the only executable and calls the `mfp` executable.

## 5. Gate design (applies to every gate in this pack)

- A gate rules only on what it can determine; anything else is declined and reported, not vetoed.
- The two-sided controls (K1b, K2c, K2d, K3b, K4) print the asserted value for the shipped input AND for a defective
  one; a control whose mutant does not move the value is a defect of the control. The others print one value.
- The layering test carries its own positive control (`test_the_gate_can_see_a_violation`).
- Persisted artifacts a gate may reject are written before the gate runs.

## 6. Build order that worked

1. Models, errors and the policy/budget core with exhaustive tests on the state machine (`queue.py`, rung 1).
2. One adapter at a time, each against captured pages (those fixtures are NOT shipped; see section 9).
3. Download + naming + index; then the CLI verbs; then the local API (loopback guard first).
4. The GUI over the API, feature-sliced, with lint-enforced layer boundaries (`eslint-plugin-boundaries`).
5. The Electron shell and the PyInstaller sidecar (`scripts/build-all.ps1`: renderer, sidecar, shell, ai-kit).
6. The analysis side: `stack`, then `brief`, then `sheet` (D-167), then the kit and the agent contract.

## 7. Acceptance (`verify/run_controls.py <new-empty-dir>`; K1b, K2c, K2d, K3b, K4 print both asserted values; K1a, K2 precondition, K2e, K5 print one)

| Control | What it asserts | Two-sided pair printed |
|---|---|---|
| K1a | the shipped pytest suite passes in a scratch copy | passed / failed / errors / skipped counts |
| K1b | the layering test fails when core imports an extension | shipped `failed=0` vs mutant (`import mfp.sheet` in `download.py`) `failed=1` |
| K2a | `mfp sheet` finds the 7 known cuts of an 8-colour clip (2 s each) | `cutTimes` rounded `[2, 4, ..., 14]` |
| K2b | a static 12 s clip has no cuts | `cuts = 0` |
| K2c | caption lines attach only when given | lines present with `--subs`, absent without, `speech NOT covered` flagged |
| K2d | the positive control is live | shipped `cuts = 7` vs mutant (`CUT_SCORE_FLOOR = 250`) `cuts = 0` |
| K2e | the sheet image is written | file size in bytes |
| K3a/K3b | `kit.json` "files" equals the files on disk | declared 7 / actual 7 vs a stray file: actual 8 |
| K4 | no model SDK is imported by `src/` | 0 hits in the program vs 1 for a planted `import anthropic` |
| K5 (optional `--node`) | `npm ci` + `npm run check` pass in `gui/` and `electron/` | vitest pass counts |

The controls copy `reference-impl/` into the scratch folder, run `git init` and `git add` THERE (three hygiene
tests read `git ls-files`), and never touch the repository. Pass criteria: every line `PASS`, last line
`SUMMARY: 11/11 controls pass` (13/13 with `--node`).

## 8. Adapt to your environment (re-check before trusting)

- Python 3.12+; packages from `verify/requirements.txt` (`pyproject.toml` is the declared source). ffmpeg and
  ffprobe on PATH, or `mfp tools --install ffmpeg`. Tested on Windows 11; the code resolves `%APPDATA%` paths
  and PyInstaller artifacts for Windows only.
- The default output root is `D:/output/MediaGrabbed` (`src/mfp/config.py`); set `outputRoot` in the config or
  pass `--out` for another drive.
- Instagram, Threads, and X posts without a video (pictures or text) need a Chrome install for the public-page read;
  X videos, YouTube and Bilibili do not.
- yt-dlp is held to the floor in `deps.lock.json` (`minVersion`); below it, YouTube is refused up front.
- To publish a build of your own: `electron/package.json` `appId`, the icon (`scripts/generate-icon.ps1`), the
  update channel (none ships), and your own code-signing, which this pack does not provide.
- Node (tested with v24.22.1; no older version was tried) builds `gui/` and `electron/`. Dependencies are in `gui/package-lock.json` and
  `electron/package-lock.json`; licences in `THIRD_PARTY_NOTICES.md`.

## 9. Declared edits relative to the origin (everything else is byte-identical)

Of the 318 files under `reference-impl/`, 263 are byte-identical to the origin at the commit above and 55 differ
(compared with line endings normalised; of the files added since v2.4.0 three differ, only by the
invented ids of item 1: `gui/src/shared/lib/origin.test.ts`, `tests/unit/test_origin_reporting.py`, `tests/unit/test_x_response.py`).
The differences are produced by `_control/media-fetch-read-kit/refresh.py` (kept outside this repository) and are
only these kinds; the original strings are not reproduced here.

1. **Third-party identity neutralised (362 replacements over 81 distinct strings, spread over the test files,
   design records, `references/`, a few GUI and source files):** real account handles, post short-codes, post ids and display names that the origin's tests and
   notes used as examples are replaced by neutral tokens of the same shape (for example `demo_account`,
   `ABCDEFGHIJK`-style codes, snowflake-shaped ids chosen so the tests that derive times from ids still pass). Three ids the
   origin's ownership tests had already invented are replaced as well, because they were near real ones. The set also covers a
   Bilibili uploader name, numeric ids, a video title, description and tag names and a short-link code (all
   replaced by placeholder words), third-party GitHub owner/repo pairs cited as examples in one test, a display name,
   and one product phrase from a test sentence, a bare Bilibili video id, a public pull-request author's handle and
   fork (replaced by a role word), and tracking-parameter values in example links. The maintainer's screen
   additionally fails on any bare post-code-shaped token in backticks, and on any bare Bilibili video id, that is not
   a neutral `Demo` token. **Kept on purpose:** names of other people's public projects cited as prior art in a design
   note (for example OCR and subtitle-extraction repositories in the stack concept note), and the author's own private
   tool and project names in design records; they identify no person's account and are the "keep tool names" class.
2. **Private locations neutralised in design records, `CLAUDE.md` and `AGENTS.md`:** workspace paths become
   `<WORKSPACE>/`, the author's Claude config folder becomes `<CLAUDE_HOME>/`, and the origin's installer
   application ID in one design note becomes the neutral one below.
3. **`electron/package.json`:** `appId` becomes `io.github.wizerdbache.mediafetchpipeline` (1 edit). The Release
   installers were built from the origin and carry the origin's ID.
4. **`LICENSE`:** the copyright holder line is the author's public account name (1 edit).
5. **Real-fixture tests made skippable (4 edits):** `tests/unit/test_adapter_instagram.py` (2 classes) and
   `tests/unit/test_ytdlp.py` (2 fixtures) skip when the captured third-party page or format list is absent. They
   are not shipped; the suite prints the skip count (40; twelve of them read a real X page or a real answer of X, which the origin itself keeps out
   of its repository and skip by their own mark).
6. **`tests/unit/test_post_brief_kit.py` (3 edits):** the personal-data regular expression and its needles no
   longer name the author's machine-specific strings; the check keeps the same structure.
7. **`electron/package-lock.json` (1 edit):** a third-party maintainer's contact line inside an upstream licence
   text is removed.
8. **`tests/unit/test_caselib.py` (1 edit, plus the identity set above):** one example string in a "not a web
   URL" test that named a private work folder is replaced by a neutral folder path; the test's assertion is unchanged.
   In the same tests a third-party repository's owner handle (and two post ids) are neutralised through the
   identity set of item 1; the repository NAME itself is kept on purpose (the "keep names of public projects"
   class), so the examples still read as a repository.
9. **`references/media-fetch-pipeline-decisions.md` (4 edits):** the author's local install folder in two
   places becomes a placeholder, and one sentence now says the build it calls "installed" is the author's own
   rebuild, not the Release asset (wording only).
10. **Files not copied:** captured real-post fixtures (`tests/fixtures/ytdlp/*`, `tests/unit/test_real_fixtures.py`),
   `node_modules`, build output, `release/` binaries, virtual environments, session records. `verify/unshipped_paths.txt`
   lists every unshipped path the shipped text cites.

The refresh script also runs a names screen (private locations, home-user names, session ids, exchange folders,
vault names, third-party identity patterns, platform-URL ids, the excluded organisation names read from the
owner's private names list) with planted positives for every kind, and stops on any hit.

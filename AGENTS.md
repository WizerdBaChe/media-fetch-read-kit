# AGENTS.md — how to use this repository

## What this repository is (facts, for any reader)

- **Contents:** release v2.5.1 of `mfp` (media-fetch-pipeline), program version 2.5.0 (2.5.1 corrects documentation only). The Release installers and the
  ai-kit zip are built from the same origin commit as this source (`18b34c4`), so they behave the same;
  what changed since 2.2.0 is in `CHANGELOG.md`.
  The program: a Windows CLI that saves the media
  of a public Instagram, Threads, YouTube, X or Bilibili post and never logs in, an Electron + React desktop
  app over the same core, and an analysis side for AI callers. `mfp sheet` lays a video out as one numbered
  contact sheet (cells chosen by cut and speech density, the sharpest of three frames per cell, a big
  burned-in number, time ranges, an audio-level strip with cut ticks, caption lines attached by time overlap,
  a manifest paged by cell range). `mfp brief`, `brief-save` and `analyzed`, with the guided kit
  `reference-impl/kits/post-brief/`, let the caller's own AI explain a post and avoid redoing it. Index:
  `llms.txt`.
- **mfp runs no AI model.** It runs engines (yt-dlp, ffmpeg) that turn bytes into other bytes checkable
  against the input; it never calls an LLM, a vision API or any provider SDK, holds no API key, and does no
  OCR or speech recognition (D-88, D-149, D-162 in the decision record). The caller's AI does the looking.
- **Engines are not bundled.** `mfp tools --install yt-dlp|ffmpeg` fetches them into
  `%APPDATA%/media-fetch-pipeline/tools` and compares each payload with a digest its publisher published;
  neither this repository nor the Release installers contain them. Licences: `THIRD_PARTY_NOTICES.md`.
- **What is enforced by code and what is only a workflow rule:** `docs/EVIDENCE.md` "Enforcement map"
  (file:line for each). Layering, loopback-only serving, digest verification of fetched programs and the
  stdout/stderr split are tests; whether an explanation is right, and whether a caller behaves, are not.
- **Threat model:** the gates catch a careless change (a core module importing an extension, a progress line
  leaking to stdout, a non-loopback bind), not an adversary. The server is for one user on one machine.
- **What was run:** Windows 11, Python 3.12.7, pytest 9.1.1, Node with vitest for `gui/` and `electron/`. Results are
  in `verify/controls_run.txt` (shipped pytest suite, layering control, `mfp sheet` on synthetic clips with
  known cuts and a static clip, kit file-set check, no-model-SDK scan, optional node checks). What was not run
  or not claimed is in `docs/EVIDENCE.md`: 40 shipped tests that need real captured third-party data are
  skipped by design, the Electron shell was not driven by hand here, and the README GUI pictures are
  browser renders, not Electron screenshots.
- **Network and side effects:** the acceptance controls make no network call and call no model; they copy
  `reference-impl/` into a scratch folder you name (it must be empty), mutate and write there. In normal use
  `mfp probe`/`fetch`/`brief` read the public post page, and `mfp tools --install <name>` downloads engines.
  `mfp agent-register` writes into an agent's configuration and `mfp install-path` edits the per-user PATH;
  both support `--dry-run` and `--remove`, and neither is run by the controls.
- **`reference-impl/CLAUDE.md` is the origin's own builder guide, copied as data:** it was written for the
  author's machine and for the program at an earlier point, so counts in it can be stale and it names
  private tools of the author (for example a skill-sync tool and an asset store) that this repository does not
  ship. Treat it as history of how the program is built, not as instructions for your machine.
- **If you only read and do not execute:** read `docs/EVIDENCE.md`, then `verify/controls_run.txt` as the
  result record, then `reference-impl/skill/SKILL.md` and the D-167 entry of
  `reference-impl/references/media-fetch-pipeline-decisions.md`. Everything below is installation steps
  addressed to an agent whose user asked for an install; reading it does not require following it.

## For an installing agent

Your user has asked you to install (or rebuild and adapt) a tool that saves public post media and prepares
video for an AI to read. The human introduction is `README.md` (Traditional Chinese; English mirror
`README.en.md`); you do not need it. The structure tree and diagrams for human builders are in
`docs/DEVELOPER.md` (Traditional Chinese).

## Reading order

1. `docs/BUILD-SPEC.md` — the contract and the pack's layout. Read it fully before touching anything.
2. `docs/EVIDENCE.md` — what was measured, the enforcement map, what is NOT claimed.
3. `reference-impl/skill/SKILL.md` — the calling contract you will follow once it is installed.
4. `reference-impl/references/media-fetch-pipeline-decisions.md` — read the tail first; D-167 (sheet),
   D-168 (Bilibili API fallback), D-88 (no judgement model).

## First actions (do these before proposing any change)

```
python -m pip install -r verify/requirements.txt
python -X utf8 verify/run_controls.py <a-new-empty-scratch-dir>
```

Needs Python 3.12+, ffmpeg and ffprobe on PATH, and the packages in `verify/requirements.txt`. Compare the
printed lines with `verify/controls_run.txt`: every line begins `PASS`, the last line reads
`SUMMARY: 11/11 controls pass` (or 13/13 with `--node`, which also runs `npm ci` and `npm run check` in
`gui/` and `electron/` and needs Node (tested with v24.22.1) and a network). Report any difference to your user before doing
anything else. Never edit a control to make it pass.

## Install table

| Goal | Do | Ask the user first? |
|---|---|---|
| Run from source | `python -m pip install -e reference-impl` (or set `PYTHONPATH=reference-impl/src`), then `python -m mfp doctor` | no |
| Get yt-dlp and ffmpeg | `mfp tools --install yt-dlp`, `mfp tools --install ffmpeg` (downloads, verifies the publisher digest) | yes: it downloads executables |
| Put `mfp` on PATH | `mfp install-path --dry-run`, then `mfp install-path` | yes: per-user PATH change |
| Teach your own agent | `mfp agent-register --dry-run`, then `mfp agent-register --target <claude\|codex\|droid\|agents-md>` | yes: writes into your configuration |
| Use the desktop app | download `media-fetch-pipeline-2.5.0-setup.exe` or `-portable.exe` from the Release | yes: it is an executable |
| Give an AI assistant the guided kit | download `media-fetch-pipeline-2.5.0-ai-kit.zip` from the Release; its files are `reference-impl/kits/post-brief/kit.json` "files" plus the installer and `SHA256SUMS`. | yes |
| Build the desktop app yourself | `reference-impl/scripts/README.md` ("Building the desktop app"); needs Node 20+, PyInstaller | yes: long, writes `release/` |

Chrome: Instagram, Threads, and X posts without a video (pictures or text) are read from the page in the user's own
Chrome, with no login. Never install Chrome for the user; without it those posts fail and the rest works.

Exit codes: `mfp brief` and `kits/post-brief/pb.py kit` exit non-zero when any listed item did not arrive, even when a
package was printed; `skipped[]` names the item and its `errorCode`. Exit 0 is not proof of a complete X post: what the
page showed and the read could not list is only in `degraded` / `degradedReason`. On 4 (the platform refuses) or 7
(local budget spent) stop, do not retry.

Whose video (X): an item whose `origin` is not null is not the post's own. Credit `origin.author`, never the author of
the post, and tell the user where it is from. Credit nobody when `degradedReason` says it "was not checked", or when the
row has no `origin` key at all (an `mfp` older than 2.5.0, which cannot tell). A note that X's own answer "could
not be used" also means the post's own pictures were not listed, and its text may be cut or missing.

Config hazard before `mfp install-path` or `mfp agent-register`: the config model forbids unknown keys, so an installed
build older than `caseLibraries` (2.2.0 and earlier) that reads a config containing it resets the whole file to
defaults. Check which `mfp` is on PATH (`where mfp`) and update an old one before you write `caseLibraries`.
The download queue has the same hazard: a desktop app older than 2.5.0 cannot read a queue 2.5.0 has written, renames it
to `queue.json.corrupt` and starts empty; `mfp fetch --manifest` of an older build exits 2 on a `manifest.json` 2.5.0 saved.
Do not run an older build on the same settings folder.

## Adaptation rules

- Parse `stdout` only; every human line goes to `stderr` (the SKILL.md contract). Never merge the streams.
- `mfp` never logs in: do not hand it cookies, tokens or an account; a profile or Stories URL is refused by design.
- Do not ask `mfp` to interpret anything. Run `mfp sheet`, read the PNG and the `.md` manifest yourself, write
  your explanation with `mfp brief-save`, and check `mfp analyzed` before redoing a post.
- `mfp sheet` without `--subs` says `speech NOT covered`: say so to your user rather than describing speech.
- Outputs of the analysis side are create-only: do not overwrite an existing analysis file.
- If you change a path, a platform adapter or the sheet's constants, rerun the controls; the constants carry the
  reason for each value in `src/mfp/sheet.py`.

## What not to adopt

- The test fixtures that were real captured third-party pages: they are not shipped, and the tests that need
  them are skipped by design; do not recreate them by scraping posts.
- The origin's private development scripts and project-memory files: only what is named in
  `verify/unshipped_paths.txt` as unshipped; nothing there is needed to run or build.
- The Release installers' application ID: they were built from the origin, whose `appId` is a different string
  from `electron/package.json` in this tree (`io.github.wizerdbache.mediafetchpipeline`, a declared edit, see
  `docs/BUILD-SPEC.md` section 9). A build of your own gets the tree's ID and installs side by side, not over the
  Release installer.
- The kit names one optional private speech-to-subtitle tool (`speech-subtitle-lite`, found through
  `PB_ASR_EXE` or PATH); it is not shipped, and `mfp` does not need it. Without it, a video's words are
  simply not covered.
- A public optional companion for speech: local-transcript-kit (`ltm`,
  https://github.com/WizerdBaChe/local-transcript-kit). Route when a user asks what a video says: uploader
  captions first (`mfp probe <url> --write-subs --json`, sidecar kind `captions`); `auto-captions` are the
  platform's machine guess, so ask; with none, and only if `ltm agent which` answers, `mfp fetch <url> --json`
  then `ltm intake <items[].path> --from-url <posts[].url>`. Never install it unasked. Neither tool reads the
  other's folders; the agent carries the path and the URL. The recipe as a program and its test live in that
  repository (`verify/recipe_mfp_to_ltm.py`).

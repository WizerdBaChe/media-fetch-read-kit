# Changelog

All notable changes to this repository. Major and minor versions follow the program (`mfp`) version; a patch
may be a packaging revision of this repository over the same program version (user ruling 2026-11-22). A new
program capability is a minor even while the origin's version string has not moved (2.3.0, 2026-12-10).
Earlier program versions (2.0.1, 2.0.2, 2.0.3, 2.1.0) were published in the older repository
`WizerdBaChe/media-fetch-pipeline`; this repository starts its own history at 2.2.0.

## [2.5.1] - 2026-12-31

Documentation revision. The program is unchanged: `reference-impl/` is still the cut from origin commit
`18b34c4586eb0c7592b96354df97c326938013a4`, and the Release installers and the ai-kit zip are re-attached unchanged from
2.5.0 (same files and SHA-256).

### Fixed (in this repository)

- README and README.en told the reader to run `mfp tools --install` with no program name; it exits 2 (`expected one
  argument`) and installs nothing. They now give `mfp tools --install yt-dlp` and `mfp tools --install ffmpeg`. The
  passing mentions in AGENTS.md and DEVELOPER name the argument too.

### Added (in this repository)

- README and README.en: what to do when YouTube stops working (stop on exit 4 or 7, update yt-dlp, confirm with
  `mfp doctor`, what to attach to a report).
- EVIDENCE: a manual YouTube check of 2026-12-31 with yt-dlp 2026.12.12.

## [2.5.0] - 2026-12-22

New capability (whose video an X post holds), so a minor. `reference-impl/` is cut from origin commit
`18b34c4586eb0c7592b96354df97c326938013a4`; the Release installers and the ai-kit zip are built from that same commit.

### Added (in the program source)

- `origin` on every item (`fetch` and `probe --json`, the three lists of `brief`, the queue, `_info.txt`, the queue row and
  the explain page of the desktop app): `null` for the post's own, otherwise `relation` (`quoted`: in the post it quotes;
  `linked`: on a page it links to; `reused`: another account's, shown again), `url` and `author` (P-102, D-171). `_info.txt`, the
  command output and the desktop app show the page; the author's name is in the JSON and the kit. It is read
  from X's own answer to yt-dlp, so it costs no extra request and needs no Chrome.
- X posts with a video: every video is listed (only the first was), the pictures beside a video come too, and a long text
  is whole (it stopped at about 280 characters, with nothing saying so).
- `degradedReason` says when X's own answer could not be used: whose video it is "was not checked", pictures beside it are not
  listed, and a long text can be cut short. A linked page's video is still labelled then; the note says the post's own words
  and pictures are missing. The queue row of the desktop app does not show these notes.
- `kits/post-brief/` 1.5.0, object schema 5: `read.videos[].origin` and `read.imageOrigins`. A video's `origin` key is left
  out when `mfp` is too old to say, which is not the same as `null`; `imageOrigins` is then an empty list. New file `REFERENCE.md`: the table of symptoms moved there from
  `SKILL.md`; installing the kit copies three files now (D-172).

### Changed (behaviour a caller can depend on)

- The manifest of an X video post is filed under the post's id (it was the video's id). File names change with it, so a
  post fetched before is saved again under the new name; and `mfp brief --with-video` now finds and reuses a saved X video post.
- A queue that 2.5.0 has written cannot be read by an older build (its models forbid unknown keys): the older build
  renames it to `queue.json.corrupt` and starts empty. `mfp fetch --manifest` of an older build exits 2 on a `manifest.json`
  2.5.0 saved, for the same reason; `brief-save` into such a folder still works. 2.5.0 reads the older files.
- `mfp stack` on a post counts videos only; a picture beside the video is not a second video.

### Fixed (in the program source)

- An X post without a video of its own came back as the video of the quoted post, under the poster's name, or as that of the
  linked page, with that page's author, words and date; nothing said so in either case.

### Not covered

- A repost has not been measured. A post showing another account's video, and a link to a post that only quotes a video,
  are tested on synthetic answers only. The pictures of an ad card are neither saved nor mentioned.

### Changed (in this repository)

- README, README.en, AGENTS.md, llms.txt, BUILD-SPEC, DEVELOPER and EVIDENCE describe the above; the "video only, with no
  note" caveat is gone.

## [2.4.0] - 2026-12-22

New capability (pictures of X posts), so a minor. `reference-impl/` is cut from origin commit
`20cb32f1106d783a377a44fe71324a813597d940`; the Release installers and the ai-kit zip are rebuilt from that same
commit. The program's own version string moves from 2.2.0 to 2.4.0, equal to this repository's from now on.
2.3.1 below was prepared on 2026-12-11 and never published; this release contains it.

### Added (in the program source)

- X posts without a video: `mfp fetch`, `probe` and `brief` read the pictures from the post's own logged-out page (needs
  Chrome, never a login), the author's continuation posts included. Anything the page shows and the answer does
  not hold (a video in a continuation, a picture that did not load, pictures of a quoted post, text still cut off)
  is counted in `degradedReason` (decision record P-101). Not covered: a post mixing a video and pictures is answered
  by yt-dlp, yields the video only, and carries no note.
- Error code `transfer_interrupted`: a download broke off at every source the platform named; the message says at
  which byte.

### Changed (behaviour a caller can depend on)

- `mfp brief` and `kits/post-brief/pb.py kit` exit non-zero when any listed item did not arrive, even when other
  items arrived and a package was printed; `skipped[]` rows carry `errorCode` and `detail` (D-170; kit 1.3.0, object
  schema 4). A script that relied on exit 0 there was being told a failure was a success.
  What an X page read could not list is not an item: exit 0 with the gap in `degradedReason`, or 3 when the post then has
  neither words nor pictures to hand over.
- `mfp fetch` and `mfp probe` open the page when yt-dlp finds no video in an X post, and spend one more unit of the local
  fetch budget on it. Where they exited 3, they now exit 0 with the pictures, 3 when the page holds none, 6 without
  Chrome, 4 when the platform refuses, 7 when the budget is spent, and 5 when the post is not on the page (removed,
  visible only when logged in, or the page has changed).
- `mfp brief` on a post that could not be read at all exits with that failure's own code (3, 4, 5, 6 or 7) instead of
  always 1.
- `pb.py save` clamps `mfp`'s exit 2 and 3 to 1, as `kit` did.

### Fixed (in the program source)

- Bilibili: one of the two servers holding a file can have a hole in its copy, so every retry stopped at the same byte.
  The download now continues on the other server when its address is known (the platform named a backup, or yt-dlp
  handed out the Akamai copy), and only when the size agrees and the answer starts at the byte asked for (P-100).
- A resume answered from another byte than asked for is refused; it could be saved as a whole file before.
- X: after a page change the author's display name was returned as the post's text.
- X: a picture post that links to another site failed with that site's error, because yt-dlp follows the link.
- The setup and diagnostics panels said X never needs Chrome.
- Three docstrings named the real posts they were measured on. Docstrings travel inside the installers, so the ids were
  removed at the origin.

### Changed (in this repository)

- README, README.en, AGENTS.md, llms.txt, BUILD-SPEC, DEVELOPER, EVIDENCE: the "installers are the older 2.2.0 build"
  caveats are gone; the config caution now names only installs of 2.2.0 and earlier.
- `docs/assets/build_assets.py --only gui` waits for the tool check to finish and copies the GUI source on every run; it
  kept photographing the source of its first run. The first-run and diagnostics pictures are retaken.
- `verify/installer_string_scan.txt`: the scan now also opens the program modules compressed inside the executables,
  which the 2.2.0 scan could not see, and searches the third-party identifiers of BUILD-SPEC section 9.

## [2.3.1] - 2026-12-11 (not published)

Fixes only, so a patch. Both program fixes come from an outside cold run on Ubuntu 24.04 (2026-12-11).
`reference-impl/` is cut from origin commit `aa39fb5d` (six commits after the
2.3.0 cut, `42a30cc`). The Release installers are not rebuilt: still the 2.2.0 build of `efb5b16`.

### Fixed (in the program source)

- `src/mfp/doctor.py` imported `winreg` at module level and `cli.py` imports the doctor unconditionally, so on
  Linux or macOS every `mfp` verb failed at import time and the shipped test suite collected 0 tests. The
  registry is now optional: without it the Chrome lookup falls through to the configured path and the install
  paths. Checked with `winreg` made unimportable (`verify/no_winreg_run.txt`): the v2.3.0 tree fails on
  `import mfp.doctor` (child exit 1), this release passes 11/11 controls.
- An `NO_PROXY` entry httpx cannot parse, such as a bracketed IPv6 `[::1]` (common in containers and cloud VMs;
  upstream encode/httpx#2659), made every httpx client fail to build with a bare
  `InvalidURL: Invalid port: ':1]'`. Every httpx client (download, toolchain fetcher, Bilibili API, the
  Instagram CDP helper) is now built by `download.new_http_client`, which reports the offending entries as the
  new error code `proxy_env_invalid` (exit 6), only after asking httpx itself which `NO_PROXY` key fails; a
  harmless entry such as a bare `::1` is never blamed for a broken `HTTP_PROXY`, and a broken `*_PROXY` is named
  on its own, in the spelling the user set (`http_proxy` on a case-sensitive system, since urllib reads the
  lowercase name first) (decision log P-99 and its corrections). The GUI shows it with a hint, not a retry
  button. `tests/unit/test_proxy_env.py` (26 tests) now ships with the reference impl.

### Fixed (in this repository)

- `verify/run_controls.py`: an `mfp` that prints nothing (as on Linux before the fix above) is now a named FAIL
  with its exit code and last stderr line instead of an `IndexError` that ended the run before its SUMMARY;
  K2d also requires the shipped run to find 7 cuts.

## [2.3.0] - 2026-12-10

New capability in the program source, so a minor version: the program's own version string in the origin is
still 2.2.0 (the origin does not bump it between builds), this repository's minor follows the capability.
`reference-impl/` is cut from origin commit `42a30cc4d2a9c37f4ee57b0ef05f9436e1890c39` (seven commits after
the 2.2.1 cut, `d277202`). The Release installers are not rebuilt: they are still the 2.2.0 build of `efb5b16` and contain
neither the 2.2.1 Threads fix nor anything below; running from source has all of it.

### Added (in the program source)

- `mfp analyzed --cases` (D-169): besides mfp's own runs, look a post up in local case libraries
  (`<library>/*/case.json`). The source URL and each `--link` URL are compared on a normalised key (scheme,
  `www.`, trailing slash, tracking parameters are unified; a known platform's post is keyed by its id; a
  GitHub, GitLab or Hugging Face repository is keyed as the repository, so `.git` and `/tree/...` pages match);
  a hit is routing only (library, case id, file, field). New module `src/mfp/caselib.py` and its tests.
- Config field `caseLibraries` (list of folders; empty by default) and `--case-root` to override per call.
  With none configured, `--cases` refuses with exit 2 instead of reporting a miss it never looked for.
- `--json` is unchanged without the new options; with them it is an object `{runs, cases, libraries}`.

### Fixed (in the program source)

- The exit-3 row of `skill/SKILL.md` and the `PostUnavailable` docstring in `src/mfp/errors.py` no longer say
  that only Instagram answers with its own "cannot be shown" page; both name Threads too (P-98), and the
  post-brief kit's failure table gained the `post_unavailable` row.
- Not changed at this origin commit: the Threads error-route pattern (`^Barcelona\w*ErrorRoot\.react$`) is still
  wider than its one measured case (`BarcelonaGeoBlockedErrorRoot`); the origin's own comment states the
  restriction kind is "carried, not read". Listed as an open origin item, not edited here.

### Changed

- `kits/post-brief/SKILL.md`, `skill/extensions/brief.md`: document `--cases` / `--link`, the new `--json` shape
  and a `post_unavailable` row in the failure table; the close-up step gives `--cells` as one integer, not a
  range (the copied command failed before).
- `references/media-fetch-pipeline-decisions.md`: decision D-169 and a hazard note: a config field must only be
  written after a build that knows it is installed, because an older build forbids unknown keys and resets
  the whole config file to defaults.
- `docs/BUILD-SPEC.md` section 9: five new declared edits (one in the case-library tests, four in the decision record: the author's install
  folder becomes a placeholder and the "installed build" is said to be the author's own rebuild, not the Release
  asset) and eight new identity entries, of which six occur in the tree (the run printed 77 distinct strings,
  was 71; 353 replacements, was 333): a repo owner handle in two spellings, post ids.
- `README`, `README.en`, `AGENTS.md`, `docs/DEVELOPER.md`: the Release files are said to be the 2.2.0 build
  (no `--cases`, no v2.2.1 fix) and that the installed program resets a config holding `caseLibraries`; the
  "deliberately not unified" cases of the URL matching are stated; `docs/EVIDENCE.md` gains the evidence-rung row
  for the matching (examples plus enumerated tables, no property test).
- `verify/unshipped_paths.txt`: lists the origin's `docs/evidence/` folder (cited by the decision record).

## [2.2.1] - 2026-11-22

Packaging revision. `reference-impl/` is cut from origin commit `d2772024c1671bbeaa685852af6d6dcf41845a80`
(program version still 2.2.0, four commits after the 2.2.0 build). The Release installers are re-attached
unchanged from 2.2.0 (same files and SHA-256, built from `efb5b16`); they do not contain the fix below.

### Fixed (in the program source)

- Threads' own restricted page ("not available to everyone") is `post_unavailable` (exit 3) instead of
  `upstream_structure_change` (exit 5); the message no longer says "Instagram answered" (decision record P-98).

### Changed

- `skill/SKILL.md`: asked what a video says, the assistant looks for platform captions first and, only when
  `ltm agent which` answers, offers the optional local-transcript-kit; it never installs it unasked.
- README, README.en, AGENTS.md, llms.txt: the optional route to local-transcript-kit and its boundary (separate
  installs, neither reads the other's folders, mfp still does no speech recognition).
- The fourth origin commit touches a maintainer page (`tools/state-model/`) that this repository does not ship.
- The origin pinned line endings per consuming program; `reference-impl/` follows it byte for byte (278 files
  differ only in line endings).

## [2.2.0] - 2026-11-10

First release of this repository. The program is the origin's version 2.2.0 (commit
`efb5b16c691c74d75d902bfc8591108e32670a2c`, built 2026-10-29); the packaging, documentation and
verification around it are new here.

### Added (in the program, since 2.1.0)

- `mfp sheet`: lays a video out as one numbered contact sheet: cells follow cuts and speech density, the
  sharpest of three frames per cell, a big burned-in number, time ranges, an audio-level strip with cut ticks,
  caption lines attached by time overlap, a manifest paged by cell range (D-167). It reads local files only and
  does no OCR or speech recognition.
- The guided kit `kits/post-brief/` and the ai-kit zip (kit files, the setup installer and `SHA256SUMS`).
- Bilibili: when yt-dlp loses the page state, the official API is read instead (D-168).
- Documentation of what X shows to a logged-out reader, and the probe records behind the Bilibili change.

### Fixed (in the program, since 2.1.0)

- yt-dlp results no longer claim a post was read when only yt-dlp answered.

### Added (this repository)

- README (Traditional Chinese) and README.en.md, with a hero made by running `mfp sheet` on an explainer video,
  four GUI screens (browser-rendered), and a rendered flow diagram with its mermaid text version.
- `docs/DEVELOPER.md`, `docs/BUILD-SPEC.md`, `docs/EVIDENCE.md` with the Enforcement map, `llms.txt`, `AGENTS.md`.
- `verify/run_controls.py`: two-sided acceptance controls (shipped test suite, layering mutant, `mfp sheet` on
  synthetic clips with known cuts, kit file set, no-model-SDK scan, optional node checks), its recorded run
  `verify/controls_run.txt`, a fresh-clone transcript and the list of unshipped paths.
- `docs/assets/build_assets.py`: regenerates every README image from the shipped program.
- `reference-impl/`: a byte copy of 309 origin files (260 identical, 49 with declared edits; BUILD-SPEC section 9),
  produced by a refresh script that also screens for private locations and third-party identity.

### Changed relative to the origin (declared edits, see `docs/BUILD-SPEC.md` section 9)

- Third-party account handles, post codes and ids in tests and notes replaced by neutral tokens.
- Private locations in design records replaced by placeholders.
- `electron/package.json` `appId` is the neutral one; the Release installers carry the origin's.
- Four real-fixture tests skip when the captured page is absent (29 tests skipped in this tree).
- Captured third-party post fixtures are not shipped.

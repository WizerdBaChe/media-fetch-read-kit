# Changelog

All notable changes to this repository. Major and minor versions follow the program (`mfp`) version; a patch
may be a packaging revision of this repository over the same program version (user ruling 2026-11-22).
Earlier program versions (2.0.1, 2.0.2, 2.0.3, 2.1.0) were published in the older repository
`WizerdBaChe/media-fetch-pipeline`; this repository starts its own history at 2.2.0.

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

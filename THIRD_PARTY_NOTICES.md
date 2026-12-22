# Third-party notices

This repository's own code is MIT (`LICENSE`) and its documentation and images are CC BY 4.0 (`LICENSE-DOCS`).
No third-party package is vendored into the source tree: the dependencies are installed from their own registries,
and the two engines are fetched by the program on the user's machine. One small table is adapted from an upstream
project (next section).

## Material taken from upstream

`src/mfp/adapters/bilibili_api.py` carries the 64-entry mixin-key permutation table (`MIXIN_KEY_ENC_TAB`) and follows
the WBI request-signing approach that yt-dlp's Bilibili extractor uses (the module docstring cites yt-dlp PR #17898,
unmerged on 2026-10-29). yt-dlp is published under the Unlicense (public domain dedication) at the time of writing; the
table is a published constant of Bilibili's web signing, not creative text. If yt-dlp changes licence, the change does
not apply to what was taken before.

## Engines the program fetches (not bundled)

`mfp tools --install yt-dlp|ffmpeg` downloads each program from its publisher into
`%APPDATA%/media-fetch-pipeline/tools` and installs it only after the payload matches the digest the publisher
published. Neither this repository nor the Release installers contain them, so this repository redistributes
neither. Their licences are the publishers' and apply to your use of what you download; read them at fetch time,
because the build `mfp` selects can change.

| Program | Where it comes from | Role |
|---|---|---|
| yt-dlp | the yt-dlp project's published release | reads a post and downloads its media; held to `minVersion` in `deps.lock.json` |
| ffmpeg and ffprobe | a published Windows build named in `src/mfp/toolchain.py` (`_gyan_ffmpeg_payload`); a second published build (BtbN, the `win64-gpl` archive, `toolchain.py` lines 208-210) is the fallback source | merges tracks, extracts frames for `mfp sheet` and `mfp stack` |
| Chrome (optional) | the user's own installation | public-page read for Instagram, Threads and X posts without a video; never bundled, never driven with a login |

Licence of what you fetch: yt-dlp is published by its project under its own licence (the project states the Unlicense; the Windows executable it publishes bundles further components under their own licences, which this repository did not review). ffmpeg is LGPL or GPL depending on the build: the fallback archive named above is a GPL build, and Windows builds from the primary source are commonly GPL builds too (not verified here), so check the licence of the build you receive. Which build `mfp` picked and where it came from is shown by `mfp tools` (D-151). These statements describe the publishers' terms as understood at the time of writing, not a licence review of any build.

## Python dependencies (declared in `pyproject.toml`; versions are those the controls ran with, printed on the `ENV` line of `verify/controls_run.txt`)

| Package | Version | Licence | Use |
|---|---|---|---|
| pydantic | 2.12.3 | MIT | models and validation |
| httpx | 0.28.1 | BSD-3-Clause | page requests |
| websockets | 17.0.1 | BSD-3-Clause | event stream |
| fastapi | 0.136.0 | MIT | local API |
| uvicorn | 0.45.0 | BSD-3-Clause | local API server |
| pillow | 12.3.0 | MIT-CMU (HPND-style) | contact-sheet and stacked-image pixels |
| pytest | 9.1.1 | MIT | tests (dev only) |
| pyinstaller | 6.x | GPL-2.0-or-later with the bootloader exception | builds the sidecar executable (build only, not a runtime dependency) |

The installers bundle a CPython runtime and the runtime packages above, built with PyInstaller from the origin's
build environment (their versions can differ from the table: the installer carries, for example, pydantic 2.13.5); PyInstaller's
bootloader exception means the produced executables are not themselves placed under the GPL. Licences are read
from the installed packages' metadata at the time of the run recorded in `verify/controls_run.txt`.

## npm dependencies (direct; the full resolved trees are in the two `package-lock.json` files)

`gui/`: react 19.2.8, react-dom 19.2.8, zustand 5.0.14, vite 6.4.3, @vitejs/plugin-react 4.7.0, vitest 2.1.9,
jsdom 25.0.1, eslint 9.39.5, eslint-plugin-boundaries 5.4.0, eslint-plugin-react-hooks 7.1.1,
eslint-import-resolver-typescript 4.4.5, typescript-eslint 8.67.0, @testing-library/{react,jest-dom,user-event},
@types/* and globals: MIT, except eslint-import-resolver-typescript (ISC), typescript 5.9.3 and @playwright/test
1.62.1 (Apache-2.0).

`electron/`: electron 43.4.0 (MIT), electron-builder 26.15.3 (MIT), concurrently 10.0.5, cross-env 10.1.0,
wait-on 9.1.0, vitest 4.1.10, @types/node (MIT), typescript 5.9.3 (Apache-2.0).

The installers redistribute Electron and its Chromium runtime; their licence texts ship inside the installed
application (`LICENSE.electron.txt`, `LICENSES.chromium.html`).

## Other material

- `docs/assets/demo/fanout-demo.mp4` is a video the author made, re-encoded smaller; `fanout-demo.srt` was written
  for the demo. Both are part of this repository's documentation (CC BY 4.0). No third-party post, account or
  media is shipped; real captured post fixtures from the origin are deliberately not included.
- The README badges are images loaded from `img.shields.io` when a page is viewed; nothing from that service is
  stored in this repository.
- No fonts are bundled in this repository. The README images were rendered with whatever CJK serif font the build
  machine had (a system font, not redistributed here); a different machine changes the type, not the content. The
  burned-in numbers of `mfp sheet` use the font search in `src/mfp/sheet.py` and fall back to Pillow's default.

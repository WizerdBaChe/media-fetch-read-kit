# REFERENCE.md — post-brief, looked up when needed

`SKILL.md` is read for every post; this file is not. Open it at the row that
matches what you see. The rules that cannot wait for a look-up are in
`SKILL.md`, "When something looks off".

## What can go wrong

| Symptom | What it means |
|---|---|
| `where mfp` finds nothing, or `pb.py check` exits 3 | `mfp` is not installed or not on PATH. Re-run the setup program with "add to PATH" ticked, or run `mfp.exe install-path` from its install folder (`resources\sidecar`); `pb.py` also accepts `MFP_EXE`. |
| `mfp is not on PATH` (exit 3) from `pb.py kit` | Same as above. |
| `python` is not found | Use the `mfp`-only path; only video speech needs Python. |
| `videoNote` is set | The post has video(s) the kit did not watch. Read them with `mfp sheet` (`SKILL.md`, "A video post is explained only when the video is read too") before explaining; if that cannot run, tell the user the visuals are not part of your explanation. |
| `analyzed --cases`: `no case library is configured` (exit 2) | Add the case-library folders to `caseLibraries` in mfp's config, or pass `--case-root <dir>`. If `--cases` is an unrecognised argument, `mfp` is older than this option: look in the case libraries by hand. |
| `mfp sheet` is an invalid choice | `mfp` is older than this kit. Install the current release; until then say the visuals were not examined. |
| `heard: true` | The speech was transcribed (`transcript.srt`). The pictures are seen only through `mfp sheet`. A transcript already in the run folder is reused; `--refresh` re-decodes. |
| `heard: false` + `transcriptNote` | The speech tool is missing (`speech-subtitle is not installed` — set `PB_ASR_EXE` to its exe) or failed (`exited 4` = GPU busy or out of memory; retry later — it never falls back to CPU). The kit itself is fine; say the speech was not heard. |
| `skipped[]` holds `video_not_fetched` | There was a video and `--with-video` was not passed. Re-run with it. |
| `skipped[]` holds `transfer_failed`, exit code not 0 | Something that was asked for did not arrive; the object is printed all the same and stderr names the item and the class. Unless the stop rule in `SKILL.md` applies, run once more with `--refresh`. If it fails the same way, explain what did arrive and say what is missing. `transfer_interrupted` means the download broke off at every source the platform named, and `detail` says at which byte. |
| X post: `degradedReason` starts with "the page also shows" | The post has something the kit does not hold (a video in a continuation, a picture that did not load, pictures of a quoted post). What is in the kit is still the post's own. Say what is missing. |
| X post with a video: `degradedReason` is set | It counts what was left out: media of the post it quotes, or a video or picture that could not be had. "was not checked" means nobody could tell whose video this is (`SKILL.md`, "When something looks off"). |
| X post with a video, `mfp` older than 2.5.0 | No `origin` and no such note, so whose video it is stays open (`SKILL.md`, "When something looks off"); pictures beside a video are missing too. |
| Bilibili answers `rate_limited` (HTTP 412) on every link | The platform refused this network address, not the link. If the user is on a VPN or Cloudflare WARP, that exit address is a common reason (`https://www.cloudflare.com/cdn-cgi/trace` shows `warp=on`). Say so and let the user decide; after they turn it off, try once. Never loop. |
| exit 4 or 7 | The platform is blocking, or the local budget is spent. The stop rule in `SKILL.md` applies. |
| `pb.py kit` exits 1 and stderr names `[post_unavailable]` | The platform (Instagram, or Threads) answered with its own "this post cannot be shown" page, so there is nothing to explain. Tell the user the post is not visible logged out. Do **not** say it was deleted: removed, private, region-limited and audience-limited look the same from here, and the kit never logs in. Do not retry and do not try variations of the URL. |
| `reused: true` | The post was already on disk. No platform request was made; asking again was free. |
| `degraded: true` | `degradedReason` says what is off. `image_size_unresolved`: the pictures are fine, a size is unknown. |
| `schemaVersion` is 1 and `read.transcripts` exists | An old `pb.py`. Version 2 replaced it with `read.videos` when transcription left `mfp`; version 3 added `heard` / `transcript` from the separate speech tool, version 5 `origin`. |

## Why `mfp` fetches and the skill looks

`mfp` never runs a judgement model — no LLM, no vision call, no API key, no
provider interface. It runs engines that turn bytes into other bytes: yt-dlp
and ffmpeg. Explaining a post is not that kind of step, so it cannot live in
`mfp` and it does not: the looking is yours. The seam is a question you can
apply to any new step — **does this need an opinion?** If yes, it belongs
in the skill.

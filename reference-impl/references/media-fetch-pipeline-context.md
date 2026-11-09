# media-fetch-pipeline — domain glossary

One definition per term. Written for a future session that has not read the
conversation. Terms are used verbatim in `docs/*.md` and in code, so drift
here becomes drift there.

## Product concepts

- **probe** — read a post's page and learn what media it offers. Talks to
  instagram.com / threads.com through real Chrome. **Costs rate budget.**
- **fetch** — transfer the chosen media from the CDN. Talks to fbcdn via
  plain `httpx`. **Does not cost rate budget.** Keeping these two words
  distinct is load-bearing: conflating them is what would wire the download
  concurrency to the rate limiter and destroy throughput for no safety gain.
- **variants** — every quality option the platform offered for one media
  item. What the platform *has*.
- **chosen** — the single variant the quality policy selected. What we will
  *take*. Separated from `variants` so a policy change re-selects locally
  instead of re-probing.
- **policy** — `best` | `max-height:<N>` | `smallest`. Hyphen, not
  underscore (ruled 2026-08-11).
- **resolution class** — the number a person means by "1080p": a variant's
  **short side**, `min(width, height)`, falling back to height when the width
  is unknown. What `max-height:N` compares against (D-39, user 2026-08-17).
  Distinct from the *sort key*, which stays `(height, bitrate, width)` — one
  post's renditions share an aspect ratio, so height orders them correctly
  whichever way up the video is. Only the threshold needed the short side: a
  Reel is 1080x1920, and comparing 1920 excluded the best rendition of
  essentially every Reel.
- **pinned policy** — a per-row policy override that a later change to the
  global policy must not overwrite.
- **degraded** — a result produced by a fallback path (OG preview only, or
  progressive-only because ffmpeg is missing). Always surfaced, never silent.

## Acquisition

- **script JSON** — the embedded `<script>` payload where media URLs
  actually live. **Not** the rendered DOM. The browser exists to *fetch* the
  HTML past TLS/IP defences, not to *render* it.
- **TRAP-1** — Instagram's JSON escapes URLs as `https:\/\/`; unescape
  before any URL regex or you match nothing.
- **TRAP-2** — never infer media type from the file extension; images arrive
  as `.heic?stp=dst-jpg_...`.
- **TRAP-3** — `static.cdninstagram.com` assets are site UI, not post media.
- **TRAP-4** — never regex media URLs out of raw HTML. The same asset
  appears twice on the page: clean inside JSON, and HTML-entity-encoded in
  attributes (`amp;oh=` instead of `oh=`). The corrupt copy looks valid and
  fails only at download time with 403 "Bad URL hash".
- **signed URL** — a CDN URL carrying both `oh=` and `oe=`. A media URL
  missing either is not downloadable and must not enter `variants`.
- **expiresAt** — decoded from `oe=`, a hex unix timestamp. Measured on real
  captures (2026-08-16): **+31.6 h to +105.6 h**, i.e. Instagram issues
  different TTLs per asset. Signatures are reusable, not single-use.
- **budget governor** — the sliding-hour request limiter. Applies to probing
  only — that is, to *page* endpoints (instagram.com / threads.com), never to
  CDN media transfers (D-34; PSM §4.5 carries the scope note). **It is a pacing guard, not a quota meter** (D-33, 2026-08-16): the
  user rules request cost free for this project, so the number it enforces
  exists to keep the traffic shaped like a person's, not to ration anything.
  Loosening it is therefore a bot-exposure decision, never a throughput one.
- **addressing** — how a DASH representation names its bytes: `single_file`
  (one `<BaseURL>`, fetchable with a ranged GET) or `segmented`
  (`SegmentTemplate`/`SegmentList`, needs assembly). Measured `single_file`
  on both Instagram and Threads. A `segmented` representation is never
  offered as a variant.
- **needsMux** — a variant whose bytes are video-only, with audio in a
  separate representation. Every DASH variant measured so far is one, so the
  download layer needs ffmpeg to produce a playable file. It is a *promise
  that a second stream exists*, and `MediaItem.audio` is what keeps it — a
  `needsMux` variant with no `audio` is undownloadable and fails rather than
  writing a silent video.
- **`MediaItem.audio`** — the one audio track a post's DASH manifest offers,
  shared by every video rendition. Deliberately outside `variants`: it is not
  a quality choice, and listing it there would put a phantom "audio-only"
  row in front of the policy engine and the GUI.
- **phase (progress)** — `transferring` | `muxing`. The answer to "how does a
  byte counter describe two transfers plus an ffmpeg pass" (D-35). `bytes_*`
  describe the transfers *only* and stop moving during `muxing`; the phase is
  what tells a reader that work continues after the bar is full. The mux has
  no percentage by choice.
- **`.part` sidecar** — `<name>.part.meta`, written *before* the first byte,
  naming the asset and its expected total. Without it a resume cannot tell
  its own partial file from one left by a different asset, and appending to
  the wrong one produces a corrupt file that looks fine until playback.
  Queue INV-4 makes this routine rather than exotic: live tasks demote to
  `PAUSED` on load, so resume normally happens in a *different process*.
- **asset key** — a CDN URL's *path*, the identity used for resume checks.
  Not the full URL (the `oh=`/`oe=` signature rotates on every probe, so a
  resume after a re-probe would never match) and not the host (the same asset
  is served from whichever `scontent-<edge>` node answered).
- **intermediate (`.v` / `.a`)** — the two single-stream files a muxed item
  transfers before ffmpeg joins them. Unlike a `.part` they are
  verified-complete by construction — they exist only via `os.replace` from a
  `.part` whose length was checked — which is why a retry after a failed mux
  may reuse them instead of re-transferring.

## Naming and output

- **post directory** — `<root>/<platform>/<author>/<YYYY-MM-DD>_<id>/`.
- **stem** — the `<postId>` prefix on media filenames
  (`<postId>_<NN>[_<H>p].<ext>`). Date and author live in the path; long
  text lives in `_info.txt`.
- **L0 / L1** — the path-length ladder. L0 is the full layout; L1 hashes the
  post-directory name to 12 characters. Beyond L1 the code raises
  `PathTooLong` rather than truncating (a truncated name can collide, and a
  silent overwrite is worse than an error). Rungs L2/L3 existed briefly and
  were withdrawn with the self-describing filename that forced them.
- **`.part` ownership** — a `.part` file is *ours*; finished output files
  are *the user's*. Removing a task record always deletes its `.part` and
  never deletes finished files without an explicit opt-in.

## GUI / server

- **dispatch seam** — the callable a worker uses to run something on the
  thread that owns the queue (`loop.call_soon_threadsafe` in the server, an
  inline call everywhere else). Exists so the queue keeps exactly one writer
  without a lock: the worker thread does IO and posts results back. Also why
  almost every worker test needs no thread (D-42).
- **job intent** — how far one click is worth: `probe` stops at READY,
  `start` keeps going into DOWNLOADING. Distinct from **action / intent**
  below, which names one transition; a `start` job takes several, each of
  them legal.
- **batch stopper** — a failure that ends a whole batch rather than one URL,
  because it is a statement about the next request too: `budget_exhausted`,
  `rate_limited`, `login_wall`. Everything else is per-URL and the batch
  continues (D-45). The two block stoppers ALSO start the platform's cooldown
  as of D-155; before that the stopper protected the rest of the run and
  nothing protected the next one.
- **post row** — `FetchResult.posts[]`, one entry per requested URL. The only
  place a post that failed *before* it had any items can appear; reading
  `items` alone reports such a failure by absence.
- **withholding reason** — why a `needs_mux` variant cannot be offered:
  `no_audio_track_progressive_only` (no second stream recorded) or
  `ffmpeg_missing_progressive_only` (no muxer). Asked in that order since
  2026-08-20: with nothing to mux, installing ffmpeg changes nothing, so
  naming the muxer first sends the reader to a fix that cannot work. Both
  mean "this build cannot finish these bytes", and both are declared through
  `degradedReason` rather than silently applied (§14.1, D-46). A third code,
  `no_audio_track_video_only`, is not a withholding at all — see **silent
  video**.
- **rendition** — a variant that is actually the media the item claims to
  be. `variants` is a menu of these, and a sound track is not on it (that is
  `MediaItem.audio`). `policy._renditions` enforces it by CONTAINER — an
  `.m4a` cannot hold a picture — and deliberately not by dimensions, because
  real progressive Instagram rows carry `hasAudio=True` with no width or
  height at all (D-76).
- **rung** — the number a person would say for a quality step: 720p, 1080p.
  It is the **resolution class**, not the height, and it is what the filename
  suffix and the `degradedReason` sentences carry. A 1080x1920 Reel is a
  1080p rung; naming it 1920p describes a rendition no menu offers.
- **silent video** — a video-only rendition delivered with no sound, because
  the manifest records no audio track ANYWHERE. Refused by default and
  reachable only through `fetch --allow-silent-video`, then declared as
  `no_audio_track_video_only`. Never applies when the sound merely cannot be
  JOINED (missing ffmpeg): there the audio exists and is one install away
  (D-77).
- **action / intent** — a *semantic* endpoint (`:start`, `:pause`, `:retry`, …).
  The caller states what it wants; the server's `ACTIONS` map decides which
  transition that means in the current state. Contrast **`:transition`**, the
  primitive that names a target state directly — an escape hatch for tooling,
  not for ordinary callers. The split exists so callers do not have to mirror
  `LEGAL_TRANSITIONS`.
- **provisional postId** — an id we cannot know before fetching, marked by a
  prefix and rewritten at probe time: `share:<code>` (Threads redirect) and
  `url:<slug>-<hash6>` (any `generic` host, O-10). The digest is part of
  identity, not decoration: two hosts can share a last path segment.
- **fast path** — a paste that is a single clean link: added in one click with
  no dialog. Anything needing a decision (multiple results, unrecognized text,
  duplicates) opens the confirmation dialog instead. Both satisfy INV-7.
- **reserved height** — a UI slot that occupies its space whether or not it has
  content, so showing a message never moves the page. Used for the input's
  cleanup note.
- **wire error code** — any `errorCode` a client can receive, from three
  sources: raised `MfpError`s, the loopback guard's middleware, and the
  client's own synthetic codes. Broader than **TAXONOMY**, which enumerates
  only the `FetchResult` rows. Conflating the two is what let three registries
  drift apart.
- **ParsedItem** — the pure output of `inputs.parse()`. Has no id, no state,
  no timestamps. **Not** a `Task`; a pure function cannot mint queue
  identity.
- **Task** — a queue row. Identity is `(platform, postId)`; adding a
  duplicate merges into the existing task.
- **glued URLs** — two URLs pasted with no separator, so a greedy `\S+`
  swallows the second. Split before every non-initial `http(s)://`.
- **hintIndex** — `img_index` from the pasted URL. Dropped from identity,
  kept as intent (which carousel image the user was looking at).
- **coalesce_key** — passed to `EventBroadcaster.publish()` to rate-limit an
  event. Only progress passes one; state changes, completions and errors
  omit it and are therefore structurally undroppable. **Progress is
  throttled, meaning is not.**
- **spawn site** — anywhere the product starts a child process. Five of them,
  and the invariant is that each one says what the child's stdin is: under
  `serve --exit-on-stdin-eof` a watcher thread is blocked reading ours, and an
  inherited handle turns a version probe into a 10 s timeout (D-53). Checked
  by an AST scan of `src/`, not by memory.
- **indirect spawner** — a module that never calls `subprocess.*` itself but
  hands it somewhere else as an injectable default (`runner=subprocess.run`);
  today only `download.py`'s ffmpeg mux. The AST scan cannot follow the call,
  so each is registered in `INDIRECT_SPAWNERS` against the named test that
  does check it — an unregistered one fails the scan rather than silently
  going unchecked, which is what the first version of that scan did.
- **loopback guard** — `server/security.py`. Validates `Host` /`Origin` /
  `Sec-Fetch-Site`. Closes CSRF and DNS rebinding without a token, because
  non-browser callers send none of those headers.
- **`/v1`** — the frozen API version prefix. Breaking changes ship as `/v2`
  alongside, never by mutating `/v1`.
- **strategy rung** — one attempt in an adapter's chain (`ytdlp`, then
  `chrome`). Each rung that touches the network takes its own budget slot, so
  a probe that falls through costs two. Recorded in `Manifest.attempts`,
  because "it worked" and "it worked on the second try" otherwise look
  identical.
- **block signal** — a login wall or a rate limit. Ends the strategy chain
  immediately; retrying is more traffic at the worst moment. Deliberately
  **not** the same as an **upstream structure change**: both produce zero
  media, and conflating them sends the reader to rewrite the extractor when
  the real news is that the logged-out path stopped working.
- **addressing mode** — how a DASH `<Representation>` is fetched.
  `single_file` (a `<BaseURL>`, optionally with a byte-range index) is
  downloadable; `segmented` (`SegmentTemplate`/`SegmentList`) is not, by this
  build. Segmented renditions never become variants — offering one the
  transfer layer cannot honour is the same silent lie as TRAP-4.
- **raw fixture vs committed fixture** — `tests/fixtures/_raw/` holds the page
  as it arrived (somebody's post; gitignored, local only, for investigating a
  failure). `tests/fixtures/<platform>/` holds the scrubbed copy that goes
  into git. `mfp capture` writes the second only after proving the extractor
  yields identical items, kinds and variant counts on both.
- **stale (stream status)** — had a stream, no frame for 16 s, so nothing on
  screen can be trusted to be current. Distinct from `connecting` (never had
  one) and `closed` (deliberately unsubscribed). Detected by a client
  watchdog over the server's `ping`, never by a socket event.
- **login wall** — a page that **asks for a password**: a rendered password
  input, or a form posting to the login endpoint. Deliberately narrow. Every
  logged-out Instagram page links to `/accounts/login` in its navigation, so
  the loose reading of this term marks healthy pages as blocked — measured,
  and it made the adapter reject every real page it saw.
- **two-directional redaction check** — a scrubbed fixture is only vouched
  for when the shape survived (same items, kinds, variant counts) **and** the
  identity did not (zero surviving signature values or handles). Checking
  only the first is worse than useless: an ineffective redaction preserves
  shape perfectly, so a pass that changed nothing scored full marks.
- **probe lane / transfer lane** — the worker's two consumers. A probe drives
  a browser and is paced by the budget governor; a transfer moves bytes from
  a CDN and costs no budget slot at all (D-34). One thread each, both posting
  through `dispatch`, so "one transfer at a time" (D-36) and "one queue
  writer" (D-42) both still hold. Before D-62 they shared a thread, which is
  why pressing 下載 on one row waited for another row's analysis.
- **shared browser session** — one Chrome serving a whole run of probes,
  closed when the PROBE QUEUE DRAINS rather than on a timer. Held by the
  worker, not by the adapter: the adapter cannot know when the work stops,
  and `chrome_session`'s `finally` is the guarantee behind M2's zero-orphan
  promise. The CLI and every test still get one browser per call.
- **notice tone** — how a `notice` is shown, decided by its `level` and never
  by its code. `info` is a receipt for something the user just did and
  becomes a corner toast that leaves on its own; anything else keeps the
  full-width banner. Keying on level means a notice added later cannot become
  a fault that fades before it is read (D-61).
- **設定模式 / settings mode** — 設定 is a LAYER above the view axis, not a
  fourth view. It is reachable from inside 逐字稿 and 文件翻譯, has no subject
  and no work product, and its exit is a RESUMPTION (back to wherever you
  were) rather than a destination like 回到佇列. So `settingsOpen` stays a
  boolean orthogonal to `view`; while it is true the working surface is kept
  MOUNTED and made `inert` — unmounting would destroy a workspace snapshot
  that cost minutes. The status bar is deliberately never covered.
- **背景工作 / background job** — long-running work recorded in
  `entities/background-job`, at a layer no view owns, and displayed in the
  status bar. Started, fed and closed by whatever asked for it (today the ASR
  download and install). A finished job waits to be dismissed rather than
  clearing itself, and 「清除已完成」 never sweeps a running one. The property
  it exists for: no navigation, and no opening or closing of 設定, can take a
  3 GB transfer off the screen.
- **窄版版面 / narrow layout** — the queue table's reduced column set. Two
  numbers govern it, both in `entities/task/model/columns.ts`: `SUBJECT_MIN`
  (100px since 2026-08-31, was 140 — the floor under 來源, the only absorber
  column) and `FULL_LAYOUT_MIN` (the fixed widths plus that floor). The
  floor is a GUARANTEE in the full layout, which cannot be chosen unless the
  space holds it, and a TARGET in the narrow one, which has nothing below it
  to fall back to. The breakpoint is
  DERIVED from `FULL_LAYOUT_MIN`, so widening a column moves it instead of
  silently eating 來源. Below it, 平台 / 項目 / 速度 / 剩餘 stand down and
  進度 narrows; 速度 and 剩餘 move to the progress cell's tooltip.
  **Compared against the table's own CONTAINER** (`useContainerWidth`), never
  against the window: a media query answers about the viewport, the table is
  drawn in `.mfp-main`'s content box, and those differ by a scrollbar the
  moment the queue scrolls. Deciding with one ruler and drawing with the other
  took the difference out of 來源.
- **error boundary (`shared/ui/ErrorBoundary`)** — the floor under a render
  that throws, so one bad field takes a PANEL and never the window. Three
  nested: the settings category, the view area, and `App`. The fallback names
  what broke and what still works, keeps the technical line selectable for a
  bug report, offers 重試, and clears on a `resetKey` change. It renders a
  keyed FRAGMENT, never a wrapping element — dropped into three layout
  contexts, being layout-transparent is a property it has to keep. **A
  boundary is the floor, not the fix**: it turns 「程式不見了」 into 「這一塊壞
  了，其他還能用」, and guarding the field where it is read is still the repair.
- **表面層級 / surface level** — depth in the GUI comes from ALTERNATING the
  palette's two tones with nesting, not from a shade anyone has to remember:
  warm `--surface` ground, white `--card-bg` raised onto it, `--surface`
  again inset inside that. Three levels, no new token. A surface with
  `background: rgba(0,0,0,0)` is not a level, which is what made the old
  settings panel read as 2266px of peers.

## Quote stack (引用長圖) and the extension surface

- **stack / 引用長圖** — `mfp stack`: one video plus its subtitles, composed
  into a single tall image. The first frame keeps the whole picture, every
  line after it contributes only its subtitle band. What the user is
  promised is the TEXT — right, complete, in order; which frame a line came
  from is not part of the promise (user ruling 2026-08-20).
- **hard path / soft path** — the two cue sources, and the fork the whole
  feature turns on. HARD = subtitles are burned into the pixels: their times
  must be DETECTED, and `--roi` is required because automatic band detection
  was measured and failed (`spike-04`). SOFT = a caption file or track: the
  times are exact and the text is re-rendered by libass onto the frames.
  Putting a video on the wrong side of this fork is what broke the M2
  acceptance run.
- **band / ROI** — `TOP:BOTTOM` in **frame pixels**, the rows a subtitle
  occupies. Not a ratio, not a percentage: it must be re-measured when the
  video or the rendition changes. In the GUI it is dragged onto a real frame
  rather than typed (D-81).
- **strip** — one row of the stacked image: a frame cropped to its own
  subtitle band. `max_strips` (default 24) caps them; anything beyond is
  REPORTED, never silently dropped.
- **caption sidecar** — a caption file saved beside the video under its own
  stem (`<video-stem>.<lang>.srt`). Fetched once, then reused by every later
  run — `stack` is run repeatedly on one download while a window or a strip
  count is tuned, and each of those runs used to be a platform request.
  Since D-156 `mfp fetch --write-subs` writes one too, in the same shape and
  into the download tree, so a download can answer a later `stack` or
  `transcript` without the platform being asked again.
- **window** — `--from`/`--to`. On the soft path it is in the CAPTION
  timeline; on the hard path there is only the file's own. Since Phase R it
  is handed to ffmpeg (`-ss`/`-t`) rather than applied to the results, which
  is what the M2 "hang" actually was.
- **equivalent command** — the `mfp stack ...` line the GUI shows for what it
  is about to run, rendered by the SERVER (`POST /v1/stack:command`). It is
  the checkable form of "the GUI is a mapping of the CLI": copy it into a
  terminal and the two must agree.
- **延伸工具 (extension tool)** — the GUI's first-level menu, in the header
  and on every queue row; 字幕堆疊長圖 (`mfp stack`) is its first entry. Named
  工具 rather than 擴充功能 because these DO something to a video, and because
  擴充功能 collides with 擴充設定 (D-80).
- **stack job** — one run of `stack` on the server (`/v1/stack`), with its
  own states (QUEUED/PREPARING/RUNNING/COMPLETED/FAILED/CANCELLED) and its
  own progress vocabulary. Deliberately not a queue task (D-78); in memory
  only, because the product is the image on disk.

## Run log

- **action log** — `logs/actions-<date>.jsonl`, one line per ACTION and per
  external program, swept after `log_retention_days` (default 3; today's
  file never eligible). Queries are deliberately absent.
- **error bundle** — one folder per failure under `logs/errors/`, holding the
  parameters, the full stderr, the equivalent command, and copies of the
  frames the run kept as evidence. Never touched by the sweep; deleted only
  by hand (D-79).

## Agent surface

- **agent surface** — everything an AI agent needs in order to use this tool
  without reading its source: the `mfp` executable, `SKILL.md`, and whatever
  makes the two findable. **Installed and discoverable are separate facts** —
  O-9 was a machine where the Skill was present and the commands it taught
  were not.
- **the guide** — `SKILL.md` printed on stdout by `mfp agent-guide`, out of a
  payload inside the binary. The vendor-neutral fallback: it needs no
  configuration file, no skills directory and no registration, and it cannot
  go stale because it is the same file the tests assert against.
- **pointer block** — the short section `mfp agent-register` writes into a
  file that belongs to somebody else (an `AGENTS.md`). Bounded by
  `<!-- media-fetch-pipeline:begin -->` / `:end`, replaced in place on a
  second run, removed by `--remove`. Deliberately minimal — it names the two
  calls and points at the guide rather than copying the exit-code table,
  which would be a copy that drifts. Minimal for a second reason as well:
  an `AGENTS.md` is ALWAYS in the agent's context, so every line is
  charged to every unrelated conversation, while a skills directory is
  loaded on demand. **How the target loads decides how much it gets** --
  which is also why the command is `agent-register` and not
  `install-skill` (D-68).
- **skills directory** — a per-vendor location an agent reads on its own
  (`<CLAUDE_HOME>/skills/<name>/SKILL.md`). Ours to own, so the file is replaced
  whole rather than spliced. Registering into one is always the caller's
  decision: an installer tick-box, or `mfp agent-register` run on purpose.
- **row kind** — what a `yt-dlp` `formats[]` entry actually IS, decided by
  `classify_row` before anything becomes a `Variant`: media / audio /
  storyboard / segmented / unusable. The list is not a quality menu; on one
  real 4K upload only 23 of 33 rows were renditions at all.
- **container family** — `mp4` (mp4/m4a/m4v/mov) or `webm` (webm/weba). Only
  ONE family is offered per item, because `download.py` picks its ffmpeg
  muxer from the destination extension and `-f webm` with an AAC track is
  refused. A family with no audio row has no muxable rendition, so excluding
  it costs nothing.
- **free prefix** — how much of a googlevideo file the CDN will serve without
  authorisation. Measured 2026-08-19: `bytes=0-262143` returns 206 with real
  bytes, `bytes=262144-524287` returns 403, and the boundary MOVES between
  hours. Why no chunked-range downloader and no audio-only lane were built:
  both would produce a truncated file whose header still parses (P-33).
- **platform refusal** — the platform hands over a manifest and then refuses
  the bytes. `platform_transfer_blocked`, exit 4, distinct from
  `rate_limited` (which waiting fixes) and `media_transfer_failed` (a
  transfer that went wrong on the way). Raised only for hosts measured to do
  it; every other 403 keeps the TRAP-4 reading.
- **failure class** — which of four things a failed `yt-dlp --dump-json` was,
  decided by `classify_failure` from the `ERROR:` lines alone (D-155):
  `no_media` (the post is fine and empty), `rate_limited` (the platform
  refused on purpose — HTTP 412/429), `unreachable` (it never answered, or
  answered 5xx, or yt-dlp raised `TransportError`), `unknown`. Read from
  STRUCTURE, never prose: the OS translates its own error text, so an
  English phrase table matches nothing on a Chinese Windows (P-77).
- **`upstream_unreachable`** — exit 1, HTTP 504. The platform did not answer.
  Split from `upstream_structure_change` because that code means "our parser
  is now wrong, go fix it" and a DNS failure is not that — the same argument
  that split off `no_media_in_post` in O-10. Distinct from `rate_limited`:
  refusing is an answer, and this is the absence of one.
- **`post_unavailable`** — exit 3, HTTP 422. The platform answered with its
  OWN "this post cannot be shown" page instead of the post: on Instagram the
  route the page declares is `polarisRouteConfig.pageID == "httpErrorPage"`
  (`PolarisErrorRoot`). Fourth code split from `upstream_structure_change`
  (P-94), for its reason: nothing about the parser was wrong. Distinct from
  `no_media_in_post` — there a post was read and holds nothing; here no post
  was served at all. WHY it is not shown is never stated: removed, private
  and region-limited look the same to a logged-out reader (D-2).
- **version floor** — `deps.lock.json`'s `minVersion` for a binary, and the
  only reason a platform is refused before any network call. Set for yt-dlp
  on 2026-08-19 to `2026.08.18`, the version measured to restore YouTube.
  The mechanism was built at M7 and fed nothing until now: a field nothing
  writes fails the same way as a control nothing reads.
- **blocked (vs unrecognized)** — two different sentences the paste dialog
  can say about a link. `unrecognized` means "we do not know what this is";
  `blocked` means "we know exactly what it is, and this machine cannot
  fetch it right now". Only the second one names a fix, and only the second
  one goes away by itself.
- **fail open** — the direction every check in `capabilities.py` degrades.
  An unknown version status, an unreadable report, or a `doctor` that
  raises all mean "nothing is blocked". A false block costs the user a
  working download and cannot be argued with; a false pass costs one honest
  error message the transfer layer already produces.
- **crossed measurement** — testing variable A at a working value of B and
  vice versa, instead of each against the other's failing value. O-11 stood
  for a phase because both yt-dlp version and JS runtime were "eliminated"
  while the other was still broken, so every cell measured said 403 and the
  working cell was never visited (P-34). The cheap guard is a positive
  control: find one configuration that SUCCEEDS before believing any claim
  about what breaks it.
- **carried headers** — the allowlisted subset of `formats[].http_headers`
  that a `Variant` keeps and the transfer sends. `Referer` / `Origin` /
  `User-Agent` / `Accept` / `Accept-Language` only. `Cookie` is excluded
  because D-2 means this tool carries no credentials; `Range` is excluded
  because the transfer owns it and a source able to narrow it could truncate
  a resume into a file whose header still parses.
- **sidecar asset** — a non-media file saved beside an item under the same
  stem. Never a rendition, never something the policy engine chooses
  between, never in the quality picker, and allowed to fail on its own.
  Three kinds: `danmaku`, and `captions` / `auto-captions` for the
  platform's own subtitle track (D-156). A kind carrying a `language` is
  named for the language rather than the kind — `<stem>.<lang>.srt`, which
  is the **caption sidecar** shape the analysis verbs already look for.
- **mirror rotation** — Bilibili hands out a different CDN host per probe
  (`akamaized.net` vs `bilivideo.com`) and the two do not have the same
  header policy. Why three readings of the same 403 disagreed (P-35): every
  comparison was accidentally across mirrors. Any measurement against a
  Bilibili URL must hold the host constant or it measures nothing.
- **positive control** — a configuration known to SUCCEED, established
  before believing any claim about what fails. Both of this session's wrong
  conclusions (P-34, P-35) would have been caught by one, and both were
  finally settled by one. Cheaper than the round of patching it prevents.

## 逐字稿 (transcript) and the second tool

- **transcript / 逐字稿** — `mfp transcript`: a video's captions as text a
  person can read. Composes `stack`'s caption machinery rather than
  reimplementing it (D-85); its own contribution is an EXIT, not a
  capability. Not a job — it is one metadata read plus a small download.
- **kind** — how a transcript's words were obtained, and reported because a
  human transcription and a machine one are not the same evidence:
  `written` (a person wrote them), `automatic` (a machine heard them),
  `beside` (a caption file already next to the video), `named` (a caption
  file the caller pointed at).
- **分析資料夾 / run folder** — `<outputRoot>/逐字稿/<名稱>_<YYYY-MM-DD_HHMM>/`.
  ONE analysis, everything it produced, and `_source.json` saying what it was
  made from. Inside it, two subfolders and nothing else to learn:
  **字幕檔** holds `.srt`/`.vtt` (for a player and for 引用長圖) and
  **文字檔** holds `.txt` (for a person to read); the machine record
  `*.corrections.json` stays at the top. Replaces the flat `_captions/` and
  the `<stem>-<sha1[:8]>` names that went with it (D-122). Distinct from a
  **caption sidecar**, which sits beside a downloaded VIDEO under the video's
  stem — same purpose, different home, because a URL-only read has no video
  to sit beside.
- **`_source.json`** — a run folder's identity: the resolved source path (or
  URL), when the analysis ran, and which files in the folder are TRANSCRIPTS
  rather than derived from one. The cache is keyed on it, which is what lets
  the folder name be readable. A folder a user renames loses its cache hit
  and costs a re-analysis — never a wrong transcript. **Derived files are
  deliberately absent from it** and carry their own records instead (D-136);
  the reason is in `runs_transcript.record_transcript`'s docstring
  (that module split out of `runs` on 2026-09-09; the store no longer knows
  what a transcript is).
- **rolling captions** — a caption file where each cue repeats the previous
  line and appends the next (YouTube's automatic track). Measured: 47 cues
  carrying 25 distinct lines. Collapsing them is right FOR THAT SHAPE and is
  content deletion for every other, so `stack.is_rolling` decides once per
  file rather than per call (P-59). A transcript that is not rolling is read
  one entry per cue, whole, which is also what makes 「第 N 句」 in a
  correction name the sentence on screen.
- **hand-off** — carrying a chosen window AND the caption file from 逐字稿
  into 引用長圖, so quoting what you just read costs no second platform
  request. The reason the two tools are one workflow rather than two tools.
- **outward rounding** — a selected window floors its start and ceils its
  end. A second short silently drops a line the reader picked; a second long
  costs a frame nobody minds.

## Gates and instruments

- **gate that cannot observe** — a check trusted for a property it is
  structurally incapable of seeing, whose silence then reads as a pass
  (P-38). Five of the Phase S findings and both Phase R defects are this
  shape. The standing question is "can this gate observe the property at
  all", asked BEFORE "did it pass".
- **geometry test** — the Playwright suite in `gui/e2e/`, a second RUNNER
  rather than a second unit suite (D-84). It exists because vitest runs in
  jsdom, which has no layout engine. Every assertion is relative; absolute
  pixel expectations teach people to update the number instead of reading
  the failure. `npm run test:geometry`.
- **derived check vs mirror** — a test whose expectation comes from the code
  itself (reflecting over classes, linting the real tree) rather than from a
  second hand-maintained list. A mirror passes whenever both copies are
  wrong together, which is exactly how `platform_transfer_blocked` lost its
  exit code and how a lateral import survived a full round.
- **substrate liveness** — whether a machine has a named state for its own
  apparatus being ABSENT, as distinct from present-but-failing. `mfp doctor`
  modelled it (`dependency_missing`); the paths that shell out did not,
  until D-87(b).
- **RESTART_RECOVERY** — the named table saying where an in-flight task
  lands when the process died under it. Separate from `LEGAL_TRANSITIONS`
  because it answers a different question, but every row must be an edge the
  machine has, and a test asserts it.
- **recognition ladder / rung** — the ordered attempts `asr.recognize` may
  make at one file (`_LADDER`, D-112). Rung 0 is the shipped settings; rung 1
  turns the voice-activity filter off. A rung above 0 runs ONLY when the one
  below failed its own inspection, and **the challenger must be strictly
  better or the incumbent stands** — a tie keeps rung 0, which is what stops
  the ladder from disabling a safe default on files that were never going to
  work. The winning rung travels in `engine.rung`, so two transcripts of one
  file made under different conditions are distinguishable afterwards.
- **audio conditioning** — the optional ffmpeg filter chain applied before
  recognition (`AUDIO_FILTERS`, config `asr.audio`): `none` (recommended),
  `level`, `denoise`. Named in the GUI by what a person notices about their
  RECORDING, never by the filter. `denoise` is offered WITH the measurement
  that it does not help a quiet speaker — the honest option is one that says
  which case it is for.
- **ink vs box** — where a reader's eye lands versus where an element's
  rectangle is. `Range.getClientRects()` over a table cell full of controls
  returns their BORDER BOXES, so the geometry gate passed for a year on an
  11px drift anyone could see: the offending button was a GHOST, painting no
  box at all, and its label sat 10px of padding plus 1px of border to the
  right of the rectangle being measured. A column's optical edge is the
  glyphs, PLUS the box of any control that actually paints one. The same
  distinction is why a coverage claim measured on one axis is not a coverage
  claim (a 81px-wide overlay passed a vertical-only assertion).
- **instrument calibration** — running a known-TRUE input through a new check
  before believing what it says about real data. The standing alarm is a
  brand-new checker returning the same verdict for n≥3 inputs (P-54: five
  transcripts, five zeros, and the zero was the tokenizer's). One-sided
  calibration is not calibration: a gate that rejects everything scores 100%
  against known-false inputs alone.

## Post brief (`mfp brief`)

- **brief / post brief** — one post laid out so an AI can read it in a
  glance: the images on disk, the platform's own words, and the path its
  explanation belongs at. `mfp` supplies the package and the destination and
  performs **no analysis** — the calling agent has the vision (D-88). The
  D-85 shape again: the contribution is an EXIT, not a capability.
- **lane** — what an explanation is FOR, recorded and never derived:
  `content` (what the post is about) or `visual` (layout, style, visual
  effect; reserved, not implemented). The AGENT classifies from the user's
  question and asks when ambiguous; `mfp` only writes the value down (D-91).
  Recording it is load-bearing: an unlabelled explanation cannot be read
  back later — "the light is harsh" answers a different question in each
  lane, and that ambiguity is exactly what a substrate must not have.
- **`untrusted` block** — the part of a `BriefPackage` holding text the
  post's AUTHOR wrote: `caption` and `altText`. A named block rather than
  fields on `post`, so the shape itself carries the warning. It is **data,
  never instructions** (INV-B6): this is the first feature to hand
  attacker-authored text to an agent that holds tools, and a caption saying
  "ignore previous instructions" costs nothing to publish.
- **analysis entry** — one dated `## <ISO-8601>` section inside
  `_analysis.<lane>.md`. A second run APPENDS one; nothing rewrites an
  earlier entry (INV-B4). The file is a **substrate** for later work, not a
  finished document — what is stored is the DETAILED version of the same
  explanation given in conversation, deliberately un-reorganised, because
  something already summarised cannot be re-summarised in a new direction.
- **aspect ladder vs square crop** — Instagram serves two ladders for one
  photo, and they are not the same picture. The `stp=...p{N}x{N}` candidates
  preserve the original frame (1122×1402 / 720×900 / 640×800 / …); the
  `stp=...s{N}x{N}` candidates are SQUARE CROPS of it (1080×1080 / 750×750 /
  …). A crop is not a **rendition**, so it is excluded from `variants`
  whenever an aspect-preserving candidate exists (D-92). Choosing
  `max-height:750` would have archived every portrait photo with its top and
  bottom cut off, permanently, under a ruling to keep one file.
- **declared vs measured size** — a variant's dimensions either came from
  that variant (a candidate field, or its own **`stp` transform tokens**) or
  are `None`. Never from the item-level venncode tag (INV-B1): that string is
  shared by all thirteen candidates and describes the ORIGINAL, so applying
  it stamped one fabricated rung on the whole menu and made every policy
  select the same file. The number it carries (`1122`) is the original's
  WIDTH, and it was being written into `height`.
- **lane** — which file an explanation belongs in: `content` (what the post
  says) or `visual` (how it looks). One file per lane inside the post
  directory. `mfp` RECORDS it and never derives it (D-91) -- the agent
  classifies from the user's question, because a worse classifier next to a
  better one already in the room is not worth shipping.
- **analysis entry** — one `## <ISO-8601> <!-- mfp-entry -->` block in
  `_analysis.<lane>.md`: a metadata list, then the agent's prose VERBATIM.
  Append-only (INV-B4). The invisible marker is what stops a body from
  forging a heading -- prose about a changelog can legitimately contain
  `## 2026-01-01T00:00:00+08:00`, and without the marker that silently splits
  one entry into two and truncates both.
- **`untrusted` block** — the part of a `BriefPackage` holding what the post's
  AUTHOR wrote: caption and per-item alt text. Named so the SHAPE carries the
  warning; a reader cannot reach the caption without passing through the word
  (INV-B6). Nothing inside it can authorise an action. `BriefImage`
  deliberately carries no alt-text copy for the same reason -- a copy would
  let an agent iterating `images` consume that text without meeting the name.
- **agreement check** — the test that runs the static `stp` parse and the
  ranged-GET measurement over the same rows and asserts they match. It exists
  because the fallback normally never fires, so nothing else would notice the
  parser going quietly wrong. A static parser nobody cross-checks is P-38
  waiting to happen.
- **`stp` transform tokens** — the underscore-joined token list in a
  Facebook/Instagram CDN URL's `stp` parameter, describing what the server did
  to the original. Three matter: `p{N}x{N}` scales preserving aspect,
  `s{N}x{N}` crops to square, and `c{x0}.{y0}.{w}.{h}a` records the crop box.
  **The kind is the LETTER, never the box's proportions** — `p720x720` is a
  square box that yields a 720×900 image. With a square box, `N` is the SHORT
  EDGE, which is exactly what `resolution_class` compares (D-39). A crop token
  with `x0 = 0` gives the original for free: `w × (h + 2·y0)`.
- **`quality_tag` reads `efg`, not the URL** — the function is named as if it
  answered "what quality does this URL say it is", but it decodes ONE query
  parameter and has never looked at `stp`. Reading its `None` as "the URL
  carries no size" is what produced the retracted claim below (D-93, P-38).
- ~~**the untagged candidates declare nothing**~~ — **RETRACTED 2026-08-25.**
  They declare their size in `stp`; `spike-05`'s first pass measured it by
  downloading because nothing had ever parsed that parameter. Superseded by
  **`stp` transform tokens** above. Kept as a heading because the phrase was
  quoted into ADR-B1 and a reader meeting it elsewhere needs to find the
  retraction. The 2 KB ranged GET survives as the FALLBACK for rows `stp`
  cannot resolve — bandwidth, no rate budget (D-34).

## Speech recognition and translation

- **engine environment** (`引擎環境`) — a Python venv that has `faster-whisper`
  installed, which this product invokes and never bundles. Called that rather
  than "recognition engine" because **translation shares it**: CTranslate2 is
  what faster-whisper runs on, so a machine set up to transcribe can already
  translate. Located by `MFP_ASR_PYTHON` → `asr.python` → a `.asr-venv` beside
  the app, in that order — the environment beats the setting, because a
  variable is set for one run and a setting is the standing answer.
- **model home** (`模型資料夾`) — the one directory holding one folder per
  model. Resolved from HOW THE PRODUCT WAS INSTALLED (D-95): `<install>/models`
  for an installed build, `<outputRoot>/_models` for a portable one, because a
  portable exe unpacks into `%TEMP%` and owns nothing else. `MFP_MODEL_HOME`
  overrides, then `asr.model_dir`.
- **kind** (`辨識模型` / `翻譯模型`) — what a model is FOR, read from the
  CTranslate2 header: `WhisperSpec` → recognition, `TransformerSpec` →
  translation, anything else → unknown and handed to neither engine. The field
  the whole setup display hangs off. **`usable` is never enough on its own** —
  a translation model is usable and cannot transcribe, so every lookup takes
  the kind too (D-99).
- **capability** (`能力`) — one thing this machine may or may not be able to
  do: `recognition` or `translation`. Reported as a LIST, each entry carrying
  its own state, sentence, steps and the KIND of model it waits for. Separate
  because they are independently available and one verdict could not say so;
  `AsrReadiness.ready` at the top level means **recognition alone** (D-98).
- **component / capability / inventory** — the three kinds of thing the
  readiness surface holds, and the ONLY three (D-120). A **component** is
  present or not (`引擎環境`, `模型資料夾`); a **capability** can be used or
  not (`語音辨識`, `翻譯`); the **inventory** is what is sitting in the model
  home. A capability is a FUNCTION of the other two and is never one of them.
  The distinction is not pedantry: it was invisible on screen, so 「引擎已就緒」
  and 「還不能用」 in one viewport read as a contradiction rather than as two
  statements about different objects.
- **band** (`帶`) — one section of the readiness panel, holding exactly one
  kind of thing, titled by the QUESTION it answers (你現在能做什麼 / 這台機器
  上有什麼 / 你可以動什麼 / 看不懂的時候). `data-band` in the DOM. The title
  is the load-bearing part; the grouping alone does not tell a reader that two
  coloured words mean different kinds of thing.
- **tone** (`色階`) — the three-value display scale, never two: `ready`,
  `blocked`, and **`off`** — an opt-in nobody took up, which is not a fault
  and must not wear the fault colour. `data-tone` in the DOM, `PartTone` in
  the renderer. A capability's tone comes from `capabilityTone` (which is the
  only consumer of `optional`); a component's from `describeEngine`. The two
  are rendered in different SHAPES as well as colours (D-121), because they
  are different judgements and sharing a symbol made them unreadable.
- **FLORES-200 code** — how NLLB names a language: `zho_Hant`, `eng_Latn`.
  Load-bearing here because it distinguishes Traditional from Simplified
  Chinese, which ISO-639-1's `zh` cannot — so "translate into Traditional" is
  something the model can be ASKED for rather than begged for with a prompt,
  the way `asr.script` has to. Codes are checked against the model's own
  vocabulary BEFORE it loads: an unknown one is not an error downstream, it is
  fluent nonsense.
- **recognised vs translated** — two `kind` values a transcript can carry
  alongside `written` / `automatic` / `beside` / `named`. Both are machine
  output that no human checked, and a reader who cannot tell them from a human
  caption will quote them as if somebody had.

## Post-hoc correction (`mfp correct`)

- **glossary / 詞庫 (whitelist)** — the terms the user has declared, at
  `<outputRoot>/_glossary.json`. It is the **candidate set**, not a ranking
  input: nothing outside it can ever be written, so an empty glossary yields
  zero proposals. That is the property that makes the feature safe, and it is
  structural rather than tuned (D-115, D-117).
- **entry / term / alias** — an entry's `term` is the CORRECT form; its
  `aliases` are wrong forms that have actually been seen. An alias comes from
  a user's own hand correction, which is why it is exact rather than guessed.
- **tier** — `exact` (the transcript contains an enrolled alias) or
  `phonetic` (it merely SOUNDS like a declared term, same syllable count).
  Two words for two different claims: `exact` arrives ticked in the UI,
  `phonetic` never does.
- **proposal** — one offered substitution: cue, character span, was, now,
  term, tier, key, confidence. **Offering is not applying** — the two are
  separate calls with the user in between (D-116).
- **evidence / confidence** — what the decoder said about its own certainty,
  carried per cue (`avgLogprob`, `noSpeechProb`, `compressionRatio`,
  `temperature`) and per word (`prob`, with `--words`). `null` means **not
  measured**, never "unsure": a transcript recognised before Phase Z has no
  word evidence and the phonetic tier declines rather than firing blind.
- **the confidence gate** — the second, WEAK gate. Thresholds are per script
  (`zh` 0.70, `en` 0.80) because an English term inside a Chinese decode
  scores low whether or not it is right. It bounds how many proposals a
  reader must review; it is never a licence to substitute (D-117).
- **patch / 校正紀錄 (`*.corrections.json`)** — the second of the two copies:
  every proposal (including the rejected ones), why each fired, and
  `sourceSha256` binding it to the exact transcript it was computed from. A
  patch carried to a different file is refused, not applied best-effort.
- **一式兩份** — what replaces the original as the reading copy: the corrected
  transcript plus the record of what changed. **The original itself is never
  rewritten in place** and stays on disk byte-identical.

## Tidying (`mfp tidy`) and the analysis-artifact family

- **整理版 / reading copy** — a transcript with its filler cues left out,
  written as `<stem>.tidy.srt` / `.tidy.txt` plus a `.tidy.json` record.
  Never a replacement: the original is untouched, and the record can rebuild
  it (D-132).
- **語助詞清單 / filler list (whitelist)** — the terms the user has declared,
  at `<outputRoot>/_fillers.json`. The same relationship to `tidy` that the
  glossary has to `correct`: it is the **candidate set**, so an empty list
  removes nothing, structurally rather than by tuning.
- **整句規則 / whole-cue rule** — a cue is removed only when it is NOTHING
  BUT declared terms and the punctuation between them, so 嗯, 嗯嗯, 好好好 and
  OK好 go while 好像, 好不好 and 那個凹凸鏡 stay. Never a substring match:
  the cue must be EXHAUSTED by declared terms. This is what makes 好 and 對
  safe to offer at all (D-132).
- **stage / 一段** — one step of `mfp.refine`'s pipeline over a transcript.
  Two exist: `correct` (index-preserving — the cue count and every timestamp
  survive it) and `tidy` (index-collapsing). A stage decides only WHAT to
  change; where the result lands, what it is called and what record goes
  with it belong to `refine` (D-141).
- **正規順序 / canonical order (`refine.ORDER`)** — index-preserving stages
  before index-collapsing ones, so `correct` always runs before `tidy`. A
  property of the pipeline and never of the caller: `mfp correct --tidy`,
  `mfp tidy --correct` and either tick order in the GUI all produce the same
  bytes under the same name. It is what makes both stage records number the
  SOURCE transcript's cues, which the record states as `cueSpace: "source"`.
- **複合成品 / composite output** — what a run of more than one stage writes:
  `<stem>.corrected.tidy.srt` / `.txt` / `.json` / `.diff.txt`, one
  `place_set` serial for the set, and **no intermediate copy**. A run of one
  stage keeps that stage's own names and record shape unchanged.
- **組合層還原證明 / composition proof** — before anything is written, every
  stage is reversed in turn and the result must equal the ORIGINAL cues, not
  the previous stage's output. `refine_refused` (422) is a failure of this,
  distinct from `tidy_refused`, which is one stage disagreeing with itself
  (P-70).
- **分析產物 / analysis artifact** — anything a verb derives from a
  transcript: the corrected copy, the tidied copy, the composite of both, a
  translation, and the record beside each. Distinct from the transcript itself, which is the only
  thing `_source.json` records. **An analysis artifact is never written onto
  a previous one** — `runs.place_set` gives a re-run its own serial, one
  serial for the whole set so a record always describes the file beside it
  (P-62).
- **子句切分 / clause split** — sending one sentence to the translator as
  several clauses because the engine drops one otherwise. Applies to both
  translate verbs, is invisible to their callers (`translate_texts` rejoins
  before returning), and exists for a target-language fault measured on
  Chinese and absent on Latin scripts (D-130).
- **suspectLines** — the lines a translation may have lost a clause from,
  detected by one fingerprint: a source that ends a sentence and a
  translation that ends a clause. Carried on the outcome, the wire and both
  `--json` payloads. **Empty does not mean complete** — a dropped middle
  clause ends correctly and this cannot see it (D-133).
- **翻譯紀錄 (`<stem>.<flores>.translation.json`)** — the record beside a
  translation, written by both translate verbs: what it was made FROM, the
  engine payload, both languages, and a `summary` of counts (`lines`,
  `clauseSplits`, `suspectLines`, plus `blocks` / `verbatimBlocks` /
  `sentences` for a document). Its `suspectLines` list is **1-based**, like
  every other surface that prints one and unlike `tidy`'s 0-based `cue`
  (D-135). Written through the same `place_set` call as the translation
  itself, so the two can never take different serials.

## External programs and first-use guidance

- **需要的程式 (external program)** — one of the three programs this product
  needs and does not contain: yt-dlp, ffmpeg, Chrome. Named this way in the
  UI because 「相依工具」 is a developer's word for the same set, and the
  panel a stuck user is sent to has to be findable by the phrase they would
  use. `ToolStatus` is the wire shape (D-151).
- **managed copy (受管副本)** — a copy of yt-dlp or ffmpeg that THIS PROGRAM
  fetched into `%APPDATA%/media-fetch-pipeline/tools/`. The only files in
  that directory, each recorded in `installed.json` with the URL and digest
  it came from, and the only ones `mfp tools --remove` may delete.
- **source (of a program)** — WHICH of the possible copies is being run:
  `configured` (a path in `config.json`), `managed`, `path` (whatever
  `shutil.which` finds), or `system` (Chrome, found by reading the registry
  and the filesystem — it puts nothing on PATH). Resolution order is the
  first three in that order. Every status this product prints about an
  external program carries it, because three copies can be present and only
  one runs (D-151).
- **guide (使用說明)** — a one-time explanation of ONE screen, shown the first
  time that screen is opened and never again. Ids live in `TOURS` and are
  the wire values `config.guides.seen` stores; `first-run` is the launch
  dialog and is deliberately not one of them. `seen === null` means "not
  asked yet" and shows nothing — it is NOT the empty list, which means
  "show them all" (D-152).
- **caveat (a guide's)** — the unflattering paragraph rendered outside a
  guide's numbered steps: what the feature gets wrong, what it costs, what
  cannot be undone. Its own block by design — a step 5 is a step people
  skim, and this is the paragraph that decides whether somebody should
  spend the next twenty minutes.
- **fingerprint (of the analysis store)** — a hash of every run marker's
  folder name, mtime and size, carried in `_index.json`. What decides
  whether the index cache is current; it replaced a comparison of
  timestamps, which could not see a run created inside the same ~15.6 ms
  Windows clock tick, nor a deletion at all (P-73).

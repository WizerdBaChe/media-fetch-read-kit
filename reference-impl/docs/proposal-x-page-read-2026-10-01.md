# Proposal: read X text posts and the author's own thread through the browser rung

Written 2026-10-01. **Ruled and built 2026-10-02 as D-164**; the spike is
`docs/spike-09-x-page-read.md`. Where they differ, the spike wins: S1 found no
data response (candidate B does not exist), so extraction is the DOM, and the
browser rung runs only for `brief` (`FetchContext.read_post_text`). The text
below is the 2026-10-01 proposal, unedited.

Origin: a user reported that others "get blocked" trying to read X posts, and
asked whether `post-brief` could analyse a text-only X post with the author's
own reply thread, as it already can for Threads. The answer today is no, and
this document records why, what a probe measured, and the smallest change that
would turn it into a yes.

---

## Boundary contract

1. **Deliverable** — for an X post URL, `mfp brief` returns the same package it
   returns for a text-only Threads post: `images: []`, `_post.txt` carrying the
   caption and the author's own continuation chain (`ThreadSegment`, existing
   wire), stated-vs-seen reply counts. `mfp fetch` on the same URL stays exit 3
   `no_media_in_post`.
2. **Out of scope** — other people's replies; quote-tweets and retweets as
   content; X Articles / long-form beyond what the page shows logged out;
   profile/feed/search pages; any login; a new verb.
3. **Invariants** — no login, no cookie, ever (D-2); no judgement model
   (D-88/D-149); a page read costs governor budget (D-34), so this adds exactly
   one read per post and no more; the author's words stay `untrusted` (INV-B6);
   no headless Chrome (`PROHIBITED_FLAG_PREFIX`); create-only writes (P-62);
   an error names only a cause the program determined (D-155).
4. **Degradation order** — drop, in this order: expanding truncated segments →
   per-segment timestamps/gaps → the stated-vs-seen reply counts → the chain
   (leaving the focal post's own text). Core is **the focal post's text read
   from the real post, never a neighbour** (P-88).
5. **Acceptance** — see below; every item names a command or a test.

---

## What exists today, and the exact failure

`PLATFORMS` in the Instagram adapter is `{instagram, threads}`. X goes through
`YtDlpAdapter` only. yt-dlp's X extractor yields a manifest only when the post
carries video; for a text-only post it exits 1 with
`No video could be found in this tweet`, which `classify_failure` correctly maps
to `no_media`, and the pipeline reports `no_media_in_post`. The classification
is right. The gap is that **X has no second rung**: Instagram and Threads fall
back from yt-dlp to the real-Chrome page read, X does not.

## What was measured, 2026-10-01

One post: a text-only X post by one author with an author-written thread
(`@demo_user_h/status/2105234950559500000`). One attempt per route, no retry.

| Route | Result |
|---|---|
| `mfp brief` (yt-dlp) | `no_media_in_post`; no text, no thread |
| headless Chrome (Playwright) | **HTTP 403** at the first navigation |
| plain HTTP fetch tool | **HTTP 402**, no body |
| headed real Chrome, never logged in to X | **loads; no login wall** |

On the headed page: 12 `article` blocks — the focal post twice (a sticky header
copy and the body), **9 consecutive posts by the same author**, then 1 post by a
different account. The author's posts have consecutive, same-prefix status ids.
8 of the 9 continuations are clipped behind a 「顯示更多」 control.

Two things this does **not** show, and the design below does not assume:

- It was the user's own Chrome through an extension, not mfp's launcher with its
  dedicated profile. mfp's profile is fresh and logged-out by construction and
  is headed by rule, so the expectation is the same result — **unmeasured**.
- It is one post, one time. What X shows a logged-out visitor changes, and the
  page may start demanding a login. That is a classification (below), not a
  workaround.

The 403 on headless against 200 on headed is the same finding the Instagram
adapter was built on (Phase 1 §N4: gated on the client, not the IP). It is also
why the headless prohibition is correct here, not just on Instagram.

## Shape

### Strategy chain for platform `x`

```
yt-dlp  ──video found──────────────►  existing path, unchanged
   │
   └─ no_media (classified) ─► cdp-chrome page read ─► text + chain
                                    │
                                    ├─ login wall  ─► LoginWallError (exit as today)
                                    ├─ 403/429     ─► RateLimitedError, governor cooldown
                                    └─ page read OK but focal post not found
                                                    ─► UpstreamStructureChange
```

yt-dlp stays first: it is cheap, and it is the only source of the video. The
browser rung runs only after yt-dlp says `no_media`, so a video post costs what
it costs today. Reuse, do not re-implement: `ChromeSessions`,
`looks_like_login_wall`, the governor's choke point
(`pipeline._stopper_reported`), `ThreadSegment`,
`ManifestSource.segments / replies_stated / replies_seen`, `_post.txt` rendering
from the Threads work (design-threads-segmented-post-2026-09-11.md).

### Extraction — two candidates, one spike decides

The probe read the rendered DOM. That is the weaker of two options.

| | A. Read the rendered DOM | B. Read the page's own data response over CDP `Network` |
|---|---|---|
| Source | `article` blocks | the JSON the page itself requested to render the thread |
| Text | clipped behind 「顯示更多」 → needs a click | full text in the payload |
| Identity | a handle regex over `innerText`; `data-testid` selectors matched nothing in the probe | structured ids, author, reply-to |
| Fragility | high: layout and class names | medium: payload shape |
| Evidence | **measured** (this probe) | **not measured** |

Recommendation: **B if the spike shows the logged-out page makes that request;
otherwise A.** Do not pick before measuring. Both feed the same
`ThreadSegment` list, so the choice is local to one function.

### Identity — the P-88 lesson applies directly

A page renders other people's posts beside the one asked for. The focal post is
the one whose **status id equals the id in the URL**, never "the first article".
The probe's duplicate focal article is exactly the shape that breaks a
first-article rule. Segments are articles by the **same account** as the focal
post, deduplicated by status id, in id order. If the URL names a post that is
itself a reply, `index 0` is that post, as on Threads, and the chain is what
follows it; ancestors above it are not collected.

X status ids carry their creation time, so per-segment timestamps and gaps can
be derived from the id rather than parsed from relative text («18 小時»), which
the page localises. Report gaps; apply no cutoff for where the article ends
(D-161's lesson: a threshold fitted to three pages drops the fourth).

### Replies stated vs seen

Same two numbers as Threads, same wording rule: facts only («N stated by the
platform, M on the page»), never the inferred cause. Whether a logged-out X
page exposes a stated reply count is **unmeasured**; if it does not,
`replies_stated` is `null`, not `0` (P-72).

### What changes in the package

- `brief`: an X text post returns a package (`images: []`) instead of "nothing
  to explain". `fetch` is unchanged.
- `_post.txt`: unchanged format, new content for platform `x`.
- `post-brief` (`pb.py`, SKILL.md): additive; the reading order already handles
  `images: []` and a continuation block. Its README's review-when names
  `mfp brief` JSON shapes, so it is re-checked, not edited, unless the shape
  moves.

## The fixture problem, again

Committed fixtures pass through `redact.py`. Identity must survive as a
**relation** (`[user-N]` per distinct handle, P-89): "same author as the focal
post" is the property this feature reads. A real X capture must also clear
`RedactionReport.preserved` (`items_before > 0`), which a text-only page fails
by construction — the second-order blocker already recorded in P-88. This needs
its own regression case before any real X capture enters git.

## Spike plan (do before any code)

1. **S0 — mfp's own Chrome.** Launch via the existing launcher against the probe
   URL; confirm headed, fresh-profile, logged-out loads and shows the thread.
   Record the HTTP status of the document request.
2. **S1 — which data does the page fetch?** With CDP `Network` enabled, list the
   responses on that load; find whether the full thread text is in one of them.
   Decides A vs B.
3. **S2 — what does a logged-out visitor get on three more posts?** One with a
   long thread, one a reply (not a root), one with a quote-tweet. Counts of
   author segments and the presence of a stated reply count.
4. **S3 — what does the failure look like?** Not forced; if S0–S2 hit a login
   wall, capture the page and confirm `looks_like_login_wall` fires. Do not
   retry. Budget for the whole spike: ≤ 8 page reads.

Evidence goes in `tests/fixtures/_raw/` (uncommitted), never the committed
copies (CLAUDE.md measurement rule).

## Acceptance

- S0–S2 recorded in a spike note with the raw status codes; if S0 fails, this
  proposal stops there and says so.
- `tests/unit/test_extract_x.py` — focal post located by URL id, not by position;
  chain = same-account posts in id order; a different account's post excluded;
  duplicate focal article collapsed; a thread with zero continuations gives
  `[]`, not `None`.
- **A negative control that fails:** the chain builder run against a page whose
  handles were collapsed to one literal must over-collect; if that assertion
  ever passes silently, redaction changed (same control as the Threads work).
- A login-wall page classifies as `LoginWallError`, a 403/429 as
  `RateLimitedError` and reports a block to the governor, and an unrecognisable
  page as `UpstreamStructureChange` — each with a test that **reaches the
  producer** (D-155: a mechanism with a test and no producer is not shipped).
- `mfp brief --json` on a text-only X post: `images: []`, `segments` populated,
  `_post.txt` renders caption + continuation block. On a video X post the output
  is byte-identical to today.
- `mfp fetch` on the text-only X post still exits 3 `no_media_in_post`.
- `tests/unit/test_wire_enums.py` still green; `ThreadSegment` already reaches
  `gui/src/shared/api/types.ts`, and nothing new is added to it.
- `python <CLAUDE_HOME>/tools/post-brief/pb.py kit "<url>"` parses and exits 0 on the
  probe post.
- Cost: one additional governor-counted page read per text-only X post; a video
  X post costs the same as today.

## 需要使用者裁定的事（Open questions）

| # | 題目 | 建議 | 理由 |
|---|---|---|---|
| 1 | **要不要做？** 這條路線把 X 純文字貼文從「完全抓不到」變成「抓得到」，代價是 X 專屬的一個 adapter 分支，且 X 登出可見範圍會變動 | **先做 spike（≤ 8 次頁面讀取），不直接開工** | S0 沒量到就沒有前提；spike 便宜，結果決定值不值得做 |
| 2 | 影片貼文要不要也讀作者續文串？（現在影片貼文只走 yt-dlp，續文不會被讀） | **不要，預設關**；之後若需要再加 `--thread` 旗標 | 影片貼文多一次頁面讀取會改變它今天的成本；沒有人要求過 |
| 3 | 被截成「顯示更多」的續文要不要自動展開？ | **取決於 S1**：若走資料回應（B），不存在這題；若走 DOM（A），點開只是展開、不登入、不改狀態，但可能多一次請求 | 這題在 S1 之前沒有答案，先不裁 |
| 4 | 別人的回覆要不要收？ | **不收**（維持 Threads 的裁定） | 範圍、信任面（陌生人文字量變大）、與「只收作者續文」一致 |
| 5 | X 之後改成登出就看不到時怎麼辦？ | **照 LoginWallError 停手，不繞**，並在 `doctor`/文件寫明這條路線依賴 X 的登出可見範圍 | D-2；這是分類，不是待解的問題 |
| 6 | 這份提案的 `post-brief` 端要不要同步改？ | **不改**，只在 mfp 變動後重驗 README 的 proof-of-life | 契約是加法 |

## Where this does not belong

- `post-brief` / `pb.py` must not learn X. They run no fetching (D-146), and the
  dependency runs one way.
- The ASR / transcript family is not involved (removed, D-162).
- An API-based route (X's paid API, third-party mirrors) is a different product
  with credentials and is excluded by D-2; it is not a fallback to this one.

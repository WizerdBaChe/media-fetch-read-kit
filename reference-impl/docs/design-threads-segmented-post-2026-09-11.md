# Segmented posts: the author's own continuation chain

Design for **B**, written 2026-09-11 after **A** (P-88) shipped. Not built.

A Threads author who has more to say than one post holds replies to their own
post and keeps going: `1/n` in the post, `2/n … n/n` in the reply column, all
by the same account, seconds apart. The product reads the first segment and
nothing else, and nothing in `src/` has ever had a word for the rest.

---

## Boundary contract

1. **Deliverable** — `Manifest.source` carries the author's own continuation
   chain as ordered, structural data; `_post.txt` and `BriefUntrusted` render
   it; `mfp brief` is the surface that exposes it. No new verb, no new
   network request.
2. **Out of scope** — other people's replies; a verdict on whether the chain
   is one coherent article; Instagram (no comparable shape measured);
   fetching more reply pages than the first page carries.
3. **Invariants** — `mfp` runs no judgement model (D-88/D-149); no login
   (D-2); a probe costs budget and this adds none (D-34); the author's words
   stay `untrusted` (INV-B6); create-only writes (P-62).
4. **Degradation order** — drop, in this order: per-item media → the
   `_post.txt` rendering → the wire field. Core is the ordered chain on
   `Manifest.source`; without it nothing else has anything to render.
5. **Acceptance** — every item below under "Acceptance", each naming a path
   or a command.

---

## What was measured, 2026-09-11

Two real captures. `DemoShrD6` (`@demo_user_g`, the post the user asked about)
and `DemoShrA03` (`@demo_user_j`, committed). Both text-only.

| | `DemoShrD6` | `DemoShrA03` |
|---|---|---|
| root `direct_reply_count` | 8 | 41 |
| reply nodes present in the payload | 8 | **28** |
| author's own chain | 3 | 4 |
| gaps within the chain | +3s, +5s | +3s, +4s, **+6932s** |
| `taken_at` ties | 0 | 0 |
| continuation carrying media | none | none |
| `n/n` marker inside the caption text | **none** | **none** |

Five things follow, and each of them removes an option that looked obvious.

**1. The `n/n` markers are not in the text.** The user's own paste showed
`1 / 3` at the end of each segment, so parsing it was the first idea. It is
not there: a regex for `\d/\d` over the tail of every caption matched nothing
on either capture. Threads renders the indicator itself from the thread
structure. **There is no marker to read**, so identification rests entirely on
authorship and order — which is fine, because those are exactly the fields
that survive and exactly the kind of thing this tool is allowed to determine.

**2. `reply_to_author` separates a continuation from an answer.** In
`DemoShrD6`, three nodes have `user == reply_to_author == demo_user_g` and two
have `reply_to_author` naming a commenter. The ruling ("only the author's own
continuation") is therefore not a heuristic — it is a field.

**3. A self-reply is not always a continuation, and no threshold may be
invented for it.** `DemoShrA03`'s fourth self-reply lands 6,932 seconds after
the third, against 3–4 second gaps for the real continuations. Three orders of
magnitude — and n=2 posts. Inventing a cutoff from two data points is the
tuning this project keeps declining (D-155's cooldown note is the precedent).
**So the gap is REPORTED, never applied.** `mfp` emits the ordered chain with
each item's gap; deciding where the article ends is a judgement and belongs to
the reader. This is the D-146 seam applied without an exception.

> Measured after this document was written (2026-09-11, same day): a third real
> page, `DemoPostO14` (five parts), opens with a **14 second** gap. The 3–4 s
> figure above is the n=2 reading and is left as written; the live numbers are
> 3–14 s over 8 gaps on 3 pages, in D-161. A cutoff fitted to this paragraph
> would have dropped a real continuation on the next page seen.

**4. The payload carries one page of replies, not all of them.**
`DemoShrA03` states 41 direct replies and ships 28 nodes. The author's own
continuation was complete in both samples because it is posted within seconds
and sorts to the front — but that is an observation about two posts, not a
guarantee. The chain is therefore **reported with its own completeness
signal**, never implied to be whole.

**5. The committed fixtures cannot test any of this, and would pass anyway.**
This is the trap worth the most attention. `redact_html` rewrites every
username to the same literal `[redacted]`, so `user == reply_to_author`
becomes true for **every** node: the same page that has a 4-post chain in
`_raw/` reports a **29-post chain** in `tests/fixtures/threads/`. That is not
the instrument reporting absence, which `CLAUDE.md` already warns about — it
is the instrument manufacturing a **false positive**, and a test written
against the committed copy would go green while measuring nothing at all.

---

## Shape

### Wire

```python
class ThreadSegment(BaseModel):
    """One post in the author's own continuation chain."""
    post_id: str            # the segment's own `code`
    index: int              # 0 = the post named by the URL
    text: str | None        # caption; UNTRUSTED, same as `caption`
    timestamp: str | None   # ISO-8601 from `taken_at`
    gap_seconds: int | None # since the previous segment; None for index 0
```

```python
class ManifestSource(BaseModel):
    ...
    #: The author's own continuation chain, `[0]` being this post. Empty when
    #: the post has none. NEVER other people's replies.
    segments: list[ThreadSegment] = Field(default_factory=list)
    #: How many direct replies the platform SAYS the post has, against how
    #: many reply nodes the page actually shipped. A chain assembled from a
    #: partial page is still correct as far as it goes and must not be
    #: presented as complete.
    replies_stated: int | None = None
    replies_seen: int | None = None
```

`segments` is empty, not absent, for an ordinary post — a missing list is an
error and an empty one is an answer (P-72), and every consumer can iterate
without a null check.

### Extraction — `extract.py`

```python
def author_chain(html: str) -> list[ChainNode]:
    """The canonical post, then every later post by the same author whose
    `text_post_app_info.reply_to_author` is that same author, in `taken_at`
    order. Structure only; no opinion about where the article ends."""
```

Built on what A already installed: `canonical_post_code` names the post,
`locate_post_node` finds it without needing media, and the author comes off
that node. The chain walk needs no new page access of any kind.

### `_post.txt`

Segments render as their own block, after the caption, before alt text:

```
--------------------------------- caption ---------------------------------
<segment 0 text>

------------------- continued by the same author (2 more) ------------------
[2] +3s  DemoPostP15
<segment 1 text>

[3] +5s  DemoPostQ16
<segment 2 text>
```

The header states the count so a reader who sees two blocks knows whether a
third was expected. The gap is printed because it is the one signal that
distinguishes a continuation from an afterthought, and the reader — human or
agent — is the layer allowed to weigh it.

### Interaction with A, which is not optional

A prunes any media node whose `code` names a different post, subtree and all.
**Every continuation post has a different `code` by definition.** If a
continuation ever carries an image, `find_media_nodes` will skip it, and that
is currently correct — `Manifest.items` means "this post's media". Extending
media to the chain is a separate decision and is **out of scope** here; the
degradation order above puts it first to drop for that reason. Neither
measured capture has a continuation with media, so there is no evidence to
design against yet.

---

## The fixture problem, and the only two honest ways out

B cannot be tested against `tests/fixtures/threads/` as it stands. Options,
in order of preference:

1. **Make redaction identity-PRESERVING rather than identity-destroying.**
   Map each distinct username to a distinct stable pseudonym
   (`user_a1b2` from a digest) instead of one shared literal. The leak check
   is unaffected — a digest is not the handle — and every relation the
   payload encodes survives. This is the option that also unblocks anything
   else that ever needs to know two nodes share an author.
2. **A synthetic fixture** written to the shapes recorded here. Cheap, and it
   is what `test_extract.py` already does — but it encodes the same
   assumptions as the code under test (P-13), which is precisely why
   `test_real_fixtures.py` exists.

Do 1, and keep 2 as the unit-level companion. Note the second-order blocker:
`RedactionReport.preserved` requires `items_before > 0`, so a text-only page
can never be committed as a fixture at all — that gate has to be dealt with
before **any** real capture of this class enters the repo. Recorded as a
finding in P-88; it needs its own regression case, because relaxing a gate
that guards what may enter git is not a free change.

---

## Acceptance

- `tests/unit/test_extract.py::TestAuthorChain` — the chain is the author's
  own self-replies in `taken_at` order; a self-reply to a COMMENTER is
  excluded; another author's reply is excluded; a post with no replies gives
  `[]`, not `None`.
- The 6,932-second addendum in `DemoShrA03` is **present** in the chain with
  its gap reported. A test asserting it was filtered out would be pinning an
  invented threshold.
- `tests/unit/test_real_fixtures.py` — against an identity-preserving
  capture, `DemoShrD6` yields exactly 3 segments in the order
  `DemoPostF06 → DemoPostP15 → DemoPostQ16`.
- A negative control that FAILS: run the chain builder against the current
  identity-destroying redaction and assert it over-collects (29 for
  `DemoShrA03`). If that assertion ever passes silently, the redaction
  changed and the fixture story needs re-reading.
- `tests/unit/test_wire_enums.py` — `ThreadSegment` reaches
  `gui/src/shared/api/types.ts`, which is hand-mirrored on purpose and whose
  drift is a runtime `undefined`, not a compile error (P-74).
- `mfp brief --json` on a segmented post shows `segments` with 3 entries and
  `_post.txt` renders all three; on an ordinary post `segments` is `[]` and
  `_post.txt` is byte-identical to today's.
- `python <CLAUDE_HOME>/tools/post-brief/pb.py kit "<url>"` still parses — the
  contract it reads is additive.

## 需要使用者裁定的事（Open questions）— 三題全數結案 2026-09-11

1. **續接貼文如果帶圖，要不要抓？** → **抓**（使用者裁定：要抓續圖）。
   語義改變用一個欄位擋掉而不是用一句說明：續圖以 `segment_index > 0` 進
   `Manifest.items`，預設 0 讓所有既有生產者維持原意，「這則貼文的媒體」仍然說
   得出來——就是 `segment_index == 0`。
   **實作時撞到的第二層**：純文字 `1/n` 加後續帶圖是這一類最常見的形態，而
   `extract_post_or_raise` 會在續接串被讀到之前就丟 `NoMediaInPost`。分類器對
   「URL 指的那則貼文」是對的，對「整串」是錯的，所以 `_try_chrome` 捕捉這一種
   錯誤、帶著續接串重問一次，有續圖才不 raise。`UpstreamStructureChange` 不
   捕捉——一個結構跑掉的頁面不會因為多讀一點就變好。
   續圖被丟掉的方形裁切也併進 `Manifest.excluded`，否則續圖會是這個 adapter 裡
   唯一一個「有東西被濾掉而沒人說」的地方。
2. **回覆只有一頁時要怎麼說。** → 說，而且只說兩個數字。決定與逐字措辭在
   `docs/UX_WALKTHROUGH_2026-09-11.md`（UX-1＋audience-fit 提案表）。核心：
   `41 stated by the platform, 28 present on the page` 是事實；「你的續接串可能
   不完整」是程式沒有判定的因（D-155），而且少掉的 13 則大部分是別人的留言。
3. **`_post.txt` 的續接區塊要不要含 `gap`。** → 含，格式化成人看得懂的單位。
   依 decision-point contract §5：技術細節的去留看「下一個決策需不需要」，而讀者
   在這裡的下一個決策就是 mfp 拒絕做的那一個。`models` 裡維持 int 秒。

延伸到 GUI（本輪一併做）：`PostWorkspace` 只印 `caption` 就是把 1/3 當成全文，
所以 `BriefUntrusted` 多了 `continuation`，GUI 把後續段落印在同一個 untrusted
區塊裡並說明共幾段。`handoffText` 不變——它只指名檔案，不貼內文（INV-B6）。

仍然待測（不是待裁定）：真實的「續接貼文帶圖」案例。本輪的續圖路徑由合成
fixture 證明接線正確（P-13 標明），沒有任何真實頁面走過它。

# media-fetch-pipeline — decision & process journal

Decisions record the option **not** taken and why. Process entries record
walls hit, so they are not hit twice.

## Now

**Frontier (Phase Z18, 2026-09-09 深夜) — 接縫已經是真的了，而且產品分裂這件事
現在有兩條 session 在跑。** 三件事落地：字幕回報依裁定重寫並拆出
`caption_list_unavailable`（exit 1 / HTTP 503）＋唯讀查詢有了自己的 `lookup:` 桶
（PR #14）；這個 repo 自己的儀器與證據搬回自己家（PR #15）；**`runs.py` 依使用者
裁定拆成兩份（D-160，PR #16）——交接卡 §5 唯一的阻塞解除了**。四層全綠：
pytest 2785／gui check 763／geometry 53／conformance 14，`release/windows` 已依
D-100 重建並蓋章在 `6351e04`（＝目前 HEAD）。

**程式碼那一半的搬遷不在這條 session 手上。** 使用者裁定「另一個 AIWork 中的併行
SESSION 是否有處理，沒有你再動」——量過：`<WORKSPACE>/local-transcript-maker` 在
2026-09-09 21:59 有 commit、22:07 還在寫檔，工作樹是髒的。所以那邊由那條 session
負責，這邊不碰，交接卡也歸它管。**這一邊做的是 mfp 自己的那一半**：接縫拆好、
儀器歸位、紀錄整理。注意 ltm 自己的 CLAUDE.md 有 R5/R8/R10（不得 import mfp、
不得共用磁碟語彙、沒有 migration verb），所以那不會是一次「把檔案複製過去」，
而是一次現況等值的重寫（R7）。

**紀錄整理做完了，但有一項做不到，理由要留著。** `D:\output\` 現在只剩使用者自己的
媒體與三個產品的輸出樹：結構模型 bundle 進了 `tools/state-model/`（行數重量過，
是四項過期不是一項；兩張圖重畫，兩支檢查器 ALL GREEN，5＋6 根針全部 FIRED），
spike-08 的原始證據進了 `docs/evidence/`。`%APPDATA%` 裡那份 2026-08-23 的佇列
是 `scripts/seed_demo.py` 的示範資料（12 筆全部 `seed-NN`，沒有一個 `.part` 還在），
已用產品自己的 `clear_all()` 清掉並留下時間戳備份。**原本要把「跑過的」UAT 移進
archive，沒做**：22 份裡只有 3 份留下判定，其餘證據不足以說「這份結案了」。索引在
`docs/uat-INDEX.md`，照實記「未跑／部分／無記錄」。

**Frontier (Phase Z17, 2026-09-09 晚) — 字幕開關已交付，並且順手抓到三個既有缺陷。**
GUI 現在到得了 `--write-subs`（D-159：只有開關，沒有語言；全域預設＋每次加入可覆寫）。
做這件事的路上量到三件跟字幕無關的舊帳，都已修並各自帶一根針：worker 讀的是它出生
時的設定，所以品質與輸出資料夾一直也沒生效（P-81）；標頭對齊閘門的判準是一個絕對
像素預算，對 34px 的列剛好踩在界線上通過（P-82，改成位置無關的重疊判準）；
`captions.video_metadata` 是 D-34 定義下的 probe，卻一年沒付過 budget（P-83）。
P-80 留下的那個問題有答案了，但是**回報層的答案**：YouTube 的自動字幕空清單
被當成「問不到」而不是「沒有」（P-84），成因仍未確立，程式碼裡也沒有任何一句宣稱
成因。**這一輪還沒做的**：`release/windows` 重建（D-100）、`tests/conformance`、
以及使用者指名的單一份 UAT。

**Frontier (2026-09-09) — 這個檔案從今天起只講 mfp 一個產品 (D-157).** 逐字稿
家族要抽出成 `local-transcript-maker`，而 2026-09-08 那一天有兩條 session 在同一
棵樹上工作：一條在做 mfp 的 Z15，一條在寫另一個產品的 CIM/PIM。使用者點名這件事
打破了「一個專案一個調整」的紀律，並且是管理問題而不是技術問題。所以規則是**文件
住在哪個 repo，就代表它屬於哪個產品**，沒有例外；唯一跨界的物件是交接卡
`docs/handoff-local-transcript-maker-2026-09-09.md`，而它的第一個步驟就是把自己
連同 CIM、PIM 一起搬走——用過一次之後 mfp 的 `docs/` 就不再有別的產品的文件，這是
它的驗收條件。

**這一刻的真實狀況，逐項有證據**：`D:\output\mfp-state-20260909\`
（**路徑已過期——2026-09-09 深夜搬到 `tools/state-model/`，見最上面的 Z18；下面
那個 FAIL 也已了結，而且是四項不是一項**）。`model.json`
是結構的權威來源（48 個模組、7 個分區、接縫、14 列狀態），`verify.py` 拿它去對
`tests/unit/test_layering.py` 與檔案本身的行數，`calibrate.py` 用五根針證明那個
檢查器會失敗。要問「現在到底是什麼狀態」，跑 `verify.py`，不要引用任何一份摘要。
量到的事實（**這一段是 2026-09-09 早上量的，當晚已被下面那行取代**）：0 行移出，
`<WORKSPACE>/local-transcript-maker` 尚未建立，交接卡尚未使用。

**更新（2026-09-09 晚，量過）**：`<WORKSPACE>/local-transcript-maker` **已建立**，
裡面有交接卡點名的三份文件（交接卡本身、CIM、PIM）加上四份驗證紀錄——文件那一半
的搬遷已完成，交接卡已使用一次。**程式碼那一半仍然是 0 行移出**：`src/mfp/` 還
握著整個逐字稿家族，`runs.py` 的歸屬仍等使用者裁決。所以「一份文件住在哪個 repo
就屬於哪個產品」現在是真的，「一個 repo 一個產品」還不是。`verify.py` 這一輪跑出
一個 FAIL，`runner.py: says 1300, file has 1354`——那是 P-79 加了兩個函式之後
快照裡的行數過期，不是結構變了；那個 bundle 放在 `D:\output\`（使用者的媒體輸出
根目錄）本身也是個放置問題，一併留著等裁決。

**mfp 這一邊還欠的**：~~GUI 字幕開關~~ **已交付 2026-09-09（D-159），見最上面的
Z17 frontier。** **Z15 人工驗收 2026-09-09 通過**——
`DemoYtId004` 實跑 `mfp fetch --write-subs`，manifest 記的是 `kind: "captions"`
而非 `auto-captions`，`zh-TW` 195 條、15,370 B 落在影片旁邊。同一輪 `--write-subs`
也在 YouTube 以外測了：Bilibili `BV1Demo9x7Gj` 與兩支 Instagram Reel 都是零字幕軌，
三支都正確說「no captions offered」、照常下載、exit 0——那三支的字幕是燒進畫面的
像素，不是軌道，所以「沒有」才是對的答案。**而這輪驗收抓到兩個真缺陷，見 P-80。**
**已了結（2026-09-09）**：`vadSeconds > audioSeconds`
這個給使用者看的錯數字已修，原因與校準見 P-79；9/4 的 0.1.0 一對 exe 加 blockmap
（215.6 MB）已直接刪除——使用者當日明示本次不進 `archive/`，理由是 archive 太多
會混亂，這是對「永不刪除」那條常規的一次指名覆寫，不是新的常規。逐字稿家族
還沒動，所以 1.0.0（建於 `110b918`）仍然是當前的——家族真的離開時那是**新的
release 線**，不是重建這一條。

**接縫上唯一沒解決的是 `runs.py`**：機器判它 CORE 而且沒錯（它不 import 家族任何
一個模組），但內容整份是逐字稿的形狀，要走的十個模組全靠它落盤。匯入圖閘門看不見
這件事，因為它只看誰 import 誰。歸屬由使用者裁決，選項寫在交接卡 §5。

**Frontier (Phase Z15, 2026-09-08)**: `mfp fetch` can save a video's caption
track (`--write-subs` / `--sub-lang`), and the default is the language it was
SPOKEN in -- a translation has to be named (D-156, carrying D-146/P-49). The
track is taken from the probe payload and transferred as a `SidecarAsset`, so
it costs no request the media read had not already paid for (D-34); a second
`yt-dlp --write-subs` run was the obvious route and was rejected for exactly
that. Measured first: our own client GETs a YouTube caption URL at HTTP 200,
so yt-dlp's `impersonate: true` on those rows is a hint, not a condition.

**This settles which side of the seam `captions.py` is on.** It is CORE now,
not an extension, because fetching a track is acquisition under D-149's
criterion and it is what a URL-to-files tool still needs after the transcript
family leaves as `local-transcript-maker` (the CIM in
`docs/concept-transcript-tool-2026-09-08.md`). `cues.py` did NOT follow --
parsing a file and ruling on cue identity is analysis -- and the layering gate
now fails on `captions` importing `cues` rather than trusting a reviewer to
notice. Use that pair as the worked example when placing the next verb.

**Frontier (Phase Z10, 2026-09-01)**: the output root held SIX kinds of thing
separated by a leading-underscore convention, and the convention was not being
maintained -- `_staging/` appears in no module, is empty, and nobody noticed.
The user's ruling is that provenance decides the tree: who wanted a file to
exist, never what its extension is (D-142). `mfp.runs` is now the analysis
store rather than the transcripts' home; `brief` and `stack` stopped writing
into the download tree, where their output had been indistinguishable from
something the user downloaded by name; the glossary and filler list moved to
a reference root of their own, adopted by copy so a half-done move cannot
leave the corrector with no whitelist.

`mfp.index` answers「有沒有分析過這件事」and nothing else (D-145). It reopens
D-122's rejection of an index, NOT D-136's marker ruling -- the two look alike
and the difference was checked rather than assumed, then written into
`record_transcript`'s docstring where the next audit will meet it. `INV-P7`
answers D-122's objection by refusing the cache a repair path.

貼文解說 is the fourth 延伸工具 (D-144), and the desktop does the tool half
only: it prepares the package and takes an explanation back, because this
program runs no model and the panel says so on screen. `SKILL.md` split
678 -> 231 lines plus one file per tool (D-146), with the boundary enforced as
an import graph rather than a review note -- 19 verbs, 8 core, the 逐字稿
family alone 4.5x `download.py`.

**Two corrections worth carrying.** `INV-P3` as first designed refused any
`--out` outside a store, which fought the user; an ordinary export is not
pollution, so it now refuses exactly the download tree. And `mfp stack` had
been raising ImportError since 3a1a550 -- two days, 2,500 green tests, hidden
because no test invoked the handler and the GUI reaches the feature through
`routes_stack.py`, whose imports were correct.

D-148 names the seam for the second pass without building it: a promotion
produces an ASSET, its destinations already have owners, and mfp records
`tier` plus an opaque pointer it never parses.

**Frontier (Phase Z3, 2026-08-29)**: five items from one UAT round, four of
them the user's list and the fifth a question asked at the end of it. The
question was the important one. **The transcript on screen had been deleting
repeated lines since the first caption file** — 158 cues in the user's `.srt`,
113 on screen, 「好」×23 collapsed to one (P-59). It survived every layer built
to catch that class, because all of them inspect the FILE and the deletion
happened in the reader. The repair decides per file (`stack.is_rolling`)
rather than per call, and it also aligned two countings that had silently
disagreed: 「第 N 句」 in a correction now names the sentence on screen.
The other four: output is one folder per analysis with no digest in any name
a person reads (D-122/D-123); the glossary is editable, by one component
rendered in two places (D-124); a proposal is shown as the sentence it
produces with the change marked (D-125); and there is one step of history,
carrying workspace state rather than arguments (D-126/D-127).
`_captions/` is neither migrated nor read any more (P-60).

**Frontier (Phase Z2, 2026-08-28, later the same day)**: the ASR readiness
SURFACE was audited and repaired before its UAT ran. The trigger was a
screenshot: 「引擎已就緒」 and 「還不能用」 in one viewport, reported as a
state-sync bug. It was not one — `asr_models.readiness()` is still the single
judge and `doctor` still delegates to it. Every defect was in the
PROJECTION: regions answering one question from different fields, with no
visual cue that some lines describe a COMPONENT and others a CAPABILITY
(D-120, D-121). Seven contradictions found, two more created and caught
during the repair. The worst was invisible to 2,033 green tests — a
configured-but-broken engine rendered as 「尚未設定」 in the same row as
「在這裡設定的」, because `engine.present` is a boolean over a three-state
thing and no fixture ever set `path` and `problem` together (C1).
P-57 is the seam that produced it: two suites, one on each side of a contract
neither read; there is now a cross-language test that fails when a name is
added on one side only. P-58 is the repair reintroducing C4 and only the
rendered picture seeing it. Model: `docs/asr-readiness-view-model.md`
(canonical); picture: `docs/asr-readiness-map.html`; checklist updated in
`docs/uat-asr-setup.md` (items 21b, 21c, 32, 33b, 33c are the new ones).

**Frontier (Phase Z, 2026-08-28)**: post-hoc term correction is BUILT and
released, after D-115 refuted the version of it that took its terms from the
transcript. What changed is not the argument but the SHAPE, and it came from
the user: original untouched → a button that asks → a per-span diff → hand
correction and enrolment → confirm, then two copies (D-116). The hand
correction is the training signal — the wrong form becomes an alias, so the
same drift is matched exactly next time rather than guessed at.

**Two gates in series, and the weak one is the confidence** (D-117). Measured
over 1,190 words of audio whose text is in version control: CJK AUC 0.951 but
**precision 59.8%** at the shipped 0.70 threshold; Latin AUC 0.757, precision
34.1% at 0.80. Two thresholds because one would be a lie about one of the
scripts. **The AUC is the wrong ruler** — Qiu et al. 2021 report ROC-AUC
0.873 with PR-AUC 0.280 for the same signal — and Naderi et al. 2024 ran this
exact experiment on large-v3 with a 0.7 gate and WER still got worse. **The
whitelist is what makes it safe**; the threshold only reduces how much a
person has to read. Both were shown load-bearing by removing them one at a
time: `任何事情 → 任合適情` reappears with either gone, and with neither.

Two things deliberately NOT built, each with its trigger written down:
cross-system disagreement (D-118 — ~21% precision at useful recall, measured
on an 8-system ensemble; we would have two correlated ones) and the n-gram
LM / Viterbi / beam search the IME literature suggests (D-119 — the whitelist
leaves 0–2 candidates per span, so beam search solves a problem this does not
have; swap point is `score_context()`). P-55 records the lever this
deployment cannot reach: in-decoder biasing is far stronger and
faster-whisper exposes no such surface.

**Lineage**: Phase W found transcription had never worked past two minutes
(D-101..D-105) and that `initial_prompt` was deleting every English word
(D-106, P-50). Phase X answered it structurally — steering, an inspection
stage over the text (D-109), a conformance runner that knows what was said
(D-110), and a rule that a check may only fire where a baseline exists
(D-111). Phase Y found VAD deleting a whole speaker and added the two-rung
ladder (D-112..D-114).

**Measured on this machine, 2026-08-28** (RTX 5070 Laptop, 8 GB VRAM,
large-v3 float16):
- **7.7–8.0x realtime.** A 36-minute file took 288 s; a two-hour talk show is
  therefore roughly 15–16 minutes, not hours.
- **Peak host memory ~3.2 GB, and it barely moves with duration** -- 3155 MB
  for 4.9 minutes, ~3270 MB for 36 minutes. The model dominates; length adds
  ~100 MB per half hour. The 2-hour fear was unfounded.
- **Context resets are common**: ten in a five-minute recording.
- **6% of Chinese cues are sentence fragments**, which is why translation was
  left alone.

**Phase V before it**: the transcription feature grew a setup surface and a
second capability. Speech recognition and translation are two independently
available things behind one engine environment, each naming the KIND of model
it needs, and a model folder is judged by reading twelve bytes of its header
rather than by trusting its name.

**Premises**
- *P-env, verified*: engine `<WORKSPACE>/Local-AI-Transcriber-Pro\.venv`
  (faster-whisper 1.2.1 / CTranslate2 4.7.1 / tokenizers 0.22.2; NO
  transformers, NO sentencepiece), one CUDA device. Model home is now
  `D:\output\MediaGrabbed\_models`, holding a junction to large-v3 and a real
  `nllb-200-distilled-1.3B-ct2-int8`. Re-verify before trusting: a junction
  breaks if the neighbour project's folder moves.
- *P-env, verified 2026-08-28*: `pypinyin 0.55.0` is now a real dependency
  (840 KB wheel, **+0.65 MB on the installer**, measured against the previous
  build). It ships its own PyInstaller hook and `phoneticKeys: true` was
  confirmed **in the packaged exe**, not only in the source tree. Optional at
  runtime: without it the exact tier still works.
- *P-intent, user*: translation must never be bound to the same task as
  transcription — original first, explicit ask, separate verb (D-98).
- *P-intent, user*: a correction must be SEEN before it is applied, the
  original is never rewritten in place, and a guess is never pre-accepted
  (D-116). This is a ruling, not an inference — it overrode D-115's "not
  built" by changing the shape rather than the argument.
- *P-validity, ASSUMED not verified*: "一式兩份" was interpreted as
  *corrected transcript + correction record*. If that reading is wrong, only
  `correct.write_pair()` and one GUI label change.
- *P-validity, verified*: the corrector's thresholds were calibrated on
  synthesized and noise-degraded audio whose text is committed. **No labelled
  real long-form corpus exists**, so if a real recording's confidence
  distribution differs the thresholds need recalibrating — the whitelist tier
  is unaffected either way.
- *P-validity, verified*: the byte-level inspector was measured against BOTH
  real models. The translation half was measured end to end after the user
  authorised the 1.4 GB download.

**Open**
- **A live defect in the DOWNLOAD path (P-49), now with its cause named**:
  `mfp fetch` takes whatever audio track yt-dlp picks, and for a video
  carrying AI dubs that can be a dubbed one. Confirmed 2026-08-28 on
  `DemoYtId005`: **21 `dubbed-auto` audio tracks with `[ar]` enumerated
  first**, and `140-20` is the English original marked `(default)`. Still a
  format-selection decision, still not fixed.
- **UAT is the standing debt, now FIVE documents**:
  `docs/uat-post-correction.md` (25 items, newest — **section D is the only
  place the value of the corrector can be judged; item 10 failing means the
  feature must be disabled**), `docs/uat-long-audio.md`,
  `docs/uat-asr-setup.md` (44 items), `docs/uat-brief.md`,
  `docs/uat-stack-m3.md`. **Nothing in the GUI half of any of them has
  been seen by a human eye.** Phase W is the argument for why that matters: a
  defect that made the feature useless past two minutes survived a green
  suite, four review rounds and a checkpoint, because nobody had run a long
  file.
- **Sentence-level FPR and F0.5 are adopted in principle and unimplemented.**
  Yu et al. 2024 §2 and Ng et al. 2014 §3 give the metrics; both need a
  labelled regression corpus that does not exist here. The 49 corrector tests
  are their discrete version.
- **Glossary length has no ceiling and no measurement.** The biasing
  literature says benefit decays and turns negative as a list grows; nobody
  has measured where that starts here.
- **`chinese.wav` — a conformance fixture — ends in 17 invented words**
  (P-56). A ninth conformance test now catches it, but the underlying
  behaviour is the engine's and is not fixed. Confidence is blind to
  invention: the highest-scoring wrong words in the whole measurement were
  0.999 and 0.998, both from that hallucination.
- **One user ruling wanted**: NLLB writes Latin punctuation into Traditional
  Chinese output and converts script without regional vocabulary. A
  deterministic punctuation pass was NOT applied, because it changes output
  the user has not seen.
- Branch `feat/transcribe-audio`, not merged, no remote.
  pytest **2033 passed, 2 skipped**; vitest **473**; conformance **9**;
  electron 35; Playwright 4. Released at `5415c16`, dirty 0, portable
  107.5 MB / setup 107.7 MB.

The user is offline and authorised continuous execution: checkpoint per
milestone, third-party review per major segment, stop only for a genuine user
decision; cheapest option where money is involved, middle option where
resource use is.

**What changed most recently** (D-88..D-93, P-39, P-40). Phase T designed the tool's
stated purpose -- hand an AI an Instagram URL, get the post explained back --
and wrote no code. `mfp` performs no analysis (D-88): the caller already has
vision, so the contribution is an exit plus a destination, `transcript`'s shape.
One fetch at one balanced rung serves both analysis and archive (D-89, user,
after measurement killed the two-fetch plan). The explanation appends to
`_analysis.<lane>.md` beside the media (D-90). `--lane` is recorded, never
derived (D-91). And a square crop is not a rendition (D-92) -- which caught a
proposed default that would have permanently archived every portrait photo with
its top and bottom cut off. **A live defect is still live**: `mfp fetch
--policy smallest` on an Instagram photo post returns the same file as `best`,
because the item-level venncode tag stamps one fabricated rung on all thirteen
candidates. PSM M0 fixes it. Then ADR-B1 was ruled and its premise immediately
retracted (D-93, P-40): the sizes were declared in the URL's `stp` parameter all
along, so `probe` gets the whole ladder for free and the ranged GET demotes to a
fallback. P-40 is the lesson -- `quality_tag()` reads ONE query parameter, its
`None` was read as "the URL declares nothing", and that reading reached a user
decision before anyone checked which bytes had actually been examined.

**Before that** (D-82..D-87, P-38). Three things, in the order
they were asked for. The queue table's alignment was fixed at the mechanism
rather than the symptom -- one `QUEUE_COLUMNS` entry now drives header, width
and body cell, after five defects were MEASURED on real rows (操作's header
229px off its buttons; 延伸 wrapping every row to 60px against a 34px
`--row-height`; 來源 18px high because `display:flex` on a `<td>` stops it
being a table cell; 狀態 clipped 65px with no ellipsis; 畫質's select 6px off).
Replacing the whole GUI with NiceGUI was evaluated on evidence and rejected
(D-82). `mfp transcript` gave the caption capability an exit it never had, and
逐字稿 in the GUI turns a Shift-selection into a `--from`/`--to` window carried
into 引用長圖 with the caption file. Then a Mode B health check
(`docs/review-2026-08-23-architecture-health.md`): nine findings, seven fixed.

**And before that** (D-78..D-81, P-37). `--from`/`--to` never reached ffmpeg, so
`mfp stack --roi` decoded whole files; now `-ss/-t`, per-cue libass render, a
sampled pre-check, progress reporting, a run log, `/v1/stack` as a job
surface, and 「延伸工具」 with the band dragged on a real frame.

**Premises to re-confirm before continuing** (they rot):
- *P-env*: yt-dlp nightly 2026.08.18.122307 via `pip install -U --pre`
  (`yt-dlp -U` will NOT update a pip install); ffmpeg/ffprobe on PATH; this
  machine has HEVC and VP9 decoders and **no AV1 decoder**, which is why the
  4K YouTube download plays as a blank window; PyInstaller 6.22.1;
  `eslint-plugin-react-hooks` 7.1.1 and `@playwright/test` now installed in
  `gui/`.
- *P-intent (user)*: the deliverable is a quote image whose TEXT is right and
  complete; which frame it came from is not part of the promise (ruling
  2026-08-20). The GUI is a mapping of the CLI, not a second product
  (2026-08-23). The GUI engine stays React (ruling 2026-08-23, D-82).
  **The tool's stated main purpose is: hand an AI an Instagram URL and get the
  post explained back** (2026-08-25). Explanation first, archiving second,
  retrieval third and NOT to be designed for while it is undecided. Video of
  any source is deferred. One file per image, at a rung that is "clear enough
  to view", is what gets kept.
- *P-validity*: hard-path output byte-identical across the window fix (md5
  `51e50b3f`), ONE sample only; the landscape/soft path has no such baseline.
  The AVIF exclusion was verified by rebuilding and stacking a real video with
  the packaged exe -- also one sample. **The Phase-T image-ladder findings are
  n=1 per platform** (one IG carousel, one IG Reel, one Threads post; the
  carousel's 7 items were internally consistent). Overturned by an Instagram
  photo post whose candidates DO carry `width`/`height` -- the defect would
  still stand, its blast radius would shrink. The 13-rendition table came from
  a live probe on 2026-08-25 and its URLs are now expired; re-measuring needs
  a fresh probe.

**Open**: **nothing in Phase R or S has been accepted by a human yet.** Layout,
type size and the landscape wrap (~23 chars/row, libass scales the font by
`frame_width / 384`) are unruled. Two health-check findings deliberately open:
nothing asserts a slice is in the LAYER it belongs to (`boundaries` sees
imports, not placement), and `stack.py` is 1,148 lines with four modules
importing it piecemeal (recommended NOT to split until a third extension tool
arrives). The installer GREW 103.4 -> 106.6 MB despite the sidecar losing
7.5 MB -- unexplained, not investigated. Unaudited this round: security (two
named candidates around `/v1/transcript`), performance, doc drift beyond
`SKILL.md`. React Compiler lint rules deliberately OFF (six
`set-state-in-effect` sites, four in the surface awaiting acceptance).

**Open, added by Phase T/U**: ~~ADR-B1~~ and ~~ADR-B2~~ are both closed
(D-93, D-94). Still open: no fixture exists for a mixed photo+video carousel,
so INV-B3 is tested only against a hand-built manifest. `brief` is neither
blocked nor promised on Threads/YouTube. The `visual` lane is available and
unproven -- the mechanism is complete because the analysis is the agent's
either way, but nobody has run one, so nothing is known about whether a
visual-lane explanation is useful. The `stp` token grammar rests on n=1 post
(91 URLs, two capture dates); M1's agreement check is its watchdog and a
failure there means trusting the measurement over the parser.
**Considered and deliberately NOT done**: teaching `redact.py` to preserve
`stp` so the committed fixtures carry the real ladder. It would let
`test_real_fixtures.py` assert six rungs against captured data instead of
synthetic URLs, and it would narrow P-39. Rejected for now because the core
need is met, the synthetic tests are arguably better regressions (explicit and
readable), P-39's mitigation already exists in `CLAUDE.md` ("measurements run
against `tests/fixtures/_raw/`"), and it means regenerating three large
committed fixtures plus their capture-time metadata. Worth doing the next time
those fixtures are recaptured for another reason; not worth a recapture of its
own.
Two empty worktree directories remain under `.claude/worktrees/` (git
deregistered them; a live process holds the handles).
Codec-aware policy selection still NOT done. `--offset` on the soft path,
transcript `.txt` sources, and Instagram/Threads end-to-end unexercised.
## Decisions

- **D-1 Wrap existing engines** rather than write extractors. Rejected
  self-hosting `cobalt` (AGPL-3.0, Docker+Node, conflicts with a portable
  single-machine goal). Honest framing recorded in Phase 1: without the
  real-Chrome Instagram adapter, the correct advice would be "self-host
  cobalt and stop".
- **D-2 Never log in.** Rejected the practitioner advice to log a dedicated
  profile in once. Scope is narrow (individual public post URLs), so the
  capability bought is nil while the account risk is real.
- **D-3 Parse script JSON, not rendered DOM.** Rejected wait-for-media-node
  DOM reading as the primary path. Two reasons, and the second is the hard
  one: it is slower *and* DOM attribute strings are the entity-corrupted
  copy (TRAP-4).
- **D-4 Concise filenames + `_info.txt`.** Rejected the fully self-describing
  `<date>_<author>_<id>_<NN>` scheme after the user pushed back; `yt-dlp`'s
  measured default (`%(title)s [%(id)s].%(ext)s`) confirmed the instinct.
  Directly enabled withdrawing ladder rungs L2/L3.
- **D-5 GUI talks HTTP, not CLI subprocess.** One interface serves both the
  GUI and the Skill; subprocess mode cannot carry fine-grained progress; HTTP
  is the only path that could ever go remote.
- **D-6 SSE, not WebSocket.** Commands are ordinary POSTs, so
  bidirectionality is dead weight; SSE self-reconnects over plain HTTP.
- **D-7 Header guard, not a token, for O-3.** Rejected a shared token: it
  burdens every programmatic caller and does not stop DNS rebinding on its
  own. A hostile local process is explicitly out of the threat model — on a
  single-user desktop it can read `config.json` directly.
- **D-8 Normal downloader layout, not a skeuomorphic frame.** The
  "downloader feel" comes from information density (monospace numerics,
  compact rows, state tabs, bottom status bar), not decoration. A nested
  frame costs vertical space, creates nested scroll containers, and fights
  the IG-Image-Filler tokens.
- **D-9 Rejected Cloudflare Kitesurf.** Runs on Cloudflare edge = datacenter
  IP, which is exactly what Meta blocks first.
- **D-10 No optimistic UI updates.** Rejected local-first state with
  reconciliation. The transition whitelist lives on the server, so an
  optimistic move can paint a state the server then refuses — the row lies
  until the next reload. Cost is one round trip per click, on loopback.
- **D-11 (G6) The sidecar serves the SPA; Electron loads `http://127.0.0.1`.**
  Rejected `loadFile()`: a `file://` renderer sends
  `Sec-Fetch-Site: cross-site` and the O-3 guard would refuse it, forcing a
  guard exception. Same-origin needs none, and it makes the "run serve, open a
  browser" fallback the same code path instead of a second one that can rot.
- **D-12 (G6) Ephemeral sidecar port + stdout ready handshake.** Rejected a
  fixed port with `/health` polling: with `--port 0` there is nothing to poll
  until the port is known, and a fixed port collides with a standalone
  `mfp serve`. Does **not** reopen the O-3 no-token ruling — obscurity is
  additive, not the defence.
- **D-13 (G6) External tools stay unbundled** (yt-dlp / gallery-dl / ffmpeg /
  Chrome). yt-dlp goes stale on a schedule nobody controls; ffmpeg carries
  redistribution obligations not worth taking on for a personal tool; Chrome
  must be the user's real Chrome — that is the whole acquisition premise.
- **D-14 (O-10, user 2026-08-12) An unknown host goes to `generic` and yt-dlp.**
  Rejected refusing it: safe and predictable, but it made `generic` dead code
  and threw away the thousand-plus sites yt-dlp already handles. Two guards
  kept: a *known* platform's non-post page is still refused (D-2, or a paste
  becomes an account crawl), and a bare domain with no path is refused (a home
  page is not a post, and a site root handed to yt-dlp is a crawl). The
  `generic` postId is provisional `url:<slug>-<hash6>`, rewritten at probe
  time — same pattern as Threads `share:`. The digest is load-bearing:
  `a.com/x/watch` and `b.com/y/watch` share a last segment and would otherwise
  merge under INV-1.
- **D-16 (A-1, user 2026-08-12) Semantic action endpoints, not only
  `:transition`.** Rejected amending the spec to match the code. `:transition`
  pushes state-machine knowledge onto every caller; the GUI had already paid
  that cost by mirroring `LEGAL_TRANSITIONS`, and EXT-4's Skill would have been
  a third copy. `ACTIONS` maps intent→transition server-side and the GUI's
  mirror is gone. Inapplicable action → 409 (a button reporting success without
  acting is worse than an error); bulk → skip (a COMPLETED task in a
  "start everything" queue is normal, not a failure).
- **D-17 (A-2, 2026-08-12) Name the two kinds of error code.** `TAXONOMY` =
  FetchResult rows (`usage_error` correctly excluded); `all_wire_error_codes()`
  = everything a client can receive. Conflating them is what let three
  registries drift. Guarded by tests that read the TypeScript as text — the
  only place both sides are visible.
- **D-18 (R5-14/R5-15, 2026-08-16) A gesture costs one request, and the
  browser's connection budget is a design constraint.** "Select all" fanned
  out one PATCH per row. Rejected leaving it and virtualising the table (the
  user's first guess, and a reasonable one): the jank was not rendering, it
  was 230 requests through a 6-connection-per-origin budget that the event
  stream already holds one slot of. Added `POST /v1/queue:select`, and
  latest-wins coalescing on the client so ten clicks are two requests and the
  last click is the last word (concurrent requests can otherwise land out of
  order and leave the UI disagreeing with the server). Measured: 10 toggles ×
  21 rows went from 210 requests to 2.
- **D-19 (R5-8/R5-15, 2026-08-16) Stream liveness is measured, not signalled;
  removals travel as state, not prose.** Three separate findings, one theme —
  the client was trusting things it could not observe:
  (a) `EventSource.onerror` never fired when the API was killed behind the dev
  proxy, so the indicator stayed green past 30s. Rejected a shorter socket
  timeout: the fix is a server `ping` every 5s and a client watchdog that
  calls the stream stale after 16s of silence, which works through any proxy.
  (b) `EventSource` auto-reconnect is NOT unconditional — the proxy answers a
  dying stream with an ordinary error response, which is fatal, and the page
  never reconnects. Measured: API restarted, server reported zero subscribers
  indefinitely. So the watchdog redials too.
  (c) Removal broadcast only a `notice` — prose saying something happened
  without saying what to do. Measured with two real tabs: server 22 rows,
  both tabs 23. Now `RemovalResult.removedIds` and a `removed` event.
- **D-20 (R6-5, 2026-08-16) `doctor` separates required from optional.**
  A missing gallery-dl failed the whole report, but psm-batch1-core §12 puts
  the gallery-dl adapter FIRST in the abandonment order and no such adapter
  exists. Rejected hiding the check: it is still reported, as `[SKIP]`. A
  report that goes red for something the product does not need teaches the
  reader to ignore it, which costs exactly when a required binary goes
  missing.
- **D-21 (user Q1, 2026-08-16) yt-dlp stays rung 1 of the strategy chain.**
  Rejected skipping it for Instagram, where Phase 1 H1 says it usually fails:
  one subprocess costs almost nothing, and the day it starts working the path
  gets faster with no code change. `Manifest.attempts` is what makes that day
  observable -- without it, "it worked" and "it worked on the second try after
  a failure" are indistinguishable.
- **D-22 (user Q2, 2026-08-16) No Open Graph fallback, ever.** PSM §5.5
  pre-authorised one. Rejected because it returns a preview-grade image for
  the first carousel slot and reports success: the same class of failure as
  TRAP-4. The exhaustion error names the ruling so nobody re-adds it as an
  obvious improvement.
- **D-23 (user Q3, 2026-08-16) Committed fixtures are redacted, and the
  redaction is verified.** A fake URL is not a route -- nothing to capture. The
  user's own public post is the cleanest route and stays available. Third route
  built: raw page to a gitignored `_raw/`, scrubbed copy to git, and the
  scrubbed copy is refused unless the extractor yields identical items, kinds
  and variant counts on both. Redaction operates on raw text rather than
  parse-and-reserialize, because reserializing would drop the entity-encoded
  DOM copy that is the whole evidence for TRAP-4.
- **D-24 (2026-08-16) A segmented DASH representation is never a variant.**
  It cannot be fetched with a ranged GET, so offering a "2160p" the transfer
  layer cannot honour is TRAP-4's lie in another costume. `dash_unavailable()`
  reports what was skipped, so §14.1's no-silent-downgrade rule has something
  to say rather than a 720p quietly presented as best.
- **D-25 (2026-08-16) A login wall is a page that ASKS for a password.**
  Rejected the substring test on `/accounts/login`: it appears three times in
  ordinary navigation on a healthy logged-out post serving 91 media variants,
  so the adapter rejected every real page it was given. `capture` shares the
  predicate, so a fixture cannot claim a state the adapter would dispute.
- **D-26 (2026-08-16) A redaction check tests both directions or it is
  theatre.** "The extractor sees the same thing before and after" is precisely
  the property an ineffective redaction preserves best -- a pass that changed
  nothing at all scored perfect, while 110 of 126 signature values went
  through untouched. `preserved` now requires shape-kept AND identity-gone.
- **D-27 (2026-08-16) Identifiers are erased document-wide, not at their
  key.** Rejected key-scoped-only redaction: a handle also lives in the
  canonical URL, the `og:` tags and profile links, and all 17 occurrences
  survived a pass that had replaced 102 values. A 4-character floor keeps a
  short handle from corrupting unrelated text.
- **D-28 (2026-08-16) The carousel has 7 children; the "13" was never a
  count.** Rejected rewriting node location. Adjudicated from the page rather
  than by asking the user to count slides: one `carousel_media` array of 7,
  `carousel_media_count: 7` on the post node, `image_versions2` present 8
  times (7 children + container). spike-01 §2's table records key
  OCCURRENCES, which is provable inside that same table -- it reports
  `accessibility_caption` 13 times for a one-item Reel. Corrections written
  back into spike-01 and the phase log so the next reader cannot re-inherit
  it.
- **D-29 (V-1, 2026-08-16) Instagram's DASH is single-file addressed, so M4
  muxes and does not stitch.** Measured on the real Reel manifest: 5 of 5
  representations `single_file`, `dash_unavailable()` empty, 1080x1920
  reachable. Rejected designing M4 for segment assembly. What it does need is
  ffmpeg: the video representations are video-only (`ftypmp41` on a 206) with
  audio in a separate representation. Pinned by a standing test, because a
  switch to `SegmentTemplate` fails silently -- `best` would just become 720p
  progressive.
- **D-30 (2026-08-16) The port file is deleted before the launch, not after
  the run.** Chrome deletes `DevToolsActivePort` only on a graceful exit and
  we kill it, so it always survives; port discovery cannot tell a fresh file
  from a stale one and returned the dead port on its first poll. Rejected
  "delete it during cleanup" (an abnormal exit is exactly when cleanup does
  not run) and "check the file's mtime" (a race against the browser writing
  it). Also rejected reusing a still-live browser: the port timeout already
  says "close Chrome first", which is the honest outcome.
- **D-31 (2026-08-16) A profile dir INSIDE Chrome's real user-data dir is
  refused, for its own reason.** `...\User Data\Default` is not the default
  user-data dir, so Chrome 136's rule does not apply and the launch would
  succeed -- while building a nested profile inside the user's live browser
  data. Rejected widening `is_default_chrome_profile_dir` to containment: that
  predicate names the Chrome 136 behaviour and equality is what triggers it.
  Two predicates, two messages. `doctor` reports both, so it cannot pass
  something `capture` refuses.
- **D-33 (user 2026-08-16) Request cost is free for this project; the budget
  governor is a bot-protection pacing guard, not a quota meter.**
  「網路額度本專案不用管，都當 free，需要甚麼只要判定合理且通過就直接做，
  當然要做好機器人防護。」 Rejected the previous default of asking before
  each networked verification -- capture, probe and CDN reads are now taken
  without checking in, as long as the step is justified. What is NOT relaxed
  is anything that makes the traffic look automated, and the governor stays
  for exactly that reason: **serial navigation, one browser per batch, real
  Chrome, non-default profile, `--headless` prohibited, no parallel requests
  against the same host.** The reframing has teeth -- it means the governor's
  limit can never be raised "for speed", because throughput was never what it
  was protecting.
- **D-32 (user U-4, 2026-08-16) The add-note floats instead of reserving a
  line.** The reserved 15px bought "showing it never moves the page" and paid
  a quarter of the header standing blank (68px -> 51px once removed). Offered
  three ways out -- collapse-and-expand, overlay, fold into the title -- and
  the user chose a popover, which is the overlay with the objection removed: a
  styled floating pill reads as intentional where bare text over the list
  reads as a bug. Right-aligned so it overhangs empty tab-bar background
  rather than a label, `pointer-events: none` so it can never intercept a
  click. Explicitly NOT changed: it still clears on the next submit rather
  than fading on a timer -- that lifetime is D-15's accepted behaviour and
  floating it removes the reason to shorten it.
- **D-15 (user 2026-08-12) Multi-result pastes confirm in a dialog; the input
  never resizes.** Rejected the inline report strip and the resizable/growing
  textarea: a drag handle invites fixing a layout problem by hand, and a box
  that grows while typing pushes the page around. The fast path is preserved
  deliberately — a single clean link is still one click, with cosmetic cleanup
  reported in a reserved-height line — because the IG share button always
  appends `?igsh=` and a dialog every time would double the click count on the
  app's most frequent action. `widgets/parse-report` was deleted: one
  mechanism, not two.

## Process

- **P-1 Verbatim retry after a dead browser pane.** `preview_start` on an
  ad-heavy site killed Claude Desktop's GPU process; retrying the identical
  call re-triggered it. Rule: "No preview is open" means the pane already
  died — never retry. Saved to memory as `browser-pane-gpu-crash-hazard`.
- **P-2 A wrong URL sample nearly became a wrong finding.** An image 403 was
  first read as "Instagram blocks images"; it was my own truncated URL
  (TRAP-4). Cost: two extra diagnostic rounds. Lesson: when a measurement
  contradicts an adjacent measurement (video 206 vs image 403), the
  contradiction is the signal — investigate it before writing it down.
- **P-3 `TestClient` deadlocks on an unbounded SSE endpoint.** Cost one
  killed 5-minute run. Test stream behaviour against the broadcaster
  directly; over HTTP assert only the wiring.
- **P-4 A vacuously-passing test.** "Every route is under `/v1`" iterated
  `app.routes`, which FastAPI 0.141 does not flatten — the set was nearly
  empty and `all()` was trivially true. Fix: enumerate
  `app.openapi()["paths"]` **and** assert the expected endpoints are
  present. Any `all()` over a derived collection needs a non-empty
  assertion beside it.
- **P-6 A configured lint rule is not an enforced one.** The FSD boundary rule
  was set up per spec and `eslint .` was green — and a *deliberately planted*
  cross-slice import passed too. Without `eslint-import-resolver-typescript`
  the plugin cannot follow `@/…` aliases and silently skips every one. Same
  shape as P-4. **Rule: never record a constraint as enforced until you have
  watched it reject something.** Guarded now by `gui/src/shared/lib/
  layering.test.ts`, which runs ESLint programmatically and includes a case
  asserting the resolver actually resolved.
- **P-7 Windows PowerShell 5.1 turns native stderr into a terminating error.**
  `python -c "import PyInstaller" 2>$null` failed the whole build script
  exactly when the answer was "not installed" — the case the probe existed to
  detect. Never redirect a native command's stderr in 5.1; probe by file path.
- **P-8 Validate a checklist against the running system, not the spec.**
  Writing the G4 acceptance list by actually running every appendix string
  through the live parser found three silent failures the spec review had not:
  a no-URL paste vanishing, a corrupt queue rebuilding without a word, and the
  paste box clearing on a failed add. **The act of making a claim testable is
  what tests it.**
- **P-9 A guard is not a guard until it has rejected something.** Both
  cross-language drift tests (error registry, action map) passed on first run.
  Planting a deliberate mismatch proved the action-map one real; that habit
  came from P-6 and should now be automatic for any new consistency check.
- **P-10 A jsdom test cannot see a CSS truncation, so it cannot guard one.**
  `flags a row whose folder name had to be hashed (L1)` passed throughout,
  because jsdom does no layout: the note was in the DOM. On screen it was
  clipped off the end of an `text-overflow: ellipsis` cell and the row looked
  like it had no note. Same shape as P-4/P-6: a green test over a property it
  cannot observe. Anything whose failure mode is *visual* needs a measurement
  in a real engine (`getBoundingClientRect` over CDP) or a human eye — and
  the CDP measurement is the cheap one, so there is no excuse for handing the
  whole class to the user.
- **P-11 A CSS rule can lose silently, and it looks identical to not caring.**
  `.mfp-table__num { text-align: right }` never applied: `.mfp-table th` in
  the same file is one class AND one element, which outranks a bare class.
  The numeric headers had therefore never been right-aligned over their
  right-aligned numbers. Nothing warns about this — not the linter, not the
  build, not a test. When a style "looks like it was never written", check
  whether it was written and lost before assuming it was forgotten.
- **P-12 Fixing what was reported is not the same as fixing what is broken.**
  R5-15's reported symptom was a stall with two tabs. Fixing the request
  storm made the stall go away — and R5-15 still failed, because removals
  were never broadcast as state at all. That second defect was found only by
  running the two-tab scenario again *after* the fix and counting rows on
  both sides. A fix is not verified by the disappearance of the symptom that
  prompted it.
- **P-13 A hand-built fixture encodes the same assumptions as the parser.**
  The DASH parser was green on synthetic fixtures and found **zero**
  representations on the first real manifest: its elements were self-closing
  and its `mimeType` was on the parent. Neither could ever have surfaced
  against a fixture I wrote, because I wrote it to match what I already
  believed. Any parser of a format someone else emits needs at least one
  input from someone else.
- **P-14 An omit in the coverage config outlives its reason.**
  `src/mfp/adapters/*` was excluded when that package held only an ABC. Five
  modules later the report still said 98% while ~500 statements were
  unmeasured and one file sat at 28%. The number was not wrong about what it
  measured; it was wrong about what it appeared to measure. Re-read the
  exclusions whenever a package's contents change character.
- **P-15 Fixing the reported symptom is not fixing the defect.** R5-15's
  reported stall disappeared once the request storm was gone -- and R5-15
  still failed, because removals were never broadcast as state at all. Found
  only by re-running the scenario after the fix. A fix is not verified by the
  disappearance of the symptom that prompted it.
- **P-16 A one-directional check scores its own failure as success.** The
  redaction verifier compared extraction before and after -- the one thing a
  redaction that did nothing would pass perfectly. Whenever a check exists to
  prove a transformation HAPPENED, "the output still behaves the same" is the
  wrong half to measure on its own; measure the thing that was supposed to
  change. Related to but distinct from P-4/P-6: those are guards that never
  ran, this is a guard that ran and looked the wrong way.
- **P-17 An escape rule bites every text-level pass, not just the first
  one.** TRAP-1 (`\/` in script JSON) was known, documented, and handled in
  `extract.py`. `redact.py` scanned the same text three weeks later and
  missed every URL in the JSON for exactly that reason. A trap recorded
  against one module is not thereby handled in the next one that touches the
  same bytes -- check the trap list when ADDING a text pass, not only when
  changing the one that found it.
- **P-18 The test suite can encode the defect as the spec.** Three test files
  pre-wrote `DevToolsActivePort` before launching the fake Chrome, which is
  the one thing a real Chrome never does -- it writes the file *after* its
  listener is up. That single convenience made "a leftover port file is
  usable" a passing property, so every second real `capture` failed while 889
  tests stayed green. The tell is a double that provides an input the real
  collaborator produces: when the fake sets up state the real thing would
  emit, the tests stop being able to see the ordering.
- **P-19 A number quoted from a record needs its units checked before it
  becomes a bug report.** "spike-01 recorded 13" launched an investigation
  into node location that ended at the source document: the table it came
  from counts key occurrences, and says so implicitly by reporting 13
  `accessibility_caption`s on a one-item Reel. The cost was a whole phase
  carrying a wrong open question, plus a user question that never needed
  asking. Before treating a recorded number as a measurement to reconcile
  against, re-read what the source was measuring -- and when a discrepancy
  appears, look for an independent statement of the same fact (here the page
  states its own child count) instead of asking a human to arbitrate.
- **P-20 Evidence a gate produced must be written by the code path that runs
  it.** The committed fixtures carried `secretsLeaked: 0` from a one-off audit
  script; `capture.py` never wrote the field. The provenance looked complete
  and would have silently emptied on the next re-capture, with nothing going
  red. If a check decides whether an artifact may exist, the artifact's
  metadata must record that check from inside the production path -- and a
  test must fail when the field is missing, not merely when it is wrong.
- **D-34 (2026-08-17) CDN transfers take no budget slot; PSM §4.5 is scoped,
  not obeyed.** §4.5 requires every outbound action through
  `ctx.budget.acquire()`; §5.6 (later, measured) says the transfer layer may
  parallelize and resume freely. Ruled for §5.6 and amended §4.5 with a scope
  note. Rejected the literal reading not on throughput grounds but because it
  **corrupts the safety instrument**: the governor's count represents pokes at
  Meta's *page* endpoints, the surface bot detection watches, so counting file
  transfers would make the pacing guard believe it had spent its hour while
  downloading one large carousel -- under-protecting exactly when traffic is
  heaviest. Pinned by `TestFetchDoesNotSpendProbeBudget`.
- **D-35 (2026-08-17) Progress carries a `phase`; the mux gets no percentage.**
  M4's open design question. A muxed item is two transfers plus an ffmpeg
  pass, so a byte counter alone fills to 100% and then sits there while
  ffmpeg works -- the bar says finished and the file does not exist. Rejected
  inventing synthetic bytes for the mux (lies about what the counter means)
  and rejected `ffmpeg -progress pipe:1` (needs a media duration this build
  does not parse, for a stream copy measured in seconds). `bytes_*` describe
  the transfers only; `phase` says whether work continues. Named upgrade path
  if a mux ever gets slow: `-progress`.
- **D-36 (2026-08-17) Transfers are serial.** §5.6 permits parallelism.
  Rejected it for now: nothing has measured a need, and one stream at a time
  is what makes `bytesPerSec` a number a person can read. Also the browser
  connection budget (D-25) says the browser-shaped ceiling is ~6 per origin,
  so the ceiling is low even when it is taken.
- **D-37 (2026-08-17) A muxed item's audio lives on `MediaItem.audio`, not in
  `variants`.** `needs_mux` was a promise with nothing to point at:
  `dash_variants` marked every DASH rendition as needing a mux while
  `build_item` discarded the audio representation. Rejected adding
  `audio_url` to `Variant` (duplicates one URL across five renditions, five
  independently-expiring signatures for one asset) and rejected putting the
  audio track in `variants` (a phantom "audio-only" row in front of the
  policy engine and the GUI quality picker).
- **D-38 (2026-08-17) Post metadata is read off the media node, not matched by
  shortcode.** A captured Instagram page carries 20 distinct `code` values and
  up to 37 nodes with a `taken_at`. Matching the URL's shortcode found a
  reference node with no metadata (measured: worked on 1 of 3 fixtures);
  taking the first node with a `taken_at` would not fail but would silently
  file a download under a stranger's name and date. Anchoring to
  `find_post_node` -- the same locator the extractor already trusts -- makes
  metadata and media structurally incapable of describing different posts,
  and incidentally rewrites the provisional Threads share id (`DemoShrA03` ->
  `DemoPostD04`) the glossary always said was provisional.

- **D-39 (user 2026-08-17) `max-height:N` compares the SHORT side.** The
  first live fetch measured a Reel at 1080x1920, so the literal reading of
  §6 excluded the best rendition of essentially every Reel and quietly
  returned 720. Offered three ways: compare the short side, keep the literal
  reading and relabel in the GUI, or leave it alone (only `best` users are
  unaffected). User chose the short side. `_sort_key` deliberately unchanged
  -- one post's renditions share an aspect ratio, so height orders them
  correctly whichever way up the video is; only the threshold was wrong. The
  yt-dlp bridge follows via a two-pool selector because the semantics may not
  differ per platform even when the expression of them must.

- **D-40 (2026-08-17) The worker re-probes before every transfer, resume
  included.** The alternative was persisting a Manifest on the `Task`, and
  it is not available: a `Task` carries a flat `variants` list, which cannot
  express a carousel's items-by-variants shape, so a PAUSED row has nothing
  to resume *from*. Re-probing costs one budget slot and buys a live
  signature, which a resume needs anyway -- and `download.py` keys its
  resume check on the URL **path** precisely so a fresh signature still
  picks up the same `.part`. The design M4 chose is what makes this cheap.

- **D-41 (2026-08-17) `capabilities` is computed, not declared.** It was a
  module constant that a milestone was supposed to remember to flip.
  `capabilities_for(worker)` reads whether anything exists to advance a
  task, which is the question the flag was always asking; an app built
  without a worker now reports that honestly instead of by omission.

- **D-42 (2026-08-17) One writer: the worker posts mutations through a
  `dispatch` seam.** Rejected: a lock around `TaskQueue` (a lock on a
  structure the event loop touches on every request), and rejected: letting
  the worker thread read the queue (same problem, quieter). The worker
  thread does IO and nothing else; `dispatch` is
  `loop.call_soon_threadsafe` in the server and an inline call everywhere
  else, which is why nearly every worker test needs no thread.

- **D-43 (2026-08-17) `--select` applies to exactly one post.** Applying one
  index spec across a batch either errors confusingly on the shortest post
  (`5-7` against a single-image post) or silently means something different
  for each. Refusing with a sentence is the honest third option; per-post
  selection is what the GUI's `selectedIndices` is for.

- **D-44 (2026-08-17) A batch stays one FetchResult, with additions.**
  §4.4's shape predates multi-URL runs: `items[].index` is the carousel
  slot, so it repeats across posts, and there is no room for a post that
  failed before it had items. Rejected: returning an array of FetchResults
  (the M8 acceptance row says "a valid FetchResult", and every consumer
  would need two code paths). Added instead: `posts[]` (one row per
  requested URL), `items[].postId`, `budgets[]` when a run spans platforms,
  and `dryRun`. A single-post result is unchanged field for field.

- **D-45 (2026-08-17) A stop reason outranks the item rows; a mixed batch is
  exit 1.** "The budget ran out" is true of the run rather than of any item,
  and is the thing the caller must act on. Where failures share one cause
  the run reports that cause; where they do not, §4.2 has no code for
  "several different things went wrong" and inventing one would put a number
  in the table no consumer knows. 1 is the residual bucket and `stopReason`
  carries the detail.

- **D-46 (2026-08-17) A `needs_mux` variant is withheld when no audio track
  is recorded, not only when ffmpeg is missing.** Both are "this build
  cannot finish these bytes", and §14.1 only anticipated the first.
  Reachable because M8 gave the yt-dlp platforms a `fetch`:
  `manifest_from_dump` marks video-only formats `needsMux` from yt-dlp's own
  codec fields but records no second stream. **Stated consequence**: on
  YouTube, `best` means the best *combined* format, not the best format.
  Delegating the transfer to `yt-dlp -f <selector>` is the named upgrade and
  `to_ytdlp_format_selector` already exists for it. For Instagram the change
  turns a transfer that failed partway with the video stream already spent
  into a declared degradation before a byte moves.

- **D-47 (2026-08-17) Ctrl-C asks the transfer to stop; the second one
  kills.** A killed process leaves a `.part` whose sidecar says it is
  resumable and a FetchResult nobody received. The handler sets
  `ctx.cancel`, the engine unwinds, `stopReason: user_cancelled` is
  reported, and the JSON the caller is parsing still arrives.

- **D-48 (2026-08-17) The server gets no synchronous `/v1/probe` or
  `/v1/fetch`; the queue is its verb surface.** M9's acceptance row asks
  that "`serve` returns identical JSON to CLI", and the obvious reading --
  add the two endpoints and diff them -- would undo what M8 just built. A
  probe takes seconds and launches Chrome, so two concurrent requests mean
  two browsers, which breaks serial navigation (D-36) and the one-writer
  queue design at once. The queue endpoints already *are* probe and fetch,
  paced and single-writer by construction. So the row is met where the two
  surfaces genuinely overlap: `GET /v1/doctor` against `mfp doctor --json`,
  including that both still alias to camelCase -- the concrete way
  "identical JSON" breaks is one side quietly dropping `by_alias`, and an
  agent would then read `None` from every field rather than fail.

- **D-49 (2026-08-17) The Skill is verified against the code, not reviewed
  against it.** A Skill is documentation an agent executes without reading
  the source, so a flag that does not exist becomes a failed command the
  agent cannot diagnose, and a wrong exit code becomes a retry loop against
  a platform already rate-limiting the user. `tests/unit/test_skill.py`
  therefore asserts properties of the FILE: every `mfp` command in it parses
  against the real argparse parser, every exit-table row matches
  `errors.exit_code_for`, and both §9 MUSTs are present. Mutation-checked by
  inventing a `--quality` flag in SKILL.md and confirming the suite goes
  red. Rejected: a review checklist item saying "remember to update the
  Skill" -- an instruction is only as good as the reader's memory of it.

- **D-50 (2026-08-17) `mfp serve` and the packaged sidecar share one flag
  definition, and `mfp.serve` is kept import-cheap so they can.** G6 put
  `--port 0` / `--ready-json` / `--exit-on-stdin-eof` / `--gui-dist` on a new
  `mfp.sidecar` entry point because `cli.py` belonged to M8 at the time. The
  merge moved them onto `mfp serve` as G6 §6 asked -- but the obvious
  two-line version has a cost the note did not price: `build_parser()` runs
  for *every* verb, and importing `mfp.serve` used to pull FastAPI through
  `mfp.server.app` and `mfp.server.security`. Measured: 442 ms, against
  `mfp.cli`'s own 236 ms. So the two FastAPI-bearing imports were deferred
  into `build_app()` and `check_bind()` -- the same seam the module already
  used for uvicorn, and for the reason its docstring already gives. Cost
  after: 244 ms (+8 ms), and `build_parser()` leaves `sys.modules` free of
  FastAPI. Rejected: duplicating the flag definitions in `cli.py` (the drift
  G6 §6 existed to prevent), and moving `add_serve_arguments` into a separate
  cheap module (splits the flags from the code that consumes them for a
  reason that turned out not to apply). Both properties are pinned by tests
  in `test_cli.py`: the flag *set* must equal the sidecar's, and a fresh
  interpreter must reach a built parser without FastAPI in `sys.modules`
  (mutation-checked -- restoring either eager import turns it red).

- **D-51 (2026-08-17) G6's implementation-layer rulings, transcribed on
  merge.** Full rationale and evidence: `docs/g6-delivery-2026-08-17.md` §7.
  The ones a later change could plausibly undo by accident:
  `listen()` is called before the ready line, not left to asyncio, so a shell
  that connects the instant it sees the line cannot race a bound-but-not-yet-
  accepting socket. `Sidecar.stop()` closes stdin first (the same EOF path a
  crash takes) and only then `taskkill /t /f`s the tree. Dev mode uses a
  fixed port (47821, `MFP_DEV_API_PORT`) because Vite's `/v1` proxy target is
  static and starts before Electron; **packaged still uses `--port 0`**.
  Electron's `userData` is redirected to `%APPDATA%/media-fetch-pipeline` so
  there is one folder to delete, not two. The static mount does **no** SPA
  history fallback: with no client-side router it would turn a mistyped asset
  path into a 200 and an empty shell. `electron/` pins typescript 5.9.3, not
  the registry's 7.0.2, to avoid two compiler generations in one repo --
  refutable, and should follow `gui/` whenever `gui/` moves.

- **D-52 (2026-08-17) O-8 is ruled: stay on `--onefile`.** Measured 0.92 s
  median over three runs (0.92 / 1.01 / 0.82), against a >10 s threshold.
  **The measurement is warm-cache and says so** -- a real cold start needs a
  reboot, which only the user can do. The ruling is taken anyway on the size
  of the margin: warm-to-cold would have to be 11x slower to cross the line.
  `scripts/measure-coldstart.ps1` refuses to guess the cache state; the
  operator declares it with `-Cache` and it is printed with the result,
  because a tool should not fill in the one field it cannot measure.
  Overturned by: a cold-start median above 10 s, in which case the change is
  `--onedir` and the script prints it.

- **D-53 (2026-08-17) Every child process is told what its stdin is, at all
  five spawn sites -- not only the one that broke.** Under
  `serve --exit-on-stdin-eof` (how `electron/sidecar.ts` launches the
  packaged server) a watcher thread blocks on `sys.stdin.buffer.read(1)`, and
  every `yt-dlp --version` probe then timed out at 10 s, so the packaged
  app's `/v1/doctor` reported a dependency the user *had installed* as
  broken. Draining the pipes changed nothing; the live reader on the
  inherited handle is what does it. `doctor` and `adapters/ytdlp` are the two
  with the same exposure; `capture`, the Instagram Chrome launcher and the
  ffmpeg mux close the class -- the mux was **measured not to hang today**
  and is fixed anyway, because it has no timeout and ffmpeg reads stdin for
  interactive commands. Rejected: fixing only `doctor`. The guard is a scan
  of the source tree, since the failure needs a child under a stdin watcher
  and no unit test stages that cheaply.

- **D-54 (2026-08-17) A UTF-8 BOM on an input file changes nothing.** Found
  by following `skill/SKILL.md` literally in the shell the product ships to:
  it tells an agent to redirect `mfp probe --json` to a file, and PowerShell
  5.1's `>` writes that with a BOM. `--manifest` refused it; `config.json`
  silently discarded every setting; `queue.json` was renamed `.corrupt` and
  the queue emptied; `deps.lock.json` silently switched off version pinning.
  Three of the four said nothing, because all three swallow decode errors by
  design -- correctly, for a genuinely broken file. `utf-8-sig` at the four
  read sites; the swallowing is untouched and a negative control pins it.
  Note what this says about the earlier "walked the Skill live" check: it
  verified the flow, not the flow *on Windows*.

- **D-55 (2026-08-17) A configured binary path is not evidence the binary
  exists.** `standard_fetch` resolved ffmpeg as
  `config.binaries.ffmpeg or which("ffmpeg")` and passed `bool(...)`, so a
  mistyped path in `config.json` reported a working muxer: the policy chose
  the video-only 1080p rendition, 9.8 MB transferred, and the muxer died with
  `[WinError 2]` -- no file, no `degradedReason`, exit 1. The comment
  directly above already promised the opposite. `shutil.which` on both
  branches, because it checks executability and applies PATHEXT, so a
  configured `...\bin\ffmpeg` still resolves.

- **D-56 (2026-08-17) A downgrade is reported on the post row, because that
  is the surface the caller reads.** `SKILL.md` §9 makes reporting
  `degradedReason` a MUST, and `FetchResultPost` had no such field -- so
  `mfp fetch <url> --json`, the first call the Skill shows, could not obey
  it. The reason reached `manifest.json` and `_info.txt` on disk and nowhere
  else; the human summary said `wrote 1 file(s)` and stopped. Now on
  `posts[].degraded` / `posts[].degradedReason` and in the summary. Rejected:
  putting it on `items[]` -- degradation is a property of the manifest, not
  of a carousel slot.

- **D-57 (2026-08-18) Both shells ship: portable AND an NSIS installer.**
  Measured, same code, same machine: `win-unpacked` reaches its window in
  1.2-1.6 s, the portable exe in 6.8-7.2 s. The portable target is a
  self-extracting archive that lays 107 MB into TEMP before Electron starts,
  so ~5.2 s of every launch is spent before a line of this project runs --
  and a second launch pays it in full just to raise the existing window.
  **This overturns shipping portable as the only shell.** Ruled by the user:
  ship both rather than swap, portable for a stick and the installer for
  daily use. Installer options and why: `oneClick: false` (the location is
  the user's choice), `perMachine: false` (no UAC for a personal tool),
  `InstallLocation` written by a `customInstall` macro because
  electron-builder left it empty.

- **D-58 (2026-08-18) The sidecar is `--onedir`. This overturns D-52.**
  D-52's reasoning was sound for the fact it had -- a warm 0.92 s median with
  an 11x margin -- and it did not have this one: a onefile binary unpacks
  ~24 MB into `%TEMP%\_MEIxxxxxx` on every launch and removes it only on a
  clean exit. Measured: graceful exit cleans up, `taskkill /F` ORPHANS it.
  Force-kill is not an edge case -- it is UAT item 11's own scenario and what
  the smoke test does. 42 directories, 522 MB, oldest 2026-08-01. The
  uninstaller cannot sweep them because `_MEI*` is the name every PyInstaller
  onefile program uses, so the source was the only place to fix it. Verified
  on the shipping path: 44 before, 44 after a packaged run that force-kills.
  The single-file property bought nothing -- the sidecar ships inside the
  shell's resources, where a directory is as good as a file. Side effects:
  artifacts shrank ~3 MB and the packaged app runs one sidecar process
  instead of two.

- **D-59 (2026-08-18) The uninstaller asks before deleting app data, and
  never touches two things.** `deleteAppDataOnUninstall` is documented in the
  installed electron-builder schema as one-click-only, so on this assisted
  installer it was inert -- the choice is made in `build/installer.nsh`
  instead. Measured leftover: 295.8 MB, of which 285.2 MB is the Chrome
  profile; all of it in one folder because `main.ts` points Electron's
  userData at the same `%APPDATA%\media-fetch-pipeline` the Python side uses.
  Never deleted: the output folder (downloaded media is the user's data --
  INV-6 one level up), and `%TEMP%\_MEI*` (ours, but the name is generic to
  every PyInstaller program, so a sweep would delete other programs' state).
  A silent uninstall never prompts and never deletes: that path is what an
  in-place update runs.

- **D-60 (2026-08-18) The server does not write sentences a human reads.**
  A `notice` carried its own `message`, composed in `src/mfp/server/` --
  English by contract -- so a bulk removal answered with an English banner in
  a Chinese UI. The server now sends `code` plus structured fields and
  `gui/src/shared/lib/notices.ts` writes the sentence, the seam `presentError`
  already used for a row. Enforced as a property of the package by
  `tests/unit/test_notice_contract.py`: an AST scan over every
  `publish("notice", ...)` that fails on a `message` key, and REPORTS a
  payload it cannot read rather than skipping it. Nothing had ever asserted
  on a notice payload, which is how an English sentence sat in front of the
  user under 1239 green tests.

- **D-61 (2026-08-18) Tone is decided by level, not by a list of codes.**
  An `info` notice is a receipt for something the user just chose to do and
  becomes a corner toast that leaves on its own; anything else keeps the
  full-width banner. Keying on level rather than on codes means a notice
  added later cannot become an error that fades before it is read.
  `aria-live="polite"` rather than `alert` is the same judgement for a
  screen reader: a receipt waits for a gap, a fault interrupts.

- **D-62 (2026-08-18) The worker has two lanes: probe and transfer.**
  Reported symptom: pressing 下載 on one row while another was being analysed
  left it in 下載中 until the probe finished. They are different kinds of work
  -- a probe drives a browser and is paced by the governor (D-33), a CDN
  transfer takes no budget slot at all (D-34) -- and sharing a thread coupled
  them for no reason anyone chose. **D-36 is unchanged in substance**: one
  transfer at a time, now on its own consumer. D-42 unchanged: both lanes
  post through `dispatch`. `drain()` runs both on the calling thread, which
  is why 33 existing worker tests pass unmodified -- the evidence that this
  is a threading arrangement and not a behavioural change.

- **D-63 (2026-08-18) The browser's lifetime is an explicit collaborator.**
  `_try_chrome` opened a `chrome_session` per page read, so every queue task
  paid the 4-6 s launch spike-02 §1 measured -- while `capture.py` had said
  since M2 that one browser should serve a batch, on a path only the CLI
  reached. Holding it inside the adapter was rejected: the adapter does not
  know when the work stops, and `chrome_session`'s `finally` -- the guarantee
  behind M2's zero-orphan acceptance -- would have had no owner.
  `PerCallChromeSessions` stays the default for the CLI and every test;
  `SharedChromeSession` is what the worker holds, closed when the PROBE QUEUE
  DRAINS rather than on a timer, because "is there more work" is the question
  an idle timeout was only approximating. A failed read drops the browser.
  Verified after a real probe: 0 of 20 live Chrome processes used our profile.

- **P-21 A test double for an external tool can hide the argv it is
  double for.** Every mux test in the M4 suite supplied its own `mux`
  callable, so the suite was green while the real ffmpeg could not write a
  file at all: it picks its output muxer from the extension, and atomic
  writes mean the output is `<name>.mp4.part`, which is no format it knows.
  The first live fetch found it after both streams had transferred
  perfectly. When a double stands in for an external binary, something must
  still assert the *exact argv* would work -- and the honest check remains
  one real invocation, which is why M4's acceptance now includes live runs
  of all three post shapes.
- **P-22 "Every X has Y" is a hypothesis until it is counted.** A standing
  test was written asserting every captured page carries `taken_at`; one of
  three did, through the code path as written. The failure was useful --
  it exposed that matching the post by `code` finds a lightweight reference
  node -- but the assertion had been written from expectation rather than
  measurement, and had it happened to pass it would have pinned a lookup
  that works by luck. Count first, then assert the count.

- **P-5 Spec defects surface during implementation, and belong in the spec.**
  Three times a build step exposed a spec error (`parse()` returning `Task`;
  `naming.py` step 5b; the `filename` trust assumption). Each was fixed in
  the spec first, then in code — a silent code-only patch leaves the next
  reader building on the wrong document.

- **P-23 Check the sampling rate against the event rate before suspecting
  the code.** A live worker run polled `/v1/queue/<id>` every 0.25 s and saw
  `bytesDone: 0` for an entire download; it looked like progress never
  reached the task. It reached it fine -- 10.3 MB at ~46 MB/s is a 0.22 s
  transfer, and the poll straddled it. The instrument that settled it was
  the SSE stream, which carries every frame rather than a sample:
  `0 -> 9795113 -> 10278051`, plus the muxing phase. Worse, the server's own
  stderr had been captured to a pipe and left unread through two runs, so
  the cheapest evidence available went unlooked-at while the expensive
  hypothesis was formed. Read the log you already have first.

- **P-24 Designing a live test is itself a review pass.** The pause-mid-
  transfer defect (`ctx.cancel` snapshotted at job start, so Pause recoloured
  the row and let the download finish) was found while writing the script to
  test it, not by running it -- and could not have been found by running it,
  because both real targets finish in under a second and the pause could
  never be timed. The unit test that now covers it asserts the running
  context flips, which is the property the live test was reaching for.
  Where a live check is impossible to time, name the property and test it
  directly; do not let "we could not reproduce it" stand in for "it works".

- **P-25 On Windows the POSIX idiom is not merely different -- it is
  silently destructive.** Four instances inside one milestone, each of which
  passes review by looking exactly like the code everyone writes:
  `os.kill(pid, 0)` is the standard liveness probe and on Windows CPython
  maps it to `TerminateProcess`, so the probe **kills the process it is
  asking about** (use `OpenProcess` + `GetExitCodeProcess`, which only
  reads). `SO_REUSEADDR` means "do not wait out TIME_WAIT" on Unix and
  "permit hijacking a live listener" on Windows -- the opposite of the intent
  (omit it; `SO_EXCLUSIVEADDRUSE` is already the default). A venv's
  `python.exe` is a *redirector* that spawns the real interpreter, and a
  PyInstaller onefile bootloader does the same, so `child.kill()` reaps the
  wrapper and orphans the server (`taskkill /t /f` the tree). And Node's
  `path.join(root, "")` normalises away a trailing separator where Python's
  keeps it, so porting a path-containment check literally re-introduces the
  bare-drive-root bug batch 1 had already fixed. A fifth, same family:
  `* text eol=crlf` in `.gitattributes` rewrites PNG bytes on checkout, and
  only on a fresh clone -- so the icon breaks for everyone except the person
  who committed it. **When porting an idiom to Windows, look up what the API
  does there; do not reason from the Unix semantics.**

- **P-26 An automated browser pane is a `hidden` tab, and Chrome clamps its
  timers to one second.** Measured: a requested 30 ms `setTimeout` fired at
  1001 / 991 / 1002 / 1002 ms. Two conclusions, and the second is the one
  worth keeping. First, **any test whose variable IS timing cannot run
  there** -- the R5-14 "rapid click" item looked like a coalescing failure
  (7 clicks, 7 requests) when it was in fact seven *deliberate* clicks a
  second apart, which is correct behaviour. Second, and generally: before
  concluding from an automated UI run, ask what the harness does to the
  quantity being measured. Sibling of P-23: there the sampling rate was
  wrong, here the actuation rate was.

- **P-27 A test double for an external binary hides the argv it stands in
  for -- and a stubbed *resolver* hides the input it resolves.** The
  ffmpeg-missing case already had a test. It passed, and the behaviour was
  broken, because the test stubbed `shutil.which` to return None: that models
  "ffmpeg is nowhere on PATH", which the code did handle. The case it did
  not handle -- a configured path that is not there -- was invisible to a
  test that had replaced the very function which would have looked. Third
  instance of this family after P-21 (a fake ffmpeg runner) and P-24 (a
  property no live test could time). When stubbing a lookup, ask which of
  its inputs the stub is now hiding.

- **P-28 A control that can only answer "fail" scores 100% on a one-sided
  calibration.** Three times in one session a negative reading was the
  instrument, not the system, and each would have been reported as a defect:
  a plaintext search of the built uninstaller found none of my strings (NSIS
  compresses the header holding the string table -- breaking the `.nsh` on
  purpose proved it WAS compiled in); `GetForegroundWindow` reported "never
  raised" for every shell and every fix (this session is not the interactive
  user, so its windows never take the foreground -- a known-good `AppActivate`
  returned True and the reading still did not move); and a Ctrl-C harness
  reported a product that would not wind down (three designs, and a canary
  that only prints on SIGINT proved the signal never arrived at all).
  **The rule: before believing a negative, feed the instrument an input that
  MUST pass.** The cost of skipping it is a fix built on a refuted model.

- **P-29 A scripted edit that matches nothing is silent.** Four replacements
  against `pipeline.py` did nothing because they carried `\r\n` and that file
  is LF while `worker.py` beside it is CRLF -- this repo's line endings are
  mixed. The ones without an assertion failed without a word and the tests
  only caught it two steps later. Detect the file's ending; assert every
  replacement.

- **D-64 (2026-08-18) The CLI ships. One spec, two entry points, one
  `_internal`.** M9 delivered `skill/SKILL.md` and the `mfp` CLI and neither
  reached an installed machine: the tree carried the Electron app and
  `mfp-sidecar.exe`, whose parser offers `serve` and nothing else, so the
  Skill taught agents to call commands that were not present (O-9, raised by
  the user). A second PyInstaller invocation would have produced a second
  copy of a byte-identical dependency tree; `scripts/mfp.spec` runs two
  `Analysis`/`EXE` pairs into ONE `COLLECT` instead. Measured: the shared
  tree grew 33,534,575 -> 42,165,533 bytes, and ALL of that is the second
  executable's own bootloader and archive -- the dependencies deduplicated
  exactly. In the shipped artifacts the cost is ~0.2 MB (portable
  104,247,665 B, setup 104,467,867 B), because 7z finds the duplication
  again. `MERGE()` would reclaim the ~7 MB of duplicated archive and was
  rejected: it makes the second executable load modules out of the first's
  directory, which is a new failure mode on the shipping path in exchange
  for 0.2 MB of download.

- **D-65 (2026-08-18) The Skill travels inside the binary, and one command
  prints it.** `mfp agent-guide` writes `SKILL.md` to stdout; the payload is
  `--add-data`'d to `agent/SKILL.md` under the bundle root, so there is no
  second copy of the file to drift and no path outside the executable to
  resolve. This is the fallback the user asked for, and its whole merit is
  that it is vendor-neutral: any agent that can run the command gets the
  full contract -- exit codes, the two no-retry rules, `degradedReason`
  handling -- in one call, with no configuration file anywhere. `--help`
  names it in its epilog so the chain from "ran the binary" to "has the
  contract" is one hop. `agent-guide --json` also reports `which`, because
  "installed" and "discoverable" are different facts and the second one is
  what O-9 was actually about.

- **D-66 (2026-08-18) Registering with an agent is always somebody's
  decision, never the product's.** There is no cross-vendor standard for a
  locally installed CLI to announce itself: Claude Code reads
  `<CLAUDE_HOME>/skills/<name>/SKILL.md`, Codex reads `~/.codex/AGENTS.md`,
  droid `~/.factory/AGENTS.md`, and a repository's own `AGENTS.md` is read
  by many tools but only inside that repository (`~/.config/agents/AGENTS.md`
  is proposed and not adopted -- deliberately not written to). So
  `mfp agent-register --target ...` writes to a target the CALLER names, and
  the only two callers are a human ticking the installer's box and an agent
  the user asked to set this up. A skills directory is ours to own so the
  file is replaced whole; an `AGENTS.md` belongs to the user so only the
  block between two markers is touched, `--remove` puts it back, and a file
  we created outright is deleted rather than left empty. Planning is
  read-only, which is what lets the installer decide by asking first.

- **D-67 (2026-08-18) The PATH edit is Python with tests, called from NSIS.**
  PATH is the one discovery mechanism that helps an agent this installer has
  never heard of, so the installer offers it -- ticked by default, undone on
  uninstall, recorded in `HKCU\Software\media-fetch-pipeline` so the
  uninstaller undoes exactly what was done and nothing else. It is NOT
  implemented in NSIS: `ReadRegStr` is bounded by the build's
  `NSIS_MAX_STRLEN`, and a truncated read written back is how an installer
  eats somebody's PATH. In `mfp install-path` the decision is a pure
  function (case- and trailing-separator-insensitive, appends rather than
  prepends, writes NOTHING when the answer is already correct) and only two
  functions touch the registry. The value's type is preserved, so a
  `REG_EXPAND_SZ` PATH keeps expanding `%USERPROFILE%` for everyone else's
  entries. Verified end to end with the shipped binary: 21 entries -> 22 ->
  21, restored byte-for-byte, `WM_SETTINGCHANGE` delivered.

  The skills tick-box defaults ON only when `%USERPROFILE%\.claude\skills`
  already exists. Defaulting it on unconditionally would write into another
  program's configuration on a machine that does not run that program;
  defaulting it off unconditionally would mean the feature is never found.
  Existing evidence that the user runs that agent is the only honest basis
  for a default here. Silent runs do neither job: a silent uninstall is what
  an in-place update performs, and undoing the PATH there would take it away
  on every update, since the silent install that follows has no page to tick.

- **P-30 A warning is a compiler's way of saying the code was not compiled.**
  `makensis` refused the build with "Variable ... not referenced or never
  set" for each page variable in turn -- one per attempt, because it reports
  the first and stops. The variables were referenced, in code the
  BUILD_UNINSTALLER pass does not compile. Read as noise ("just silence the
  warning") it would have cost the rest of the session; read as a fact it
  named exactly which pass was compiling what. The guard that fixes it,
  `!ifndef BUILD_UNINSTALLER`, is also the assertion: if that pass ever does
  compile `customInstall`, the build fails loudly on an unknown variable.
  And per P-28 the positive control was still required -- a deliberate
  syntax error inside the page function failed the build at
  `assistedInstaller.nsh` line 43, which is the `customPageAfterChangeDir`
  insertion point, proving the page is in the shipped installer rather than
  silently skipped.

- **D-68 The register command is named for what it achieves, not for one
  target's mechanism.** `install-skill` was true for `--target claude` and
  false for the other three: Codex, droid and a repo's `AGENTS.md` have no
  skill mechanism at all, only an instructions file, and what they receive
  is the pointer block. Renamed `agent-register`, pairing with
  `agent-guide`. No alias kept for the old name -- nothing has been released
  yet, and an alias would preserve the false claim at the exact moment it
  does damage: an agent reporting back "I installed the skill into Codex",
  about a thing Codex does not have. Same defect class as O-9 itself, one
  level up: text describing something the machine does not have.

  The rename also settles the payload question it exposed. A skills
  directory is loaded ON DEMAND -- only the description sits in context
  until the skill is used -- so it gets the whole 158-line SKILL.md. An
  `AGENTS.md` is loaded ALWAYS, so it gets ten lines pointing back at
  `mfp agent-guide`. **How the target loads decides how much it is given**;
  putting the full contract in an always-loaded file would charge every
  unrelated conversation for this tool. Rejected: one uniform payload
  everywhere, which would be either a tax on every Codex conversation or a
  Claude Code skill that has to fetch its own contract before it can act.

  Two regression tests: `install-skill` must now be rejected by argparse,
  and `agent-register --help` must name both mechanisms. Calibrated per
  P-28 -- the help text was read back and confirmed to report an absent
  phrase as absent, so the passing assertions mean something.

- **P-31 `sed -i` in git bash rewrites the whole file with LF, whatever it
  read.** P-29 said this repo's line endings are mixed and every scripted
  replacement must assert. This is the sharper version: the assertion has to
  cover the LINE ENDINGS, not just the substitution. One `sed -i` across
  eleven files converted every one of them to LF in the working tree. Git
  hid it -- `.gitattributes` carries `* text eol=crlf`, so the committed
  blob and the diff were both unaffected -- but the working tree is what
  makensis and PyInstaller read, and `installer.nsh` (UTF-8 with BOM, CRLF)
  is where that rule is load-bearing. It surfaced only because the NEXT
  script asserted on CRLF before writing; nothing in the build would have
  said a word. For anything under this repo's `* text eol=crlf`, use a
  Python read/replace/write in binary mode.

- **D-69 A source's format list is not a quality menu.** Measured with
  `yt-dlp --dump-json` against one real 4K upload: 33 rows -- 22 video-only,
  6 audio-only, 4 storyboard sheets, 1 progressive. This adapter translated
  all 33 into `Variant`s, so the policy engine was choosing between things
  that are not renditions. Consequences measured on the shipped code, not
  reasoned about: `smallest` returned itag 139, an `.m4a`, as the video;
  storyboards arrive with real dimensions (48x27 up to 320x180) so a low
  `max-height` could return an `mhtml` contact sheet; and `best` returned
  **640x360 on a 3840x2160 upload**, because `item.audio` was None, so
  `withholding_reason` reported `no_audio_track_progressive_only` for every
  video-only row and the single progressive format was the only survivor.
  `classify_row` now names each row -- media / audio / storyboard /
  segmented / unusable -- and only media rows become candidates.

  A row with no codec fields at all is classified as media on purpose (the
  bare-`url` shape some extractors return), and so is any image extension:
  the first draft dropped stills, which emptied the manifest for every image
  post, and the existing `test_an_image_entry_is_not_called_a_video` caught
  it on the first run.

- **D-70 The audio track is paired at translation time, and the pair must
  share a container.** Populating `MediaItem.audio` is the whole of 4b's
  selection half: with it, `best` reaches 3840x2160 and `max-height:1080`
  reaches 1920x1080, both `needsMux`, both handed to the two-transfer +
  ffmpeg path `download.py` already had. Rejected `yt-dlp -f <selector>` as
  a second downloader: the DASH URLs were verified directly range-readable
  (HTTP 206, 2.2-3.5 MiB/s, `content-range` reporting the full 712 MB), so a
  second transfer path would have bought nothing and cost progress
  reporting, cancellation, resume and naming.

  Only ONE container family is offered, because `download.py` picks its
  ffmpeg muxer from the destination extension -- `-f webm` with an AAC track
  is refused. The family with the highest reachable rendition wins among
  those that have an audio row; a family with no audio row has no muxable
  rendition at all, so excluding it costs nothing. On the measured payload
  that keeps 15 mp4 rows and sets aside 8 webm duplicates of the same
  resolutions. Those are recorded as `container_mismatch` and deliberately
  NOT announced: they cost the user no quality, and calling them exclusions
  would make a routine pairing decision read as a loss.

- **P-32 The verification wall was upstream, and the control said so.**
  **SUPERSEDED 2026-08-19 by P-34: the conclusion below is wrong.** The
  measurements stand; what they were taken to prove does not. Neither
  "eliminated" variable had actually been tested at a working value --
  the yt-dlp update went to the stable channel, and deno was installed
  but on no PATH. Read P-34 before acting on anything in this entry.
  M10's end-to-end check never ran: every YouTube transfer on this machine
  returns HTTP 403. The instrument was checked before the conclusion was
  drawn (P-28), in both directions:

    our downloader, itag 394, no Range        403
    our downloader, `Range: bytes=0-0`        206  (the size probe works)
    plain GET, `Range: bytes=0-65535`         206, real bytes
    plain GET, open-ended `bytes=0-`          403
    **`yt-dlp` itself, `-f 394+139`           403**
    **`yt-dlp` itself, `-f 18` (progressive)  403**
    `yt-dlp --extractor-args player_client=web`  no formats at all

  The last two rows are what decide it. yt-dlp cannot download this video
  either, and the progressive format is the one the product was ALREADY
  offering before M10 -- so this is not something M10 introduced and not
  something in our transfer code.

  **The first diagnosis was wrong, and the fix disproved it.** yt-dlp's own
  warning named a missing JavaScript runtime, so deno 2.9.5 was installed
  (user-authorised) and yt-dlp updated 2026.03.17 -> 2026.07.04. Both took
  effect -- yt-dlp now reports `[jsc:deno] Solving JS challenges using
  deno` -- and **every download still returns 403**. Also tried, all
  failing: `player_client=web` ("only images are available"),
  `tv` ("the page needs to be reloaded"), `ios` and `mweb` (no matching
  formats). A JS runtime is necessary and not sufficient.

  What the evidence actually says: the ANDROID_VR client still enumerates
  every format, and its URLs still serve SMALL bounded ranges (206) while
  refusing full or open-ended ones (403). That is YouTube's PO-token /
  client enforcement, which yt-dlp documents as its own topic and which
  moves continuously. **O-11 stays open**, and it is a product-shape
  question rather than a bug: whether this build takes on a PO-token
  provider and the nightly channel, or declares YouTube video transfer
  unavailable and says so honestly. Either way `doctor` must learn to check
  a JS runtime, because "no JS runtime" is a real precondition that the
  product currently reports as a bare 403.

  **Do not re-run the shotgun.** deno present, yt-dlp current, four player
  clients, ranged and unranged GETs are all measured above; the next step is
  a decision, not another attempt.

- **D-71 A settings row is editable only if something reads the field.**
  §9's table lists eight rows; the panel ships four of them as controls.
  下載完成後 and 重複貼上時 have no consumer, so they are absent rather than
  present-and-inert -- a stored setting nothing reads is the same defect as
  a Skill teaching commands the machine does not have (O-9) and a sweep
  setting wired to a function nobody called (B-2), which is three instances
  of one mistake in one round. 同時下載數 and 速率上限 are shown READ-ONLY
  with their reasons beside them instead of hidden: §9 says 1-8 for
  concurrency, but that table predates D-36 (transfers are serial), and a
  spinner that cannot keep its promise is worse than a stated constraint.
  Rejected quietly implementing §9 as written: it would have overwritten a
  later ruling with an earlier spec.

  The Doctor sub-panel calls a missing OPTIONAL dependency 未安裝（選用）
  rather than red, which is R6-5's finding applied one layer up: a report
  that goes red for something the product does not need teaches the reader
  to ignore the report. It is also where O-11's "no JavaScript engine" is
  said in words, rather than arriving later as a bare 403 on a download.

- **P-33 "Degrade YouTube to audio only" was refuted before it was built.**
  Proposed as a way to keep something working. Measured first, in three
  places, and it does not work: `yt-dlp -f m4a/bestaudio/best` returns 403
  on the current build; the same request through
  `<WORKSPACE>/Local-AI-Transcriber-Pro`'s own venv (yt-dlp pinned
  2026.3.17) and its own `ydl_opts` returns 403; and audio shares the
  googlevideo host that refuses transfers. Two unrelated codebases, one
  wall.

  The sharper measurement, and the one that closes the chunked-range idea
  as well: googlevideo serves a PREFIX and refuses the rest. On itag 139
  (3,871,021 B) the window `bytes=0-262143` returns 206 with real bytes --
  ffprobe reads the result as `mov,mp4,m4a` with the true 634 s duration,
  which is the positive control -- and the very next window,
  `bytes=262144-524287`, returns 403. `bytes=0-1048575` succeeded earlier
  in the same session and fails now, so the boundary moves; what does not
  move is that a whole file cannot be assembled. Building an audio-only
  lane, or a small-window downloader, would have produced a truncated file
  that looks valid to a player's header parse and is not.

  Also tested and refuted: `--impersonate chrome` (needs curl_cffi <0.16 --
  0.16 installs but yt-dlp reports every target unavailable; 0.15 works and
  still returns 403). The three commercial sites the user named disclose
  nothing technical; whatever they run is server-side and unpublished. O-11
  stands: this build says `platform_transfer_blocked` and does not pretend.

- **P-34 O-11 is closed, and it was never a wall. The two variables were
  never crossed.** The user forwarded a community report saying nightly
  yt-dlp plus Deno restored YouTube. Both had been recorded here as
  "eliminated by measurement" in P-32. Both records were wrong, for two
  different operator reasons:

  - **The yt-dlp update went to the wrong channel.** P-32 records
    `2026.03.17 -> 2026.07.04`. A plain date is the STABLE version string;
    nightly carries a time suffix (`2026.08.18.122307`). The fix was in
    nightly and had never been installed.
  - **deno was installed and never reachable.** `winget list` shows
    DenoLand.Deno 2.9.5, but winget wrote no shim into
    `%LOCALAPPDATA%\Microsoft\WinGet\Links`, so `deno` resolved in no shell.
    P-32 quotes `[jsc:deno] Solving JS challenges using deno`, which is why
    it was believed -- one observation of the runtime working was carried
    forward as if it held for every later run.

  Crossed, with both controls:

    yt-dlp 2026.07.04 + node reachable (`[jsc:node]` printed)   403 Forbidden
    yt-dlp 2026.08.18 + no runtime, progressive `-f 18`         format absent
    **yt-dlp 2026.08.18 + no runtime, DASH `bv*+ba`             9,100,482 B**
    yt-dlp 2026.08.18 + deno, `-f 18`                           11,829,048 B
    yt-dlp 2026.08.18 + node, `-f 18`                           11,829,048 B
    **the product, `max-height:480`                             17,616,370 B muxed**

  **The yt-dlp version alone decides it.** A JavaScript runtime is not
  necessary for the path this product takes -- it adds the progressive
  single-file formats the fallback player client omits. P-32's closing line
  ("a JS runtime is necessary and not sufficient") was exactly backwards on
  the first half.

  The generalisable error is not "I forgot a variable". Each variable WAS
  tested; each was tested while the other was still at its failing value, so
  every cell measured said 403 and the one cell that worked was never
  visited. A conclusion of the form "X is not the fix" is only supportable
  when everything else was already known-good, and here nothing was. The
  cheap guard is the one that worked in the end: **a positive control** --
  find one configuration that succeeds before believing any claim about what
  breaks it.

  Second-order: P-28 says calibrate before believing a negative. That was
  followed for the DOWNLOADER (Range probes, ffprobe on the prefix) and not
  for the ENVIRONMENT. `deno --version` in the shell that would actually run
  it costs one command and was never run for the runs that mattered.

  What shipped instead of the ban the user first asked for: `deps.lock.json`
  finally carries `ytDlp.minVersion` (the M7 mechanism had sat unused since
  it was built), `capabilities.py` turns `below_minimum` into a per-platform
  reason code, and `parse()` takes the blocked set as an ARGUMENT so
  `inputs.py` keeps its purity. The refusal is now a condition that lifts
  itself when the machine is fixed, not a sentence about the platform.

  Superseded by this entry: P-32's conclusion, its "do not re-run" list, and
  the `## Now` claim that this machine is a poor instrument -- it was a
  misconfigured one, which is a different and fixable thing. P-33's
  free-prefix measurement still stands as an observation of an OLD yt-dlp's
  URLs and no longer describes the product's behaviour.

- **D-72 A platform is refused at input only when a MEASURED condition
  breaks it, and the refusal names the condition rather than the platform.**
  The user asked for YouTube links to be blocked at paste time with "存在
  youtube連結無法抓取", filtered out, the rest of the batch queued as
  normal. The mechanism was right and the premise was not: P-34 shows
  YouTube works. Shipping the ban as specified would have written a
  permanent false statement into the product and hidden a working feature
  behind it.

  What shipped is the same UX driven by a condition instead of a name.
  `deps.lock.json` gains `ytDlp.minVersion: 2026.08.18`;
  `capabilities.blocked_platforms()` maps a `below_minimum` yt-dlp to
  `{"youtube": "ytdlp_below_minimum"}`; the dialog says the version is old
  and that updating lifts it. On a correctly set-up machine the feature is
  invisible, which is the point -- **the block exists to be absent.**

  Rejected, and why:

  - *Ban YouTube outright.* False on this machine today, and permanent: a
    user who fixed their setup would have no way to discover that.
  - *Block everything yt-dlp touches when the version is old.* X and
    Bilibili were never affected -- the 403 came from googlevideo, not from
    yt-dlp -- so this would take away downloads measured to work. The set is
    deliberately just YouTube.
  - *Fail closed when the check itself errors.* `current_blocked_platforms`
    degrades to "nothing is blocked" on any failure. Refusing a download
    because our own probe crashed costs the user something real on no
    evidence, while the opposite mistake costs one honest error at transfer
    time that the transfer layer already produces.
  - *Compute the block inside `parse()`.* It would need yt-dlp's version,
    which means a subprocess behind a function the GUI calls on every
    keystroke, and it would cost `inputs.py` the purity its docstring
    promises. The server computes it once from a cached `doctor` report and
    passes it in; `GET /doctor` refreshes the cache, which is the recovery
    path -- updating yt-dlp and re-opening Settings lifts the block in the
    same action that showed it was fixed.
  - *Gate only `/input/parse`.* `POST /v1/queue` is reachable without ever
    asking for a preview. A gate the polite caller passes through is the
    shape this project has now found in itself four times.

  Also ruled here: the support popover lists only what `identify()` really
  routes, with each platform's caveat stated. **Facebook is named as NOT
  supported** -- it has no host entry, falls to `generic`, and mostly needs
  a login this tool never does (D-2). Listing it because it sounds like it
  should work would be D-68's defect one layer up: a claim that is true for
  a smaller set than it names.

- **P-35 The confounder was in the ENVIRONMENT again, and the same guard
  caught it.** Bilibili transferred nothing: the probe succeeded and the CDN
  answered 403, wearing the TRAP-4 message about a mangled or expired
  signature. Three readings were taken before one was true:

  1. *"It is the User-Agent."* Bare request 403, UA-only 206. Wrong.
  2. *"Everything is refused."* The same UA-only case now 403. Also wrong.
  3. The host had CHANGED between probes -- `akamaized.net` the first time,
     `bilivideo.com` the second. Bilibili hands out a different CDN mirror
     per probe, and the two do not have the same policy. Every comparison so
     far had been across mirrors.

  Holding the mirror constant settled it in one run:

      cosov mirror, our UA only                      403
      cosov mirror, UA + Referer                     206
      cosov mirror, yt-dlp's full header set         206
      cosov mirror, that set MINUS Referer           403

  **The `Referer` is the necessary header**, and P-34's lesson repeated
  itself exactly: two variables were being changed together (headers AND
  which mirror answered), so each reading described a cell nobody had
  isolated. The positive control was yt-dlp downloading the same video
  successfully -- without it, the second reading ("everything is refused")
  would have looked like a platform-wide block and closed the investigation.

  Second finding, which decides the fix: within ONE manifest the video
  formats are split across both mirrors, but **every audio format sits on
  the refusing one**. So "pick a different variant" is not an available
  move -- a muxed Bilibili download fails whatever rendition is chosen.

  yt-dlp reports this per format in `http_headers` and the adapter was
  discarding it. Same shape as D-69: the source told us something and the
  translation threw it away.

- **D-73 What a source says a URL needs is carried, through an allowlist,
  and the transfer still owns the Range.** `Variant.requestHeaders` and
  `SidecarAsset.requestHeaders` carry `Referer`/`Origin`/`User-Agent`/
  `Accept`/`Accept-Language` and nothing else.

  Not a passthrough, deliberately: these values arrive from a subprocess and
  end up on our own outbound requests. `Cookie` is excluded and must stay
  excluded -- D-2 means this tool carries no credentials, and a source able
  to hand us one could make us act as a logged-in user without anyone
  choosing that. `Range` is excluded because a source able to narrow it
  could turn a resume into a truncated file whose header still parses, which
  is P-33's failure mode arriving by a different door.

  `None`, never `{}`, when nothing is carried: a manifest for a platform
  that needs no headers -- every platform measured before Bilibili --
  serializes exactly as it did before the field existed.

- **D-74 Danmaku is saved as the source's own XML, and only for Bilibili.**
  Ruled by the user 2026-08-19 after measurement: 1068 entries on one video,
  each `<d p="737.32,...">text</d>` where the first field is the appearance
  time in seconds, so the timeline is the source's rather than something
  reconstructed. Saved beside the media as `<stem>.danmaku.xml`.

  Rejected, and why:

  - *Convert to SRT/ASS.* ffmpeg cannot read the format at all
    (`--convert-subs ass` fails with "Invalid data found"), so this needs a
    converter of our own, and danmaku lane assignment and collision
    avoidance is an independent rendering problem. Deferred whole rather
    than shipped half-working.
  - *Ask for subtitles on every platform's probe.* `--dump-json` alone
    reports `subtitles: {}`; the flags cost an EXTRA request. Spending one
    per probe everywhere to serve a feature one platform has is a request we
    do not need, and D-33's guard is bot protection rather than a quota.
  - *Read every subtitle language.* Bilibili's real CC subtitles need an
    account (yt-dlp says so in a warning). Only `danmaku` is read, because
    it is the only one that comes back without a login.
  - *A settings toggle.* Nothing would read it. That is this project's
    recurring defect and it is not being added on purpose.

  A `SidecarAsset` is NOT a `Variant`: never a rendition, never something
  the policy engine chooses between, never in the quality picker. It is also
  allowed to fail alone -- the item it belongs to already succeeded, and
  failing a video the user asked for because a comments file did not arrive
  would be a bad trade. The popover says the file is written, because
  writing a file nobody asked for and mentioning it nowhere is INV-7's
  failure in another form.

- **D-75 O-10, one instance closed: `no_media_in_post`.** An X post with no
  video returned exit 5 `upstream_structure_change`, and SKILL.md tells an
  agent exit 5 means the site changed and needs a code fix -- so an ordinary
  text-only tweet sent readers to debug a parser. Measured on a link the
  user supplied: yt-dlp answers "No video could be found in this tweet".

  Now exit 3, sharing it with `unsupported_url` because they call for the
  same response: nothing here can be fetched, do not retry, do not try a
  variation. HTTP 422 rather than 502 -- nothing upstream is broken, it
  answered and the answer was "there is nothing here". The GUI's recovery is
  `remove`, not `retry`: the post is fine and retrying finds the same
  nothing.

  Matched on yt-dlp's own message and kept NARROW on purpose. The defect
  being fixed is over-broad classification, so anything not measured to mean
  "no media here" stays exit 5; curing an over-broad rule with a second
  over-broad rule only moves the problem. O-10 is not closed -- exit 5 still
  covers "the site changed" and "there is no network" -- but the case that
  actually bit is out of it.

- **D-76 A sound track is not a rendition, and the container is the only
  thing that can say so.** Measured on Instagram Reel `DemoPostS18` while
  spiking quotestack: `fetch --policy best` returned a 519 KB `.m4a` -- bare
  AAC, no picture, confirmed with ffprobe -- as `status: "ok"`, for an item
  whose `kind` is "video", out of a manifest that carried a 1080x1920
  rendition. Nothing below the choice was lying: the eleven video-only rows
  had no track to be joined to, `withholding_reason` reported exactly that,
  and `_selectable` fell back to what was left. What was left was the sound.

  Rejected the obvious predicate -- "no width or height means it is not a
  video" -- because measuring it first showed it wrong: the Instagram
  capture in `tests/fixtures/instagram` carries three progressive `mp4`
  variants with `hasAudio=True` and no dimensions at all, and on a machine
  without ffmpeg those are the only rows that can be downloaded. That rule
  trades an audio file for no file.

  What can be determined is the container: an `.m4a` cannot hold a picture,
  whatever its codec fields claim. `policy._renditions` drops audio-only
  containers from the candidate list of every item -- an `.m4a` is no more a
  rendition of an image than of a video -- and `mp4`/`webm` are deliberately
  absent from that set, because both carry video and an audio stream in one
  is indistinguishable from a rendition whose dimensions the source did not
  report. A gate may only rule on what it can determine. The dropped rows
  are counted into `manifest.excluded` as `audio_only`, the same ledger the
  yt-dlp adapter's own filter reports through (D-69): a filter nobody can
  see is the defect this project keeps repeating.

  The ending when nothing survives is an explicit failure, not a silent
  video. `download._download_muxed` refuses to ship video-only bytes as a
  file with no sound, that refusal is a named test, and reversing it is a
  ruling to be asked for rather than a patch to be slipped in. Two sentences
  around it were wrong and were corrected in the same pass: `degradedReason`
  named the withheld rung by `height` -- "the 1920p rendition" on a
  1080x1920 Reel, which does not exist -- and promised "the best
  already-muxed rendition offered instead" even when `chosen` was None,
  describing a file the user was not getting.

  Verified on the live post after the fix: 14,002,651 B, `vp9 1080x1920` +
  `aac`, and `mfp stack` then produced its 1080x2655 image from it.

- **D-77 The refusal stays the default, and the user can answer it.** D-76
  ended a soundless post with `dependency_missing` and no file. The other
  option -- deliver the video-only rendition silently degraded -- was
  rejected as a DEFAULT because it reverses a ruling that has a named test
  (`test_a_mux_variant_with_no_audio_track_refuses_to_write_a_silent_video`:
  "a broken promise must not resolve to ship the video-only bytes"). User
  ruling 2026-08-20: keep the refusal AND let the refusal be answered, which
  costs neither.

  `fetch --allow-silent-video` is per-invocation and off everywhere else.
  Rejected a config default: a setting that permanently allows silent output
  IS the §14.1 silent downgrade, just spelled once instead of every time.
  The failure message names the flag, so the choice is offered at the moment
  it becomes relevant rather than hidden in `--help`; `_dry_run_rows` calls
  the same `nothing_choosable_detail`, because a dry run whose reason
  differs from the run it predicts is a preview of something else.

  The door opens exactly one inch. It is no help when the sound EXISTS and
  only the muxer is missing -- there the file is one ffmpeg install away and
  a silent copy would spend the user's bytes discarding something
  recoverable -- and it never trades sound for resolution: a 720p WITH sound
  still beats a silent 1080p, because the flag is a floor under "nothing at
  all", not a new ceiling. Delivered files stay `status: "ok"` with the loss
  in `degradedReason` and in `_info.txt` beside the file.

  Three older defects fixed in the same pass, each measured on the live post:
  **(a)** `withholding_reason` asked about ffmpeg first, so a post with no
  audio track AND no muxer told the reader to install a muxer that would
  have had nothing to mux; **(b)** `media_filename`'s `height=` argument was
  a lie -- a 1080x1920 Reel landed as `_1920p.mp4`, and the parameter is now
  `rung=`, fed by `resolution_class` (the same 2026-08-17 ruling, in the
  other place it shows); **(c)** `smallest` returned a row with no
  dimensions ahead of a measured 720x1280, because unsized sorts as `(0,0,0)`
  -- missing dimensions are not a claim to be small, they are no claim, so
  sized renditions now win when any exist and unsized ones remain the answer
  when none do.

  Verified live on a manifest reduced to video-only rows: without the flag,
  exit non-zero, no bytes written, and the detail names the flag; with it,
  13,462,493 B whose ffprobe shows ONE stream (`vp9 1080x1920`, no audio) at
  `..._00_1080p.mp4`, and `_info.txt` carrying the declaration. The same
  manifest's three dimensionless mp4 rows -- the ones a width/height rule
  would have discarded -- were confirmed to be real videos: `h264 720x1280`
  + `aac`, 6,440,542 B.

- **P-36 Staging a file by name is not staging it by authorship, and the
  tests will not tell you.** Two sessions were live in this repo at once.
  One was building stack-from-URL and left its in-flight edits in the
  SHARED main checkout (`src/mfp/cli.py` + `src/mfp/stack.py`) rather than
  in its own worktree. This round noticed `stack.py` in `git status`, left
  it alone, and then staged `cli.py` by name without reading its diff -- so
  143 lines of the other session's work were committed under this round's
  message, and `main` was briefly BROKEN: the committed `cli.py` imported
  `caption_tracks` / `pick_caption_track` / `StackError` from a `stack.py`
  that was never committed.

  **The full suite passed anyway**, twice, because it runs against the
  WORKING TREE -- where the missing half was present as an uncommitted
  file. A green suite says nothing about what was committed. What caught it
  was reading `--stat` after the merge and asking why a one-flag change
  touched 165 lines. What proved it was checking out HEAD into a throwaway
  worktree and running from there; that is the only test that answers "does
  the committed tree stand on its own".

  Repaired without touching their bytes: `git reset --mixed` to the base,
  rebuild `cli.py` as base-blob + this round's two edits (every anchor
  asserted, since the file was live), re-commit, restore their snapshot,
  `cmp` both files against pre-surgery copies. Standing rules from it --
  stage by explicit path AND read `git diff --cached` before every commit;
  when any foreign file appears in `git status`, assume the change spans
  more files than the one you noticed; verify a claim about `main` in a
  detached worktree, never in the tree you are editing.

- **D-78 `stack` is a job, not a second kind of queue task.** The GUI needed a
  place to put quotestack work, and the queue was already there: states, a
  worker, events, cancel, a table. Rejected adding a task kind to it. The
  queue's vocabulary describes a TRANSFER -- PROBING, DOWNLOADING, EXPIRED,
  progress in bytes, a resumable `.part` keyed on a URL path -- and a job
  whose real phases are "scan a band" and "render twenty-four frames" would
  have had to borrow those words and mean something else by them. The table
  would then be showing rows whose "進度 40%" was invented.

  `/v1/stack` therefore has its own states (QUEUED / PREPARING / RUNNING /
  COMPLETED / FAILED / CANCELLED) and shares the SSE bus, which is the part
  that was genuinely general. One job at a time on its own thread, for D-36's
  reason rather than by analogy to it: both are ffmpeg-bound, and two 4K scans
  in parallel finish no sooner while making each other unresponsive.

  Jobs live in MEMORY, last 50 kept. The product of a job is a file on disk,
  which is what survives a restart; persisting the job record would add a
  second thing that can disagree with the queue about what happened. A job id
  that no longer resolves is a 404 with a hint saying the image is still where
  it was written (`stack_job_not_found`).

  Cancellation reaches the work instead of waiting for it: `should_cancel` is
  checked between frame grabs and on the scan's own `-progress` ticks, and
  terminates the child. `StackCancelled` is deliberately NOT an `MfpError` --
  no wire code, no error bundle, no taxonomy row, because nothing failed.

- **D-79 The run log keeps what failed and forgets what worked, and the two
  halves are deleted separately.** There was no log at all: the only record of
  anything was stderr, which lives as long as the terminal, and the GUI made
  that worse rather than better.

  Three rules, each a defect avoided. **(a)** Actions and external programs
  earn a line; QUERIES do not. A line per `GET /queue` or per SSE tick would
  bury the twenty lines that matter under thousands that never do, and a log
  nobody can read costs disk to say nothing. **(b)** A failure gets a FOLDER:
  parameters, the full stderr rather than the three-line tail an error message
  can hold, the equivalent command to reproduce it, and COPIES of whatever
  frames the run kept -- copies, because a work directory gets cleaned and a
  bundle pointing at a deleted frame is a bundle that lies. **(c)** Logging
  never breaks the product: every entry point swallows its own IO errors and
  complains once.

  Retention is asymmetric, by user ruling 2026-08-23: daily JSONL is swept
  after `log_retention_days` (default 3, `0` = off, today's file NEVER
  eligible -- deleting the file being written to make room for the log being
  written is how the session that mattered is lost), while error bundles are
  kept until somebody deletes them, because the failure a bundle describes is
  usually noticed long after the day it happened. Two Settings buttons, not
  one: a single "clear logs" would make the second half of that rule
  unenforceable. The sweep is forbidden from reaching into `errors/`, and a
  test says so.

  URLs lose their query string before they are written. Those queries are
  signed CDN credentials (`oe=`/`oh=`, googlevideo's `sig=`) and a log is a
  file people attach to bug reports.

- **D-80 The extension surface is two levels, and it is called 「延伸工具」.**
  User ruling 2026-08-23 on the shape: a menu button in the header AND on
  every queue row (level one, so later tools have somewhere to land), opening
  one workspace (level two). Rejected a top-level mode switch -- heavier, and
  it hides the queue while a job the queue is not running takes tens of
  seconds. The workspace replaces the content area rather than opening a
  modal, for the same reason: the queue keeps working behind it and going back
  is one click that loses nothing, because the job lives on the server.

  The name was a real fork the user raised. 「擴充功能」 reads as something
  installed from outside and collides with 「擴充設定」 -- settings FOR
  extensions, a different idea again -- so 「工具」 was chosen: it says these
  are things that DO something to a video, which separates them from 設定
  without further explanation.

  Inside, three sections in the order the decisions happen, NOT a wizard: the
  loop this feature is used in is "look at the image, change one number, run
  it again", and a wizard makes you walk the whole path to change the last
  step. The row button is rendered even where it can do nothing, disabled with
  the reason -- a control that appears and disappears teaches nobody where it
  lives.

- **D-81 The region of interest is dragged onto a real frame, and the
  equivalent command is rendered by the server.** Both answer the same
  failure. `--roi 1300:1545` was carried from one video's acceptance run to
  another's, where it landed across a speaker's chest (60%-72% down a
  2160-row frame) and every visual item failed for a reason that had nothing
  to do with what it was checking. A number cannot be judged; a band drawn on
  the picture can. `POST /v1/stack:frame` returns the frame WITH both its own
  dimensions and the scaled ones, so the picker converts a drag into a video
  pixel row without knowing how the server scaled anything; the handles are
  `role="slider"` with arrow keys, which is also the only kind of handle a
  test can move without simulating pointer physics.

  `POST /v1/stack:command` answers "what would this run" without running it.
  Rejected building that line in TypeScript: two renderers of the same mapping
  drift, and the only claim this GUI makes about itself is that it is the CLI
  with a face on it. Copying the displayed line into a terminal is now the
  cheapest way to check that claim, and it is an acceptance item (M3 G3).

- **P-37 Green component tests are not a working app, and one drive found what
  315 of them missed.** The GUI suite passed at 315 before the first real
  launch. Driving the live app then produced two defects in ten minutes.

  **(a)** Four rapid arrow-key presses on a band handle moved the edge by ONE
  step. Every move read the band from the rendered `value`, and four events
  dispatched before React commits all read the same one, so they computed the
  same result and the last write won. The test suite missed it because
  `userEvent` awaits between events -- it renders the very condition the bug
  needs to be absent. Fixed by basing each move on the last band EMITTED, with
  the ref put back in step with the prop on every render. **(b)** With the
  picker open the form is taller than the window, and 產生長圖 sat below the
  fold; no component test can see a viewport it never had.

  The standing rule: a component test proves the component. Before claiming a
  UI works, drive the real thing once -- and write the regression test for
  what that drive found, in the shape the drive found it (here: `fireEvent`
  in a loop, deliberately WITHOUT the awaits that hid it).

## Phase S — 2026-08-23

- **D-82 The GUI engine stays React; NiceGUI was evaluated on evidence and
  rejected.** The user proposed replacing the whole GUI with NiceGUI, on the
  grounds that it suits table work and makes alignment easy, and asked for a
  factual assessment. The premise was CORRECT -- alignment had broken in three
  consecutive acceptance rounds -- and the conclusion still does not follow.

  What NiceGUI genuinely offers: 3.16.0 (2026-08-12), MIT, Python >=3.10,
  built on FastAPI, and `ui.run_with(app=<existing app>)` would have kept the
  whole `/v1` surface and its ~3,200 lines of tests. Quasar's QTable does
  derive header and body alignment from one column definition. Package would
  drop ~40 MB (pywebview uses the system WebView2 instead of a bundled
  Chromium).

  Rejected on three measurements. **(a)** The ROI drag is pure client-side
  React state today; in NiceGUI every `mousemove` is a socket.io round trip to
  Python, and NiceGUI's own docs recommend throttling it -- the one
  interaction that cannot afford it is the one just accepted. **(b)** Cost:
  5,907 lines of GUI source, 316 tests, 1,225 lines of Electron with 30 tests,
  a 233-line NSIS script. **(c)** Overwriting behaviour that already passed
  UAT is a new bug by this project's own rule.

  The one thing NiceGUI would have fixed is available without it, and D-83 is
  that thing.

- **D-83 One column definition drives the header, the widths and the body.**
  Alignment was declared twice: a width on `.mfp-col--*`, an alignment on the
  header cell's class, and -- three columns out of ten -- nothing at all on
  the body cell. Nothing made the halves agree, so they drifted, three
  acceptance rounds running (UAT item 5-6; R7-5 on 2026-08-16; 操作 measured
  229px off its own buttons on 2026-08-23).

  `QUEUE_COLUMNS` in `entities/task/model/columns.ts` now emits `data-align`
  onto both `<th>` and `<td>`, with one CSS rule per alignment keyed on that
  attribute. A header that disagrees with its column is no longer a bug that
  can be written. The widths moved there too, each beside the measurement
  that justifies it -- a number whose reason lives in another file is a number
  the next person changes.

- **D-84 Geometry gets a second RUNNER, not a second unit suite.** vitest runs
  in jsdom, which has no layout engine: `getBoundingClientRect()` returns
  zeros there. An alignment defect is not something the 316 tests failed to
  check, it is something they cannot see. Playwright, four assertions, all
  RELATIVE (a header edge against its own column's body edge; a cell's centre
  against its own row's centre; row height against the declared
  `--row-height`; any overflowing cell against whether it says so with an
  ellipsis). Absolute pixel expectations were rejected: they break on the first
  font change and teach everyone to update the number instead of reading the
  failure.

  It earned its place on the first run by finding a fifth defect nobody had
  reported -- 畫質's select sitting 6px right of its own header, a margin left
  over from when two columns shared a cell.

- **D-85 `transcript` composes `stack`, and is deliberately not a job.** The
  user said they did not know how to get a YouTube video's captions. Every
  part of doing so had existed since Phase R -- track listing, preferring a
  human track, taking the language actually SPOKEN over a translation of it,
  de-duplicating rolling captions, caching beside the video. What was missing
  was an EXIT: it existed only as an intermediate on the way to an image. So
  the answer was a command, not new capability, and it composes `stack.py`
  rather than reimplementing it -- two answers to "which track, and where is
  it cached" is how a GUI ends up disagreeing with its CLI.

  Not a job (contrast D-78): a metadata read plus a small download is over
  before a spinner turns once, and job states would be a second vocabulary for
  nothing. The handlers are sync `def` so FastAPI runs them off the event
  loop; the neighbours in `routes_stack` are `async def` because ffprobe and
  one frame grab are sub-second and a caption fetch is not.

  The default rendering timestamps every line because the reader's question is
  not "what was said" but "which part do I quote", and those stamps are
  `--from`'s own grammar.

- **D-86 A selection becomes a window, and cannot be non-contiguous.** One
  `stack` run makes one image from one window, so two separate passages could
  never both be honoured. The first implementation warned about the gap; the
  warning was removed and plain click made to REPLACE rather than add, which
  makes the state the engine cannot serve unreachable instead of merely
  described. A warning for a state that cannot occur is dead code that reads
  as diligence.

  The window rounds OUTWARD (floor the start, ceil the end): a second short
  silently drops a line the reader explicitly picked, a second long costs a
  frame nobody minds.

- **D-87 Three health-check fixes: a registry row, an unmodelled apparatus, a
  second writer.** From the Mode B review (`docs/review-2026-08-23-
  architecture-health.md`, nine findings, seven fixed).

  **(a)** `PlatformTransferBlocked` declared exit 4 and `SKILL.md` documents
  exit 4 as "stop, do not retry", but the class was absent from
  `errors.TAXONOMY`, so `exit_code_for` returned None and
  `pipeline.fetch_exit_code` read that as `or 1`. The one code whose purpose is
  to stop an agent retrying came back as the code that invites one. The new
  test derives its expectation from the CLASSES, because the old one compared
  TAXONOMY against a hand-maintained mirror and a class missing from both
  passed.

  **(b)** `stack._run` mapped a non-zero exit to `media_tool_failed` and let
  `FileNotFoundError` escape, so a machine without yt-dlp got a traceback and,
  over HTTP, a 500 with no `errorCode`. `dependency_missing`/exit 6 had existed
  since M1 and `mfp doctor` reported it; the paths that USE the tool never did.

  **(c)** `TaskQueue.load()` demoted in-flight tasks by direct assignment, and
  `PROBING -> PAUSED` was not an edge the machine had. Now a named
  `RESTART_RECOVERY` table with a test asserting every row is a legal edge.
  The destinations were deliberately left unchanged -- making the write
  checkable is a correctness fix; changing where an interrupted probe lands is
  a question about what the row should SAY, and belongs to whoever owns the
  wording.

  Also: `PIL._avif` (7.53 MB, the largest file in the bundle) excluded because
  nothing reads AVIF -- verified by rebuilding and stacking a real video with
  the packaged exe, not by asserting that Pillow tolerates it.

- **P-38 A gate that cannot observe the property it is trusted for reads as a
  pass.** Five of the nine health-check findings, and both defects the
  previous round found, are the same shape:

  jsdom has no layout engine, so 316 tests could never see an alignment
  defect. `layering.test.ts` linted planted fixtures and never `src/`, so a
  real lateral import passed for a full round while the file's title promised
  the tree was clean. `test_error_registry` checks TAXONOMY ⊆ wire codes and
  never the reverse, so a lost exit code was silent. `boundaries/element-types`
  sees imports, not placement, so a slice in the wrong layer that happens not
  to import sideways still passes. `transition()` is the state machine's gate
  and the recovery path does not go through it.

  The standing question, before "did it pass": **can this gate observe the
  property at all?** Both cures this round came from asking it -- a runner with
  a layout engine, and a check derived from classes rather than from a mirror.
  The corollary: a rate is worth nothing without the ruler beside it, and a
  green suite is a fact about the gates, not about the code.

## Phase T — 2026-08-25

- **D-88 `mfp` performs no analysis; the calling agent does the seeing.**
  The user's goal is "hand an AI an Instagram URL and have the post explained
  back". The tempting build is a vision provider inside `mfp` -- Ollama, or an
  API key. Rejected: the caller is already an agent with vision, and it is the
  best analyser in the room. What is missing is not a capability but an EXIT
  and a destination, exactly the `transcript` shape (D-85). No model call, no
  key, no provider interface either: the swappable-weak-point rule applies when
  the replacement is NAMED, and one implementation is the right shape until a
  second is real. An unattended local model stays a named extension point.

- **D-89 One fetch, one balanced rung, serving BOTH analysis and archive.**
  Two reversals in one round, both driven by measurement. The plan was 720p for
  the AI and `best` for the archive; the measurement (`docs/spike-05`) showed
  Instagram's ceiling of 1080 is already under Claude's downscale threshold
  (2576 px long edge, 4784 visual tokens), so the second copy would have saved
  US$0.027 a post and cost a whole second-file mechanism -- recommendation:
  fetch once at `best`. The user went further: keep one file at a middle rung,
  "most real cases only need to be viewable", and it takes less space. Accepted.
  Two problems dissolved with it -- no second copy means no analysis cache and
  no filename collision (image filenames carry no rung suffix; only video does).
  The one-way cost is recorded rather than discovered: signed URLs live
  31.6-105.6 h, so the original is gone unless re-probed inside that window.

- **D-90 The explanation lands beside the media and a second run APPENDS.**
  `_analysis.<lane>.md` in the post directory, entries opened by `## <ISO-8601>`.
  Rejected overwriting: the file is a SUBSTRATE the user intends to re-work
  later ("整理至各個需要的檔案"), and something already summarised cannot be
  re-summarised in a different direction; also the house rule that a silent
  overwrite is worse than an error. Rejected extending `_info.txt`: its
  semantic is "what the platform said", the analysis is "what we inferred", and
  once mixed nobody can tell which sentence is whose. What is stored is the
  DETAILED version of the same explanation given in conversation -- not a raw
  model dump, and not a reorganised one.

- **D-91 `--lane` is recorded, never derived.** `content` vs `visual`. The
  user proposed a small classifier; rejected building one inside `mfp`, because
  the calling agent has already read the user's question and is a far better
  classifier -- shipping a worse one beside a better one buys certain
  maintenance cost for certain quality loss. The agent decides and ASKS when
  ambiguous; `mfp` writes the value into the filename and the entry header.
  Recording it is the load-bearing half: an unlabelled explanation cannot be
  read back, since "the light is harsh" answers a different question per lane.

- **D-92 A square crop is not a rendition.** Instagram serves two ladders for
  one photo: untagged candidates preserving the original frame (1122x1402,
  720x900, 640x800, ...) and `stp=...s{N}x{N}` candidates that are SQUARE CROPS
  (1080x1080, 750x750, ...). Measured, by fetching all thirteen. `variants` is
  a quality menu of things that ARE the media the item claims to be, so crops
  are excluded whenever an aspect-preserving candidate exists, counted through
  the existing `Manifest.excluded[]`. Kept when an item has only squares -- a
  square original's square rendition is the whole picture. This caught a
  proposed default (`max-height:750`) that would have archived every portrait
  photo with its top and bottom cut off, permanently, under D-89's one-file rule.

- **D-93 (ADR-B1, user ruled A 2026-08-25; shipped as A′) The ladder was
  declared in `stp` the whole time.** The user ruled that `probe` must know
  every candidate's size, accepting ~42 extra round-trips per carousel because
  "the cost is time, not money, and time is what you budget for when you use an
  AI". Re-verifying the ruling's PREMISE before writing it into the spec showed
  the premise was mine and it was wrong: `stp` carries `p{N}x{N}` (scale, aspect
  preserved), `s{N}x{N}` (square crop) and `c{x0}.{y0}.{w}.{h}a` (crop box, from
  which a centred crop gives the original as `w x (h + 2*y0)`). All 13 rows
  derive statically, zero requests, and agree row-for-row with the download
  measurement that produced D-92. So A's GOAL ships at C's cost.
  **Rejected**: dropping the ranged GET entirely -- it survives as the named
  fallback for rows `stp` cannot resolve (non-square `p` box, no sibling crop
  token, no `stp` at all) and as an agreement check in the test suite, because
  a static parser nobody cross-checks is P-38 waiting to happen.
  **The trap for the implementer**: classify by the LETTER, never by whether
  the box is square -- `p720x720` is a square box that yields 720x900, and a
  `w == h` classifier would mark every aspect rung as a crop and drop the entire
  usable ladder. Also: `1122` becomes a CORRECT rung after the fix (the original
  is 1122x1402), so "assert 1122 is gone" is a broken acceptance check; the
  property is six distinct rungs where there was one.

- **D-94 (ADR-B2, verified not argued) `asset_key` includes the transform,
  because one path is thirteen pictures.** The suspicion was recorded as
  conditional and unverified; the test reproduced it on the first try. Two
  renditions share one CDN path and differ only by `stp`. The single-stream
  transfer path never passes `expected_total` (only the muxed video path
  does), so `resume_offset`'s discriminating branch is dead code for images,
  and the surviving `.part` is SMALLER than the recorded total so the size
  check does not fire either. Interrupt `--policy best` at 800 of 5000 bytes,
  run `--policy max-height:720`, and 400 bytes of the small rendition are
  appended to 800 of the large one for a total of exactly 1200 -- the small
  rendition's true length. **The corruption is size-correct**, which is why
  nothing downstream could have caught it. Fix: the key is now
  `path?stp=<transform>`; `stp` does not rotate between probes (unlike the
  signature) and does not vary by edge (unlike the host), so it costs none of
  the properties the path-only key was chosen for. A `.part` written before
  this is discarded rather than continued -- one re-transfer, which is the
  direction this module always takes on doubtful provenance.
  **"Does not rotate" was asserted here and MEASURED afterwards**, when a
  review flagged it as the load-bearing unverified premise: two independent
  captures of the same post, nine days and two different acquisition paths
  apart, carry 13 `stp` values that are byte-identical, `sh2.08` included
  (`docs/spike-05-image-ladder.md` 追加三, re-runnable as
  `docs/spike-05-stp-stability.py`). n=1 post at two moments -- enough to rule
  out per-request rotation, not enough to promise permanence -- and the
  failure direction stays safe either way.
  **Rejected**: passing `expected_total` down the single-stream path. It would
  have closed this instance and left the key still unable to name the asset,
  so the next thing that shares a path would find the same hole.
  **The part worth carrying forward**: this was latent *because* `--policy` was
  broken. One file per path was true only while every policy returned the same
  file. **Fixing M0 is what made it reachable** -- repairing a gate changes what
  the gates around it are exposed to, so the blast radius of a fix deserves the
  same look as the fix.

- **P-41 Two reviews, four defects, and every one of them was "a wrong number
  where the doctrine says None".** The M0/M1 work was dispatched to two
  adversarial reviewers because the user asked for third-party verification
  per major segment. What they returned was not style: (1) the recovery of an
  item's original size accepted a row that merely LACKED `stp` as proof that
  it was the full picture, so a mixed payload would scale every rung off a
  thumbnail's ratio -- and M1's fallback only repairs sizes that are `None`,
  so a wrong one has no net behind it; (2) `parse_stp` collapsed "no resize
  token" and "a resize token this grammar cannot read" into `original`, which
  reports a shrunken rendition at full size; (3) the probe-time fallback had
  neither the concurrency limit nor the time budget its own PSM card
  specified, so a drifted grammar would block `probe` for minutes in silence;
  (4) `measured_size` followed redirects and buffered whole responses, so a
  substituted placeholder would be parsed and its dimensions reported as the
  rendition's.
  **The pattern is one shape**: every finding was a path where the code
  produced a confident number instead of admitting it did not know. That is
  the same defect this whole phase existed to remove, arriving through paths
  the fix itself opened. A repair is a new surface, and it deserves the
  suspicion the original had.
  **Also worth keeping**: the reviews were right about things the tests were
  green on. 1,612 passing tests did not see any of the four, because none of
  them could -- the shapes involved are not in the corpus. Green is a fact
  about the gates.

- **P-42 Four reviews, seven defects, and the suite could not see one of them.**
  Two rounds of adversarial review (M0/M1, then M2-M4 plus a security pass)
  against a suite that went 1,612 -> 1,687 passing. Every finding was real and
  none was style. The reason none could be caught is the same each time: the
  suite's inputs did not contain the shape. No test used a post id with an
  underscore, so a substring glob handed item 1 item 0's picture. No test used
  a `--post` directory without a manifest, so `brief-save` wrote an orphan
  analysis file into the output root. No test used a real `run_fetch`, so
  `brief` downloaded the video it then reported as skipped. The adversarial
  test for entry forgery used a timestamp without the marker and the marker
  without a timestamp -- and the regex needs both.
  **The lesson is about corpora, not carefulness**: a green suite is a
  statement about the inputs someone thought of. Reviewing FOR MISSING INPUT
  SHAPES found more than reviewing for wrong logic did.
  **Second-order, and the more useful half**: three findings were places where
  a REPAIR opened the hole. `asset_key` needed `stp` only because M0 made
  `--policy` work; the video download only mattered once `brief` existed to
  disclaim video; the entry-forgery route exists because SKILL.md tells the
  agent to quote suspicious captions. A fix is a new surface. Review it as
  one.
  **What the security pass confirmed rather than found** is worth keeping too:
  `Path.resolve()` on Windows normalises junctions, 8.3 short names and UNC
  forms, so the containment check holds against the classic path aliases. The
  gap there was scope, not bypass -- INV-B6 claimed a property of the post
  DIRECTORY while only delivering it for the package.

- **P-40 A function's NAME was used as the boundary of what had been checked.**
  `quality_tag()` decodes exactly one query parameter (`efg`). Its `None` was
  read as "this URL declares no size", and that reading became a written
  finding, an ADR, and a question put to the user -- who answered it and
  accepted a cost that did not exist. Nothing was measured wrongly; the
  measurement was aimed at the wrong place because the instrument's name
  described a larger territory than its body. Sibling of P-38 (a gate ruling on
  what it cannot observe) and of P-39 (a redacted instrument reporting absence);
  the three share one shape, so the check is now: **before writing "X declares
  nothing", name the exact bytes that were examined.** The evidence was in the
  spike's own output -- `distinct stp values: 13` -- printed and not read.
  Cost: one wrong ADR, one user decision spent on a false premise. Caught
  before any code was written, which is the only reason it was cheap.

- **P-39 The instrument was redacted, and the null result read as a fact.**
  The first Phase-1 measurement reported "no platform declares image
  dimensions anywhere". It was true of the committed fixtures and false of
  Instagram: redaction strips `image_versions2.candidates[]` down to `url` and
  rewrites the query, so both the dimension fields and the `efg` quality tag
  are gone. Re-running against `tests/fixtures/_raw/` gave the real answer.

  P-38's shape one layer up: the check could not see the property, and its
  silence was read as information. Worth recording specifically because
  `capture`'s two-directional redaction check VOUCHES for these fixtures -- and
  it vouches for item count, kinds and variant counts, none of which is
  dimensions. A fixture can be correctly vouched for and still be unusable for
  a given measurement. **Measurements run against `_raw/`**, now stated in
  `CLAUDE.md` as a property of the assets rather than as a thing to remember.

- **D-95 (user, 2026-08-28) The model home follows the INSTALL SHAPE, not a
  constant.** An installed build keeps models in `<install dir>/models`; a
  portable build keeps them in `<outputRoot>/_models`. Rejected: a single
  `%APPDATA%` default. The reasoning is about what each build OWNS -- an
  installer asked for a directory and got one, and a portable exe was copied
  to a stick and owns nothing except the output root the user already chose.
  Mechanically the two are told apart by `PORTABLE_EXECUTABLE_DIR`, which
  electron-builder's portable target sets and nothing else does; the sidecar
  inherits the environment, so Python reads it directly rather than being
  told. `MFP_MODEL_HOME` overrides both, first, for the same reason
  `MFP_ASR_PYTHON` beats `asr.python`: a variable is set for one run, and a
  run is where an override belongs.
  **What this replaced**: `model_dir = None`, which handed the question to
  faster-whisper's Hugging Face cache -- 3 GB in a directory nobody named,
  with no surface in the GUI that could show or change it.

- **D-96 Support is decided by reading the model's own bytes; the LOAD stays
  the authority.** `model.bin` opens with a little-endian `uint32` version, a
  length-prefixed spec name and a `uint16` revision (measured against
  `Systran/faster-whisper-large-v3`: `06 00 00 00 | 0c 00 | WhisperSpec\0 |
  03 00`). Three more facts come free: `preprocessor_config.json`'s
  `feature_size` separates the large-v3 generation (128) from everything
  before it (80), the length of `config.json`'s `lang_ids` separates
  multilingual from English-only, and size on disk is size on disk. None of
  it loads the model, so the verdict costs milliseconds instead of thirty
  seconds and 3 GB of RAM.
  **Rejected**: probing through the engine (`ctranslate2.contains_model`).
  It would be a SECOND half-authority -- it cannot answer on a machine with
  no engine, which is the state this whole surface exists for -- and two
  instruments that disagree is worse than one that says what it saw.
  **What it may rule on** (P-38): a spec name that is present and is not
  `WhisperSpec` is refused, because such a model LOADS and then fails three
  layers from its cause. An unrecognised spec, an unreadable header, or a
  binary version newer than any we have seen is a NOTE on a model that is
  otherwise fine. Downgrade-and-forward, never veto.
  **Consequence for `doctor`**: the `asr` row now means "a transcript would
  work", not "this interpreter can import faster-whisper". It used to be
  green on a machine that had the engine and no model -- a capability check
  that can pass while the capability is unavailable, which is P-38's shape
  one layer up. Tightened with `test_an_engine_with_no_model_is_not_reported_as_ok`
  as its regression case.

- **D-97 Three ways in, and only a shortcut may be removed from the panel.**
  copy / move / link, because the difference between them is what happens to
  the ORIGINAL and that is the user's call, not ours. Linking is a Windows
  directory junction rather than `os.symlink`: a directory symlink needs an
  elevated process or Developer Mode, so it fails on exactly the ordinary
  machine the option exists for. Whether a junction can be made is answered
  by MAKING one and removing it (`link_probe`) -- a capability check that
  never exercises the capability is how a greyed-out button lies in both
  directions.
  **The safety property**: a junction reports the same files, the same size
  and the same layout as its target, so nothing downstream can tell them
  apart. `uninstall_entry` therefore refuses anything that is not a link, and
  `_remove_tree_quietly` checks before it recurses. A real model folder is
  sent to Explorer instead, which has a recycle bin where the panel would not.
  Two tests exist for this one property because it is the only irreversible
  thing in the feature.

- **P-43 `large-v3` matched the English-only distilled model, and nothing
  would have said so.** The lenient name match exists so a config that still
  says `large-v3` -- which every existing install has -- finds a folder
  called `faster-whisper-large-v3` instead of re-downloading 3 GB. The first
  implementation stripped `faster-distil-whisper-` the same way, which
  reduced BOTH to `large-v3`: a Chinese recording would have been handed an
  English-only model, come back as nonsense, and no layer anywhere would have
  reported a substitution. Fixed by making the table a MAPPING
  (`faster-distil-whisper-` -> `distil-`) rather than a list of prefixes to
  remove.
  **How it was caught**: a parametrised test row, written because P-42 says
  to hunt for MISSING INPUT SHAPES rather than for wrong logic. The shape was
  "two model families whose names differ by an infix".

- **P-44 The unit suite could not see the folder name it was producing.**
  Installing from a Hugging Face cache landed the model as
  `models/edaa852ec7e145841d8ffdb056a99866b5f0a478` -- a directory listing
  nobody can read and a `model` setting nobody can type. The cause: a scan
  reports the SNAPSHOT path (that is where the weights are) and the caller
  hands that same path back to install, at which point the folder's name is
  the snapshot id. **Sixty passing tests saw nothing**, because every one of
  them BUILDS the folder and therefore names it; only a run against the real
  cache had a snapshot id in it at all.
  Fixed at the point where the name is derived rather than at the two call
  sites: `inspect_model` recognises `…/models--Org--Name/snapshots/<sha>`
  structurally and recovers the repository name, which also covers a person
  browsing one folder too far in the file dialog.
  **The transferable half**: an end-to-end run against real data is not a
  slower unit test, it is a different instrument. This one cost two minutes
  and found something the suite was structurally incapable of seeing.

- **D-98 (user, 2026-08-28) Translation is a SECOND capability, never a mode
  of transcribing.** A separate verb (`mfp translate`) over a caption file
  that already exists; no flag on `transcript`, no automatic pass at the end
  of a recognition run, no path from a URL or an mp3 into it. The reasoning
  is the user's: translating is a decision made after somebody has read the
  original, and the original stays on disk where it can be corrected before
  anything is built on it.
  **Consequence throughout**: `AsrConfig` gets `translation_model` as its own
  field rather than a mode of `model` (writing a translation model into
  `model` silently breaks transcribing); readiness returns a LIST of
  capabilities rather than one verdict, because a machine that transcribes
  and cannot translate is not "not ready"; and `doctor`'s `asr` row reads
  the recognition entry only.
  **Rejected**: one `ready` covering both. It would make every
  transcription-only setup -- which is most of them -- read as incomplete.

- **D-99 The two kinds of model are told apart by twelve bytes, and the
  KIND is what the user is shown.** `WhisperSpec` in the CTranslate2 header
  means recognition, `TransformerSpec` means translation, anything else is
  reported as unknown and handed to neither engine. Before translation
  existed, "not a Whisper model" and "not a model" were the same sentence,
  so a perfectly good NLLB folder was told it was wrong.
  Everything the setup panel shows hangs off that field: a type badge on
  every row of the model list, a capability table naming which KIND each row
  is waiting for (「還缺一個翻譯模型」 rather than 「還缺一個模型」), and a
  per-row 「需要 sentencepiece」 when a model's tokenizer is one this engine
  cannot read.
  **Why NLLB and not a per-pair family**: FLORES-200 treats `zho_Hant` and
  `zho_Hans` as different languages, so "translate into Traditional Chinese"
  is something the model can be ASKED for. It is the deterministic answer to
  the same problem `AsrConfig.script` can only beg for with a prompt.
  **What it costs**: nothing installed. `OpenNMT/nllb-200-distilled-1.3B-
  ct2-int8` ships `tokenizer.json` and no SentencePiece file (listing read
  2026-08-28), and `tokenizers` is already a faster-whisper dependency --
  verified on this machine: ctranslate2 4.7.1 and tokenizers 0.22.2 present,
  transformers and sentencepiece absent.
  **Verified 2026-08-28** against the real model (1,401,014,433 bytes, user
  authorised the download): the inspector reads it as TransformerSpec v6,
  202 languages, `tokenizer.json`, no extra package -- all correct.
  Chinese→English, Simplified→Traditional and Chinese→Cantonese all produce
  genuine translations with the cue timings intact; 8.5 s to load, 2.1 s for
  five lines on CUDA float16. `xyz_Abcd` is refused by name BEFORE the 1.4 GB
  load, which is the check doing exactly what it was built for.
  **What the eye caught that no test could**: NLLB writes `.` and `,` into
  `zho_Hant` output rather than `。` and `，`, and it converts the SCRIPT
  without converting regional vocabulary (`显卡内存` -> `顯示卡內存`, not
  `記憶體`). Both are the model's behaviour, not this product's; whether to
  add a deterministic punctuation pass is the user's ruling and is recorded
  as an open question rather than silently applied.

- **P-45 Two defects in one afternoon, both invisible to the layer that
  should have caught them.** The vocabulary check was written for Whisper
  (`tokenizer.json` / `vocabulary.*`) and applied to every kind, so a Marian
  translation model carrying `shared_vocabulary.json` was condemned for
  "missing" a file it was never going to have -- caught by a unit test whose
  only merit was using an input shape nobody had tried. And `_run_translate`
  named a class that does not exist; 1,846 tests passed, because **no test
  called a CLI handler at all** -- the layer was covered by tests of the
  functions below it and by nothing at its own level. Caught by an
  end-to-end run, now pinned by `test_the_cli_verb_runs`.
  **The shape they share** is P-42's: a check or a layer with no input of
  the relevant shape passing through it. The cheap general defence is the
  one that worked twice here -- run the real thing once, at the real
  boundary, before believing the suite.

- **P-46 The CLI layer had no tests at its own level, and three defects
  lived there.** `_run_translate` named a class that does not exist; it then
  called a method that does not exist on the class that does; and
  `_run_asr_add` filed a translation model into `asr.model`, the field the
  recogniser loads, **breaking transcription on the live machine it ran on**.
  Every one of them was written the same day as an API route that had the
  same rule and a test for it.
  The hole is structural, not careless: `_HANDLERS` entries were covered by
  tests of the functions BELOW them -- `translate_file`, `install_model`,
  `readiness` -- and by nothing that called a handler. So every name a
  handler mentioned was unchecked, and the two undefined-attribute defects
  are simply what that produces.
  **What found each**: the first two, an end-to-end run; the third, an
  end-to-end run against a REAL 1.4 GB model, which is the only thing that
  ever exercised `asr-add`'s selection branch. **The third one did damage** --
  the config had to be repaired by hand -- which is the argument for the rule
  rather than for the tests: a handler that can write a setting can break the
  product, so it needs a test at its own level before it ships, not after an
  end-to-end run finds it.
  Now pinned by `test_the_cli_verb_runs`, `test_the_cli_verb_runs_all_the_way_
  through`, and two `asr-add` cases -- the refusal path and the happy path,
  because the first three tests only reached the refusal.

- **D-100 (user, 2026-08-28) A verified feature that is not in `release/` is
  not delivered.** The standing rule from here on: every feature that is
  finished and verified is REBUILT into `release/` before the round closes,
  including the round that introduced this rule. Green tests are a statement
  about the source tree; the artifact in `release/windows/` is the only thing
  the user can actually run, and until the two agree the feature exists for
  the developer and not for anyone else.
  **Why it needed writing down**: Phase U and Phase V both ended with a green
  suite, a checkpoint and no build. The transcription feature was verified on
  2026-08-27 and the newest installer on disk predates it, so the user's own
  machine could not exercise a single thing either phase built -- which is
  also why three UAT documents are unrun. An unrun UAT is not always laziness;
  sometimes there was nothing installed to run it against.
  **Made observable rather than remembered**: `build-all.ps1` now stamps
  `release/windows/BUILD.json` with the commit, branch, timestamp and the test
  counts the build refused to proceed without. "Is the release current" is
  then `git log <that commit>..HEAD --oneline` -- a question with an answer,
  where before it was a guess from file dates.
  **Deliberately not a gate.** Nothing fails when the stamp is behind HEAD:
  during development it is behind HEAD almost always, and a check that is red
  95% of the time trains people to ignore it (P-38 -- a gate may only rule on
  what it can determine, and "should this commit have been released" is not
  something a build script can determine). It reports; the human rules.

- **D-101 BOTH pipes are drained concurrently, because the RESULT is the
  thing that overflows.** `recognize` and `_run_translator` read the child's
  stderr to EOF and only then read stdout. stderr's EOF is the child exiting;
  a child blocked writing stdout cannot exit; neither side ever moves. stdout
  now has its own thread in both.
  **What it cost**: transcription only ever worked on clips. Measured
  2026-08-28 -- 20 segments finished, 40 hung **forever** -- and 40 segments
  is under two minutes of speech, because a Windows anonymous pipe holds a
  few KB and the result is one JSON object carrying every segment. The
  36-minute file that exposed it sat at 0% GPU for fifteen minutes looking
  exactly like a slow model, which is why it had never been recognised as a
  hang. Afterwards the same file completed in 288 s at 7.7x realtime.
  **Rejected**: a timeout. It would convert a permanent deadlock into a
  slightly faster permanent failure, on precisely the recordings this feature
  exists for.
  **The comment was half-right, which is why it survived review.** It said
  stderr must be drained as it arrives, and gave the correct reason. Nobody
  asked the same question about the other pipe.

- **D-102 The script instruction rides `hotwords`, and the reason is the
  RESET, not the scroll-out.** `initial_prompt` is prepended to `all_tokens`
  once and each window is prompted with `all_tokens[prompt_reset_since:]
  [-223:]`, so it scrolls out after a minute or two. `hotwords` is
  re-inserted by `get_prompt` on every window and is untouched by
  `prompt_reset_since`. Both are now passed.
  **The first prediction was wrong and the measurement said so.** On a clean
  five-minute Chinese recording `initial_prompt` alone held Traditional for
  all 69 lines -- the model's own Traditional output refills the window and
  sustains itself, so scrolling out costs nothing by itself. What costs is a
  window needing temperature above 0.5, after which the next window runs with
  no previous text AND no prompt. Forcing that condition on every window
  separates the arms completely: **62 of 72 lines Simplified with the prompt
  alone, 2 of 27 with hotwords as well**, and the drift starts at the
  28-second mark -- the first window the prompt no longer reaches.
  **Not hypothetical**: the same recording logged TEN real resets in five
  minutes, and a talk show is made of the passages that cause them.
  **What it costs**: 27 tokens per window, checked against
  `MAX_HOTWORD_TOKENS` with the model's own tokenizer before transcribing --
  a future edit lengthening that sentence is the failure this catches.

- **D-103 A COMPLETE result outranks the exit code.** CTranslate2's CUDA
  teardown returned STATUS_STACK_BUFFER_OVERRUN (-1073740791) on 3 runs out
  of 3 on this machine, **after** a transcription that was finished and
  correct. Reading the exit code first threw that work away and reported an
  engine that "exited -1073740791 without saying why".
  Two halves, and both are needed. The runner FLUSHES its result (`emit`):
  stdout is block-buffered when it is a pipe, so the first version of this
  produced a zero-byte stdout and lost 36 seconds of work to a buffer. The
  caller then trusts a parseable `ok: true` payload regardless of the exit
  code, and says on stderr that the engine died on the way out.
  **This is not a weakened check.** Every failure path in both runners writes
  `ok: false` before exiting, and a payload truncated mid-write does not
  parse -- both still fail. Only the case where the work demonstrably
  finished changed. Pinned by `crash-on-the-way-out` and `crash-mid-write`.

- **D-104 The engine reports on its own output, and the report is not a
  veto.** `health` counts temperature fallbacks, context drops, low-confidence
  windows, the longest run of identical lines, and peak memory. A run with
  three or more identical lines in a row is called degenerate -- three
  because two is a person repeating themselves.
  **It found one on its first real run**: seven identical lines, timestamps
  running past the end of the audio. Nothing else in this product could see
  that, because a degenerate transcript is a complete file that parses.
  **Why it also travels as a progress record**: the server forwards
  `on_progress` to the event stream and drops the engine's human lines
  entirely, so a warning printed for the CLI's stderr is invisible in the
  GUI -- and the people most likely to hand this a two-hour recording are the
  ones using the window.
  **Rejected**: refusing to write a degenerate transcript. It would destroy a
  good 95% to protest a bad 5%.

- **D-105 (measured, no change made) Translation does NOT need a
  sentence-merging layer.** The suspicion was that per-cue translation loses
  coherence because cues split sentences. Measured on a real Whisper
  transcript: **6% of Chinese cues do not end in terminal punctuation** --
  Whisper's own segmentation already produces whole sentences, which is
  exactly what a sentence-level model like NLLB wants.
  **Rejected on the evidence**: merging continuation cues and emitting one
  cue for the merged span. It would have changed the shape of every subtitle
  file to fix 6% of them, and the 6% are single clauses whose neighbours are
  adjacent in time anyway. The core need is met; the right move was to stop.

- **D-106 (user-raised, 2026-08-28) `initial_prompt` is never used, because
  it DELETES ENGLISH from code-switched Chinese speech.** 晶晶體 -- Mandarin
  carrying English technical terms, the ordinary register of Taiwanese
  engineering and research talk -- is the case, and the English terms are the
  load-bearing words in it.
  Measured on a recording carrying 26 such terms, Chinese sentences with
  genuine English pronunciation stitched in:

      initial_prompt only (what shipped before this day)   0 of 26 kept
      initial_prompt + hotwords (what shipped that morning) 23 of 26, corrupted
      hotwords alone                                      24 of 26, clean
      no instruction at all                               25 of 26, Simplified

  **Zero.** Every term silently dropped, leaving sentences with holes where
  the words had been. Two differently-worded prompts both scored 0/26 --
  including one that explicitly asked for English to be preserved -- so it is
  the mechanism, not the wording: `initial_prompt` joins `all_tokens`, which
  the model reads as "the transcript so far", and a pure-Chinese seed says
  this is a transcript with no English in it. `hotwords` sits outside that
  running text and only biases.
  **The morning's build was also visibly corrupted**, which the term count
  alone did not show: 62 U+FE50 SMALL COMMA characters instead of `，`, and
  five doubled fragments (`performanceperformance`, `tagag`, `deployploy`).
  Both come from the prompt and both are gone with it.
  **Regression check against D-102's accepted result** -- Simplified
  characters under the forced post-reset condition, on a recording that
  should have none: no instruction 180, `initial_prompt` alone 154, hotwords
  23–32. The property D-102 bought is kept. On code-switched audio post-reset
  the new instruction scores 26 of 26 against the old one's 19.
  **Rejected: `multilingual=True`.** faster-whisper's per-window language
  switch made no difference here (25/26, same as no instruction) because
  晶晶體 switches mid-sentence and the window is 30 seconds.
  **Rejected: dropping the instruction entirely.** Best on English (25/26)
  and it gives up Traditional Chinese -- 25 Simplified characters in the
  mixed recording, 180 post-reset.

- **D-107 The standing instruction may DESCRIBE the rule and must not
  DEMONSTRATE vocabulary.** `hotwords` biases toward the tokens it contains,
  so the wording is a safety question and not a style one.
  The best-scoring candidate on code-switched audio was an example sentence
  in the wanted register -- 「我們先 review 這個 pull request，再決定要不要
  merge。」, 24 of 26 -- and it then **hallucinated twenty English words into a
  pure-Chinese recording**, including "nobody can tell if you are still" in
  the middle of a Mandarin monologue. Disqualified on the second axis it was
  tested against, which is the only reason it is not in the product.
  What ships is 「繁體中文，英文詞彙保留英文。」: an instruction naming both
  jobs, carrying no English of its own, and clean on every axis -- 24/26
  English kept, 0 Simplified, 0 invented English, 0 U+FE50.
  Pinned by a test asserting the instruction contains no Latin characters.

- **D-108 (measured, no change made) Translation handles 晶晶體 as it
  stands.** NLLB passes embedded English technical terms through untouched
  and produces fluent output around them -- 「這個 model 的 performance」 →
  "the performance of this model", 「不是 config 的問題」 → "not a config
  problem". No source-language handling, term protection or glossary was
  needed. The residual errors in the measurement were the test voice's
  English pronunciation, not the translator's.

- **D-109 (design, user-directed) Steering is not verification, so the
  pipeline gains an inspection stage.** Everything before this was a point
  fix. The structural fault under all of them: the product steered the engine
  with hints -- a language, a script request, a prompt -- and then wrote
  whatever came back. It could say what it had ASKED for. It could not say
  what it had GOT.
  That is why `script="trad"` went months without anyone able to answer "is
  this transcript actually Traditional", why D-102 had to be measured by hand
  rather than being a property the product reports, and why D-106 could delete
  every English word without a single check noticing.

      audio -> recognise -> [inspect] -> caption file
                                |
                                +-> findings, reported and never enforced

  `src/mfp/quality.py` is the stage. Three properties define it:
  **pure** (cues in, findings out -- no engine, no model, no audio, so it can
  be exercised exhaustively at unit level, which is the whole point given
  what got past 1,900 green tests); **reporting only** (a suspect transcript
  is still the deliverable, and a check that can refuse will eventually refuse
  wrongly); and **about the ARTIFACT, not the producer** -- it runs on a
  caption track from anywhere, because the properties belong to the file.
  Seven checks: `simplified-script` (the claim that had no check),
  `repeated-line`, `stops-early`, `thin-coverage`, `backwards-cue`,
  `sparse-text`, `presentation-punctuation`.
  **`findings` is kept separate from `health`**, and the separation is the
  design. `health` is a black box's report on itself and can only be believed;
  a finding is a property of the file that anyone holding it can re-derive.
  When the two disagree, the second is the evidence -- and `tests/conformance`
  asserts they agree about repetition, so a disagreement means an instrument
  is broken.
  **Rejected: a normalisation step.** This module was drafted with one, on
  the argument that folding U+FE50 SMALL COMMA to U+FF0C is a lossless
  rendering fix needing no ruling. Checking the claim killed it: Unicode
  decomposes U+FE50 to U+002C, the ASCII comma, so the fullwidth target is a
  CHOICE about how Chinese should be punctuated -- the same open question as
  NLLB writing `.` into Traditional output. One ruling should settle both, and
  neither belongs in housekeeping. The product does not rewrite the user's
  transcript at all.

- **D-110 (design) Deletion needs a THIRD layer, because the first two are
  structurally blind to it.** Unit tests run a stub, and a stub returns what
  it was told to. `mfp.quality` inspects the text, and deleted words leave no
  trace in text (P-50). Neither could have caught D-106.
  Measured before building anything: is deletion visible at all? Same audio,
  read two ways -- **1.43 characters per second with 26 English terms
  removed, 3.11 with them intact; coverage 98.4% against 98.9%.** So density
  sees it and coverage does not, and 1.43 vs 3.11 is too narrow to rule on
  because a slow deliberate speaker produces the same number honestly. Density
  ships as a REPORTED number with its floor beside it, and never as a gate.
  What actually catches deletion is knowing what was said. `tests/conformance`
  runs the real engine over synthesized audio whose content is committed, and
  counts. **Positive control run: reinstating the old `initial_prompt` fails
  it at 5 of 21 terms and names every missing one.**
  A second RUNNER, not a second unit suite -- the same separation Playwright
  has and the same reason (D-84). Excluded from `pytest -q` via `addopts`,
  because a default run would either spend twenty seconds of GPU time on
  every invocation or skip eight tests forever and teach people that skips
  are normal.
  **The audio is generated, not committed**: 16 MB of wav against a
  deterministic script that is committed. The mixed recording is stitched
  from two voices -- Chinese fragments to the Chinese voice, English to the
  English one -- because a zh-TW voice reading "deploy" mispronounces it, and
  a test built on that would report a synthesis defect as a recognition
  defect (P-51).

- **D-111 (design) A check may only fire where a baseline exists.**
  `DENSITY_FLOOR` holds one language. That is not an omission to be filled in
  later; it is the rule. A floor is a measured baseline, Chinese has one
  (3.11 correct against 1.43 damaged) and no other language here does, so
  every other language gets its density reported and never judged.
  Same rule elsewhere in the module: the script check does not run without a
  CLAIM to check against, because a platform caption track was never asked to
  be Traditional and flagging it would be ruling on something nobody
  requested; and the timeline checks do not run without a duration, because
  guessing one would invent the finding.
  This is P-38 applied at design time rather than discovered at review time.

- **P-47 The suite was green because no test had ever produced a LARGE
  result.** Every ASR stub emitted three segments. Three segments fit in a
  pipe; forty do not, and forty is under two minutes of speech -- so the one
  input shape that mattered was the one nobody had written down. This is P-42
  again and sharper: the missing shape was not an exotic filename, it was
  *the ordinary case at scale*.
  **What found it**: running a 36-minute file. Not review, not a test, not
  reading the code -- and the code had a comment explaining, correctly, why
  the OTHER pipe had to be drained as it arrived.
  **The lesson that generalises**: when a boundary is documented as needing
  care for one direction, ask the same question about every other direction
  before believing the comment. A half-applied rule reads exactly like a
  fully-applied one.
  Now pinned at 40, 600 and 4000 segments, with a watchdog inside the stub so
  a regression FAILS in bounded time instead of hanging the suite.

- **P-48 Three of this session's own instruments were broken, and each one
  reported success.** In one afternoon: (1) `peak_memory_mb` returned `None`
  on Windows because ctypes was passing the pseudo-handle as a 32-bit int --
  a memory probe that cannot see memory, indistinguishable from one that
  works; (2) a Simplified-character detector counted 音, 理 and 容, which are
  identical in both scripts, so it reported drift in text that had none; (3)
  the measurement harness had the very deadlock it was measuring, and a
  second harness lost its whole output to an unflushed buffer.
  **None of them raised.** All three produced a plausible number or a
  plausible verdict.
  **The rule**: run the positive control BEFORE believing the measurement,
  and make the instrument fail loudly when it cannot see. `peak_memory_mb`
  now has a test asserting it returns a real number; the character detector
  asserts every pair actually differs AND is spoken in the recording, and
  refuses to run with fewer than 20 usable pairs. A detector with nothing in
  it scores every transcript clean.

- **P-49 A refuted premise, caught by a positive control rather than by
  another patch.** A 36-minute English talk detected as Arabic at 100%, so a
  language-detection fix was written and did not work -- VAD, six windows and
  a threshold above 1.0 all returned the same answer. Rather than guess a
  fourth parameter, one diagnostic printed the per-window probabilities and a
  second English file as a control: the control came back `en` at 99.8%, so
  the model and the pipeline were fine.
  **The audio was an AI-dubbed Arabic track.** Confirmed against YouTube's
  own `en-orig` captions for the same seconds: they say "it seems that model
  performance keeps accelerating… Arc AGI 3 to 30%, which is incredible",
  while forcing English produced "I believe that my model performance is
  constantly improving… You have raised Arc AGA 3 to 30%" -- same meaning,
  different words, the signature of a round trip. The detector was right.
  **The change was kept and its justification rewritten**, because a comment
  claiming a fix that was never measured is worse than no comment. VAD before
  classification and a ceiling on the vote are defensible on their own; what
  they cannot do -- out-vote a confident wrong first window -- is now written
  down beside them.
  **The live defect this uncovered is in the DOWNLOAD path, not this one**:
  `mfp fetch` takes whatever audio track yt-dlp picks by default, and for a
  video with AI dubs that can be a dubbed track. The archive then holds an
  Arabic dub of an English talk with nothing recording that it happened. The
  only surface that currently reveals it is the runner's `language detected:`
  line. Not fixed here -- it is a format-selection decision, and it needs a
  multi-dub video to verify against.

- **P-50 A defect that deletes content leaves nothing behind to notice.**
  A Chinese `initial_prompt` removed every English word from code-switched
  speech, and the transcript that came back was fluent, well-punctuated
  Traditional Chinese. Nothing was garbled, no warning fired, `health` was
  clean, the line count was normal, and the file parsed. **A reader who did
  not already know what was said could not tell.**
  Every check this project owns looks for something WRONG in the output.
  Deletion produces output that is right about everything except what is
  missing, so it is invisible to all of them -- and the same blindness covers
  a dropped sentence, a skipped speaker, and a passage lost to VAD.
  **What found it**: the user asking, from domain knowledge the code does not
  contain. Not a test, not a review, not a measurement anyone had thought to
  take -- and the feature had shipped that morning with the defect partly
  masked by an unrelated change made hours earlier.
  **The lesson that generalises**: for any transform, ask what it would look
  like if the transform silently dropped part of its input, and whether
  anything downstream could tell. Where the answer is no, the test needs a
  KNOWN input and a completeness assertion, not a plausibility one. That is
  what the 26-term recording is.

- **P-51 The instrument was built before the experiment, and it paid for
  itself twice.** The 晶晶體 measurement began with a control -- the English
  terms alone, in an English voice -- because a zh-TW synthesiser mangling
  "deploy" would have produced a recognition defect that was really a
  synthesis defect. The control read 25 of 26, so the arms meant something.
  It then caught a second problem: the first scorer counted "P-Value" as a
  LOST term because it matched on raw substrings, and the control is where
  that surfaced rather than in a result that would have been believed.
  Two audio arms were built for the same reason -- one voice throughout, and
  Chinese and English fragments stitched from two voices. The stitched arm is
  the faithful one, and comparing them separated real defects from the test
  voice's accent (`faceline` for `baseline`, `raise condition` for `race
  condition` appear only in the single-voice arm). Continues P-48.

- **D-112 (measured) The voice-activity filter deletes speech, so recognition
  gets a second attempt — and the second attempt has to earn its place.**
  `vad_filter=True` was correct reasoning: silence is where Whisper
  hallucinates. On a two-person call where one voice is much quieter, it is
  also how the conversation disappears. Measured on a 5m26s recording: silero
  kept **37.1s of 326.5s (11%)**, and the 89% it dropped was the far
  speaker — the entire substance. What came back was four fluent lines, three
  of them the engine's own `hotwords` string.
  The ladder is two rungs. Rung 0 is unchanged. Rung 1 turns the filter off
  and runs ONLY when rung 0 fails its own inspection, so an ordinary
  recording never pays for it. Same file, same model, idle GPU:

      filter on         4 / 3 segments    degenerate on both runs
      filter OFF      158 / 158           0 fallbacks, no findings, 15x
      normalised + on 125 / 127           8.6x, plus a whole ffmpeg stage
      normalised + off 140                no better than plain off

  **The challenger must be strictly better; a tie keeps rung 0.** That is the
  entire protection for the case this must not break — half an hour of
  ambience is stuck and repeating with the filter either way, so neither
  attempt wins and the original stands. A retry that throws is caught and the
  first result kept: a second attempt is an optimisation, and it must never
  be able to turn a poor transcript into no transcript.

- **D-113 (measured, rungs NOT built) Conditioning rescues the filter and
  buys nothing, and denoising is worse than doing nothing.**
  `dynaudnorm` takes the retained share from 11% to **98%** — it genuinely
  fixes what the VAD sees. It then produces 125–140 segments where turning
  the filter off produces 158, at 8.6x rather than 15x, for the price of a
  new ffmpeg stage in the pipeline. `highpass + afftdn + dynaudnorm` takes
  the retained share **DOWN to 9%**: a quiet speaker is exactly what a
  denoiser removes.
  Both were measured and neither was built. "Add audio conditioning" is the
  kind of improvement that ships on intuition and would have made this worse.
  The `condition` stage has a designed place in the pipeline and nothing to
  put in it, which is the right shape until a second implementation is real.

- **D-114 (design) Severity is the DISTANCE, not the fact of being over the
  line.** `sparse-text` fired correctly on the deleted transcript — 0.31
  characters per second against a floor of 2.0, six and a half times under —
  and said 「如果講話速度本來就慢，這是正常的」. The instrument saw it and the
  sentence talked the reader out of it.
  The alarm line is calibrated from BOTH ends: 0.31 (content gone) must be a
  `warn`, and 1.43 (the D-106 case, every English term deleted) must stay a
  `note`, because the project already ruled that an honest slow speaker sits
  right beside it. Half the floor is the only line that separates them. A new
  alarm may raise what the old code could not; it may not re-judge a case
  already decided.
  Same round, same principle: `prompt-echo` rules on the instruction the
  runner ACTUALLY used, now reported verbatim in `engine.instruction`, rather
  than on a copy in `mfp.quality` that would go stale the first time the
  wording changed. A gate must observe the thing, not a memory of it.

- **P-52 A measurement taken on a busy machine is a measurement of the
  machine.** The first timing pass reported that conditioning cost 5–17x and
  concluded rung 1 could not be the normalised path. Every number was wrong:
  an unrelated high-GPU-load task was running and nothing had recorded a
  baseline. **The user knew and the instrument did not.** Re-run with the GPU
  idle and `nvidia-smi` captured before and after each case, the same
  comparison came out 8.6x rather than 0.7x.
  What survived the retraction is instructive: VAD retention (CPU-side,
  deterministic), segment counts, and findings were all unaffected — only the
  wall-clock claims died. **Separating "what did the machine do" from "what
  did the code produce" is what made the retraction partial rather than
  total.**
  **The rule**: a timing figure gets an idle baseline recorded beside it or
  it does not get published. This is 「量測類的判決要先量閒置基準」 met in the
  field, and it cost a whole round of reasoning to learn.

- **P-53 The third repair opened the third surface.** `initial_prompt`
  deleted English (D-106), so it was replaced by `hotwords` — which then
  wrote itself into a delivered transcript three times. VAD was on to stop
  hallucination — and deleted a conversation. Normalisation was measured to
  rescue the VAD — and made decoding slower and less stable.
  Three rounds, three fixes, three new failure modes, every one of them
  invisible to the checks that existed when the fix was written. Continues
  P-50: the shape is not "this feature is buggy", it is **every repair is a
  new surface, and the checks that would see its failure do not exist yet
  because nobody had imagined that failure.** The practical consequence is
  that a repair ships with the instrument that can see ITS characteristic
  failure, not only with a test that the old failure is gone.

- **D-115 (measured, NOT built) Post-hoc term correction from the transcript
  alone cannot work, because the transcript does not contain the evidence.**
  The idea was good and it is the right SHAPE: correcting text after the fact
  is checkable where steering is not (D-109), a substitution can be listed,
  diffed and undone, and a glossary applied downstream cannot delete content
  the way `initial_prompt` did. The user ruled that the term list should come
  from the transcript itself rather than from a maintained glossary.
  **The refutation is arithmetic.** Voting between spellings needs at least
  two spellings of one term in one file. The drift that motivated this --
  `V-glue`/`Vigoo`, `微影`/`維穎`, `凹凸鏡`/`auto鏡` -- is drift ACROSS RUNS,
  and a user only ever holds one transcript. Measured over four real
  transcripts of the same recording: every one is internally consistent for
  every technical term in it.
  What clustering DOES find in a real transcript is homophone collisions
  between different words, and applying the majority vote to them damages
  correct text:

      任何事情  ->  任合適情     (何事×1 loses to 合適×4)
      3D的示意圖 ->  3D的是一圖   (示意×2 loses to 是一×2)
      它是      ->  他是

  Every firing on real data was a false positive, and the chosen mode was
  automatic application. That is the silent-mutation defect class this
  project fears most, built deliberately.
  **What would work is the whitelist that was declined**: a maintained
  glossary is safe precisely BECAUSE it is a whitelist -- `任何事情` survives
  because `合適` is not a technical term, while `機板 → 基板` fires because
  `基板` is listed and shares a reading. That property was not made clear
  when the option was put to the user, which is part of why the weaker one
  was chosen.
  **Stopped here rather than switched.** `pypinyin` (0.8 MB) had been
  approved for this and was installed only for the measurement; it was
  uninstalled and never entered the dependency set, so the installer is
  unchanged. The isolation point if this is revived: the corrector needs a
  term SOURCE, and only that source changes -- clustering, pinyin keying and
  the disclosure/undo surface are the same either way.

- **P-54 The instrument returned zero on everything, and the zero was the
  ruler.** The first clustering pass reported 0 variant clusters in all five
  transcripts, which read as a clean refutation. It was not: the tokenizer
  took maximal runs of CJK, so 「玻璃機板上要挖」 was ONE token and 「凹凸鏡」
  -- present four times in the text -- appeared zero times in the token list.
  A detector that cannot see the thing reports its absence.
  **What caught it was running the positive control before believing the
  negative result.** Feeding it pairs observed by hand (`機板`/`基板`,
  `微影`/`維穎`) showed the pinyin keying working perfectly while the
  tokenizer never delivered the terms to it. Re-measured with n-grams, the
  instrument fired 19-21 times per transcript -- and only then could the real
  finding (all of them false positives) be read at all.
  **The rule this is an instance of**: 「剛寫好的檢查器對 n≥3 回傳一致判決是
  儀器故障的訊號」. Five files, one answer, zero — that pattern is the alarm,
  not the result. Both controls are needed: a known-TRUE input as well as a
  known-false one, because a gate that rejects everything scores 100% on a
  one-sided calibration.

- **D-116 (user ruling) The correction flow is the feature; the matching is
  the implementation.** D-115 refuted post-hoc correction as it was built —
  decide and apply in one step, terms taken from the transcript. The user
  revived it by ruling on the SHAPE instead of the algorithm:

      原檔（完全不動）→ 按鍵詢問「要不要智慧校正」→ 執行並給 diff
      → 手動再校正 → 錄入白名單庫 → 確認後輸出一式兩份代替原檔

  Four properties fall straight out of that and are written as properties of
  the artifact rather than as workflow reminders: the original is never
  rewritten in place; nothing is applied before it is seen; **the hand
  correction is the training signal** (the wrong form becomes an `alias`, so
  the same drift is matched EXACTLY next time rather than guessed at); and
  the deliverable is a pair — the corrected transcript plus the record of
  what changed and why.
  What "一式兩份" means was interpreted rather than asked, and the isolation
  point is named: if the reading is wrong, only `correct.write_pair()` and one
  GUI label change. Four files are written (`*.corrected.srt`,
  `*.corrected.txt`, `*.corrections.json`, `*.corrections.diff.txt`) and the
  original is byte-identical afterwards, asserted in a test.
  **Guesses arrive UNTICKED and enrolled spellings arrive ticked.** A
  pre-ticked checkbox is a decision made on the reader's behalf, and the
  decision this feature exists to protect is theirs.

- **D-117 (measured) The confidence gate is real, weak, and only useful in
  series with the whitelist.** E1 ran nine arms of audio whose text is in
  version control — 1,190 words — and asked whether `word.probability`
  separates wrong words from right ones:

      CJK    AUC 0.951    at < 0.70: recall 77.3%, precision 59.8%
      Latin  AUC 0.757    at < 0.80: recall 50.0%, precision 34.1%

  **Two numbers, not one, because one would be a lie about one of the
  scripts**: an English term inside a Chinese decode scores low whether or not
  it is right (`feature` 0.040 and `paper` 0.109 were both CORRECT), so the
  pooled 0.926 flatters the Latin case by drowning it in the Chinese one.
  **The AUC is the wrong ruler and the literature says so.** Qiu et al. 2021
  (arXiv:2103.06716, Table 2) report ROC-AUC 0.873 and PR-AUC 0.280 for the
  same signal, because errors are rare and a ranking metric cannot see that.
  Precision was added to the instrument for that reason, and at the shipped
  thresholds **four in ten flagged CJK words are actually correct**.
  Naderi et al. 2024 (arXiv:2407.21414, Table 4) ran exactly the experiment
  this could have become — Whisper large-v3 plus a 0.7 word-confidence gate,
  post-hoc correction — and WER still went 2.78 → 2.86. So the confidence
  gate is not a licence: it is one of **two weak gates in series**, and the
  whitelist is the load-bearing one. The threshold's real job is reducing how
  many suggestions a person has to read.
  Both were shown to be load-bearing by removing them one at a time: with the
  ceiling raised to 1.01, or with `合適` enrolled, `任何事情 → 任合適情`
  reappears exactly as D-115 recorded it. With both in place it does not.

- **D-118 (measured elsewhere, NOT built) Cross-system disagreement is a
  review router, not a substitution licence.** The plan was to use "our
  transcript disagrees with YouTube's automatic captions" as a second
  evidence channel. Karbalaie et al. 2026 (10.3389/frai.2026.1829902, Fig.
  6A) measured that with 8 ASR systems over 76,736 human-corrected token
  positions: at the strictest band PPV **56.3%**, at the high-recall
  operating point **≈21%** — and the same paper states that agreement does
  not imply correctness, because shared errors stay invisible. We would have
  **two** systems, both Whisper-family and therefore more correlated than
  that ensemble, so 21% is an upper bound rather than an estimate.
  The audio and the reference captions are archived; the channel is not
  built. What it could honestly do — highlight a span for a human — is
  already done better by the confidence score, which at least ranks.

- **D-119 (design) n-gram LM / Viterbi / beam search: deliberately not built,
  with the trigger written down.** The IME literature's pipeline (lattice →
  LM score → Viterbi or beam → rank) maps onto this problem only above the
  waterline. IME has a lossless observation of the READING — the keys the
  user pressed — and post-hoc correction has none: `pypinyin` re-derives a
  reading from characters the engine may already have got wrong.
  Concretely, the whitelist reduces each span to 0–2 candidates, and beam
  search exists to make searching a LARGE candidate space tractable. An
  n-gram LM would only decide between two candidates that are both enrolled
  AND homophones, which is rare — and D-115 already demonstrated that an
  LM-shaped score acting alone damages correct text.
  **The isolation point**: acceptance goes through `score_context(before,
  after, candidate) -> float`, whose only implementation returns a constant.
  KenLM, `librime-octagram` or a small neural LM replaces that one function;
  candidate generation, phonetic keying, the disclosure surface and the
  enrolment loop do not change.
  **The trigger to revisit**: a real case where two enrolled terms are
  homophones and the wrong one is chosen, OR tier-B false positives measured
  to come from "right reading, wrong context" rather than from "not in the
  whitelist". Until one of those exists this is 為了做而做.

- **P-55 The strongest lever is the one this deployment cannot reach.** Sun
  et al. 2022 (arXiv:2205.09058, Table II) measure in-decoder contextual
  biasing at R-WER 13.2 → 7.6 — far better than anything a post-hoc stage can
  do, because it acts while the acoustic evidence is still present. Every
  implementation modifies the decoder or requires training, and
  faster-whisper/CTranslate2 exposes neither.
  Worth recording as a KNOWN better answer rather than quietly omitting it:
  the design here is the best available under a constraint, not the best
  available. If the engine layer ever changes, this is the first thing to
  reconsider, and it would make most of the correction stage unnecessary
  rather than better.
  The same round found the mirror image: `hotwords`, which this project
  already uses for the script instruction, IS a biasing surface — and D-107
  already established it must describe rather than demonstrate vocabulary,
  because a `hotwords` string carrying English examples hallucinated twenty
  English words into a pure-Chinese recording. So the biasing lever this
  deployment does reach is one it has already been burned by.

- **P-56 The gold recording had a hallucinated ending nobody had looked
  for.** `chinese.wav` — synthesised from eight sentences committed to this
  repository, used by `tests/conformance` since Phase X — comes back with
  「請不吝點贊,訂閱,分享,打賞支持明镜及點點栏目」 appended after the recording
  ends. Seventeen words of YouTube outro boilerplate, invented.
  It was found by accident, while building an instrument for something else,
  because that instrument compares against the KNOWN text. The conformance
  suite has run against this same file for a phase and never noticed: it
  asserts that anchors are PRESENT, and invention adds rather than removes.
  **`simplified-script` can see part of it** (`镜`, `栏`), which is the
  closest anything came.
  **The shape**: P-50 said a check looking for something wrong cannot see
  deletion. This is the other half — a check looking for what should be there
  cannot see what should NOT be. And the confidence gate is blind to it too:
  the highest-scoring wrong words in the whole 1,190-word measurement were
  `目` at 0.999 and `吝` at 0.998, both from this hallucination. **Confidence
  finds mishearing; it does not find invention.**
  **The check written to catch it did not catch it, first time.** The first
  version compared transcript length against the known text with 25% of
  headroom, chosen by intuition; the observed hallucination measures **1.10x**
  and would have sailed through — a green test named after the exact defect it
  cannot see. Replaced by the share of the transcript that cannot be ALIGNED
  to the known text, calibrated from both ends on real payloads (10.3%
  hallucinated, 0.4% clean, ceiling 5%). The rule that saved it is the
  ordinary one: **run the known case through the new check before believing
  it**, which cost one command and would have cost a phase.

- **D-120 Three kinds of thing, one band each.** The readiness surface holds
  exactly three: a COMPONENT is present or not (引擎環境, 模型資料夾), a
  CAPABILITY can be used or not (語音辨識, 翻譯), and the INVENTORY is what is
  in the folder. A capability is a function of the other two and is never one
  of them. Those three used to alternate five times down the panel and share
  one green/orange vocabulary, so 「引擎已就緒」 and 「還不能用」 in one
  viewport read as a contradiction rather than as two statements about
  different objects — which is exactly how a user reported it, before UAT had
  begun. The panel is now four bands whose HEADINGS name the question each
  answers; the reordering is secondary, the headings are the fix.
  Rejected: colour-coding by kind without headings. Colour is what was
  already overloaded, and adding a fourth meaning to it is the disease.

- **D-121 A capability's verdict and a component's presence may not share a
  symbol.** They shared `.mfp-asr__part-state[data-ok]` — one CSS class, one
  green/orange pair, two entirely different judgements. A reader had no way
  to tell which of the two a given coloured word meant. Now: capability
  verdicts are PILLS (`.mfp-asr__cap-state`), component presence is text with
  a ●/▲/○ mark (`.mfp-asr__part-state`), and the scale is three-valued —
  `ready` / `blocked` / `off` — because an opt-in nobody took up is not a
  fault and must not wear the fault colour. The glyph is deliberate
  redundancy: colour alone fails in greyscale and for red/green deficiency.

- **P-57 Two green suites, one on each side of a contract neither of them
  read.** `_translation_status` emitted `action="pick-translation"`. A Python
  test asserted it. The renderer's union did not contain the name, so its
  label ternary and its dispatch both fell through to the `pick-model`
  branch — and a user told 「選一個翻譯模型」 got a button that opened a
  browse-for-a-NEW-folder dialog. Both sides were tested. The seam was not.
  Same round, same shape, four more times: `optional` was declared with a
  docstring promising 「the panel never renders an opt-in capability as a
  fault」, defaulted `True`, set by neither builder and read by no renderer;
  `open-home` was in the union and emitted by nothing; `model_unusable` was in
  the enum and produced by no branch; `Capability.headline` was computed for
  both capabilities and rendered for one, so 「還沒有翻譯功能」 had never
  appeared on a screen.
  **The fix is a check, not a resolution**:
  `test_every_action_the_server_emits_is_one_the_renderer_knows` parses the
  action literals out of `asr_models.py` and the union out of `types.ts` and
  asserts set equality BOTH ways. Adding a name on one side only now fails.
  A field whose guarantee nothing implements is worse than no field, because
  the docstring is read as a description of behaviour.

- **P-58 The repair reintroduced the defect it was repairing, and only the
  PICTURE could see it.** Fixing C2 (「還缺一個翻譯模型」 printed beside 「有 2
  個可以用的翻譯模型」) meant deleting a column, which lost the instruction
  「what KIND of file do I need」. Putting that instruction back as its own
  line produced 「引擎已就緒，還差一個辨識模型。」 immediately followed by
  「還需要一個辨識模型。」 — C4's shape, the same fact twice, inside the card
  that the C4 repair had just cleaned up. Every `no_model` detail the server
  writes already names the kind, so the line was never needed.
  It was found by rendering the panel out-of-process and LOOKING at it. Not
  one of the six assertions written for C2/C3/C4 could see it: they all
  checked for the absence of a string, and this was a redundant presence.
  **A green suite is a statement about the inputs someone thought of (P-42);
  a rendered page is a statement about what a reader actually meets.** For a
  surface whose defects are all "two things that disagree", the second is not
  optional.

## Phase Z3 — 2026-08-29

Five items from one UAT round. Four were the user's list; the fifth arrived
as a question at the end of it — 「預覽內沒有出現『嗯』『好』這類回覆字，但文
字檔跟 srt 中卻都有?」 — and was the only defect in the round that had been
shipping, silently, in every transcript this product has ever shown.

- **P-59 The transcript on screen was deleting words, and it had been doing
  it since the first caption file.** `stack.unique_lines` de-duplicated
  caption lines by whole-file identity, keyed on first appearance. That is
  correct for YouTube's rolling captions, which it was written for and
  measured on (47 cues, 25 distinct lines). It is content DELETION for
  everything else, and `transcript.load` had been calling it for everything
  else. Measured on the user's own file: **158 cues in the `.srt`, 113 lines
  on screen** — 「好」 said 23 times became one, 「嗯」 13 times became one.
  Every layer this project built to catch exactly this class missed it:
  `mfp.quality` inspects the engine's output before the file is written,
  `tests/conformance` compares the `.srt` against known audio, and the
  deletion happened downstream of both, in the reader. D-109 says the product
  is checked over the text after the fact — the text it was checking was not
  the text anyone saw.
  **The fix is a decision about the FILE, not a parameter on the call.**
  `stack.is_rolling` measures how many cues repeat a line from the cue before
  them and answers once per file; above a third, the rolling reader runs, and
  otherwise `cue_lines` returns one entry per cue, whole. The threshold sits
  far above 「嗯」「嗯」 said twice in a row (a few percent) and far below a
  rolling file (100% on the fixture, 46/46 on the measured window).
  The negative control is the test that matters: a gate that answers
  "rolling" for everything is the defect, not the repair.
  **The second thing it bought**: `cue_lines` produces exactly the cues
  `translate.parse_cues` produces, so 「第 N 句」 in a correction now names the
  sentence the reader is looking at. They had been two different countings.

- **D-122 One folder per ANALYSIS, and the digest is gone from every name a
  person reads.** Output was `<outputRoot>/_captions/<stem>-<sha1[:8]>.<lang>
  .srt`, flat, eight files per recording. The user's two complaints were the
  suffix (「乍看不像時間戳也不像雜湊」) and the pile. The suffix was not
  decoration: it is what stopped two `recording.mp3` from different folders
  sharing a transcript, and a wrong transcript looks exactly like a right one.
  It is replaced rather than removed. `mfp.runs` gives every analysis its own
  folder — `逐字稿/老師的設計講解_2026-08-29_1432/` with `字幕檔/` and
  `文字檔/` inside it — and moves identity into `_source.json`, which records
  the resolved source path. The cache reads markers instead of parsing names;
  the folder name is free to be readable because nothing depends on it.
  Shape ruled by the user: 「一次分析一個母資料夾（加上分析的時間做區隔），
  裡面兩個子資料夾，srt 跟 txt 分開」.
  **A re-analysis never writes into an existing folder** (`open_run` only
  ever creates). `--refresh` is a second analysis, and the first one's
  transcript may already have been corrected by hand.
  Rejected: keeping the digest but moving it into the folder name. It answers
  the pile and not the complaint. Rejected: an index file mapping key →
  folder. Faster, and a second thing that can be wrong about what is on disk.

- **D-123 Everything derived lands in the analysis it came from.** A
  translation used to go to `_captions/` and a corrected copy went to
  `source.parent` — which for a `.srt` the user pointed at from their own
  folder meant this product writing into a directory that is not its own.
  `runs.workspace_for` resolves all three cases: the source is already in a
  run folder, some earlier run was made from it, or it gets one of its own.
  Routing by extension (`runs.place`) is applied to `--out` as well: one
  layout, no exceptions, so a caller never has to know the tree to write into
  it correctly.

- **D-124 One editor for the glossary, rendered in two places.** The
  whitelist could only be appended to, which made its first typo permanent —
  and this list decides what the corrector is ALLOWED to write, so a wrong
  entry there is a wrong word in every transcript corrected afterwards. Now
  `/v1/glossary:update` and `:remove` exist, `mfp correct --forget` with
  them. The user's ruling on the UI was the useful constraint: 「設定面板增
  區塊，同時在校正面板內用類似 iframe 的概念，使用彈窗直接叫出設定面板的項
  目，就不用維護兩次」. So `entities/glossary/ui/GlossaryEditor` is ONE
  component; 設定 renders it inline and 逐字稿 renders the same one in a
  dialog. An entity rather than a feature because two features may not import
  each other, and because a copy of the list per surface is a copy that goes
  stale.
  **A rename onto an existing term is refused, not merged** (409,
  `glossary_conflict`): two entries silently becoming one is a deletion, and
  only the user knows which alias list they meant to keep.
  **The delete confirms in its own row**, not in a dialog — this editor is
  itself inside a dialog half the time, and a modal over a modal is a trap
  the Escape key cannot reason about.

- **D-125 A proposal is shown as the sentence it produces, with the change
  marked.** It was `機板 → 基板` beside 「第 4 句」. Now it is 「我們在一個玻璃
  ⟨基板⟩ 上面」 with the substitution highlighted and the old form named in
  the muted note beside it. Ruled by the user, who asked for 「有點像 git 的
  diff 那樣，但不用顯示舊的」, and it is the same argument `correct.diff`
  already makes on the server: two nearly-identical Chinese sentences side by
  side are unreadable at exactly the moment it matters.
  Only the proposal's OWN change is applied in its row. A cue with two
  suggestions gets two rows; folding both in would ask the reader to approve
  a sentence no single checkbox produces.
  `highlightOf` returns null rather than guessing when the text no longer
  reads as the proposal says — marking characters by a stale offset would
  highlight the wrong word, which is worse than showing a pair.

- **D-126 One step back, and exactly one.** 逐字稿 → 引用長圖 was a one-way
  door: the only exit was 回到佇列, which threw away a transcript that had
  cost minutes of recognition. The slot is single by the user's ruling
  (「只要保留一個上一次動作快照，否則無限增生很麻煩」), and that is also the
  only promise that can be kept — a deep stack would hold whole workspaces,
  most of them stale, and four presses would arrive somewhere nobody could
  predict.
  **What is restored is the workspace's STATE, not its arguments.** The
  transcript itself travels in the snapshot; a return that re-read would cost
  the platform request or the recognition all over again. Verified live: one
  `POST /v1/transcript` for the whole round trip, 158 lines and the selection
  back on screen.
  `back` empties the slot. Keeping it would make 上一步 a toggle between two
  screens, which is a different promise than the button makes.

- **D-127 A folder that was just picked answers in a dialog.** Picking the
  model folder rendered its verdict in a block further down the settings
  panel; a reader who did not scroll concluded the picker had done nothing
  and picked again — for a good folder AND a wrong one. Choosing a folder is
  the moment the question changes from 「哪個資料夾」 to 「這個模型要用複製還
  是捷徑」, and a question the reader cannot see is one they cannot answer.
  The wrong-folder case gets the same weight and a 「換一個資料夾…」 button,
  because sending a reader back to find the 瀏覽… button behind a dialog is
  how a dead end gets built.

- **P-60 The old `_captions/` is not migrated and not read.** The user
  ruled 「清掉別再用，資料我拿出來了」. Nothing deletes it — that folder holds
  the user's files — but no code path looks in it any more, so an audio file
  transcribed before this round will be transcribed again on its next read.
  Said here because the cost is silent: the only symptom is a wait nobody
  expected.

## Phase Z4 — 2026-08-30

- **P-61 A PID is not an identity, and the queue lock believed it was.** A
  sidecar killed at 03:04:56 left `queue.lock` naming PID 35532. The next day
  at 03:04:48 Windows handed 35532 to `dllhost.exe`, so `process_is_alive`
  answered True forever and the app refused to start — naming a Windows COM
  surrogate, with no way out but deleting a file the user was never told
  about. `GetProcessTimes` is what turns the number into an identity: two
  processes can share a number, but not a number AND the instant it was
  issued. The payload now carries the holder's creation time, and a lock
  written before that field existed is settled by the same reasoning applied
  to `startedAt` — the writer existed before it wrote, so anything created
  after that instant is somebody else.
  **The first diagnosis was wrong, for a reason worth keeping**: `%APPDATA%`
  reads through the Bash tool return a virtualized copy in this environment.
  The copy named a dead PID and looked harmless; the real file named the live
  one. Anything asserted about a file under `%APPDATA%` is read with
  PowerShell.

- **D-128 The audio track is chosen by language; bitrate only breaks ties.**
  P-49 closed. Reproduced against the live payload: YouTube publishes 21
  audio tracks for one talk, every one at 129.473 kbps, `[ar]` enumerated
  first — so `max(by bitrate)` was a 21-way tie broken by list order, and the
  archive holds an Arabic AI dub of an English talk with English subtitles
  beside it.
  Bitrate cannot decide this and never could, because every dub ships at the
  original's bitrate. yt-dlp already knew: `language_preference` is 10 for
  the original and -1 for every dub, and `_variant()` was dropping that field
  along with `language`. **The defect was invisible rather than merely wrong
  because the MODEL had no word for it** — the manifest could not record
  which track was taken, so no downstream layer could ever have caught it.
  `Variant` now carries `language` and `is_original`; selection is
  `(is_original, bitrate)`, which leaves every single-track platform
  resolving exactly as before. `--audio-lang` asks for a dub on purpose.

- **D-129 `stack.py` was split along the seam its consumers drew, not along
  its line count.** The health check's trigger was fan-in 4 (§3.4 recorded
  3). The number was the weaker half of the signal: measured per consumer,
  the four importers used disjoint halves. `transcript` and `translate` used
  the cue parser and the caption fetcher and not one line of the frame
  engine, and `translate` was reaching across the boundary for three private
  names (`_TAG`, `_TS`, `_secs`) to do it.
  Four modules, not the three the seam suggests: `mfp.cues` (pure, runs no
  program), `mfp.captions` (yt-dlp), `mfp.mediatool` (the shared subprocess
  runner), `mfp.stack` (the frame engine). **`mediatool` exists because
  without it the split has no point** — `captions` and `stack` share one
  runner, and importing it from `stack` would have left `stack` at fan-in 4.
  The error family moved to `errors.py`, where every other domain error
  already lives; `all_wire_error_codes()` finds them by walking subclasses,
  so a class in a module nobody imported is a code that silently leaves the
  wire surface. Measured after: `stack` fan-in 3 with all three importers
  stacking something, `cues` a leaf with one import of its own, no cycles.

- **D-130 The engine loses clauses on Chinese targets, so it is asked for
  smaller pieces.** Measured against `nllb-200-distilled-1.3B-ct2-int8`:
  `Previously it chose by bitrate alone, which was a tie on YouTube.` came
  back as 之前它只選取比特速率, — the second clause gone — while the same two
  clauses sent separately both translated.
  **It is a target-language fault, not a general one.** The same sentences
  into `fra_Latn`, `deu_Latn` and `jpn_Jpan` came back whole; `zho_Hans` sits
  between; `zho_Hant` — this product's default — is the worst, mangling even
  「the cat sat on the mat」. Beam size, `max_decoding_length`,
  `length_penalty` and `min_decoding_length` were each tried and changed
  nothing, and the raw hypothesis tokens confirm the model stops rather than
  the decoder dropping anything.
  Both verbs now cut at clause boundaries and rejoin. Two things this does
  NOT fix, written where a reader meets them: a sentence with no comma has no
  boundary to cut at and can still lose a phrase, and a dropped MIDDLE clause
  ends correctly so `looks_truncated` cannot see it. That check is a warning
  and never a refusal — **a quiet run is not a clean run**.

- **D-131 A document is not a transcript, so `translate-doc` is its own
  verb.** `translate_file` splits a `.txt` with `raw.splitlines()`, one line
  per unit: right for a transcript where a line IS an utterance, wrong for
  prose three ways at once — a hard-wrapped paragraph arrives as fragments,
  blank lines are dropped by that filter, and a `## heading` comes back
  translated including its hashes.
  The shared part is the ENGINE and stays in `mfp.translate`; what differs is
  segmentation and structure. **Structure is held OUT of the request rather
  than masked with a placeholder and hoped for.** A masked span that comes
  back mangled is a corrupted document no assertion downstream can see, and
  how NLLB treats a given placeholder cannot be measured from here. Splitting
  costs fluency across an inline span and cannot lose anything;
  `translatable_runs` is the named swap point for when there is a corpus to
  measure the alternative on.
  Before writing, the output is re-parsed with the same parser and compared:
  every block still there in order with its kind, every verbatim block
  byte-identical, every block that had words still has words.

- **D-132 The filler remover deletes whole cues and nothing else.** Measured
  on a real 158-cue transcript BEFORE the feature was written:

      token   occurrences   whole cue   inside a sentence
      嗯               13          13                   0
      好               46          23                  18
      那個             28           0                  28
      就是             13           0                  13

  The whole-cue column is unambiguous. The other one is where meaning lives:
  seven of the 18 embedded 好 are content (角度調好, 一個好像, 做的好不好,
  我剛好明天) and all 28 那個 are demonstratives naming real things. A
  string-match pass over those would damage the transcript rather than tidy
  it, so there is no code path to one; `is_filler_cue` is the swap point for
  when a tagger exists.
  **One measurement refuted the obvious design**: the rule 「a filler is
  cue-initial and followed by a comma」 matched ZERO cues in that file. The
  candidate set is the user's own list (D-116 reused) — empty removes
  nothing, and `--add-common` is an explicit act. 好 and 對 are offerable
  ONLY because of the whole-cue rule, and a test asserts those two facts
  together so relaxing one cannot quietly outlive the other.
  Deletion is the class nothing downstream can see, so `apply` proves itself:
  `restore(kept, removals)` must rebuild the input exactly before a byte is
  written. Verified end to end — 41 of 158 removed, every one 好/嗯/OK/對對對,
  and the record rebuilt the original.

- **P-62 The create-only rule was written one layer above the files it is
  about.** `runs.open_run` only ever CREATES, so a second analysis cannot
  land on a transcript the user may already have corrected by hand — and
  every analysis verb then silently replaced its OWN previous output inside
  that folder. Measured by doing it: a hand-edited `.tidy.srt` was gone after
  a second `--apply`. Folders had the rule; the files inside them did not.
  `runs.place_set` takes the whole SET of names and picks one serial for all
  of them. That is why it takes a dict rather than being called per file:
  `correct` writes four files and `tidy` three, and letting each find its own
  free name would file a record under `.tidy.json` describing an output that
  had gone to `.tidy-2.srt`. **A record that no longer matches its subject is
  worse than the overwrite it was avoiding.**

- **P-63 A translation could be written onto its own source.** Both translate
  verbs name their output after the TARGET language, so a source already
  named for one collides with its own output:
  `字幕檔/talk.eng_Latn.srt --from zh --to en` resolved to that same path and
  the source was replaced. The same-language refusal does not catch it —
  that check reads the FILENAME and `--from` overrides the filename.
  `correct` and `tidy` cannot reach this, because their outputs always gain a
  `.corrected` / `.tidy` infix; only the verbs whose output name is a
  function of a FLAG need the guard. Raised, not renamed: choosing another
  name on the user's behalf leaves them a file they did not ask for and no
  way to know why. **The guard runs before `place_new` can dodge the
  collision with a serial** — a serial quietly renaming the output is the
  right answer to 「I ran this twice」 and the wrong answer to 「this would
  land on my source」.

- **D-133 What the code can measure, the copy has to say.** `translate_texts`
  had been computing which lines look truncated since D-130; the CLI printed
  it and `/v1/translate` dropped it — so the one reader who cannot see stderr
  was the one reader never told. The outcome, the route, both `--json`
  payloads and the GUI type now carry `suspectLines`, and 「已翻好 N 行」
  became 「翻好 N 行」 because the first is a completeness claim this build
  cannot vouch for. The caution appears only when there is something to
  caution about — a warning that fires every time is one nobody reads — and
  reads `--warn`, not `--danger`: it is a caveat, not a failure.

- **D-134 `tidy` reaches the desktop; `translate-doc` does not, yet.** Adding
  the routes made `tidy_refused` client-reachable, which cost it an
  `ERROR_STATUS` row (422, with the rest of the 「read fine, cannot be used」
  family) and a GUI presentation — the registry test refused the build until
  both existed, which is the gate doing its job rather than an obstacle.
  Offered removals start TICKED, the opposite of the corrector's phonetic
  tier and not an inconsistency: a removal is only ever offered for a cue
  made entirely of terms the user put on their own list, so it is their rule
  firing rather than the machine guessing.

## Phase Z5 — 2026-08-30

- **P-64 The refusal nobody wrote, and the folder it left behind.** Every
  verb over an existing transcript reads a path the caller supplied, and
  four of them read it with a bare `source.read_text()`: `correct` and
  `tidy`, each from the CLI and from its route. A file that is not there
  therefore left as `FileNotFoundError` — over HTTP an uncoded 500, which
  the GUI's table can only present as 「未預期的錯誤，請回報」; on the CLI a
  traceback plus an `unexpected` error bundle, the pair reserved for
  DEFECTS. It had behaved that way since `correct` shipped, so this is not a
  regression: the refusal was simply never written, and no test named an
  absent path (P-42 again — a missing INPUT SHAPE, not wrong logic).
  **`usage_error`, not a new code.** `transcript.resolve`,
  `translate_document` and both `/v1/stack` path readers have answered "no
  such file" with it since they shipped, and
  `test_a_missing_file_is_a_usage_error_not_a_500` asserts it over HTTP. A
  second code for one sentence would leave the GUI's table describing two
  things a reader cannot tell apart, and would overwrite an accepted
  behaviour to do it.
  **The second half is what reasoning about it would have missed.**
  `/v1/translate` and `mfp translate-doc` compute their output folder as an
  ARGUMENT to the call that refuses — `runs.workspace_for` / `runs.open_run`,
  both of which only ever CREATE — so every refused translation of a
  nonexistent path left an empty `逐字稿/gone_2026-…/` behind. The guard is
  therefore called at the CALLER, before the folder is resolved, and not
  only inside `translate_file`. Other refusals in those verbs (a `.pdf`
  handed to `translate-doc`, a missing `--from`) still create the folder
  first; that is the same shape, untouched this round and written down
  rather than half-fixed in silence.

- **D-135 A translation now says what it was made from.** F4 gap G1.
  `correct` writes four files and `tidy` three, each set including a record;
  both translate verbs wrote only the product, so a `talk.eng_Latn.srt` on
  disk could not name its source, its model, how many clauses had to be
  split to get it, or which lines `looks_truncated` flagged. All four facts
  existed in memory and reached stdout exactly once — the same shape as
  D-133, one layer over.
  `<stem>.<flores>.translation.json`, shaped like `tidy.record`, and written
  through **one `place_set` call with the output** rather than a second
  `place_new`: the whole point of that function is that a record and its
  subject share a serial (P-62), and the case that proves it is a run where
  the translation was deleted and its record was not — a per-file call would
  hand the next run the freed `.srt` name and file its record under `-2`.
  Two smaller rulings inside it. `translate_texts` now RETURNS the clause
  split count instead of only saying it, because the record is where that
  number belongs. And `suspectLines` in the record is **1-based**, matching
  the CLI's `--json`, the route and the GUI caution, and deliberately not
  matching `tidy`'s 0-based `cue`: one key name meaning two things in two
  files is exactly the disagreement P-59 is about, and the key already has
  a meaning on three surfaces.

- **D-136 The run marker records transcripts and nothing else — on purpose.**
  F4 gap G4 asked for marker entries for all four analysis verbs. The answer
  is no, and it is written into `runs.record_transcript`'s own docstring so
  the next audit meets it where it would look:
    * `transcripts` answers exactly ONE question — which file may be handed
      back as the cached transcript for this source (`Run.captions`). A
      translation must never answer it: a wrong transcript looks exactly
      like a right one (D-122). So derived rows would need a SECOND key, and
      a key nothing reads is worse than no key (P-57).
    * Every derived set already carries a record filed under one serial with
      the file it describes — `*.corrections.json`, `*.tidy.json`, and now
      `*.translation.json`. That record holds strictly more than a marker row
      could, and `place_set` is what stops it drifting from its subject.
    * `--out` can send a derived file outside any run folder, so the map
      could only ever be a PARTIAL index that reads as a complete one —
      which is the reason D-122 rejected an index in the first place.
  **The trigger to reopen it is named**: something needing to enumerate
  derived files WITHOUT reading the folder. Nothing does today.

- **D-137 文件翻譯 is a THIRD 延伸工具, not a row in the transcript
  workspace.** F4 gap G3, the half D-134 left open. The tempting home was
  beside translate/correct/tidy, and it is the wrong one: every control in
  that workspace acts on the transcript ON SCREEN, and this verb takes a
  `.txt`/`.md` the user has somewhere else entirely. Putting it there would
  have made 「翻譯」 mean two different things one above the other, the
  lower one silently ignoring the transcript the reader is looking at.
  延伸工具's own docstring says it is 「the place later tools land」, so it
  landed there, with its own view — the same shape as its two neighbours.
  **From a queue ROW it is offered disabled, with the reason.** A row hands
  a tool the folder it downloaded into, which is the one input this verb
  cannot take. That also retired a dead field: `ExtensionDef.available` /
  `unavailableReason` had been declared and rendered since the menu shipped
  and never set by anything (P-57's shape). Applicability is a fact about
  the DOOR, not about the tool, so it is now a per-instance `unavailable`
  map — one mechanism, in use.
  Three smaller consequences worth recording. `--from` has no default and
  the button stays disabled until it is answered, because a document carries
  no language in its name and a wrong one produces fluent output that is not
  a translation of anything. The language list moved to
  `shared/lib/languages`, since two feature slices now need it and slices in
  one layer may not import each other (the lint rule that forbids it is
  itself tested by running ESLint). And the Chinese-target caution is one
  constant plus one predicate in that same module, so the two panels cannot
  word a measured claim differently.
  The route is `/v1/translate:doc`, beside `/v1/translate` rather than in a
  module of its own: what the two share is everything a ROUTE does — the
  engine lookup, the two refusals, the progress event, the blocking-work
  reasoning — and what differs lives one layer down (D-131). The lookup and
  both refusal sentences are now in one `_translation_engine`, for the
  reason `cli._translation_runtime` exists: two copies of the only sentence
  that explains the second model is two chances to fix one of them.

- **D-138 `doctor` stopped checking gallery-dl, and the conditions for putting
  it back are written where it was removed.** User report 2026-08-30: the row
  「gallery-dl｜未安裝（選用）」 warns but, unlike the recognition engine, offers
  no setup guidance. The guidance could not be written, because there is
  nothing to guide anyone towards.

  What it was for, from this project's own Phase 1 work:
  `phase1-prior-art-sweep.md` H2 established gallery-dl as the canonical
  image-site engine and gave it the role 「圖片為主站點（IG carousel）的補位引
  擎」; the engine split there was 「影片走 yt-dlp、圖片走 gallery-dl」, and
  `psm-batch1-core.md` planned `gallerydl.py` for M7.

  Why it never arrived, and why it cannot: §12 put the gallery-dl adapter
  FIRST in the abandonment order on day one, and it was in fact abandoned --
  `cli.py` refuses `--platform gallerydl` outright. Worse for its original
  purpose, the same sweep records that gallery-dl needs
  `--cookies-from-browser` for Instagram, i.e. a login state, and D-2 forbids
  carrying credentials anywhere for any platform. The one job it was designed
  for is structurally unreachable in this product; Instagram was solved with
  a CDP adapter instead.

  So installing it changes no behaviour whatsoever, and the row was telling
  every reader they lacked something inert. That is R6-5 one step further: a
  check the reader can do nothing USEFUL about teaches them to stop reading
  the report, exactly as a check that goes red for something optional does.

  **Bring it back when** a new image-first platform is supported that (1)
  yt-dlp does not cover, (2) needs no login, and (3) has a maintained
  gallery-dl extractor. None of Instagram / Threads / YouTube / X / Bilibili
  qualifies. That trigger lives in `doctor.REQUIRED_BINARIES`, beside the
  removal, rather than only here — a rule kept where the reader will not be
  standing is a rule nobody applies. `deps.lock.json` keeps its `galleryDl`
  entry: removing a field is a schema change, and the lock file is read by
  builds.

  A second thing in the same table, found while looking at it: every not-OK
  row's only explanation was the server's `detail`, an English developer's
  sentence in a Chinese panel. It is NOT translated at the source -- the same
  string goes to `mfp doctor --json` and to that command's English stderr, and
  moving a machine-facing string into another language to fix a GUI is the
  wrong layer. The panel derives a Chinese sentence from fields it already
  receives (`found` separates absent from present, `version` separates "will
  not run" from "ran but said nothing usable"), so no schema grew a field, and
  it still prints the server's own words underneath in a quieter tone: that is
  the line worth pasting into a bug report, and O-11's javascript-runtime
  detail (「Note that Java is a different thing」) says something no derived
  sentence would.

- **P-65 D-138 wrote the rule and then broke it, one file away.** Its own text
  says a rule kept where the reader will not be standing is a rule nobody
  applies — and the sweep that removed the gallery-dl check stopped at the
  code. Six documents went on requiring it: `skill/SKILL.md`, which an agent
  executes without ever reading the source; `psm-batch1-core.md` M1, which
  `doctor.py`'s own module docstring cites as its authority, so the code and
  its stated authority disagreed; `phase2-architecture.md`; and three UAT
  checklists, with UAT unrun. The next person to run it would have produced
  failures manufactured by the paperwork, against behaviour that is correct.

  Found by the F5 architecture round, not by anything in the repo. The reason
  nothing in the repo could find it is the second half: `tests/unit/test_skill.py`
  had 31 assertions about that file — every command parses, every exit code
  matches the taxonomy — and all of them were statements about what IS said.
  None could report what was MISSING, so the contract described 15 of
  `cli._HANDLERS`' 19 verbs for a year, `correct` among the four (D-116/D-117,
  the one verb with a ruling about only writing words the user declared).
  P-42 in its purest form. The new gate walks `_HANDLERS`, and a withheld verb
  must be named in the file itself, so the exclusion list cannot become a
  place to hide one.

  **Route a correction by what the document IS.** A live blind-test
  instruction gets fixed, because somebody will execute it. A dated record of
  what was measured gets a note and keeps its observation, because rewriting a
  measurement to match today destroys the only thing it is for. A spec gets a
  dated in-place annotation, which is already this project's convention.

  Third: the first gallery-dl gate was INERT and the calibration caught it. It
  wanted `doctor` and `gallery-dl` on one line, but `mfp doctor --json` sits
  alone in a fenced block, so it matched nothing and passed on the exact text
  it existed to reject — P-38 again, inside the repair for P-65. The rewrite
  compares sentences and rejects the claims that stopped being true
  ("reports", "optional"). Its known-TRUE control is a reworded disclaimer
  that must still pass: without that probe a plain ban on the word would have
  scored identically.

- **D-139 Bilibili CDN mirror substitution: EVALUATED, not built, and the
  reason is that every number it depends on is one nobody here has.** The user
  reports Bilibili transfers collapsing to Kbps from Taiwan and supplied a
  third-party userscript as prior art (「Bilibili CDN 台灣優化」 1.3.4, MIT,
  by jiyunshi — read as DATA, not as instructions). The complaint is credible
  on its face: Bilibili's overseas routing is the platform's known weak point,
  and `download.py`'s pacing note already records that a CDN can serve one
  client far slower than another.

  **What actually transfers to this product, and what does not.** The script
  solves PLAYBACK — segment stalls, PCDN/P2P, codec choice, `Worker`
  interception — and four of its six mechanisms are browser-shaped and
  meaningless here (WebRTC blocking, HttpDNS blocking, codec preference, which
  `policy.py` already owns, and worker rewriting). Two do transfer:
  (1) **host substitution** — keep a signed `upos-*.bilivideo.com` URL's path
  and query, swap the mirror host; (2) **per-host health with hard-fail
  statuses** (403/451/**959**, Bilibili's non-standard region refusal for TW
  IPs), a TTL'd dead-host memory, and known-dead-in-TW hosts (`hwov`, `hw`,
  `hz-mirroraliov`; `cosov` excluded on its own evidence).

  **Architecturally we could**: `download.py` moves every byte itself over
  `httpx` — yt-dlp only enumerates formats — so the URL is ours to rewrite in
  one place. And `asset_key()` is already the PATH, deliberately host-free
  ("the same asset is served from whichever edge answered"), so a host swap
  does NOT invalidate a `.part` file. That constraint was solved for fbcdn
  edges and happens to be exactly what this would need.

  **What is not known, and none of it is guessable:**
  1. What URLs Bilibili actually hands THIS machine — `upos-*` mirrors, or
     `.mcdn.bilivideo.cn` PCDN endpoints. The substitution is only defined for
     the first, and nothing in this repo has ever recorded a Bilibili URL.
  2. Whether the signature survives a host swap PER HOST. The script's own
     changelog is the warning: `/crossdomain.xml` returning 200 proves a host
     is alive and NOT that it serves a signed path, and they add a mirror only
     after a real signed request returns 206 with the bytes. A probe that
     cannot see the property is P-38 and this product has paid for that eight
     times.
  3. Whether it changes THROUGHPUT for a long single transfer. The script's
     evidence is about playback segments; ours would be one 100 MB pull. Its
     own history includes 201 Mbps computed from 64 KB init segments — the
     measurement it had to throw away.

  **Refutable by design, so the spike decides rather than the enthusiasm:**
  fetch one real Bilibili video's manifest, then pull the SAME signed path
  from the original host and from each candidate mirror, 20 MB each, three
  rounds, recording status / first-byte / MB/s. It is a NO if the original
  host is already fast, if the signature does not survive the swap, or if the
  spread is inside the run-to-run variance. It is a YES only if some mirror is
  reliably several times faster than what the platform handed us.

  **If it becomes a yes, the shape is constrained before it is written**:
  the platform's own URL is always the fallback and never removed; a mirror is
  used only after a signed-path probe returned 206; health is remembered with
  a TTL; and D-34 still holds — mirrors are CDN endpoints, so they cost no
  rate budget, but the probe count per download stays bounded and cached. The
  substitution is between mirrors the platform itself runs and does not touch
  authentication, so D-2 is untouched. Attribution would be owed to the
  script's author.

- **P-66 The geometry gate measured a shell the product does not ship.** 移除
  hung outside the window through a whole Z6 round that added four geometry
  tests specifically about the table fitting, and every one of them passed.
  The reason is not a wrong assertion: `desktop()` feature-detects the Electron
  preload bridge, a browser has none, and Playwright is a browser — so
  「開啟檔案位置」 (97px) rendered as 「複製路徑」 (72px) in every run. The
  widest cell in the table existed only in the shell nobody was measuring, and
  the fits-the-window check was honest about the window and silent about the
  contents. Measured 2026-08-31: 268px of column against 290px of controls, 14
  of which landed past the table's right edge, which is the horizontal
  scrollbar the report was about.

  P-38's shape one level further out. The instrument could see the property
  (`scrollWidth > clientWidth` was right there) and was pointed at an artifact
  that differs from the shipped one in exactly the dimension being measured.
  So the fixture now installs the bridge and the fit is checked in BOTH shells
  — `mfp serve` really does answer a browser — and the new assertion is stated
  as the property rather than the symptom: no control may be drawn outside the
  column that holds it, which names 「已完成 / 移除 / 22px」 instead of a number
  about a window, holds in both layouts, and catches the NEXT button added to
  a row without anyone remembering to re-measure. Calibrated against the old
  width: it fails, twice, with that message.

  The same round, the same cause, the other half of the window: 設定 jumped
  sideways when 語音辨識與翻譯 was selected. It is the only category tall
  enough to scroll (1233px against a 729px viewport; the other four measured
  729 exactly), so a classic scrollbar appeared, took 15px off the content box,
  and re-centred a `margin: 0 auto` page by 7.5px — the category list included.
  `scrollbar-gutter: stable both-edges` removes the class rather than allowing
  for it. **What matters more than the fix: this project's gate cannot see it.**
  Playwright's Chromium draws overlay scrollbars — measured at 0px, including
  with `--disable-features=OverlayScrollbar` — so a before/after measurement of
  the page's left edge passes either way. The test asserts the DECLARATION and
  says so in its own docstring; the movement is a manual item. A gate that
  looks like it ruled on more than it can observe is worse than no gate.

  Third, and the user's question rather than a defect: 語音辨識與翻譯's rows
  were 40px out of step with every other category because `.mfp-settings__row`
  is a CSS class, not a row primitive — so a new block could only copy it or
  guess, and four blocks guessed (7.5rem twice, 7rem, 5rem, against 10rem).
  `--settings-label` is now the shared track, and a second gate reads the
  STYLESHEET: a rule inside 設定 whose first grid track is a hand-written
  length fails unless it is named, with a reason, as not a settings row. The
  value column is deliberately NOT shared — a form row caps its control and a
  status row lets its value run, and those are different rows. What the eye
  reads down is the left edge.

- **D-140 (user-raised, measured 2026-08-31) A recording is not required to be
  in ONE language, so the language is MAPPED across the file and each passage
  is decoded in its own.** Everything before this decided the language once —
  `faster_whisper.transcribe` builds its `Tokenizer` before the segment loop
  and forces that token on every 30-second window afterwards, whether the
  caller named the language or detection guessed it. Detection itself returns
  at the first window over its threshold, so on a file with a clear opening,
  window 1 decides the next fifty minutes.
  **Measured on the user's own 51-minute meeting** (English for the first
  half, Mandarin for the second): 72 of 103 windows were Mandarin, all 103
  were decoded as English. The delivered `.srt` carried 1255 cues and **zero
  CJK characters**, 15.6% of them verbatim repeats of the previous cue (1.1%
  on a single-language recording from the same machine the same day), an
  87-cue run of `Yes.`, and 41:14–43:47 as five windows of `Thank you very
  much.` — two and a half minutes of a research meeting, gone.
  **`LANGUAGE_DETECTION_SEGMENTS = 6` cannot help and never could.** It raises
  the ceiling on how much speech detection MAY consider; it does not make
  detection keep looking once one window is confident.
  **The design**: scan every window (`encode` + `detect_language`), restrict
  the vote to a candidate set, smooth into contiguous stretches with a
  four-window floor, decode each stretch with its own language and its own
  instruction. Rebuilt end to end on the same file: 1380 cues, **915 with CJK
  (66%)**, duplicates 15.6% → 10.9%, and the two deleted passages back.
  **The scan costs 4%** (20.3s against 433.7s of decoding), which was the one
  number the whole design was waiting on.
  **`agreement` is the honest half.** Each stretch reports the share of its own
  windows that voted for it: 1.00 and 0.97 on the settled passages, 0.60 and
  0.64 on the genuinely bilingual middle. A passage where the speakers swap
  faster than a 30-second window cannot be resolved at this scale by anything,
  so it is REPORTED rather than smoothed into a tidier-looking wrong answer.
  **Rejected again, for new reasons: `multilingual=True`.** D-106 rejected it
  on 晶晶體, where a 30-second window is useless because the switching is
  intra-sentence — that finding stands and this one does not overturn it. Read
  at `transcribe.py:1192` it also takes top-1 with no threshold and no
  candidate set, carries `previous_tokens` across a flip so the running
  context stays in the old language, applies one global `hotwords`, and does
  not record which language each `Segment` used — so the product could not say
  what it produced (D-109).
  **Rejected: decoding both ways and keeping the better `avg_logprob`.**
  Measured wrong in BOTH directions (P-67).
  **Output naming: `mul`** (user ruling), ISO 639-2 for "multiple languages",
  with the plan written beside the transcript as `<base>.mul.language.json`
  carrying the raw per-window votes as well as the stretches. `mul` is not
  `zh`, so `quality._script` now reads the plan — otherwise the Simplified
  check would have silently stopped running on exactly the files that gained
  the most new Chinese.

- **P-67 The decoder's own confidence cannot arbitrate between languages, and
  a degenerate loop scores best of all.** The obvious fallback for a contested
  passage is to decode it under both hypotheses and keep the one the engine
  liked better. Measured on 15:00–18:00 of the recording above, which is
  genuinely English: `avg_logprob` was **−0.884 for the correct English** and
  **−0.638 for a fluent Chinese mistranslation** of it. The wrong language
  won. It is a per-token mean and Chinese output is both shorter and more
  confident per token, so the two hypotheses are not on a comparable scale.
  Worse, at 41:00–44:00 a Chinese decode that had **degenerated into eleven
  copies of one line** scored −0.291 against the English decode's −1.161: a
  loop predicts itself extremely well. The language question is settled by the
  language detector's probability, which is the instrument built for it, and
  never by the decoder's likelihood.

- **P-68 The standing instruction can REPLACE a passage, not merely leak into
  it — and it is the flip side of the property D-102 bought.** `get_prompt`
  re-inserts `hotwords` on every window AND it is not subject to
  `prompt_reset_since`. That is exactly what makes the Traditional-Chinese
  instruction survive a context reset, and it means a window hard enough to
  force a temperature above `prompt_reset_on_temperature` runs with **no
  previous text and the instruction as its entire prompt** — leaving the
  decoder nothing to continue but the instruction.
  Measured at 41:00–44:00 of the recording above: with `ZH_HOTWORDS`, 11 cues
  and 99 characters, every one of them the instruction; without it, 85 cues
  and 512 characters of real content. **Not a quiet passage** — silero kept
  177.4s of 180s (99%), rms 0.0285 against 0.0234 on a normal stretch.
  **`quality._prompt_echo` did not recognise it.** The captured text was
  `中文詞彙保留英文。`, a CORRUPTED form of 「繁體中文，英文詞彙保留英文。」
  containing neither of its clauses as a substring. The result was a
  misdiagnosis rather than a blind spot — `repeated-line` fired — but it
  pointed the reader at the audio when the cause was the instruction. Both the
  runner and the check now match on a shared RUN of characters, and a run of
  three or more gets its own code, `instruction-capture`, because "the
  instruction leaked in once" and "the instruction ate five minutes" have
  different remedies.
  **This repair is a prerequisite of D-140, not an extra.** In the shipped run
  the instruction never reached those passages at all, because the whole file
  was decoded as `en`. D-140 hands `ZH_HOTWORDS` to ~38 minutes of hard
  multi-speaker Chinese that has never received it. A fix is a new surface.
  **Rejected: suppressing the instruction's token ids.** The recording this was
  found on is ABOUT 中文 and 英文.

- **P-69 The suite had no file that changes language, and that absence is the
  whole defect.** Every conformance fixture was either one language or
  code-switched WITHIN a sentence — and the second is a different phenomenon,
  because a 30-second window cannot follow it either way. Nothing anywhere
  exercised a recording whose language changes at PASSAGE scale, which is the
  only case a per-file language token gets wrong for minutes at a time. P-42's
  shape exactly: hunt for missing INPUT SHAPES before hunting for wrong logic.
  `tests/conformance` now carries `switched.wav`, with anchors on both sides
  of the change, and its halves are deliberately longer than
  `MIN_STRETCH_WINDOWS` — a fixture with one-minute halves would fail against
  correct behaviour and teach whoever hit it to change the constant.

- **P-70 `correct` and `tidy` were never mutually exclusive; they were each
  written as the LAST step.** Both owned the transformation, the record AND
  the file names, so neither could be a middle stage. The GUI turned that
  into real exclusivity — both panels were bound to `transcript.source` and
  neither re-pointed after applying — so a reader who wanted both got two
  sibling files, each missing the other's half. Measured 2026-09-01, chaining
  the two verbs by hand on a six-cue transcript, in both orders:

      order            result text   name                        corrections record
      correct→tidy     identical     talk.zh.corrected.tidy.srt  cue [1, 3]
      tidy→correct     identical     talk.zh.tidy.corrected.srt  cue [0, 1]

  The text composes; nothing else does. One piece of content acquired two
  names, seven files landed where four were wanted, and the two records ended
  up in **two coordinate systems** — `[0, 1]` are the numbers of the tidied
  file and mean nothing against the transcript the user holds. The worst part
  is the quietest: `tidy.apply` proves `restore(kept, removals)` rebuilds its
  INPUT, and in a chain that input is the intermediate, so 「the record can
  rebuild the original」 stopped being true at exactly the moment two
  deletions composed. **An invariant stated about one call does not survive
  composition unless something states it about the composition.**

- **D-141 `mfp.refine` — the stage order is a property of the pipeline, not
  of the command line.** Index-preserving stages run before index-collapsing
  ones, so `correct` always precedes `tidy` whichever verb, flag or checkbox
  asked for them. That is not tidiness: `correct.apply` asserts the cue count
  and every timestamp are unchanged, so running it first leaves BOTH stage
  records addressed in the source transcript's own numbering, which the
  record states as `cueSpace: "source"`. `mfp correct --tidy` and
  `mfp tidy --correct` are two doors into one room and produce byte-identical
  output; `.tidy.corrected` is a name this product can no longer emit.
  **One output set, one serial, one record, no intermediate** — the composite
  writes `<stem>.corrected.tidy.{srt,txt,json,diff.txt}` through one
  `place_set` (P-62), and a single stage keeps today's names and today's
  record shape exactly, because those are on disks that exist.
  **The proof moved up a level.** Before a byte is written the removals are
  put back and the substitutions reversed, and the result must equal the
  ORIGINAL cues; `refine_refused` (422) is what a failure is called, and it
  is a distinct code from `tidy_refused` because「this stage disagrees with
  itself」and「the composition disagrees with the transcript」have different
  remedies. It is deliberately redundant against today's two stages and is
  the thing that will still hold when a third arrives. A test plants a fault
  that BOTH stages pass — `correct.apply` checks count and timestamps, not
  that only the proposed spans changed — and only the composition catches it.
  **Two smaller rulings inside it.** The removals are re-derived against the
  text the run actually produced whenever the plan HAS a correction stage
  that found something, because the plan's removals were computed against
  the fully-corrected text: un-ticking a correction otherwise leaves a
  removal describing a line that is no longer there, and `tidy.apply`
  refuses a change the user is entitled to make (measured — `耗`
  un-corrected against a removal recorded as `好`). With no correction stage
  they pass through untouched, so a tidy-only run keeps that refusal, which
  is the right answer for a record written against another version of the
  file. And the desktop is now ONE panel with two checkboxes rather than two
  panels: `correct-transcript` and `tidy-transcript` are retired into
  `refine-transcript`, and `/v1/refine:propose` / `:apply` take a stage SET
  whose order is discarded, so 「只做校正」 is a plan of length one rather
  than a second feature with its own code path.
  **`translate` stays outside the pipeline**: it changes the language, and a
  glossary and a filler list for `zh` do not apply to the result. The order
  if it ever joins is correct → tidy → translate, and that is a note, not a
  plan.

- **P-71 A repair that could not be shown to repair anything, recorded as
  such.** The GUI suite failed once with
  `[vitest] No "ApiError" export is defined on the "@/shared/api/client"
  mock` — three tests across `translate-transcript` and `refine-transcript`,
  both stores whose error path runs `cause instanceof ApiError`. The
  hypothesis was the shared mock idiom: 16 test files built their factory
  with `vi.importActual<…>("@/shared/api/client")`, which re-resolves the
  alias from the test file, and a concurrent resolution can hand back the
  MOCK, whose spread then has no `ApiError`. All 16 were converted to the
  `importOriginal` form, which vitest hands the factory already bound to the
  module being mocked.
  **The conversion is verified; the repair is not.** A throwaway probe
  confirmed `importOriginal` returns the original module with `ApiError`
  intact and the `api` stub still applied, and the change is 32 lines in for
  64 out with no assertion touched. What is missing is the positive control:

      old idiom   0 failures / 19 runs   (10 vitest, 5 npm run check,
                                          1 --no-isolate, 3 cold-cache check)
      new idiom   1 failure  / 57 runs   (cause unknown — the loop that hit
                                          it discarded the output)

  **A gate with no failing input is not a gate** (P-38's shape, turned on
  ourselves): 19 green runs of the code that is supposed to be broken means
  the instrument cannot see the phenomenon, so 57 green runs of the fix prove
  only that nothing regressed. The one unexplained failure on the NEW idiom
  is the honest part of this entry — it may have been the same race, and
  nothing here rules that out.
  **The trigger to reopen is the error text itself.** If that message appears
  again, the hypothesis was wrong and the next step is not another idiom
  change: it is capturing the failing run's full output, which is what was
  missing both times it fired. Nobody may cite this repair as「the flake was
  fixed」.

- **D-142 Provenance decides the tree; the file's own attributes do not.**
  User ruling 2026-09-01: mfp's output keeps only what the user asked for by
  name, and everything an analysis verb consumed or produced goes somewhere
  else -- "以此為根據而不是檔案屬性". The confirmation that preceded it found
  SIX provenance classes sharing one root, separated by nothing but a
  leading-underscore naming convention: manual downloads, `stack`'s fetched
  video (indistinguishable on disk from a manual download), `brief`'s
  `_analysis.*.md` written INTO the download tree, the glossary and filler
  lists, the model home, and a 74 MB `.aac` the user dropped at the root with
  no rule governing it at all.
  Rejected: keeping one root and separating by convention. `_staging/` is the
  refutation -- it appears in no module under `src/`, is empty on disk, and
  nobody noticed. A convention nobody enforces is not a boundary.
  `INV-P10` states it as a property: provenance may not be inferred from a
  suffix or a path string; the writer declares it.
  **What this does NOT overturn**: D-122's layout INSIDE a run. The user
  confirmed the reading -- the criterion governs which TREE a file enters,
  not how files are arranged once inside one. `runs.place` therefore keeps
  routing by extension, and its docstring is corrected to say which question
  it answers, because the current wording reads as a cross-tree rule.

- **D-143 A post that `brief` fetched is analysis output, not a download.**
  D-89 fetches one copy that is both what the agent looks at and what is
  kept; D-142 asks whose copy it is. It is the analysis's.
  Rejected: images to the download tree, explanation to the analysis tree,
  joined by a pointer. It splits one post across two trees and puts
  `brief --refresh` in a position to write into the download tree, which is
  the exact defect D-142 exists to remove.
  **The cost is accepted and written down rather than designed around**: a
  post the user later downloads by hand will exist twice. No "promote to a
  download" action is built and no format is reserved for one -- reserving a
  shape for an undecided layer is the mistake D-136 already recorded.

- **D-144 The desktop door does the tool half; the model stays outside.**
  Ruling R3 puts `brief` on the desktop, and the desktop runs no model, so
  the button cannot be「解說給你聽」. It prepares the package, shows the
  images, hands over a copyable run path and question, and takes an
  explanation back through `brief-save`.
  Rejected: the desktop calling a model itself. It would overturn D-88, which
  is not a gap but the reason this tool has no provider interface, no API key
  and no vendor coupling anywhere; `concept-post-brief` lists it under 明確
  不做. A second rejection worth recording: offering the tool from a queue
  ROW. A row hands over a downloaded folder, which is the one input this verb
  cannot take, so it is offered disabled with the reason (D-137's rule).
  Consequence that must not be skipped: `ExtensionMenu`'s docstring says
  extensions are「對影片做事的東西」. 逐字稿 already broke that by taking
  local audio and `brief` breaks it further. The sentence is corrected in the
  same commit that registers the tool -- a classification whose stated reason
  contradicts its own registry teaches the next reader the wrong tier.

- **D-145 The analysis index routes and does not describe.**
  User ruling: global retrieval answers「有沒有分析過這件事」and shows no
  content unless the reader follows the pointer, because a first-pass
  analysis is rough and the thing worth citing is the refined material.
  **What this reopens is D-122's rejection of an index, not D-136's marker
  ruling** -- the two look alike and are not. D-136 refused to record derived
  files in the run marker; the index enumerates RUNS and never the files
  inside one, so its trigger ("something needing to enumerate derived files
  WITHOUT reading the folder") did NOT fire, and that was checked and written
  into `record_transcript`'s docstring when `mfp.index` was built rather than
  assumed. D-122's objection is the live one: an index is "a second thing
  that can be wrong about what is on disk". `INV-P7` answers it by making the
  index a CACHE with no repair path -- stale or unparseable means rebuild,
  never reconcile -- so it cannot hold a wrong belief, only an absent one.
  D-136's third bullet raised a second objection that applies to any index,
  that `--out` could scatter artifacts and leave a partial map reading as a
  complete one; `INV-P3` removes that by refusing an analysis artifact placed
  outside every store.
  Rejected: a summary or first-line preview column. It is what makes an index
  worth reading and it is exactly what the ruling forbids -- a rough sentence
  quoted out of its folder reads as a finding.
  Bonus repair: legacy store roots are walked too, so `_captions/`, orphaned
  by P-60, becomes visible again instead of staying lost.

- **D-146 Two briefs, one seam: mfp owns acquisition and destination, the
  tool owns the loop.** User ruling: `brief` exists twice -- as a pipeline
  and an extension inside mfp, and as a standalone tool that depends on mfp
  the other way round -- with the standing constraint that mfp stay light and
  correctly tiered rather than become a one-stop shop.
  The seam is measurable, not aesthetic: **does this step need a model?**
  quotestack, 逐字稿 and 文件翻譯 are complete without one; `brief` cannot
  close its loop without one. So the agent-facing contract belongs to the
  brief TOOL, and mfp keeps a thin core contract.
  **The measurement that settles the tiering complaint**: 19 verbs, of which
  8 are core (one of those a development aid); the 逐字稿 family alone is 7
  verbs and ~5,866 lines against `download.py`'s 1,307 -- 4.5x the core
  identity. `skill/SKILL.md` is 658 lines teaching all 19, of which `brief`
  occupies about 70: an agent must read the whole acquisition contract to
  explain one Instagram post.
  Rejected: hanging the agent surface on mfp and letting SKILL.md grow. That
  is the present state and it is the symptom.
  `INV-P9` makes the boundary a property rather than a habit -- core modules
  may not import extension modules, enforced by an import-graph test, so a
  reverse reference fails the build instead of being noticed in review.
  **Isolation point, declared because the reading could be wrong**: if「相同
  的兩項」meant that mfp keeps only the fetch half, the flip is the single
  verb `brief-save`. Moving it out degrades `mfp brief` to a fetch-with-
  context and touches no other milestone.

- **D-147 The manual-acceptance list is ranked, not counted.**
  User ruling 2026-09-01:「檢驗項目太容易膨脹，開一堆的檢驗項目等於沒驗」,
  now carried by `<CLAUDE_HOME>/ops/references/uat.md`.
  The previous framing of this project's UAT debt -- "~226 items across eight
  documents, the largest single risk" -- is retired. Item count is not
  coverage; 226 was the symptom, not the debt. Under the admission gate most
  of those items never should have been items: anything the 2429 pytest / 595
  vitest / 29 Playwright assertions already decide leaves the list, and an
  observation nobody would act on is not written at all.
  Measured finding from the re-derivation: `uat-2026-08-30-tidy-and-
  translation-caveat.md` (42 items) tests the 整理面板, which Phase Z9
  replaced with `RefinePanel`. Those items are retired, not rewritten.
  Eight documents averaging ~28 items each is a SCOPING finding -- every past
  delivery exceeded what one acceptance pass can carry -- and the answer is
  to split per milestone, never to raise the cap.

- **D-148 A second pass produces an asset; a first pass produces cleaned raw
  data, and only the first one lives here.** User addition 2026-09-01: the
  pipeline that organises a first-pass analysis, and the filing of what it
  produces, are a different thing from the analysis -- with a different
  destination and a different mark in the global index.
  The destinations already have owners. The four-store taxonomy (user ruling
  2026-08-16) assigns concrete assets to `<WORKSPACE>/AssetVault`, task-
  triggered domains to knowledge-pack skills governed by their own
  `INTAKE.md`, and abstract concepts to a vault kept deliberately separate
  from AssetVault. `asset-vault`'s own contract says its modes wait for an
  explicit ask and never self-trigger mid-build.
  **So the second pass is a MODE of the brief tool's skill, not a new
  skill.** A new skill would have to restate governance that three existing
  owners already hold, and the copy would go stale -- the failure `INV-P9` is
  written against, one layer up.
  Rejected: mfp owning the promotion. mfp may not name an asset store for the
  same reason its core may not name an extension; and a tool that must never
  run a model has no business deciding what is worth keeping.
  **What mfp contributes is one column.** The index gains `tier` --
  `raw` for a first pass, `asset` for a promoted one -- plus an optional
  outbound pointer naming where a promoted run went. A tier marker and a
  pointer are routing, not content, so `INV-P6` holds: the reader still
  learns that the thing exists and must still follow the pointer to read it.
  Nothing about the second pass is BUILT this round. What is built is the
  column that makes it expressible, and the seam that keeps it out of mfp.

- **D-149 `INV-P8` said something false about this build, and it was being
  used as the tiering criterion.** Stated as「mfp 不執行模型」-- mfp does not
  run models -- while `mfp transcript` runs faster-whisper against a 3 GB
  model and `mfp translate` runs `nllb-200-distilled-1.3B-ct2-int8`
  (`translate.py:168`). Both were there when the invariant was written. A
  rule that is false about the artifact it governs is worse than no rule,
  because it is still trusted: read literally it forbids two shipped verbs,
  so the only way to keep using it is to read it loosely, and a loosely-read
  criterion cannot decide the next case.
  **The property that is true and load-bearing**: mfp calls no LLM and no
  vision model, holds no API key and no provider interface, and makes no
  judgement that would need one. The distinction is ENGINE versus JUDGEMENT
  -- yt-dlp, ffmpeg, whisper and NLLB perform determined transformations of
  bytes into other bytes and their output is checkable against the input;
  a model asked what a picture MEANS returns an opinion, and there is nothing
  to check it against. D-88's own reasoning was always the second kind
  ("the caller is already an agent with vision"), so this restates the
  criterion rather than moving it.
  Rejected: renaming the invariant to「不執行大型模型」. Size is not the
  property -- a 1.3B translation model is not small, and a hosted judgement
  call over an HTTP API weighs nothing locally. Also rejected: leaving it and
  writing "read this loosely" beside it.
  What this changes in the code: nothing. What it changes is which side of
  the seam the NEXT verb lands on, which is what the criterion is for.

- **D-150 A post is its words and its video too, not only its pictures.**
  User ruling 2026-09-02. The text was never missing -- it was in
  `manifest.json` and in `_info.txt`'s tail, in both places as an ordinary
  unlabelled field, which is the hole `skill/extensions/brief.md` documented
  rather than closed. It is now `_post.txt`, whose first line says whose
  words these are, reachable only through `untrusted.textPath` (INV-B6: one
  door, with a sign on it). The hand-off block NAMES that file and still
  never quotes it -- naming is what lets an agent reach the words, quoting is
  what would put a stranger's text into somebody's prompt.
  The video half is the same ruling and a different mechanism: `--with-video`
  transfers the post's video into the same analysis run, because the only way
  this product can know what a video SAID is `mfp transcript`, and `fetch`
  cannot supply the file -- `fetch` writes into the download tree by
  definition (`INV-P1`), while a video that exists because an analysis wanted
  it is analysis output (D-143). Off by default; a run fetched without it is
  not reused for a call that wants it.
  Both halves are acquisition, so both are mfp's under D-146's criterion as
  restated by D-149. Neither needs a model; deciding whether a post is worth
  explaining still does, and that is still outside.
  Rejected: `video_not_supported_yet` as the skip code. It became false the
  moment the flag existed, and a code that misstates the build's capability
  teaches every reader the wrong next step. Now `video_not_fetched`.
  Declared non-goal: the DOWNLOAD tree is unchanged. `mfp fetch` still writes
  the caption into `_info.txt` and no `_post.txt` -- widening this to every
  download was not asked for, and the labelling problem is sharpest where the
  reader is an agent.

## Phase Z12 — 2026-09-02

- **D-151 The two programs this product cannot work without are fetched by
  the product, into a directory it owns, and resolution names the winner.**

  User report 2026-09-02, watching somebody else use it: 「第一個障礙馬上出現
  在 yt-dlp 跟 ffmpeg 沒安裝與引導」. The state before this: a machine with
  neither opened onto an empty queue that looked completely ready; pasting a
  link and pressing 開始 failed with a sentence about PATH; and the one place
  that named the problem, 相依工具檢查, offered the instruction 「請安裝它，或
  在設定檔裡指定完整路徑」. That sentence assumes the reader knows what a PATH
  is, where `config.json` lives, and which of eleven files on a GitHub release
  page is theirs. The user's framing is the design premise and is worth
  keeping verbatim: 「我們要假設使用者甚麼都沒有且甚麼都不會」.

  **Fetched, not bundled**, and the user reasoned this out before asking:
  yt-dlp changes weekly, and a frozen copy is a broken copy within a month --
  which is the same argument `AsrConfig` already makes about the speech
  engine, one size class down. `%APPDATA%/media-fetch-pipeline/tools/` holds
  only files this program wrote, each recorded in `installed.json` with the
  URL and digest it came from.

  **Resolution is configured -> managed -> PATH, and every status says which
  one won.** The managed copy beats PATH because it only exists if somebody
  pressed a button, so it is the most recent explicit act -- and the person
  pressing it is precisely the one whose PATH holds a yt-dlp too old for
  YouTube. Without the source in the answer, 「我更新了，為什麼還是舊版」 is
  unanswerable. `mediatool.run_tool` resolves any bare program name, which is
  one chokepoint covering `stack`, `captions` and the ytdlp adapter; it also
  closed a pre-existing hole, since `stack.py` built eight ffmpeg command
  lines that ignored `binaries.ffmpeg` entirely.

  **Nothing is trusted for arriving over HTTPS.** Every redirect hop is
  checked against a host allowlist before the request leaves, and every
  payload is compared against a digest the publisher published separately
  (yt-dlp's `SHA2-256SUMS`, gyan's `.sha256`). A payload that does not match
  is deleted, not installed. This is the only place in the product that
  fetches an executable and then runs it. `_place_zip` never calls
  `ZipFile.extract`: every destination is our directory plus a name from the
  spec, so an archive cannot choose where its files land.

  **An install that cannot run is a failure, not a success.** `install` ends
  by running the thing and reading a version; Windows Defender quarantining
  `yt-dlp.exe` is the common cause and the message names it. Without that
  branch the panel goes green about a file that is already in quarantine.

  Chrome is deliberately NOT installable this way, and `TOOL_LINKS` is where
  that shows: installing a browser is not something a media downloader gets to
  do to somebody's machine. Its row links out instead. It is also answered by
  `doctor.check_chrome` rather than by `shutil.which`, because Chrome puts
  nothing on PATH and 「尚未安裝」 on a machine with Chrome open in front of
  the user is the fastest way to make a setup panel stop being believed.

  Sources measured 2026-09-02, both linked from ffmpeg.org: gyan.dev's
  `ffmpeg-release-essentials.zip` (106 MB, publishes `.sha256` and `.ver`
  beside it, so the version can be shown BEFORE the transfer) is primary, and
  BtbN's GitHub build (163 MB, digest via the API) is the fallback -- it
  exists because the primary is one person's domain. Extraction matches on
  BASENAME, which is what lets one rule serve two different archive layouts.

- **D-152 A guide appears where it is about, once, and is never in the way.**

  The user asked for 「第一次使用 popup 式引導流程，要各部分分段」. Segmented,
  not one launch tour: a tour explains four screens to somebody who has seen
  none of them and is forgotten before the second. Each 延伸工具 explains
  itself the first time it is opened, when the thing being described is
  already on the other side of the dialog.

  This does not reopen D-80's ruling against a wizard. That objection was
  about a RECURRING loop -- 「look at the image, change one number, run it
  again」 -- where a wizard makes you walk the whole path to change the last
  step. These are shown once, dismissed in one click, and never stand between
  the user and a control again; 使用說明 in each workspace header brings one
  back on purpose, and 設定 → 診斷 resets them all.

  **Seen-state is server state.** `localStorage` is per Electron profile and
  per user-data directory, so anything that resets it brings every guide back
  -- and somebody told how 逐字稿 works on every launch learns to dismiss the
  dialog without reading it. `POST /v1/guides:seen` APPENDS on the server
  rather than letting the panel `PUT` a whole config, because the first launch
  is exactly when two guides are dismissed within a second of each other and
  the second `PUT` would carry the config it read before the first.

  **Unknown is not the same as seen-nothing.** `seen === null` shows NOTHING.
  Writing `seen: []` on a failed request -- the obvious-looking thing -- means
  "show them all", and would hand the first-run dialog to somebody who has
  used this app for a month because one request timed out. The cost is that a
  genuinely new user sees nothing while the sidecar is still starting, which
  is why `MainPage` asks again when the session reports the server reachable.

  Every guide carries a `caveat` rendered OUTSIDE the numbered steps: machine
  transcripts have errors, the stack tool guesses from pixel changes, machine
  translation needs a human. It is the paragraph that decides whether somebody
  should spend the next twenty minutes, and a step 5 is a step people skim.

- **P-72 A new endpoint reintroduced the exact defect the resilience suite
  exists for, and 39 specs went blank at once.**

  `/v1/guides` returning `{}` -- which is what a sidecar built before this
  round answers -- left `seen` as `undefined`, which is not `null`, so
  `shouldShow` called `.includes` on it, React unmounted the whole tree, and
  every Playwright spec timed out waiting for a queue row. Same shape as the
  2026-08-30 `AsrReadiness` case that `resilience.spec.ts` was written for,
  in a store written the same afternoon that lesson was being cited.
  The rule the fix encodes: a response is SHAPE-CHECKED, never trusted for
  type-checking. `Array.isArray(x?.seen)` or it is an error -- and for the
  tool list specifically, a missing list must be an ERROR rather than an
  empty one, because 「沒有缺任何程式」 and 「問不到」 are different answers and
  only one of them means the banner should stay away.

- **P-73 A cache cannot be told it is stale by a clock that ticks slower
  than the thing it is watching.**

  `index._cached` asked whether any run marker was mtime-NEWER than the
  `_index.json` file. Windows updates file times on the system clock tick --
  about 15.6 ms -- so a run folder created in the same tick as the cache has
  an mtime EQUAL to it, the strict `>` is false, and a run that exists on
  disk is invisible to `mfp analyzed` until something else happens to
  invalidate the cache. It surfaced on 2026-08-31 as `1 failed, 2513 passed`
  with the output discarded, stayed unidentified through Z11, and was
  captured on 2026-09-02 only because a full run happened to be redirected to
  a file. Two days for a two-line comparison.

  Three things worth keeping from it.

  **The instrument was the reason it hid.** Only a test creates two runs
  inside 15 ms, so the population that can see this defect is one test, run
  a few times a day, on one operating system. `>` versus `>=` is not a
  question a review catches; a suite that reproduces the tie deliberately
  is. The regression test forces the timestamps with `os.utime` instead of
  racing for them, so it fails on the old code every time.

  **The replacement removes the clock rather than adjusting it.** `>=` would
  have fixed the reported case and left the shape of the bug in place -- a
  correctness claim resting on timestamp resolution, which is a property of
  the filesystem and not of this program. The cache now carries a
  `fingerprint`: a hash of every marker's folder name, mtime and size. A new
  run changes it because the NAME is in it, whatever the clock says. It
  costs nothing, because the old check already stat-ed every marker and only
  the comparison changed.

  **The old rule could not see a deletion at all**, and nobody had noticed:
  removing a run folder makes nothing newer than the cache, so `mfp
  analyzed` kept listing a run that was gone. That case now has a test too.
  Written down because it is the general shape -- a staleness check built
  from "is anything newer" is blind to subtraction by construction, and the
  reported symptom was the other half.

  Known and deliberate blind spot: a marker rewritten IN PLACE, to the same
  byte length, inside one clock tick is still invisible. No product path
  does this -- `runs.open_run` only ever CREATES -- and the old rule was
  equally blind to it. `SCHEMA_VERSION` is 2, so every `_index.json` already
  on a disk is rebuilt once on first read.

## Phase Z13 — 2026-09-02 (architecture drift review)

- **D-153 Instagram's profile-prefixed post URL is a post URL.**

  `https://www.instagram.com/<username>/p/<code>/` is what the address bar
  holds when a post was opened from a profile, which is how most links are
  copied. `_IG_PATH_RE` did not accept it, so four links a user pasted on
  2026-09-02 came back「not a recognised post URL」-- about URLs they could
  plainly see were posts. The prefix is now optional, and `/reels/` and
  `/tv/` are named alongside `/p/` and `/reel/`.

  **The prefix is dropped from `canonicalUrl`, and NOT for INV-1's sake.**
  The first draft of this change said it was: that identity would otherwise
  file one post as two tasks. It would not. INV-1 keys on
  `(platform, postId)` and the shortcode is identical in both spellings, so
  the queue merges them either way -- measured, not reasoned:
  `normalize()` on both forms gives `identity equal: True` with the
  canonicalisation removed. What actually needs the two spellings to agree
  is `canonicalUrl`, because `runs.key_for` files an analysis under that
  string; two spellings would be two source keys for one post, and a
  `brief` made from one link would not be found from the other. The comment
  now says that, and the test asserts the `key_for` equality rather than
  describing it.

  A wrong stated reason is worse than a missing one. It is what the next
  reader acts on, and this one would have taught them that INV-1 keys on a
  URL.

  Known, unchanged, same shape: `instagram.com` and `www.instagram.com`
  still produce two `canonicalUrl`s. `analyzed` catches that with
  `canonical_post_key`; `runs.find` on a bare source does not. Not touched
  this round -- it is off the reported path and changing it moves existing
  archive keys.

- **D-154 `standard_fetch` asks `toolchain` which ffmpeg runs, like
  everything else, and `resolution` takes the config explicitly.**

  D-151 said which copy runs is `mfp.toolchain`'s answer and no call site
  may re-derive it with `shutil.which`. The sweep that wrote that sentence
  fixed eight sites in `stack.py` and missed one: `adapters/base.py` read
  `ctx.config.binaries.ffmpeg` and resolved it itself.

  The consequence was one stale setting producing two behaviours. Measured
  on this machine with `binaries.ffmpeg` pointing at a file that is not
  there: `mediatool.resolved_command` -- `stack` and `captions` -- fell
  through to the managed copy and worked, while `standard_fetch` got `None`,
  set `mux_available=False`, and handed `download_manifest` no muxer. A
  YouTube fetch quietly lost every rendition that needs joining, and the
  panel meanwhile said 「使用系統上原本就有的」. Z12 recorded TWO deliberately
  different answers to「a configured path that is not there」(`doctor` uses
  it verbatim so a typo is visible; `toolchain` falls through so a stale
  setting cannot black out a working machine). There was a third, it was
  nobody's intent, and it was the silent one.

  `toolchain.resolution` now takes `binaries=`, so a caller holding a config
  object passes it instead of the module-level overrides being mutated from
  a call site -- which would make the answer depend on who loaded a config
  first. `ctx.config` stays this call's authority.

  **The loosened guard ships with the case it used to catch.** The
  2026-08-17 defect -- a configured path trusted for being a non-empty
  string, `mux_available=True`, 9.8 MB transferred, `[WinError 2]` in the
  muxer -- is `test_adapter_base.py::test_nothing_anywhere_still_reports_no_muxer`
  and is green on both the old and the new code. What changed is only what
  happens when a working copy exists somewhere else. The Instagram adapter's
  own version of that case was rewritten to drive the real resolver with its
  two lookups blinded, rather than stubbing `toolchain.resolve` outright,
  which would have made it agree with itself.

- **P-74 One field, two renderers, and only one of them kept up.**

  `ToolStatus.source` can be `configured`, `managed`, `path` or `system`.
  `mfp tools` renders all four. The GUI's `describeSource` had cases for
  three and a default returning 「已安裝」 -- so Chrome, the only tool that
  reports `system` and the one a machine is most likely to hold several
  copies of, rendered as exactly the sentence D-151 says a tool status may
  never be on its own. The function's OWN docstring says so, six lines above
  the default that did it.

  The enum's definition was the enabler: `ToolStatus.source`'s comment
  listed three values while the module emitted four, so the short switch
  looked complete to anyone checking it against the field. `toolchain.SOURCES`
  is now the one list.

  **The general shape, which is why this is a P and not a one-line fix.**
  `types.ts` says of itself: "Hand-written rather than generated: the Python
  side is the single source of truth ... the tradeoff is that a backend
  field rename shows up as a runtime `undefined` here, not a compile error."
  That is a fine trade for a surface nobody touches, and `types.ts` is the
  third most-changed file under `src/` + `gui/src/` + `electron/` since
  2026-08-01: 30 commits, behind `cli.py` (50) and `theme.css` (31).

  **The population is named because it changes the answer.** Counted over
  the WHOLE repo `types.ts` is sixth, and the five above it are
  `decisions.md`, `phase-log.md`, `cli.py`, `context.md` and `SKILL.md` --
  three of which are the design record, which is supposed to change every
  round and carries no drift risk of this kind. "Most-changed code file" and
  "most-changed file" are different claims and only the first one is the one
  being made here. One seam was already gated this way and
  the gate exists because it caught a real defect (`AsrSetupStep.action`,
  `pick-translation` emitted by the server and absent from the renderer, two
  green suites either side of a contract neither read). Three more seams had
  no gate at all, and one of them had already drifted.

  `tests/unit/test_wire_enums.py` reads the renderer's source from Python
  and fails on a one-sided addition to `TaskState`, `Platform` or
  `ToolStatus.source`. Calibrated three ways, each reddened: a GUI case
  renamed, a tenth `TaskState` added on the Python side, `generic` dropped
  from the `Platform` union.

  The lesson that generalises: a hand-mirrored enum needs a gate wherever it
  is RENDERED, not only where it is typed. The GUI's TypeScript union was
  right the whole time; the switch statement reading it was not, and no type
  checker can see that a `default:` branch is a missing case.

- **P-75 An exception in a background thread has nobody to report to, so it
  reported to nobody.**

  `test_worker_lanes.py`'s fake adapter returned
  `FetchResult(ok=True, items=[], posts=[])` -- without `outputRoot` or
  `budget`, both required. So EVERY call raised `ValidationError` inside
  `mfp-worker-transfer`. The worker's failure path caught it, the assertions
  read notes written BEFORE the return, and the suite stayed green. A test
  named 「transfers stay serial」 was measuring serialisation of the FAILURE
  path, and had been for as long as the fixture existed.

  **It was only ever visible as a flaky warning.** Whether pytest notices a
  dying thread depends on when it dies relative to teardown, so the same tree
  produced「1 warning」on one run and「2 warnings」on the next. This round's
  own first-draft checkpoint recorded exactly that observation as「not
  reproduced, not diagnosed, no capture」and left it for the next sighting.
  The capture arrived an hour later from `build-all.ps1`'s stage 0, which
  prints the traceback in full -- which is the second half of the method note
  below.

  The fixture is fixed, and `pyproject.toml` promotes
  `PytestUnhandledThreadExceptionWarning` to an error. The site was never the
  point: a background thread is precisely where an exception has no caller to
  return to, and this suite runs several of them. Calibrated: restoring the
  old fixture now FAILS instead of warning.

  **Method note, and the reason this is a P.** The other eight findings of
  the 2026-09-02 review came from READING -- comparing what the records claim
  against what the code does. This one could not have. It came from running
  the thing and looking at what it printed, including the part that was not
  a failure. A warnings summary is where a defect goes to be ignored: it is
  printed after the green count, it does not fail anything, and it appears
  intermittently, which trains the reader to treat it as noise. Read the
  warnings, or arrange for them not to be warnings.

- **P-76「One writer」was a hope on the one path nobody had bound a writer
  on, and the broken fixture above is what had been hiding it.**

  Repairing P-75's fixture made the transfer take the SUCCESS path for the
  first time, and the lane suite immediately began failing 3 runs in 10 with

      PermissionError: [WinError 32] ... 'queue.json.tmp' -> 'queue.json'
      (thread mfp-worker-transfer)

  `worker.py` opens by stating its whole threading design: the queue is not
  thread-safe and is not made thread-safe there; every mutation is posted
  back to the thread that owns the queue; ONE writer. The default `dispatch`
  was `lambda run: run()` -- inline, unserialised -- and its comment vouched
  for it: safe "while nothing is threaded -- construction, `drain()`, and
  every test". `test_worker_lanes.py` calls `start()`, which runs both lanes.
  Two threads then wrote `queue.json` through the same `.tmp` name, and on
  Windows `os.replace` collides. A worker thread died, which this project
  treats as worse than a crash.

  **The shipping path was never exposed**: the server calls
  `bind_dispatch(loop.call_soon_threadsafe)` before `start()`. What was
  exposed is every other caller of a public API that permits the
  combination. The default is now an `RLock`-guarded method -- `RLock`
  because a dispatched callable may dispatch again on the same thread. The
  bound dispatch is untouched and stays the stronger guarantee: one THREAD
  owning the queue, not one mutation at a time.

  Calibrated twice, because 3-in-10 is a symptom and not a gate: removing the
  guard fails the lane suite 3 times in 10, AND fails a new deterministic
  test in which two threads dispatch at once and the callable reports its own
  overlap.

  **Two lessons, and the second is the one worth keeping.** First: a comment
  asserting a precondition ("nothing is threaded here") is a claim about the
  whole codebase, and this one was refuted by a file in the same repo. It is
  the same shape as P-74 -- a definition that was shorter than the thing it
  defined. Second, and this is why it earns its own entry: **a broken test
  fixture does not merely fail to catch bugs, it actively conceals them.**
  Every transfer in that suite died before reaching the persist path, so the
  race could not occur, so nothing ever raised. The suite was green because
  it was broken. 「A fix is a new surface」 already says a repair opens
  defects; this is the inverse and it is nastier -- a DEFECT was closing one.

  Left open, deliberately: whether `start()` should refuse when no dispatch
  has been bound. It would make the invariant structural instead of
  defensive, and it is a behaviour change to a shipping component -- a
  decision, not a review finding.

## Phase Z14 — 2026-09-03 (a rate limit reported as a page-structure change)

- **D-155 An error message may not name a cause the program did not
  determine, and `upstream_structure_change` was naming one for every
  failure yt-dlp had.**

  **What was reported.** A Bilibili link copied from the browser's address
  bar failed with 「頁面結構改變，無法解析」; the same video pasted from the
  page's 分享 button worked. The user asked whether that was a flow problem
  or a program problem, having already changed how they copy links to work
  around it.

  **What was measured, and it is the whole finding.** Both URLs normalise to
  the byte-identical string `https://www.bilibili.com/video/BV1DemoV4ex1`.
  `inputs.normalize` keeps only `_MEANINGFUL_PARAMS` (`{"v"}`), so every
  Bilibili query parameter -- `buvid`, `share_source`, `spmid`, the lot --
  is dropped from `canonicalUrl` whether or not it is on the tracking list,
  and `worker.py` probes `task.canonical_url`. The failing error text prints
  that same clean URL. An hour later all three spellings, INCLUDING the one
  that had failed, returned rc=0 and 28-34 KB of JSON. The 412 was Bilibili's
  risk control answering the moment, not the URL. **There was no parsing
  defect and there never had been.**

  So the user's workaround was a false attribution -- and it was the
  product's own error message that taught it to them. That is the defect
  worth fixing, and it has three parts.

  **1. The classifier was a two-way switch whose `else` branch asserted a
  cause.** `YtDlpAdapter.probe` asked one question -- does this stderr say
  the post has no media -- and reported `upstream_structure_change` for
  everything else. A rate limit, a DNS failure, a platform outage and a
  genuine markup change all came out as 「平台可能改版了」, which is exit 5,
  which the agent surface documents as "needs a code fix, not a retry". This
  is P-74's shape exactly: a `default:` branch answering a question it cannot
  answer. `classify_failure` replaces it and reads STRUCTURE rather than
  prose -- the forwarded HTTP status (412/429 → refused, 5xx → upstream
  fault) and yt-dlp's `TransportError` wrapper -- with `unknown` keeping the
  old destination. `UpstreamUnreachable` (`upstream_unreachable`, exit 1) is
  split off for the same reason `no_media_in_post` was in O-10.

  Two smaller repairs came with it, both about what the classifier is even
  allowed to see. It reads only lines yt-dlp marked `ERROR:`, because a
  *successful* Bilibili probe ends with `WARNING: Subtitles are only
  available when logged in` -- one plausible phrase table away from calling
  every Bilibili failure a login wall, on a line that was never about the
  failure. And the message quoted to a human is now the last ERROR line
  rather than `stderr[-1]`, which for a year could quote a trailing warning
  as the reason a run died.

  **2. `report_block` had no caller. Not "the wrong one" -- none.**
  `FetchBudgetGovernor.report_block` was written for PSM §7, documented,
  and unit-tested, and from the day it was added until today nothing in
  `src/` called it. `cooldownOnBlockMs` had therefore never once elapsed in
  the product: a platform that had just refused us went on being polled at
  the ordinary pace, which is precisely what keeps a risk-control window
  open. `pipeline._stopper_reported` is the one producer, placed where rule
  1 already lives so that the Instagram chain, the yt-dlp adapter and
  `download.py`'s CDN 429 all enter cooldown the same way -- one producer,
  not four.

  **3. Bilibili was in the `default` bucket at 1s intervals** -- four times
  faster than Instagram, against a system that refuses on frequency. It has
  its own bucket now (2.5s, 120/hr). `for_platform` reads the field by name
  instead of testing platforms one at a time, so declaring a field is the
  whole of adding a bucket; the cooldown is left at the default because
  nothing here has measured how long Bilibili's window is, and inventing a
  number from one data point is the tuning this project keeps declining.

  **Deliberately NOT done: a blind probe retry.** It was on the list and it
  is the wrong move twice over. For the case at hand a retry is exactly what
  must not happen -- the platform just said no. And a retry on `unknown`
  would double the cost of every 重新分析, making the GUI's
  「重新分析會消耗 1 個配額單位」 false. If a retry is ever wanted it belongs
  behind a transport-only condition, and it should arrive with the quota
  copy changed in the same commit.

  **Calibrated in both directions**, because a classifier that answers
  `unknown` to everything scores perfectly on an all-positive table. The
  classification table carries four rows that must keep returning `unknown`;
  the block wiring was run with the call removed (3 tests fail) and with it
  firing on every stop reason (2 different tests fail, including the one
  asserting that our OWN budget cap is not reported as the platform's
  refusal). Verified end-to-end against the real binary, not a fake: an
  unresolvable host now returns `upstream_unreachable` and exit 1 where it
  used to return `upstream_structure_change` and exit 5, and the reported
  Bilibili URL probes to 12 variants and a danmaku sidecar.

- **P-77 A classifier that matches an operating system's words is matching a
  translation.**

  The first draft of the transport branch was going to look for
  "connection refused". Capturing what yt-dlp actually prints on this
  machine is what stopped it:

      Failed to establish a new connection: [WinError 10061]
      無法連線，因為目標電腦拒絕連線。 (caused by TransportError("..."))

  Windows returns socket error text in the UI language, so an English phrase
  table would have classified nothing here -- and would have passed review,
  passed its own tests written from the same English strings, and failed
  only on the machines it was written for. The fix is to match the thing that
  is not prose: `TransportError` is the exception's NAME, and yt-dlp puts a
  numeric HTTP status beside its own message. Both are stable under
  localisation; neither is a sentence.

  The general form, and it is the reason this is a P rather than a comment:
  **a string a classifier depends on has an author, and the author is not
  always the program you are reading.** Before matching one, ask whose words
  they are. yt-dlp's own phrasings (`No video could be found in this tweet`)
  are fair game and are what `_NO_MEDIA_PHRASES` has always been. The
  operating system's are not, and neither is anything that reaches the text
  through a locale.

  Related to P-38 from the other side: that rule says a gate may only rule on
  what it can observe. This one says to check what the observation is MADE OF
  before trusting the ruling.

- **P-78 The privacy gate's refusal branch deleted the history it exists to
  protect, and it had never run.**

  Found while publishing this round's mirror, by reading the branch rather
  than by tripping it. `publish-mirror.ps1` opens by regenerating the target
  tree, and that code is careful in a way it explains at length: clear
  everything EXCEPT `.git`, because an earlier version deleted the target
  outright and orphaned the clone the tag and the release point into. Ninety
  lines later, the refusal path was

      Remove-Item -LiteralPath $Target -Recurse -Force

  with no exclusion. The FIRST time this gate ever refused a publish, it
  would have destroyed the mirror's history -- the exact outcome the top of
  the same file was written to prevent. It never had refused, which is the
  whole reason nobody had seen it: **the branch that runs only on failure is
  the branch no successful run exercises**, and a gate that always passes is
  a gate whose failure path has never been executed once.

  Same family as D-155's `report_block` and, before it, the version floor
  「a field nothing writes fails the same way as a control nothing reads」.
  The generalisation this one adds: it is not enough for a mechanism to have
  a producer. **A destructive path needs to have been RUN, at least once, on
  purpose.**

  Fixed by using the same `Where-Object { $_.Name -ne '.git' }` filter the
  export uses, and calibrated on purpose: a needle planted in a shipped
  source file, the gate refused with the right message, `.git` survived at
  `af2eef3`, and the working tree came back 0 files.

  **The first attempt at that calibration was invalid, and the reason
  generalises.** The needle was planted in the TARGET tree -- and the script's
  first action is to wipe and re-export the target, so the plant was deleted
  before the gate could see it. The gate passed, exit 0, and a careless reader
  would have written down 「control fired: no」 and concluded the needle was
  wrong. **A positive control planted into a tree the instrument regenerates
  tests nothing.** Plant it where the real defect would enter -- upstream of
  every step the instrument performs -- or the control measures the
  instrument's cleanup instead of its judgement.

  Also added to `$identity`: `1DemoV4ex1`, the Bilibili video whose captured
  stderr every D-155 classification test is written from. It is a real
  third party's video with a title and an uploader. Every occurrence today
  is under `tests/` or `references/`, both of which the script drops -- which
  is precisely when an identifier belongs in the CONTENT scan rather than
  nowhere, by the rule the script's own comment states for `demo.user.three`.
  The path rules cover it until someone quotes that stderr in a docstring to
  explain the regex.

## Phase Z15 — 2026-09-08 (the caption track `fetch` could not save)

- **D-156 Fetching a caption track is acquisition, so `captions.py` is core
  and `mfp fetch` can do it.**

  Measured 2026-09-08: the only `--write-subs` on the fetch path was
  `adapters/ytdlp.py`'s Bilibili danmaku request, and it runs under
  `--dump-json --no-download`, so nothing was ever written -- the URL was
  taken out of the payload. Real caption discovery and download lived in
  `captions.py`, which `test_layering.py` classified as an EXTENSION,
  reachable only from `mfp transcript` and `mfp stack`. A user asking `mfp
  fetch` for a video's subtitles got no file and no sentence saying why.

  User ruling: the transcript family is being extracted as
  `local-transcript-maker`, and **caption discovery and download stay in
  mfp**. Taking the platform's own track is acquisition under D-146's
  criterion as restated by D-149 -- nothing is asked what anything MEANS,
  and the bytes are checkable against what was requested. So `captions` is
  CORE now, with the reason in its own docstring; `test_layering.py` states
  the test it has to pass -- "the list a standalone tool would depend on if
  it were extracted tomorrow" -- and this module is on mfp's side of that
  seam.

  **`cues.py` deliberately did not follow it.** It parses a caption file and
  rules on what a cue is; that is analysis, it runs no programs, and it goes
  with the transcript family. The two were one module until 2026-08-30, so
  the direction is now enforced rather than remembered: `captions` importing
  `cues` fails `test_a_core_module_never_names_an_extension`.

  **The track rides the probe we already paid for.** `--dump-json` already
  carries `subtitles` and `automatic_captions`, so the chosen track becomes
  a `SidecarAsset` on the manifest and is transferred beside the media like
  Bilibili's danmaku. Measured against DemoYtId001 (157 automatic tracks):
  our own httpx client GETs the `srt` at HTTP 200, so yt-dlp's
  `impersonate: true` on those rows is a hint about how *it* would fetch
  them and not a condition of fetching them. That is what keeps this on the
  right side of D-34 -- a probe costs rate budget and a transfer does not,
  and this adds only a transfer. Rejected: a second `yt-dlp --skip-download
  --write-subs` run after the download. It is the code `stack` already uses
  and it would have been less work, but it is a second page read per post
  for something the first one had already handed us.

  **The default is what was SPOKEN** (D-146/P-49, carried by
  `captions.ORIGINAL_LANG`). `--write-subs` alone takes the original track;
  a translation has to be named with `--sub-lang`. Asking YouTube for `en`
  on a Mandarin video returns fluent English that nobody said, and no layer
  downstream can tell that from a real English track.

  **Danmaku is not a caption track, and the picker could not tell.** Bullet
  comments ride in `subtitles` under their own key, Bilibili's real CC
  subtitles need a login and are therefore never in that dict (D-2) -- so
  the comments are frequently the only written "track", which is exactly the
  shape `pick_caption_track` resolves by returning the only one there is.
  Asking a Bilibili video for its spoken language would have saved the
  comments twice under two names. The adapter drops the key before picking,
  and the test that proves it carries the known-true positive beside it: the
  picker really does return `("danmaku", False)` when nothing stops it.

  **What is NOT claimed anywhere.** No `Captions:` line in `_info.txt`. The
  transfer is best-effort like every sidecar, so a line written from the
  manifest would go on claiming a track whose transfer failed. The file's
  own name carries the language (`talk_00_1080p.en-orig.srt`), which is the
  same shape `captions.fetch_captions` writes and the shape
  `caption_sidecars` finds -- so a `--write-subs` download answers a later
  `mfp stack` instead of making it re-ask the platform, and the disclosure
  is a thing on disk rather than a sentence that can be wrong.

  **`--manifest` refuses the flag rather than ignoring it.** The track is
  found while probing, so a saved manifest that has none cannot grow one
  without the second page read `--manifest` exists to avoid (§4.1); the flag
  is on `probe` for exactly this reason, as `--audio-lang` already was.
  Accepting it silently would be a mechanism with no producer (D-155).

  Declared non-goals: the GUI has no toggle (`caption_language` defaults to
  None, so a queued task behaves exactly as before); nothing is routed
  through the analysis run store, because `fetch` writes into the download
  tree by definition (`INV-P1`); and a track offered in neither `srt` nor
  `vtt` is not saved at all -- `json3` is a real caption format that no
  player, no `cues.caption_cues` and no human opens.

  Bonus repair, unrelated to the feature and pre-existing: `captions.py`
  raised a `UsageError` it had never imported, so `mfp stack --subs
  missing.srt` -- the one thing a user does wrong with that flag -- produced
  a NameError instead of the sentence written for it. It survived because
  no test had ever passed `resolve_caption_source` a path that does not
  exist: a missing input shape, not wrong logic (P-42).

- **D-157 Two products, two repositories, and the document's location is
  what says which is which** (2026-09-09). The transcript family is leaving
  as `local-transcript-maker`, and on 2026-09-08 two sessions worked the same
  tree on the same day -- one on mfp's Z15 feature, one writing a different
  product's CIM and PIM into mfp's `docs/`. Nothing broke technically; what
  broke was the user's ability to say what a round was about, and they named
  it: the「one project, one adjustment round」discipline. So the rule is a
  property of the ASSET, not a reminder to a reader -- a document about
  product X lives in product X's repository, with no exception. The single
  crossing object is the handoff card, whose first step moves itself out.

  Rejected: a shared `docs/` with a naming convention. A convention is only
  as good as the reader's memory of it, and this repository has already
  watched one die (`_staging/` under the leading-underscore convention,
  D-142). Rejected too: waiting until the code moves before separating the
  documents -- the code cannot move until `runs.py` is ruled on, and that
  ruling is weeks of calendar time in which the confusion keeps compounding.

  What this decision does NOT settle: `runs.py`. It is CORE by the layering
  gate and that gate is right on its own terms -- it checks who imports whom,
  and `runs.py` imports nothing from the family. But its content is
  transcript-shaped throughout (`record_transcript()`, `Run.captions()`, the
  `字幕檔/` layout, `LEGACY_STORE_DIRS`) and all ten departing modules
  persist through it. An import-graph gate cannot see the shape of a file's
  contents, so this is the second instance of「the instrument's vocabulary
  does not cover the class the rule names」in this repo. Options are in the
  handoff card §5; the choice is the user's, because it decides where their
  existing transcripts live.

- **D-158 A document is named for the verb it ships, because D-157 asks a
  reader to judge ownership and the filename is what they reach for**
  (2026-09-09). D-157 was written on 2026-09-09 and misfired the same day.
  A careful reader, holding the project registry, applied it to nine
  documents in `docs/` and reached the opposite of the truth: 「these are two
  OTHER products' documents, move them out」. All nine specify mfp's own
  verbs. `mfp --help` lists `stack`, `brief` and `brief-save` today.

  The cause is not carelessness, it is that D-157 gives one signal —
  location — and the reader resolves it through the filename. Six documents
  were named for `quotestack`, which the 2026-08-19 Concept Note marks in its
  own title as a **暫名** and whose 落點裁決 in the same document is 「併入
  `mfp`」; it shipped as `mfp stack` (`src/mfp/stack.py`, `routes_stack.py`,
  `stack_jobs.py`, the GUI's first 延伸工具). Three were named for
  `post-brief`, which is worse, because that name IS a live separate tool
  (`<CLAUDE_HOME>/tools/post-brief`) — but the three documents specify mfp's half
  of that seam, not the tool's: `psm-post-brief.md`'s own title read 「PSM —
  post brief (`mfp brief` / `mfp brief-save`)」 and even its M4 「agent
  contract」 lists only mfp files (`skill/SKILL.md`, `tests/unit/test_agent.py`).
  `pb.py` states the split from the other side: 「the capabilities stay in
  `mfp` and the loop lives out here」. A third confusion rode along: `post-`
  meant 貼文 in `post-brief` and 事後 in `post-correction`, two meanings one
  directory apart.

  **So ownership is decided by which code a document governs, and the name
  says which verb that is.** The strongest evidence is the direction of the
  citations: `src/mfp/stack.py`'s module docstring names the concept note as
  the source of every rule in it, and `tests/unit/test_policy.py` cites
  spike-04 for the `.m4a` measurement. Shipping code pointing AT a document
  is what says whose the document is; a word in the filename is not.

  ```
  concept-quotestack-2026-08-19.md  -> concept-stack-2026-08-19.md
  spike-03-quotestack-m0a.md        -> spike-03-stack-m0a.md
  spike-04-quotestack-m0b.md        -> spike-04-stack-m0b.md
  uat-quotestack-m1.md              -> uat-stack-m1.md
  uat-quotestack-m2.md              -> uat-stack-m2.md
  uat-quotestack-m3.md              -> uat-stack-m3.md
  concept-post-brief-2026-08-25.md  -> concept-brief-2026-08-25.md
  psm-post-brief.md                 -> psm-brief.md
  uat-post-brief.md                 -> uat-brief.md
  ```

  **What was updated and what was deliberately left.** Live pointers were
  corrected: `stack.py`, `routes_brief.py`, `test_policy.py`, the standing-UAT
  list in this file's 「Now」, the 延伸工具 glossary entry in the context file
  (it still said 「quotestack is its first entry」 beside two neighbours that
  already said `mfp stack`), and every cross-reference inside the nine. Dated
  records were NOT rewritten — phase-log checkpoints, the three
  architecture-health reviews and their findings/coverage JSON,
  `cleanup-2026-08-27.md`, `uat-2026-08-31-z6-layout-and-settings.md` — because
  each records what was true on its date, and the findings JSON carries paths
  as evidence. `git mv` preserved history and the table above is the trace;
  user ruling 2026-09-09: 「舊有資訊只要有文字能追就可以，重點在於未來要能高效率
  讀對資訊」.

  Rejected: keeping the names and adding a `docs/` index mapping code name to
  verb. That is a second artifact a reader must know exists, which is the same
  objection D-157 raised against a naming convention, and this entry is the
  proof it holds — the reader who misfired had the registry open.

  This does not reopen D-157. D-157 says where a document lives; D-158 says
  what it is called so that D-157 can be applied without a lookup.

- **P-79 A per-slice number summed across overlapping slices is not a
  measurement of the file** (2026-09-09). `health.vadSeconds` -- the one
  witness to the failure mode nothing downstream can see, because audio the
  voice-activity filter drops leaves no trace in a transcript that reads
  fluently -- was computed by summing each stretch's `duration_after_vad`.
  Every stretch is decoded from a slice padded by `STRETCH_PAD_SECONDS` on
  both sides, so the slices OVERLAP, and each overlap was counted twice. A
  36-minute recording reported **2193.68 seconds of audio kept out of 2183.68
  that exist** (`docs/spike-08-loop-baseline-2026-09-08.md` §5).

  Two things made it live so long. The excess is exactly two pads per interior
  boundary, so it is **zero for a single stretch and grows with the plan** --
  every short recording looked right, and the language-stretch work that
  introduced multi-stretch plans (D-140) is what turned a correct number into
  a wrong one without touching the line that computes it. And the number is
  only ever READ as a ratio (`mfp.quality.inspect_run` divides it by
  `audioSeconds` and compares against a floor), so the finding it drives kept
  firing at the right times; what was wrong was the seconds shown to a human
  in that finding's own sentence, and no test asserted the one thing that is
  arithmetic rather than a threshold: `vadSeconds <= audioSeconds`.

  The overlap cannot be subtracted afterwards -- `duration_after_vad` is one
  scalar per slice with no information about WHERE in it the speech was -- so
  the repair keeps the ratio and multiplies it by the file's length.
  `kept <= offered` holds for every slice, so the result cannot exceed the
  recording **by construction**; that is the property the old sum never had,
  and the reason this is a repair and not a clamp. `stretch_slice()` now
  defines the padded span once, because the bug was two readers disagreeing
  about it.

  Calibrated the way P-78 demands, by planting the pre-repair line back into
  the shipping function: 13 tests go red, including the exact 2193.68 case.
  `test_never_exceeds_the_file[0]` -- the single-stretch parameter -- stays
  GREEN with the defect planted, which is the instrument confirming the
  invisibility this entry is about. `tests/unit/test_vad_accounting.py` keeps
  the old implementation as its named positive control rather than describing
  it. Rung 1/0 with a two-sided control, not rung 2: Hypothesis is not in this
  project's interpreter and adding a test dependency was not this repair's
  call (`<CLAUDE_HOME>/rules/verification-ladder.md`).

- **P-80 The filter that knew what a caption track is ran downstream of the
  choice that needed it** (2026-09-09). Found by Z15's human acceptance, on
  the first four real videos it was ever pointed at. YouTube publishes the
  live-chat replay INSIDE `subtitles`, beside the real tracks, keyed
  `live_chat` and offered in bare `json` -- not `json3`, which is a caption
  format. `choose_caption_file` rejected it, because `SAVEABLE_FORMATS` is
  applied there; `pick_caption_track` did not, because nothing told it. So the
  same payload failed in two opposite directions:

  - `DemoYtId002` (「三分鐘學會做出屬於你的CC字幕」, and it has a written
    `zh-TW` track): `live_chat` made `len(manual) == 2`, the
    one-written-track shortcut did not fire, and nothing else matched. Exit 3,
    「could not tell which caption track is the original language」 -- **while
    exactly one caption track was on offer.** Fourth instance of D-155's
    shape: an error naming a cause the program had not determined.
  - `DemoYtId003`: `live_chat` was the ONLY written track, so it WON the
    shortcut. `mfp transcript --list` reported 「written captions: live_chat」
    and a run announced 「fetching written live_chat captions」 before exiting
    3 on 「wrote no 'live_chat' caption file」 -- on a video carrying 158
    perfectly usable automatic tracks it never reached.

  Fixed at `tracks_of`, the one place a payload becomes tracks, so every
  consumer is covered at once rather than each chooser separately (the
  `Budget.report_block` lesson, D-155). The predicate is STRUCTURAL -- is this
  published in a format captions are published in -- never the key name:
  `live_chat` is the extractor's word and matching it would catch today's
  instance and nothing else (P-77). And the set is deliberately WIDER than
  `SAVEABLE_FORMATS`, because the two paths have different powers:
  `fetch_captions` runs yt-dlp with `--convert-subs srt` and can take a
  `ttml`-only track that the sidecar route cannot.

  **The repair opened the next one, which is the P-42 point again.** With
  `live_chat` gone, `DemoYtId003` fell through to the generic `-orig` scan,
  which is unconditional and sat ABOVE the video's own declared language. The
  video reports `zh-Hant`, has an automatic `zh-Hant` track, and also carries
  an unrelated `en-US-orig` -- so the scan returned ENGLISH for a Mandarin
  video, the one thing `--sub-lang`'s own help promises the default will never
  do (D-156/P-49: a translation has to be NAMED). The declared language now
  outranks a suffix on somebody else's track; the scan keeps the job it was
  written for, a video whose language the platform does not report.

  Calibrated with both needles planted back in the shipping code: needle 1
  turns 3 tests red, needle 2 turns the ordering test red on exactly
  `('en-US-orig', True) != ('zh-Hant', True)`. `DemoYtId004` -- the video that
  already worked -- returns the same answer before and after, which is the
  no-regression half.

  **Left unfixed, and it needs a ruling.** YouTube's automatic-caption list is
  not stable across reads. Four consecutive `mfp transcript --list` runs on
  `DemoYtId003`, same code, same URL, minutes apart: `automaticCount` came
  back **158, 0, 158, 158**. The written list and the spoken language were
  stable throughout. A video therefore has automatic captions or does not
  depending on which read you catch, and the consequence is not cosmetic --
  `--recognize auto` transcribes only when no track exists, so the 0 read
  sends a 36-minute file to a 9.8-minute ASR run it did not need. Whether the
  answer is a retry, a cache, or simply saying 「問不到」 rather than 「沒有」
  (P-72) is a design decision, not a repair.

## Phase Z17 — 2026-09-09 (the caption toggle, and the four things it uncovered)

**Now.** The GUI can reach `--write-subs`; the worker follows Settings without a
restart; the header's alignment gate rules on a class rather than on four
hand-listed controls; a metadata read pays for itself; and an empty automatic
list on YouTube is reported as 「問不到」 rather than 「沒有」. P-80's open item
is answered as a REPORTING decision — the cause of the empty read is still not
established, and no code claims it is.

- **D-159 一併存字幕 is a switch, at two levels, and never a language**
  (2026-09-09, user ruling). `mfp fetch --write-subs` had shipped in Z15 and the
  GUI could not reach it. The shape mirrors `policy`: a default in 設定, an
  override beside the paste box, and the row's value tri-state so `null` means
  「follow the setting」. The user ruled the override belongs to **each add**
  rather than to each row, so `AddUrlsForm` is the producer and there is no
  queue column — and `TaskStoreState.setWriteSubs` was therefore DELETED rather
  than shipped, because a store method with no caller is D-155's shape in a
  language no type checker warns about. The server's `PATCH` keeps
  `writeSubs`/`clearWriteSubs`: the agent surface reaches it and the Python
  suite exercises it, so that one has a producer.

  **No language selector, and that is the ruling.** Naming a language asks the
  platform to TRANSLATE (D-156/P-49), so the value sent is always
  `captions.ORIGINAL_LANG`. The user asked for 「orig」 to read 「Auto detect」;
  in the GUI it already does, as 「原始語言（自動判斷）」 in `TranscriptWorkspace`,
  with an accepted test (UX walkthrough F9) asserting the DOM never contains
  `orig`. The new toggle is on/off, so the string never appears there either.
  `orig` survives only as the CLI/wire value (`--sub-lang orig`), where it is a
  yt-dlp token and not a label; renaming it to English inside a
  Traditional-Chinese GUI would regress accepted behaviour, so nothing was
  renamed. **Open**: whether the CLI token should gain an alias.

  The tick SHOWS the global value, and an override that lands back on it
  collapses to `null` again: two identical-looking ticks must not mean two
  different things.

- **P-81 The worker read the settings it was born with** (2026-09-09).
  `PUT /v1/config` REBINDS `app.state.config` rather than mutating it — it has
  to, because a half-applied config is worse than a rejected one — and
  `TaskWorker` held the object handed to its constructor. Measured through the
  real `serve.build_app` wiring, after a `PUT`:

  ```
  app.state.config.policy     = max-height:720   worker._config.policy     = best
  app.state.config.write_subs = True             worker._config.write_subs = False
  ```

  Pre-existing since the settings panel shipped, and never about captions: 品質
  and 輸出資料夾 have both been going into that stale object. It surfaced now
  only because the caption default would have joined them, and 「tick 一併存字幕,
  press 下載, get no captions until you restart」 is not a defect a new feature
  may ship with. `_config` is now a property over a provider that `create_app`
  binds beside `bind_dispatch`, for the same reason that one exists: the worker
  is built before the app whose config it must follow. Unbound, it still reads
  the constructor snapshot, so nothing outside the server changed.

  `_auto_clear_loop` is the one caller that already had this right, and its own
  comment states the rule the repair restores: 「a change in Settings must not
  need a restart」. A rule kept by one caller and broken by three is not a rule.

- **P-82 A gate whose predicate is an absolute pixel budget rules only on the
  row it was written for** (2026-09-09). The alignment survey allowed 「half a
  line of body text」, spelt `apart > 10`, written against a 21px line. The new
  一併存字幕 tick sits in a 34px row; pinned to the TOP of that row — a whole
  line above its own word, which is exactly the 跑版 the survey exists to catch
  — it measured `apart = 10.0` and passed ON the boundary. Control centre
  y=14.5; the label's first line y=17.0–32.0. Measured, not reasoned.

  Tuning the number would have fixed this row and left the next height unruled,
  so per the user's standing ruling 「微調一次失敗就改結構」 the predicate
  changed shape: the control's centre must lie INSIDE the band its label's first
  line occupies. No number, so no row height it cannot rule on. This is the
  global rule's own case — a gate's predicate may not be a POSITION in an
  artifact that grows.

  **And the header's own test was a hand-written list of four.** The header
  draws seven things. 一併存字幕 arrived as the fifth and 支援哪些網站 had been
  the sixth for months, unmeasured. The list stays — it carries a claim about
  the four controls meant to FILL the row, and equal tops is the wrong sentence
  about a 13px tick or a 22px round 「?」 — but its scope exemption now names the
  event that retires it, and beside it sits the class-wide claim that does hold
  for all seven: one centre line, surveyed off the DOM rather than off a list.

- **P-83 A read that pokes a page endpoint is a probe, whatever module it lives
  in** (2026-09-09). `captions.video_metadata` says in its own docstring that it
  is a platform request and that the budget governor exists because they are not
  free. It then took no slot, for the life of the product. `mfp fetch` was never
  affected — its probe goes through the adapter, which acquires — but
  `mfp transcript` and `mfp stack` read metadata themselves, so four `--list`
  runs back to back were four unpaced requests at whatever rate a person presses
  enter. D-33's pacing guard is bot protection; a path that routes around it is
  not paced by being small, and D-34 already says which side of the line a probe
  is on.

  It now acquires before the read. `BudgetExhausted` is the governor doing its
  job and is allowed out; any OTHER failure — an unreadable state file, a URL no
  extractor names — logs `captions.unpaced_read` and reads anyway, because
  pacing is a courtesy to the platform and the read is what the user asked for.
  The platform key comes from `inputs.identify`, never a hand-rolled host match,
  so a read shares its sliding hour with the fetch of the same post; two
  spellings of 「youtube」 would be two windows, which is a bigger budget rather
  than a smaller one. The first version DID hand-roll it, called
  `identify(url)` against a three-argument signature, and had the `TypeError`
  swallowed by the very `except Exception` that keeps the read alive — pacing
  that is silently a no-op, which is P-78's shape one layer down. Its own test
  caught it.

- **P-84 An empty list from a platform that swallows its own refusals is not an
  answer** (2026-09-09). This is P-80's open item, and the ruling is 「report
  unknown」 rather than the retry that was written for it first.

  Measured on `DemoYtId003`, 158 automatic tracks: `-J` returned
  `automatic_captions: {}` on 2 of 6 reads, and on 3 of the next 6 after a
  seven-minute rest — the first read of the rested batch included. Exit 0, no
  stderr, all 74 top-level keys present, every other field identical in shape.
  Only the payload SIZE differed, 157 KB against 697 KB, and size is not
  something a program may classify on. `player_client=android` rolled
  158/158/0/158; every other client this build could reach exited 1.

  **The cause is NOT established, and the code claims none.** The strongest lead
  is a rate limit: asking the same platform for the FILE (`--write-auto-subs`)
  returned an explicit `HTTP Error 429` on 4 of 8 attempts in the same session,
  and yt-dlp surfaces the 429 there while reporting nothing at all on `-J`. What
  was never observed is one empty `-J` carrying that 429 — the two are
  correlated in time and nothing more. Naming 429 in a user-facing message would
  be D-155's own defect one layer up, so the message names the AMBIGUITY and not
  a cause.

  **The retry was written, measured, and deleted.** Three reads per answer still
  answered wrongly 2 times in 10, at a cost of 18 reads for 10 answers, because
  the empty reads arrive in RUNS rather than independently. Under 「微調一次失敗
  就改結構」 that is the end of tuning; and if the lead is right, a retry is more
  of the thing being refused. What replaced it is P-83's budget slot — correct
  on D-34's terms whatever this turns out to be, and NOT claimed as the fix —
  and one predicate, `empty_automatic_is_trustworthy`, at the single place the
  answer is formed. `mfp transcript` now raises two different sentences, because
  the advice differs: 「no caption track at all」 sends a reader to `--roi` for
  burned-in pixels, 「no caption list came back」 sends them to wait a minute and
  run it again. One message covering both teaches the first reader to do the
  wrong thing.

  **And the first version of this fix split the SENTENCE and left the CODE.**
  Both answers were still raised as `no_captions_available`, exit 3 — and
  `skill/extensions/transcript.md` documents exit 3 as 「there is nothing here
  to retry」, which is the exact opposite of the advice in the message beside
  it. A reader who is a program got 「沒有」 while the human reading the same
  run got 「問不到」. That is D-155's rule broken one layer above the message,
  and it is the fourth instance of the shape O-10 first recorded. The
  ambiguous case is now `caption_list_unavailable`, exit 1 — following
  `upstream_unreachable` word for word: not a block (exit 4 forbids the retry
  that is right here), not a budget stop, not a code fix, and 1 already means
  「no specific named cause, read errorCode」, so no exit-code table changes.
  Over HTTP it is 503 rather than 422, because 422 says the answer is no and
  here there is no answer. `test_error_registry.py` is what makes the other two
  registries follow; needle 2 (deleting the GUI row) turns it red on exactly
  `Left contains one more item: 'caption_list_unavailable'`.

  **Still open**: what the empty read actually IS. The next instrument is a read
  that keeps yt-dlp's own verbose output (`-v`) beside the payload, so a refusal
  and an absence can be told apart within ONE observation rather than across
  two.

- **P-85 「One instance per process」 was a sentence in a docstring, and the
  fix for P-83 made it false the same afternoon** (2026-09-09).
  `FetchBudgetGovernor`'s own first line has said it since the class was
  written. Nothing checked it. P-83's repair gave `captions.py` a module-level
  governor of its own — under a comment that ALSO said 「one governor per
  process」 while the code made one per module — and inside the GUI's server
  that is two live governors, the worker's and the caption reader's.

  Two of them do not share an hour. `_load` runs once, at construction;
  `_persist` writes the instance's WHOLE view of every platform. So the second
  one to write erases the first one's requests, and the sliding window
  under-counts — which is the single failure mode D-33 says this component
  exists to prevent. A guard that reports a smaller number than the truth is
  worse than no guard, because the product then believes it.

  Repaired where the requirement was written: `budget.shared_governor(config)`
  is now the default construction for all three callers — the worker, the
  pipeline and the caption reader — and an injected governor is still the
  caller's own, because that is what every test and the whole injected-clock
  design depend on. The first caller's config wins, stated in the docstring
  rather than solved: budget limits are not editable from the GUI, and a
  governor that swapped limits under a half-full window would be a worse
  answer than a stale one.

  **And one object now serves more than one thread**, which it never did
  before: the worker's probe lane and the `/v1/transcript` route are in the
  same process. `acquire` computes its gap from `last_request_at` and then
  SLEEPS, so two callers that both read before either writes wait the same
  interval from the same instant and fire together — one gap of pacing for two
  requests. Every mutating entry point now runs under the instance's lock, held
  across the sleep on purpose: serialising the requests IS the guard. The
  decorator `_serialised` rather than a `with` inside each body, so a fourth
  entry point is one line and cannot half-happen.

  Calibrated with both needles in the shipping code: removing `@_serialised`
  turns `test_the_pacing_gap_holds_across_threads` red on 3 runs of 3; giving
  the caption reader its own governor back turns
  `test_the_default_construction_of_every_caller_is_one_object` red on the
  identity assertion.

  **The suite was reading the developer's own budget file.** `tests/conftest.py`
  pins the log directory and the speech engine for exactly this reason and had
  no row for `%APPDATA%/media-fetch-pipeline/budget-state.json`, so any test
  reaching a default-constructed governor read the person's real sliding hour
  and wrote a fake clock's timestamps back into it. Rare before, routine once a
  process-wide instance exists. Both halves — the file and the shared instance —
  are now reset per test.

- **D-160 `runs.py` 拆成兩份，因為匯入圖看不見形狀。** 使用者裁定（2026-09-09）。
  交接卡 §5 把它列為家族抽出的唯一阻塞：分層閘門判它 CORE **而且沒判錯**——它不
  import 家族任何一個模組——但它的內容整份是逐字稿的形狀，而且要走的十個模組全靠
  它落盤。兩個答案都對，因為匯入圖只看誰 import 誰，看不見「檔案裡裝了什麼形狀」。
  這種情況要搬，不是要辯。

  `record_transcript()` 與 `Run.captions()` 移到 `mfp.runs_transcript`，跟家族
  並列為 EXTENSION。`_source.json` 的 `transcripts` 這個 key 現在**只有一個檔案
  在寫、只有一個檔案在讀**——這才是這次拆分真正買到的東西：家族離開的那一天，這個
  檔案跟著走，而 `runs.py` 不需要動任何一行就已經不是在講逐字稿。

  `Run.captions` 變成自由函式是刻意的：一個會回答「我的哪個檔案是逐字稿」的
  dataclass，就是一個知道逐字稿是什麼的 store，而那正是要分開的東西。
  `_write_marker` 同時轉正為 `write_marker`——擁有 marker 裡一個 key 的模組仍然
  需要 store 幫它寫檔，從底線後面伸手進去會把邊界變成一個慣例而不是一個介面。

  **字幕檔／文字檔留在 `runs.py`，而且那不是例外。** 它們命名的是使用者親自裁過的
  版面（D-122），`place` 讓每一個分析動詞的產出都走它，`brief` 也寫進 文字檔 而它
  根本不是逐字稿動詞。**按副檔名分流，不等於知道檔案的意思**——這句話就是接縫本身。

  接縫自己帶檢查（`test_runs_transcript.py::TestTheSeam`），因為匯入圖仍然看不見
  形狀：它 parse `runs.py`，只要那兩個名字其中之一被定義在裡面就失敗，並且帶一根
  真的針（把 `captions` 放回 `Run` 上，那一項變紅，還原後變綠）。

- **P-86 閘門在它要判的東西存在之前跑過，所以綠燈什麼都沒證明。**
  `test_source_hygiene` 掃的是 `git ls-files`。把 spike-08 的證據搬進 repo 那一輪，
  我在 `git add` **之前**跑完整套測試，2780 綠——因為那些檔案當時還沒被追蹤，掃描
  根本沒看到它們。下一輪才炸：`stdout.json` 帶著 UTF-8 BOM。
  **一個以「被追蹤的檔案」為母體的閘門，必須在檔案進索引之後才跑。**

  修法不是把 BOM 拿掉。那是一份原始擷取，證據的全部價值就在於沒有人動過它；那個
  BOM 是關於「當初用 PowerShell 錄的」這件事的事實。所以閘門排除
  `docs/evidence/`，並且照「放寬閘門要附回歸案例」那條常規附上控制：把前綴放寬到
  `docs/` 必須讓它變紅，實測會。排除清單只有一條，而且要保持數得完——第二條想加的
  時候，先問那個目錄裝的真的是擷取，還是有人準備豁免自己的產出。

- **P-87 負對照的針綁在版本控制會改寫的位元組上。**
  `calibrate_owner.py` 用 `read_bytes()` 讀被植入的檔案（為了事後用 hash 證明它按
  位元組還原），針卻是用換行字元 LF 寫的。這兩件事在 2026-09-09 撞上：那個 bundle 搬進
  repo，`.gitattributes` 的 `* text eol=crlf` 把它正規化成 CRLF，於是 O2——六根針裡
  唯一跨行的那一根——比對不到，**靜靜地不再是一個對照**。

  它報的是 `VOID`（針只命中 0 次）而不是 PASS，這是唯一讓這件事還救得回來的地方：
  一個「我沒能植入」和一個「我植入了但檢查器沒反應」必須是兩個不同的輸出。現在針
  會被翻譯成檔案自己的換行慣例，六根全部重新 FIRED。**一個對照不能依賴一個
  版本控制會重寫的位元組。**

- **P-88 拿「有沒有媒體」當「這是哪則貼文」的答案，所以一則純文字貼文同時得到兩個
  錯的結果：被說成程式要修，以及下載到別人的影片。**（2026-09-11）

  **怎麼被發現的。** 使用者問的其實是另一件事——Threads 的「分段式貼文」（1/n 在
  主文、2/n…n/n 在自己的回覆串）抓不抓得到。查證途中先撞上更前面的一道牆：
  `https://www.threads.com/share/DemoShrD6/` 是一則純文字貼文，`mfp` 對它回
  `upstream_structure_change`、exit 5——而 agent 介面把 exit 5 記載為 *needs a
  code fix*。頁面有 803,690 bytes、載入完全正常、`post_metadata` 連 363 字的內文
  都讀得出來，使用者卻被告知他的網址有問題。這是 D-155 那條規則的第五次重演。

  **量到的東西，兩件，第二件比第一件嚴重。**

  一、`extract_post_or_raise` 是一個二選一開關，它的 `else` 分支斷言了一個原因。
  「找不到媒體」只有一個出口，而「頁面改版」和「這則貼文本來就沒有媒體」是兩件
  完全不同的事。`no_media_in_post` 這個代碼在 O-10／D-75 就是為了這個缺陷從
  `upstream_structure_change` 拆出來的，當時只關掉 yt-dlp 那一個實例，並且白紙黑字
  記著「O-10 is not closed」。這就是剩下的那個實例。

  二、**追下去發現 committed 的 Threads fixture 本身就是證物。**
  `tests/fixtures/threads/DemoShrA03`（`@demo_user_j` 的 `DemoPostD04`）也是一則
  純文字貼文——它的三個節點全部 `media_type=19`、`image_versions2.candidates == []`、
  沒有 video、沒有 carousel。而 `mfp` 從那個頁面抓出來的那支影片，屬於
  `demo_user_a` 的 `DemoPostG07`，是頁面上並排渲染的推薦貼文。也就是說
  `fetch` 會下載一個陌生人的影片、把它歸檔到 `threads/demo_user_j/…_DemoPostD04/`、
  然後回報成功。這是 TRAP-4 的等級（「看起來成功了」），也正是 Q2 裁決當初拒絕
  og-fallback 要防的東西。fixture 的 `meta.json` 把 `itemCount: 1` 記成期望值，
  測試檔的註解還把「1 item, 6 variants」寫成「worth pinning」——**一個記錄了錯誤
  期望的 fixture 不只是抓不到缺陷，它會遮住缺陷**（P-76 的形狀，再一次）。

  **根因是同一個。** `find_post_node` 用媒體節點當錨，`find_media_nodes` 掃整頁拿
  第一個有媒體的節點。於是「這是哪則貼文」的答案是「第一個有圖的」——對有圖的貼文
  剛好對，對沒圖的貼文是運氣，而只要頁面上有別人的貼文帶著媒體，答案就是別人的。

  **修法，三個站點，缺一個都等於沒修。**

  1. **身分要有一個不經過媒體的來源。** `canonical_post_code` 讀
     `<link rel="canonical">`（退回 `og:url`）。4/4 真實擷取都有，4/4 都指向媒體錨
     會指的同一則貼文，而且它就是解析 share code 的東西：`/share/DemoShrD6/` 的
     canonical 是 `@demo_user_g/post/DemoPostF06`。**這不是被 Q2 否決的 og-fallback**：
     那條裁決講的是拿 `og:image` 當媒體來源，這裡讀的是身分、永遠不讀媒體 URL。
     2026-08-17 否決過的兩個替代方案也不是這個——「比對 shortcode」有身分沒有完整性
     檢查、「取第一個有 taken_at 的」有完整性檢查沒有身分，兩者各自敗在對方會補上的
     那一半；`code` + `taken_at` 兩個條件同時要求才成立。
  2. **`find_media_nodes` 不得回傳自稱屬於別則貼文的節點。** 而且必須用剪枝
     （`walk_own_objects`）而不是過濾：只跳過外來的 carousel 容器、卻仍然走進它，
     它的子節點沒有自己的 `code` 可以被拒絕，下一個迴圈就會撿走一個——
     `test_a_carousel_belonging_to_another_post_is_skipped` 在出貨前抓到這一點。
     反過來，Instagram 的 carousel **子節點各自帶著自己的 `code`**（`DemoPostA01`
     的七張是 `DemoPostL11` 等等），所以「只有明說不一致才算外來」和剪枝兩件事必須
     同時成立，否則一則普通貼文的每一張圖都看起來像別人的。
  3. **策略鏈的終點不得覆寫已經判定出來的原因。** `probe` 的 fallthrough 對每一種
     失敗都 `raise UpstreamStructureChange`，所以只修分類器什麼都不會改變——chrome
     那一級丟出的 `no_media_in_post` 會被吞掉、重新發成 exit 5。現在終點只在最後
     一級沒有判定出更具體的原因時才斷言，Q2 那段訊息也因此還留在它該在的地方。
     取「最後一級」而不是「最具體」是刻意的：yt-dlp 對一則它根本解析不動的
     Instagram 貼文說「沒有媒體」，會被後面 chrome 真正判定出來的東西蓋過去。

  **分類表，以及分開頭兩列的那個結構性讀數。**

  | 找得到貼文節點 | 有提供媒體 | 能用 | 判定 |
  |---|---|---|---|
  | 否 | — | — | `upstream_structure_change` (5) |
  | 是 | 是 | 一個都沒有 | `upstream_structure_change` (5) |
  | 是 | 否 | — | `no_media_in_post` (3) |
  | 是 | 是 | 有 | ok |

  中間兩列以前是同一列。分開它們的是 `_offers_media`，而它讀的是 candidate **列表**
  不是 key 的存在：Threads 純文字貼文帶著 `image_versions2 == {"candidates": []}`，
  key 在、是個 truthy 的 dict、提供的是零；TRAP-4 的頁面則是 candidate 存在但簽章
  壞掉。測 key 的存在對這兩者會給出同一個答案。

  **對照（P-78：一個從沒紅過的閘門沒有被測過）。** 新測試對 pre-fix 的 src 跑：
  `test_the_extractor_agrees_with_the_post_about_having_media` 和
  `test_no_extracted_media_belongs_to_another_post` 在 `threads/DemoShrA03` 上紅，
  在兩個 Instagram fixture 上綠（4 passed）——所以它不是一個什麼都拒絕的閘門；
  端到端那條在 `adapter.py:190`（就是終點那一行）紅。還原後全綠。

  **fixture 的期望值是重新推導的，不是放寬的。** `meta.json` 的
  `itemCount`/`variantCount`/`kinds` 是「被測程式的快取輸出」而不是 provenance，
  1 item / 6 variants → 0 / 0，理由就是這一條。`url`、`platform`、`htmlLength`、
  `secretsLeaked` 沒有動。同時補了兩個**問頁面而不是問我們上次的答案**的檢查
  （`stated_media_offer`、`urls_belonging_to_other_posts`），因為一個 snapshot 圍欄
  只能說「行為變了」，永遠說不出「行為是對的」——它就是這樣綠著蓋了三個星期。

  **兩個已知限制，都是猜測不是量測。**
  - **轉發／引用貼文（repost / quote post）**：如果它的媒體節點帶的是原貼文的
    `code`，會被 2. 跳掉、然後被判成 `no_media_in_post`。fixture 裡沒有轉發貼文可以
    量。這個取捨的方向跟 Q2 一致（大聲拒絕好過一個看起來合理的錯檔案），但它是猜的，
    第一個真的跑到轉發貼文的人就是那個測試。
    **2026-09-11 量掉了，兩半都不是原本猜的樣子。**
    （a）**引用貼文（quote post）本來就在 fixture 裡，只是沒人去看**。兩份 Threads
    擷取一共有 3 則真實的引用貼文，路徑是
    `text_post_app_info.share_info.quoted_post`——而**這正是 P-88 那支影片走的路**：
    `DemoPostM12` 是 `demo_text_user` 的純文字引用貼文，它引用的 `DemoPostG07` 是別人
    的影片。引用貼文自己的 `media_type` 是 19、candidates 是空的；被引用貼文的媒體
    掛在它**自己的 code** 底下。所以剪掉它是**對的**，不是限制——那個媒體屬於被引用
    的作者，把它記在引用者名下就是 P-88。實機 `mfp probe` 跑 `DemoPostM12` 回
    `no_media_in_post`（exit 3），這是真話。
    （b）**轉發（repost）沒有自己的網址，所以那個怕的情況不存在。**
    `threads.com/@demo_user_j/reposts` 上有 4 則非空的 `reposted_post`，外層節點的
    `code` **全部是 `None`**，而頁面上每一個連結都指向**原貼文**
    （`/@demo_other_user/post/DemoPostK10` 等 4 則）。使用者拿不到一個轉發的網址可以餵給
    `mfp`，他拿到的是原貼文，而那就是一則普通貼文。實機驗證：從轉發清單點進去的
    `DemoPostC03` probe 成功，1 張圖，`segments` 為空。
    回歸案例 `test_a_quoted_posts_media_is_never_this_posts_media`，正對照在同一次
    呼叫裡跑：不加 code 過濾的走訪會拿到 4 個 URL，其中 1 個是被引用貼文的。
  - **`redact.RedactionReport.preserved` 要求 `items_before > 0`**，所以一個零媒體
    的頁面永遠不可能被 commit 成 fixture，這一類到現在沒有 committed 的真實擷取。
    這是同一個根因長在儀器上，但它是一道守著「什麼可以進 git」的閘門，改它的嚴格度
    要自帶回歸案例，所以 P-88 那一輪沒有動，只記在這裡。
    **2026-09-11 同日在 D-161 動了**：`items_before > 0` 換成
    `items_before > 0 or post_located_before`，零媒體頁面因此可以進 git，而
    「兩邊都空」仍然被拒——那是一份空 fixture，永遠綠、什麼都不測。回歸案例是原本
    那條 `test_a_page_with_nothing_to_extract_is_not_reported_as_preserved`，它在
    第一版放寬後**真的紅了**，因為第一版寫成 `before == after` 而漏了「要先有東西」
    這半句。

- **D-161 分段式貼文：只收作者自己的續接串，只報結構，不判斷它是不是一篇。**
  （2026-09-11，使用者裁定範圍為「只收作者自我續接」）

  Threads 的 `1/n` 是**畫出來的，不是寫出來的**：兩份真實擷取的所有 caption 尾端
  用 `\d/\d` 掃過，一個都沒有——那個標記是 Threads 從討論串結構 render 的。所以
  辨識只能靠**作者身分**與**時間順序**，這兩個都是欄位。`author_chain` 收的是
  `is_reply` 且 `reply_to_author == 作者本人` 且 `taken_at >= 根貼文`的節點，
  其他人的留言永遠不會進 `_post.txt`，也不會進 `untrusted`。

  **`gap_seconds` 報而不用。** 量到的真實續接是 3–14 秒，而 `DemoShrA03` 的第 4 段
  是 **6,932 秒**後的補充——大約是最接近的真實間隔的 500 倍，三頁八個間隔。把它變成
  門檻是拿幾個資料點發明調參，這個專案一直在拒絕這件事（D-155）。所以第 4 段**照收**，
  把秒數格式化成人看得懂的單位印給讀者，由讀者裁定。這就是 D-146 的接縫問題：
  「這一步需要意見嗎？」需要，所以它不在 mfp 裡面。

  **上界已經自己動過一次，這條本身就是不設門檻的證據。**（2026-09-11 追記）寫這條的
  當下兩頁真實資料給的是 3–5 秒。同日實跑第三頁——`threads.com/share/DemoShrE7/`，
  解析為 `DemoPostO14`，五段，`brief` 端到端跑通——第一個間隔就是 **14 秒**，一次把
  上界推到將近三倍。如果當初照 3–5 秒寫死一個門檻，它會在下一頁就丟掉一段真的續文，
  而且是**靜默**丟掉：使用者不會知道少了一段。這不是一個待補的洞，這是當初不設門檻
  的理由被下一份資料證實。這一頁沒有收進 fixture：它的形狀（媒體全在第 1 段）
  CHAINS 已經涵蓋，真正還缺的案例是**續接段自己帶圖**。

  **回覆數是兩個獨立量測，一起印，而且只印數字。** `direct_reply_count` 是平台
  宣稱的（41），`replies_seen` 是這一頁真的帶回來的（28）。少掉的 13 則**大部分是
  別人的留言**，所以「你的續接串可能不完整」是程式沒有判定的因（D-155），寫出來會
  比較貼心而且是假的。回歸測試直接斷言輸出不含 `incomplete`／`truncated`／
  `may be missing`／`probably`。呈現決定的完整記錄在
  `docs/UX_WALKTHROUGH_2026-09-11.md`（含 audience-fit 提案表）。

- **P-89 去識別化把 fixture 唯一要測的那個「關係」也一起銷毀，於是 fixture 變成
  一個假陽性。**（2026-09-11）

  `redact_html` 以前把每個 handle 都換成同一個字串。對「有沒有媒體」那類問題無害，
  對 `author_chain` 是致命的：它讀的關係是「這則回覆的作者**就是**貼文作者」，全部
  塌成一個值以後，這個關係對頁面上**每一個人**都成立。committed 的
  `DemoShrA03` 因此報出 **29 段**續接串，raw 頁面是 4 段。

  這不是「redaction 讓 fixture 變弱」——CLAUDE.md 早就警告過 committed fixture 會
  報出屬於儀器的**缺席**。這是**假陽性**，比缺席壞得多：一個對著它寫的測試會綠著
  什麼都沒量（P-76）。

  修法是**把身分當關係保留、當值銷毀**：每個不同的 handle 拿到自己的序號代號。
  三個細節都是實測撞出來的，不是設計出來的：
  1. **序號不是 digest。** `_placeholder_url` 用 digest 是為了 re-capture 的 diff
     穩定，那個取捨在這裡是錯的——handle 是永久的公開識別碼，它的 digest 任何握有
     猜測的人都能驗證，而 `count_leaked_secrets` 只檢查簽章值，不會發現。
  2. **代號的形狀是 `[user-N]` 不是 `user_N`。** IG/Threads 的 handle 只允許字母、
     數字、`.`、`_`，所以 `user_1` 是一個真人可能擁有的帳號；`[user-1]` 不可能。
     一個真值可以等於的 placeholder，會讓下一次 `collect_identifiers` 略過那個真人
     ——同時 `redact_and_verify` 失去冪等性（實測 `secrets_leaked=2`）。
  3. **替換要由長到短。** `bob` 是 `bobby` 的前綴，照首次出現順序替換會在頁面上留下
     `[user-1]by`：一個碎掉的洩漏，外加一個悄悄接錯人的關係。
  4. **代號化不能取代抹除，它只是排在抹除前面。** 為了讓 handle 活到被代號化，
     `IDENTIFIER_KEYS` 被排除在抹除迴圈之外——然後比 `MIN_IDENTIFIER_LENGTH`
     短的名字就從縫裡走進 git 了（兩份真實擷取實測：`full_name` 的 `JC` 與 `KK`）。
     短值不能代號化（全域替換 `JC` 會打到無關文字），所以代號化之後要再掃一次，
     把還站著的識別值就地抹掉。`count_leaked_secrets` 看不見這個——它只檢查自己
     **收集過**的識別值，而短值從來沒被收集。

  對照（P-78）：`test_collapsing_the_pseudonyms_makes_the_chain_over_collect` 把
  committed fixture 裡所有代號壓成同一個，斷言 chain **變長**。沒有它，上面那些
  斷言可以被一個從沒拒絕過任何東西的機制滿足。

- **P-90 `verify_redaction` 只在擷取當下跑過一次，所以之後 extractor 一改，
  committed fixture 就開始測一個 redaction 發明出來的形狀。**（2026-09-11）

  `stp` 這個 query 參數被抹成 `x`。擷取當天（2026-08-16）沒差，因為當時的 extractor
  不讀它。後來 `parse_stp` 開始用 `stp` 分 crop 與 rendition、並回推 candidate 沒有
  宣告的尺寸——而那一頁的 candidate **完全沒有 `width` 欄位**，`stp` 是唯一線索。
  於是 committed 的輪播 fixture 從那時起報 **13 renditions/item**，真實頁面是
  **6 renditions + 7 crops**，而 91 這個數字一直是被 pin 住的期望值。

  兩件事一起錯了，而且是同一個形狀的兩面：
  1. **`stp` 不該被抹。** 它是裁切框與縮放 token（`c0.140.1122.1122a_dst-jpg_e35_
     s640x640_tt6`），一個像素框不是一個人。原樣保留。
  2. **沒有任何東西在事後比較過兩份副本。**
     `test_a_committed_fixture_extracts_what_its_raw_page_extracts` 就是那個比較，
     `_raw` 不在時 skip——它只能在「會建 fixture 的那台機器」上跑，而那正是唯一
     有意義的地方。正對照是歷史缺陷本身而不是發明的：把 `stp` 抹回 `x`，6 變 13，
     實測會紅。

  **通則：一道只在寫入當下跑過的檢查，不是一道閘門，是一次簽名。** 被它簽過的
  artifact 會繼續被信任，而簽名的前提會隨著程式碼漂走。

- **D-162 逐字稿家族從這個產品移除，不是搬走。**（2026-09-16，使用者裁定：
  「逐字稿清乾淨，現在這個工具不要有這個功能，其他再說」）

  D-157 把兩個產品分成兩個 repo 之後，程式碼那一半一直沒動：`src/mfp/` 握著十個
  模組、`asr/` 引擎行程、兩支路由、GUI 六個區塊，1.0.0 照樣出貨。這一輪**不搬**——
  `local-transcript-maker` 自己的 R5／R8／R10 本來就禁止共用程式碼與搬遷動詞——
  而是從這裡**刪除**。歷史留在 git，還原點是 tag `pre-transcript-removal-2026-09-16`。

  留下的東西，每一項有自己的理由：`cues.py` 與 `captions.py`（`stack` 與
  `fetch --write-subs` 在用）；`runs.py`（`brief` 與 `analyzed` 的版面，D-160 已經拆過）；
  `分析/` 底下使用者既有的逐字稿資料夾（那是使用者的檔案，`analyzed` 照樣列得出來）；
  `.gitignore` 裡的 `.asr-venv/`（400 MB 的 venv 還在磁碟上，拿掉忽略規則等於邀請它
  被 commit）；`.asr-venv` 與 `D:\Media\_models` 本身沒有刪，交給使用者。

  三件必須跟移除一起做、否則會壞在看不見的地方：
  1. 設定檔的 `asr` 欄位要**退役**，不是消失（P-91）。
  2. `agent-register` 要會清掉退役的延伸說明檔（P-92）。
  3. `tools/state-model` 封存為歷史快照、不重畫：它畫的正是這次移除之前的接縫，
     重畫只剩一側，那張圖已經沒有要回答的問題。

  **外部消費者，不在本輪範圍**：`<CLAUDE_HOME>/tools/post-brief` 的 `pb.py kit` 以子行程
  呼叫 `mfp transcript`。這一輪之後那一步會以 argparse 的 exit 2 大聲失敗，不會靜默。
  使用者裁定「其他再說」。

- **D-163 Q2 的「重試一次」落在一併存字幕，因為它指名的那句訊息已經不在了。**
  （2026-09-16）

  使用者對 `uat-release-2026-09-09.md` Q2 的裁決是「試一次，加一句告示」，對象是
  逐字稿的 `caption_list_unavailable`。那句話跟著 D-162 移除；但同一個不確定性留在
  `fetch --write-subs`：它讀的是同一份 `-J` payload，而 `_warn_no_captions` 在 YouTube
  回空的自動字幕清單時說 `no captions offered`——正是 D-155 禁止的「程式沒有判定的
  原因」。這條推翻 2026-09-09「不自動重試、訊息裡也不叫人再試」的裁決，推翻者是
  使用者本人。

  做法：`Manifest.captionsUnconfirmed`，只在 `SILENT_ON_REFUSAL_EXTRACTORS` 上、要了
  字幕、沒選到任何一軌、自動清單為空時成立；adapter 重讀**一次**並付
  `lookup:<platform>` 的額度，重讀本身失敗絕不讓 probe 失敗；兩次都空，就講「無法
  確定」而不是「沒有」。2026-09-09 那組量測（一次答案讀三遍，十次仍錯兩次；空讀成串
  出現）仍然成立，所以這裡**不宣稱**重試會修好它——是使用者判斷，多讀一次的時間成本
  換一個多一分機會的答案值得。

- **P-91 `extra="forbid"` 加上「驗證失敗就整份重建」，讓刪掉一個設定欄位等於洗掉
  使用者的全部設定。**（2026-09-16）

  `CamelModel` 禁止未知欄位，`load_config()` 在任何 `ValidationError` 時從
  `default_config()` 重建。兩件事單獨看都對：前者抓打錯的鍵，後者讓一份壞掉的檔案
  不會讓程式起不來。合起來，移除 `AppConfig.asr` 之後，每一份舊的 `config.json` 下次
  啟動都會驗證失敗，**輸出資料夾、品質、流量額度全部回到預設**，而且沒有任何訊息。

  修法是一組**明列的**退役鍵，在驗證之前丟掉，載入時不寫回檔案。不是泛用的「忽略
  未知鍵」——那會把 `extra="forbid"` 抓打錯鍵的保護一起拆掉。

  **通則：移除一個會被寫進磁碟的欄位，是一次資料遷移，不是刪一行型別。**

- **P-92 一個只會寫「現在這一組」的註冊器，永遠退不掉任何東西。**（2026-09-16）

  `agent.EXTENSIONS` 驅動寫入、刷新、移除三條路，三條都只迭代**當前**清單。一個
  延伸工具從清單拿掉之後，使用者 skills 目錄裡那份舊說明永遠不會被刷新、也不會被
  刪，而 `plan_install` 仍然回報 `unchanged`。本輪開始時實測：
  `<CLAUDE_HOME>/skills/media-fetch-pipeline/extensions/` 仍有 `transcript.md`
  （14,535 B）與 `translatedoc.md`。修法：明列 `RETIRED_EXTENSIONS`，安裝與移除都會
  清掉，不用萬用字元。這是 `plan_install` 裡「過期的契約比沒有契約更糟」那段註解
  寫過的同一個缺陷，只是換成刪除的方向。

- **P-93 一個「判定正確」的例外，在它帶得出任何東西之前就被丟出來，於是整則純文字
  貼文變成「沒東西可解說」。**（2026-09-22）

  **怎麼被發現的。** `pb.py kit` 對一則純文字 Threads 貼文（`DemoPostE05`，說明文字＋
  作者自己的一則續接回覆＋兩張 GitHub 預覽卡）回 exit 1：「nothing to explain: the
  probe of <url> produced no manifest」。P-88 讓 probe 對這種貼文說出**真話**
  `no_media_in_post`，但 `_try_chrome` 在建出 manifest **之前**就丟出例外；
  `probe_urls` 把它記成 failed、`manifest=None`，而 `brief` 對「沒有 manifest」只剩
  一句不帶原因的話——它的註解還寫著「probe 自己的錯誤已經以例外傳出來了」，那是錯的
  （`probe_urls` 不重拋）。這是 D-155 的形狀第六次：程式**判定**出來的原因被訊息藏掉。

  **修法：判定不變，讀到的東西跟著判定走。**
  1. `fetch`／`probe` 對這則貼文仍然是 `no_media_in_post`、exit 3——對下載而言
     「沒東西可抓」就是正確答案，agent 介面的 exit 表不用動。
  2. adapter 照樣把 manifest 建完（說明文字、作者續接串、連結，媒體清單為空），掛在
     `NoMediaInPost.text_manifest` 上再丟；`ProbeOutcome.text_manifest` 接住它，
     **不進** `to_row`，所以 `probe --json` 失敗列仍是 `manifest: null`。
  3. 只有 `brief` 用它：開 run、寫 `manifest.json`（純文字貼文的 manifest 就是抓到的
     全部）、寫 `_post.txt`、**不做任何傳輸**。`reusable_post` 對零項目的 manifest
     直接視為完整，否則每次呼叫都會重新 probe（INV-B7）。
  4. 沒有 text manifest 時，「nothing to explain」現在附上 probe 的 `errorCode` 與細節。

  **同一頁上量到的第二個缺陷：續接串的順序。** 那則續接回覆的 `taken_at` 與貼文
  **同一秒**，而 `author_chain` 用 `(taken_at, code)` 排序——回覆的 code 字典序在前，
  於是回覆變成第 1 段、貼文變成第 2 段。D-161 的 docstring 早寫著「如果出現同秒，
  `code` 是穩定的次鍵」，這一頁就是那個「如果」，而 code 的字典序跟時間無關。現在
  同秒時貼文本身優先，其餘以 `pk`（數字 media id，隨時間增加、解析度比一秒細）排，
  `code` 只當最後的穩定鍵。

  **連結。** Threads 的預覽卡 URL 是 `l.threads.com/?u=<編碼後的目標>&e=<追蹤 token>`，
  inline 的 link fragment 則已經是目標本身。`ManifestSource.links` 收作者貼文與其
  續接串（範圍同 `author_chain`，別人的回覆永遠不收）的連結，拆掉 shim、只留
  http(s)，依閱讀順序去重；`_post.txt` 多一個 `links` 區段。**刻意不放進
  `BriefUntrusted`**：`test_the_renderer_knows_every_untrusted_field`（P-74 那道閘）
  當場擋下——package 的欄位就是 INV-B6 要求 GUI 呈現的欄位，而這一輪不動 GUI。

  **Share link 沒有另外的缺陷。** `/share/DemoShrC05/` 由 Chrome 正常跟隨轉址，
  canonical 解析成 `DemoPostE05`；它跟直接網址失敗的原因是同一個。fixture 用 share
  link 擷取（`threads/DemoShrC05-1f7228`，零媒體、2 段、9/9 回覆），所以它同時是
  share link 的回歸案例。

  **對照（P-78）。** 新測試對修正前的 `src/` 跑：11 條紅（brief 6、adapter 4、
  real-fixture chain 1）；還原後全綠。只拿掉「同秒時貼文優先」那一條、真實頁面仍然
  綠——因為 `pk` 單獨就排對了——所以另加一條沒有 `pk` 的合成案例，它在只拿掉那一條
  時紅。

  **沒有解決、也不在本輪範圍：** PATH 上的 `mfp`（`<install-dir>\resources\
  sidecar\mfp.exe`，2026-09-04 的打包版，還帶著逐字稿動詞）早於 P-88，對同一則貼文
  回的是 `upstream_structure_change` exit 5。`pb.py` 沒設 `MFP_EXE` 時跑的就是它，
  所以這個修正要重新打包並安裝後，使用者端的 `pb.py kit` 才會看到。

- **P-94 平台自己回的「這則貼文無法顯示」頁，被讀成「頁面結構改變」。**（2026-09-23）

  **怎麼被發現的。** Z19 addendum 記了一條沒定案的觀察：打包版 2.0.0 對一則 Instagram
  貼文 `mfp probe` 回 exit 5，同日其他 IG／Threads 貼文正常。本輪用**一次** `mfp capture`
  重現（Chrome 載入一個頁面，不經 yt-dlp、不動 budget governor），之後所有分析都離線
  對那份原始頁面做。

  **量到的是什麼。** 633,728 bytes、HTTP 沒有登入牆（`looks_like_login_wall` false）、
  `<title>Instagram`、沒有 canonical、35 個 script payload 裡沒有任何
  `carousel_media`／`video_versions`／`image_versions2`。頁面自己說得很清楚：初始 route 是
  `polarisRouteConfig = {"pageID": "httpErrorPage"}`，`rootView.resource = PolarisErrorRoot.react`，
  `props = {page_type: "MEDIA", failure_reason: null, restricted_age: null}`，畫面文字
  「錯誤／Post無法顯示／此連結可能故障了，或是此個人檔案已經移除。」兩份既有 IG fixture
  在同一個欄位是 `pageID: "postPage"`（`PolarisLoggedOutDesktopWWWPostRoot`），三份 Threads
  capture 根本沒有 `polarisRouteConfig`——所以這個判準不會把正常頁誤判。

  **所以那不是結構改變，而是 D-155 的形狀第七次。** `extract_post_or_raise` 的第一列
  （「定位不到貼文節點」）同時收容了兩件事：payload 真的搬家了，以及平台根本沒給貼文。
  前者要修程式（exit 5 的意思），後者跟程式無關。

  **修法。** 新 `post_unavailable`，exit 3（與 `no_media_in_post`、`unsupported_url` 同類：
  這裡沒東西可抓，別重試、別換寫法）、HTTP 422、GUI recovery `remove`。判準讀 parse 出來
  的 route 欄位，不讀畫面句子（P-77：句子會被在地化）；而且**只在定位不到貼文時**才問，
  定位得到的頁面永遠不會被它改判（有測試守著）。訊息不講原因：頁面自己的 `failure_reason`
  是 null，刪除／不公開／地區限制在未登入視角下無法分辨（D-2），所以只說「平台不顯示這則
  貼文、原因未判定」。

  **redaction 要多一個可觀測量，否則這份 fixture 永遠進不了 git。** 錯誤頁沒有 item 也沒有
  post node，`preserved` 的兩個形狀檢查都是 `0 == 0`／`False == False`，於是被當成空頁拒收
  ——正是 P-88 那次「純文字頁從來沒有被提交過」的同一個洞，只是換一種頁。`RedactionReport`
  加 `error_page_before/after`（預設 False，並且是**比較**而不是存在），`capture` 的 meta 多
  `platformErrorPage` 與 `errorPageBeforeAfter`；`test_real_fixtures` 依 meta 把錯誤頁和貼文頁
  分成兩組，貼文頁的斷言（有 canonical、有媒體宣告）不會套到錯誤頁上。

  **對照（P-78）。** 新測試對修正前的 `src/` 跑：6 條紅，核心那條正是回報的症狀
  （`'upstream_structure_change' == 'post_unavailable'`）；兩條負對照——同一個 route 換成
  `postPage` 仍是 exit 5、已定位到的純文字貼文仍是 `no_media_in_post`——修正前後都綠。

  **沒有判定、也沒有宣稱的事：** 這頁為什麼出現（刪除／私人／地區）；Threads 有沒有對應的
  錯誤頁（三份 capture 都沒有 `polarisRouteConfig`，沒有樣本可量）；`failure_reason` 非 null
  時是什麼型別（沒見過，所以原樣帶著、不強轉）。
- **P-95 YouTube 空字幕清單是 YouTube 自己對那支影片的回答；「手寫清單沒掉」
  是把 `live_chat` 當成字幕軌數出來的。**（2026-09-23）

  **量法。** 一次讀取同時留下 yt-dlp 的 `-v` 與 `--write-pages` 原始 player
  response（Z17 說好的下一個儀器）。`DemoYtId003` 第一讀就空；接著同一分鐘用
  visionos／web／tv／web_safari／mweb／android_vr 各要一次：五個 `OK`＋
  `streamingData`、**全部沒有 `captions` 欄位**（android_vr 為 `UNPLAYABLE`），
  headless Chrome 載入的 `ytInitialPlayerResponse` 也沒有。對照 `DemoYtId001`
  同 IP、同分鐘：ASR 軌＋156 種翻譯語言都在。共 5 格 `lookup:youtube`。

  **排除了什麼。** mfp 的解析與 `--sub-lang orig`（空的是 payload 本身，不是篩選）；
  player client 選擇（所有 client 一致）；字幕 PO Token（yt-dlp 在 `-J` 下只以
  debug 印「subtitles require a PO Token」，`-v` 下沒有這行）；整個來源被限流或擋
  機器人（對照組同時正常）；probe 與讀取之間的時差（單次讀取就空）。
  **沒辦法判定的：** YouTube 為什麼對這支影片不給 renderer——它 09-09 有 158 軌。

  **對記錄的修正。** Z17／P-84 的「空讀時 `subtitles` 不變、1 軌手寫」那 1 軌是
  `live_chat`（這支是首播，聊天重播由 yt-dlp 另外附上），`captions.py:105` 自己早就
  寫著。手寫與自動字幕出自同一個 renderer，會一起消失；那段「兩份清單不會一起掉」
  的註解改寫，`SILENT_ON_REFUSAL_EXTRACTORS` 的「限流」線索標為被這次量測推翻。
  現存程式沒有任何訊息靠那個不對稱性下結論（`automaticAnswered` 已隨 D-162 移除），
  所以行為不變、不發版。

  **通則：數一個清單之前，先確認每個 key 是不是那個清單的成員**——同一個 repo 在
  另一處已經把 `live_chat` 排除，量測腳本卻數的是原始 key。

  **同日使用者裁定（2.0.2）：訊息改掉。** CLI 與佇列列原本都說「平台拒絕回答時也會
  這樣」，那是沒有任何觀測支持的原因，正是 D-155 自己禁止的事。現在兩處只講量到的
  事實：平台有時會對**確實有字幕**的影片回空清單。常數 `SILENT_ON_REFUSAL_EXTRACTORS`
  同步更名為 `UNTRUSTWORTHY_EMPTY_CAPTIONS_EXTRACTORS`（名字本身也在宣稱那個被推翻的
  原因）；判定邏輯、旗標、重讀行為都不變。回歸測試兩面都測（量到的事實在、拒絕的
  說法不在），對修正前的 `src/` 紅、修正後綠。

- **P-96 把共用 checkout 的 `.venv`／`node_modules` 用 junction 接進 worktree，
  拆 worktree 時會把共用那份刪空。**（2026-09-23）

  **怎麼發生的。** P-94 那一輪，共用 checkout `<WORKSPACE>/media-fetch-pipeline` 被另一個
  session 佔用在它自己的分支上，所以本輪改在 linked worktree 裡做。worktree 沒有 `.venv`
  也沒有 `node_modules`，而 `build-all` 兩者都要，於是三個資料夾都用
  `New-Item -ItemType Junction` 從共用樹接過去——打包、GUI 測試、安裝檔全都正常產出。

  收尾時 `git worktree remove --force` 遞迴刪掉 worktree 目錄；**Windows 的遞迴刪除走過
  directory junction 會刪掉「目標」的內容**，於是共用樹的 `.venv`、`gui\node_modules`、
  `electron\node_modules` 變成三個空資料夾。原本要先拆掉 junction 的 `Remove-Item` 在同一
  行指令裡就失敗了（NonInteractive、少了 `-Recurse`），而**沒有人檢查它的結果**，破壞性
  的那一步就在連結還在的情況下跑了。

  **為什麼安靜。** 受損的全是 gitignore 的路徑：`git status` 乾淨、追蹤檔案一個沒少、
  `main` 跟 origin 一致——沒有任何 git 指令會提起這件事。是下一個 `Test-Path` 才看見。

  **規則。** 不要把共用 checkout 的依賴資料夾 junction 進 worktree：要嘛在擁有它們的樹裡
  建置，要嘛讓 worktree 自己有一份（`py -3.12 -m venv .venv`＋`npm ci`）。真的非接不可時，
  用 `cmd /c rmdir "<link>"` 拆連結（絕不用遞迴刪除），並在 `git worktree remove` **之前**
  確認目標資料夾還有內容。**一個存在目的就是讓下一步安全的指令，要檢查它成功了沒有，
  不能假設。**

  **復原與驗證（同日）：** `py -3.12 -m venv .venv`＋`pip install -e ".[dev]"`、`gui`／
  `electron` 各一次 `npm ci`，然後 `scripts\test-all.ps1` 全綠（python、gui 490、
  electron 35）。機器層級的同一條教訓記在 `<CLAUDE_HOME>/ops/lessons.md` L-120。

- **P-97 Threads 的長文附件不在 `caption.text`：接續段只讀到「指令:」，被宣告的內容整段
  消失，而且沒有任何錯誤。**（2026-10-01）

  **症狀。** `DemoShrB04` 第 2 段在 `_post.txt` 裡只有 20 字、停在「指令:」；頁面上顯示的是
  一份 2,424 字的提示詞（藏在「閱讀全文」後面）。

  **原因。** Threads 允許在 caption 之外附一段長文，存在
  `text_post_app_info.snippet_attachment_info.text_fragments.fragments[].plaintext`。
  `_caption_text` 只讀 `caption.text`，而那個欄位本身完整無缺，所以沒有東西會顯示「少了」。
  之前三份 Threads fixture 的 70 個節點，這個欄位全部是 `null`，因此測試一直看不到這種情況（P-42 的形狀）。

  **同一個盲點在 redaction 又出現一次。** caption 的 fragment 旁邊一定有 `caption.text`，
  所以一直是「順便」被遮蔽；長文附件**只有** `plaintext`，而它不在 `REDACTED_KEYS` 裡：
  第一份含附件的 fixture 留下了 2,446 字中的 2,436 字。已加入 `plaintext`，並從 raw 重建 fixture。

  **修正。** 貼文與接續段的文字改成 caption、空一行、再接附件（`_caption_text`，
  `post_metadata` 共用同一個函式）。反向驗證 (negative control)：拿掉修正後，5 個新測試有 4 個失敗
  （第 2 段讀到的值是 `'指令:'`，不是 caption + 附件）。

  **仍未處理（修正前就存在的技術債）。** 所有 Threads fixture 的 `og:description`、`<title>` 和渲染後的
  DOM 文字，本來就保留了貼文原文；redaction 只處理 JSON 欄位。這是既有的政策缺口，不屬於這次修正的範圍。

- **D-164 X 的純文字貼文與作者串，走 yt-dlp 之後的瀏覽器那一階，而且只給 `brief`。**
  （2026-10-02，使用者裁定「實作 X 文字貼文提案」；提案 `docs/proposal-x-page-read-2026-10-01.md`，
  量測 `docs/spike-09-x-page-read.md`）

  **缺口。** X 只走 yt-dlp，而它只在貼文有影片時給 manifest；純文字貼文一律
  `no_media_in_post`。分類是對的，缺的是第二階：Instagram／Threads 有，X 沒有。

  **量測決定了做法。** mfp 自己的 Chrome（專用 profile、有視窗、沒登入）讀得到，HTTP 200，整串
  作者文都在頁面上；但頁面**沒有任何資料請求帶著串文**，所以提案的 B（讀頁面自己的資料回應）不存在，
  只剩 A（讀渲染後的 DOM）。DOM 沒有 `data-testid`，錨點只能是結構：`<article>`、
  `/<handle>/status/<id>`、第一個 `<div dir="auto">`、`data-engagement-action="reply"`。
  八則續文有八則在 DOM 裡被截斷，頁面自己的展開鈕原地展開（不換頁、不登入）——鈕的字是
  在地化的，所以用結構找它，不用文字（P-77）。

  **身分是 status id，不是位置**（P-88 的同一課）：焦點貼文是 id 等於網址那個，因為同一則
  會被渲染兩次。串 = 焦點之後、同帳號、頁面順序連續、id 遞增的那一段；作者後來回某個留言者的
  那則同帳號但不是續文，所以要連續。時間與間隔由 id 的 snowflake 算，不解析「9月30日」。

  **誰付費。** `FetchContext.read_post_text` 預設關，只有 `brief` 開：`fetch` 對這種貼文的答案
  不管頁面寫什麼都是 exit 3，多開一次瀏覽器與一格額度是白花。開了，就是 yt-dlp 的一格加一次
  頁面讀取，不多。影片貼文只走 yt-dlp，與今天逐位元相同。

  **誠實的邊界。** 串裡出現圖或影片海報時，**不**交出「只有文字」的 manifest（`images: []`
  對一則有圖的貼文是遺漏式的謊）；照舊回 `no_media_in_post`，訊息說頁面上有幾個這個版本不讀的
  圖片節點。HTTP 403/429 → `RateLimitedError`（由頁面內 `performance` 的 `responseStatus` 讀，不開
  Network 網域）；登入表單 → `LoginWallError`；找不到焦點貼文 → `UpstreamStructureChange`，訊息只
  說看到什麼（狀態碼、貼文數），並明說原因未判定（D-155）。展開後仍被截斷的，stderr 說出來。

  **未量測、照實標記：** S2（回覆串當焦點、引用推文、超長串）沒跑；X 真正的登入牆長什麼樣沒碰到，
  只認「密碼欄位／登入表單」；引用推文用「最常出現的 status id 是自己的」這個假設。`tests/` 裡
  的頁面是照量測結構**造**的，真實 X 頁面不進 git；`TestRealCapture` 在有 `_raw/x` 的機器上才會跑。

- **D-165 貼文解說的流程以引導式工具包的形式進這個 repo，工具包是自己的本體；公開版只在使用者指名時更新。**
  （2026-10-21，使用者裁定三句，依序：「使用健檢包那種引導式+必要工具的概念進行新版本呈現(使用既有repo)
  都公開吧」；「或是乾脆拆掉這個唯一事實，否則概念不完整，然後公開版除非我指定否則不再更新(但一樣轉移工具要保留)」）

  **形狀照健檢包。** `kits/post-brief/`：給人看的 `00_先讀我.md`、給 AI 照做的 `START-HERE.md`（每個要人決定的
  地方標 STOP）、技能 `SKILL.md`、必要工具 `pb.py`（新增 `check`：只定位 Python、`mfp`、選配語音工具，
  不重做 `mfp doctor`）、`回報表.md`、`kit.json`。

  **D-146 的方向不變，改的是發行位置。** 流程仍在 mfp 之外：`pb.py` 只呼叫 `mfp` 執行檔，`src/` 沒有任何
  東西 import 它，INV-P9 照舊成立。D-162 也不變：語音工具是另一個專案（speech-subtitle-lite），工具包只
  選配地找它，不收進來。這輪不動 exe 的內容（`skill/extensions/brief.md` 原樣），所以不需要重建（D-100）。

  **「拆掉唯一事實」的讀法。** 原本的流程本體在使用者自己的 `<CLAUDE_HOME>/tools/post-brief/`，帶著個人專案與
  出處；若工具包只是它的鏡像，工具包就得跟一份別人看不到的檔案綁在一起，概念不完整。所以工具包是自己的
  本體，不設跟 `~/.claude` 那份比對的漂移閘門；兩份從此各自演進。隔離點：若讀法錯了，只要在測試裡加回
  一條逐位元比對，不動工具包本身。

  **公開版凍結。** 公開鏡像只在使用者指名時重新產生並推送；私有 `main` 推了、閘門綠了、鏡像落後了，都
  不算指名。`publish-mirror.ps1` 保留，必要檔案清單加上工具包的 ASCII 檔名（這支腳本沒有 BOM，
  PS 5.1 用系統字碼頁讀它，CJK 字面值不會比對成功）。第一句的「都公開」因此只到「可以公開的形狀」為止；
  speech-subtitle-lite 的公開也等指名。

  **閘門。** `tests/unit/test_post_brief_kit.py`：檔案集合等於 `kit.json`、兩個版本號一致、工具包只呼叫這個
  build 有的 verb、任何檔案都沒有只有這台機器讀得懂的路徑或名字。最後一項有兩邊的對照：同一個掃描在
  使用者自己的那份 `SKILL.md` 上命中 9 處，在工具包上 0 處。

- **D-166 工具包隨發行版出貨：一個 AI 工具包 zip，裝的是安裝程式；Python 改成選配；解說規則只有一份。**
  （2026-10-21，使用者問「公開版的exe裝下來也能正常使用嗎…還是應該改成ZIP之類的，整個都變成引導性」，
  看過建議後裁定「直接私有版做到公開版都完成」）

  **缺口是量出來的。** v2.1.0 的 Release 只有 portable 與 setup 兩個 exe；拿 exe 的人看不到工具包，
  工具包又要 Python。GUI 的「貼文解說」頁能用（複製一段給 AI、貼回來存），但它、`brief.md`、
  工具包 `SKILL.md` 是三份解說規則。

  **zip 放 setup，不放 portable。** portable 每次啟動都解壓到暫存資料夾，沒有固定的 `mfp.exe`；
  安裝程式的「AI Agent 支援」頁本來就把 `resources\sidecar` 加進 PATH（`installer.nsh`）。安裝由人執行，
  AI 只在 START-HERE 的 STOP 請人去點。zip 根目錄 = 工具包檔案 + setup + `SHA256SUMS`，所以 START-HERE
  只有一份（第 0 步在 zip 裡才有東西驗）。產生器 `scripts/build_ai_kit.py`，build-all 的 3b 階段；
  同樣輸入產生同樣位元組，自己先過 `--check` 才交出 zip。

  **Python 選配。** 主流程是 AI 直接呼叫 `mfp analyzed` → `mfp brief` → `mfp brief-save`；`pb.py` 只在要聽
  影片語音時必要（語音工具本身也要 Python）。

  **一份規則。** GUI 那段文字與 `brief.md` 各加一句指向技能，不複製規則；GUI 有測試守住「沒有技能的詞彙」。

  **順手修掉的既有缺陷（不是這次造成的）。** `brief-save` 用 `sys.stdin.read()`，以系統字碼頁解碼：
  一般繁中 Windows 是 cp950，AI 從 Git Bash 或 Python 送進來的 UTF-8 會變亂碼；建置這台開了系統 UTF-8
  （65001），所以從來看不到。改成讀位元組、以 UTF-8 解（去 BOM，非 UTF-8 才退回字碼頁），並新增
  `--body-file`：PowerShell 5.1 的管線會先把中文換成 `?`，路徑參數沒有這個問題。`pb.py save` 同樣修。
  回歸測試在 cp950/cp1252 包裝下送 UTF-8 位元組，並附一條證明舊讀法確實會壞的對照。

  **未驗證、照實標記：** cp950 機器上的實際表現（這台是 65001，只能用包裝模擬）；乾淨電腦上從 zip 開始
  的整段安裝；START-HERE 第 0 步的 PowerShell 指令在 PS 5.1 實跑過，但同樣是在 65001 上。

- **D-167 影片的畫面用 `mfp sheet` 讀：一張有編號的縮圖表，格子依剪接與說話密度分配，取段內最清楚的一幀。**
  （2026-10-29，使用者裁定「兩者找優點合併寫成固定流程」）

  **缺口是查出來的。** 翻過去分析影片的 session 紀錄，每一次都是當場手寫 ffmpeg 的 `fps=…,scale=…,tile=…`：
  每 60 秒一格、每 4 秒一格、每秒一格各種都有，有時燒時間戳、有時沒有；沒有任何文件記下這一步，所以每次重來，
  下一個 session 也比不出差別。對照的外部做法是 SAOS-3624/dsh-video-storyboard（MIT，只借想法、自己重寫）。

  **借了什麼。** HSV 三通道差找剪接（同亮度換色也抓得到），門檻依「約 1.5 秒一個候選」的速率反推、下限 12；
  最小間隔取 min(1.2 s, 中位鏡頭長 × 0.9)；剪接率與每秒字數疊成密度曲線、在積分上等分、邊界吸附 30% 內的剪接點；
  段內三個候選比 Laplacian 方差；格號燒進畫面；底部響度條與畫面同一條時間軸；台詞依時間重疊掛到格子、每格封頂
  並停在句尾、清單過預算就在格子邊界停下並寫出續讀指令；長且幾乎沒字的字幕段當成辨識雜訊丟掉並計數。
  **我們原有、保留的：** 每格寫時間範圍、`--from/--to` 局部放大、燒錄字幕仍交給 `mfp stack`。

  **跟 dsh 不同、刻意的。** 兩個密度訊號各自除以自己的平均後再封頂（剪接 +3、台詞 +1）：不封頂時，16 秒片裡兩句台詞
  的權重是其他地方的 5 倍，把七個等距剪接點上的格子邊界全拉歪（合成片實測）。一張圖的長寬都不超過 1568 px，
  因為直式影片只按寬度算會出 2138 px 高的圖，視覺輸入會整張縮小。預設每 10 秒至少一格、每 160 秒一張圖：
  20 秒時，一支 177 秒的投影片型說明片只剩 13 格。剪接點落在格子邊界時不算該格「有剪接」。

  **範圍刻意縮小（可再放寬）。** 只吃本機檔案（URL 先用 `brief --with-video`）；只讀現成字幕檔，不做語音辨識；
  沒有新增 agent-guide 延伸（說明寫在 `brief.md`），因此 GUI 首次啟動的導覽掃描不受影響。D-88 不變：
  每個數字都是對位元組的量測，格子代表什麼由讀者判斷。

  **驗證到哪裡。** 單元測試（純函式＋固定種子的隨機掃描，證據層級 0；venv 沒有 Hypothesis）；合成片端到端：
  已知 7 個剪接點抓到 7 個（正例）、靜止片 0 個（反例）。真片：177 秒直式說明片 10 秒跑完、18 格；
  1068 秒的 B 站片 62 秒、7 張圖 112 格、丟掉 1 句疑似音樂段的假台詞。**未驗證：** 讀圖的人（模型或使用者）
  用這張表答題是否真的比固定間隔好，只有並排比較，沒有盲測。

- **D-168 yt-dlp 讀不到 B 站頁面資料時，改讀 B 站官方 API（同 yt-dlp PR #17898 的做法），只在那一句錯誤時才走。**
  使用者 2026-10-29：「先照那個做法改一下，我會用到，要等太久了」。上游修補 PR #17898 當天仍未合併、2026.10.26 穩定版沒有修
  （`docs/probe-bilibili-initial-state-2026-10-28.md`）。

  **怎麼做。** `src/mfp/adapters/bilibili_api.py`：nav 取 WBI 金鑰 → `wbi/view/detail`（簽章）取 `View`/`Tags` →
  `wbi/playurl`（`fnval=4048`、`try_look=1`）取 DASH 影音，組成一份**跟 `yt-dlp --dump-json` 同形狀**的資料交給
  `manifest_from_dump`，所以分類、容器配對、音軌選擇、彈幕都走原本那套，這裡不決定畫質。格式帶固定的
  `Referer: https://www.bilibili.com/`（D-73 白名單內）；傳輸照舊每段帶 Range，所以 CDN 的 567 不影響。
  觸發條件只有 yt-dlp 的 ERROR 行含 `Unable to extract initial state` 且平台是 bilibili，因此上游修好的那天它自然不再執行；
  它是同平台的第二次探測，另取一個額度（D-34）。

  **不做的。** 不登入、不帶 cookie（D-2），也不嘗試繞過風控：未登入的畫質上限就是 B 站給匿名訪客的（2026-10-29 實測 480p，
  與 yt-dlp 未登入時相同）。番劇、節慶頁、互動影片不處理；分 P 只讀網址的 `?p=`，沒有就讀第 1 P。

  **錯誤分類（D-155）。** API 的失敗寫成 yt-dlp 的 stderr 格式接在原 stderr 後面，交給同一個 `classify_failure`：
  `-352`（風控）與 `-412` 記成 412 → `rate_limited`（等一下再試），連線錯誤 → `unreachable`，其他代碼維持殘差
  `upstream_structure_change`，訊息帶 API 原始代碼與文字。

  **驗證到哪裡。** 單元測試 20 個（證據層級 0）：WBI 簽章對上公開的範例向量（外部已知正確值）、網址解析、
  同形狀資料、分 P、只有那一句錯誤才觸發（412 與其他平台都不觸發）、各 API 代碼的分類。
  真實 API（2026-10-29，同一個台灣 IP，約 15 分鐘內 11 次讀取）：3 次成功（三支探測影片各一次，480p/360p ×
  avc/hevc/av1＋三條 AAC），8 次被回 `-352`；經 mfp 走的 3 次都被拒，mfp 都正確報成 `rate_limited` 並進入 5 分鐘冷卻。
  曾懷疑是「緊接在 yt-dlp 自己那次 view/detail 之後」才被拒，但間隔 10 秒仍拒、後來單獨跑也拒，所以判斷是 IP 層級的
  風控對測試量的反應，不是時序問題，沒有據此改流程。**未驗證：** 經 mfp 的端到端下載（風控期間做不到）；
  正常使用頻率下的成功率。上游 PR 用的是同一組請求，風控對它一樣有效（yt-dlp 對 -352 也是說「稍後再試」）。

- **P-98 Threads 自己的「此內容並未開放所有人查看」頁，被讀成「頁面結構改變」。**（2026-11-18）
  P-94 補了 Instagram 的錯誤頁，當時記下「Threads 有沒有對應的錯誤頁，沒有樣本可量」；這是那個樣本。

  **量到的是什麼。** 一則有圖、有動圖的 Threads 貼文，`mfp brief` exit 5。一次 `mfp capture`：421,140 bytes、
  沒有登入牆、canonical 是 `https://www.threads.com/@/post/<code>`（作者名是空的）、沒有 `thread_items`、
  沒有任何 `candidates`。初始 route 的 `rootView.resource.__dr == "BarcelonaGeoBlockedErrorRoot.react"`，
  `props = {title: 「此內容並未開放所有人查看」, description: 「特定受眾無法查看此內容。」, geoBlockRuleType: null,
  mediaPk: …}`。同一時間重新擷取既有的 `DemoShrA03`（正對照）：route 是 `BarcelonaPermalinkMobilePostColumnPage.react`，
  `thread_items` 照常在，所以不是 Threads 全面改版。已登入的瀏覽器看得到同一則貼文。

  **修法。** `platform_error_page` 多認一種：route 的 resource 名稱符合 `^Barcelona\w*ErrorRoot\.react$`
  → `post_unavailable`（exit 3），跟 P-94 同一條路，只在定位不到貼文時才問。判準讀 resource 名稱，不讀畫面句子（P-77）。
  訊息不講原因：resource 名稱寫 GeoBlocked，畫面句子卻講「特定受眾」，`geoBlockRuleType` 是 null，所以只說
  「平台不顯示給未登入的讀者、原因未判定」，並附上原始的 rule type。錯誤訊息裡原本寫死的 "Instagram answered"
  改成 "the platform answered"。

  **對照。** 對修正前的 `src/` 跑：2 條紅（核心那條 `'upstream_structure_change' == 'post_unavailable'`）；
  負對照（同一個 route 換成貼文頁的 resource 名稱）修正前後都維持 exit 5。新判準對手上全部 12 份真實頁面
  （`_raw/` 8 份＋committed 8 份重疊、加上這次 2 份擷取）只對受限頁與既有 IG 錯誤頁回非 None。
  原始受限頁是別人的貼文，不提交；測試用的是只保留判準欄位的合成 route。

  **沒有判定的事：** 受限的是地區、帳號類型還是作者設的受眾；登入後能不能看（D-2：本工具永不登入，所以這類貼文
  mfp 永遠讀不到，exit 3 就是正確答案）。

- **D-169 `mfp analyzed --cases`：重做之前也查本機案例庫（`<庫>/*/case.json`），貼文網址和貼文提到的 repo／模型／文件網址都查。**
  來源：`<WORKSPACE>/one-off-surveys\link-batch_20261207\提案單_連結分析規範_20261207.md` §1 缺口 4、§2「先查舊紀錄」；
  使用者 2026-12-07 裁定「mfp先做」。實例：link-batch 的 C8 把 sprite-stacking repo 又分析了一次，它早就是
  look-mode-lab 的案例 K02（`source_url` 是 GitHub 網址），而 `analyzed` 只認貼文網址、只看 mfp 自己的 run。

  **使用者裁定（2026-12-07，四題都選建議）。** 案例庫清單放設定檔 `caseLibraries`，另有可重複的 `--case-root` 臨時覆寫；
  預設空白（本機路徑不當程式預設，公開版乾淨）；`--json` 只有開了選項才改成物件 `{"runs","cases","libraries"}`，
  沒開時維持原本的 list（post-brief kit 的 `pb.py` 直接當 list 讀）；比對範圍是 case.json 任何字串欄位裡的網址，回報命中的欄位路徑。

  **怎麼做。** `src/mfp/caselib.py`：`url_key` 把網址化成比對用的 key，`scan` 逐庫讀一層 `*/case.json`。
  命中只回指標（庫、case id、檔案、欄位、命中的網址），不回標題、notes、tags（R2／`INV-P6` 同樣適用）。
  沒設定任何庫、或沒有任何網址可查時拒絕（exit 2），不回報一個沒查過的「沒有」；庫不存在或 case.json 壞掉
  會列在 `libraries[]`（`exists`、`caseFiles`、`unreadable`），因為「沒有命中」和「問不到」是兩個答案。
  分層（`tests/unit/test_layering.py`）把 `caselib` 歸 CORE，理由同 `index`：它是 `analyzed` 答案的另一半、只回指標、
  不問判斷模型、只 import `inputs`，也不是有選單入口的工具（模型決定）。說明寫在 `skill/extensions/brief.md`，
  不寫進核心 `skill/SKILL.md`（它有 250 行上限，`test_the_core_contract_stays_short_enough_to_always_read`）。

  **正規化的範圍（模型決定，依任務要求列出）。** 視為同一個網址：http/https；主機大小寫、開頭的 `www.`／`m.`、port；
  結尾 `/`；錨點 `#…`；第一個空白之後的文字；`inputs` 同一份追蹤參數表（`igsh`、`si`、`utm_*`…），其餘參數不計順序保留；
  mfp 認得的平台貼文經 `inputs.identify` 化成 `post:<平台>:<id>`（`/reel/` 與 `/p/`、`youtu.be` 與 `watch?v=`、
  `twitter.com` 與 `x.com`）；GitHub／GitLab／Hugging Face 化成 repo 本身（去 `.git`、`/tree/…`、`/blob/…`），
  GitHub 的 owner/repo 不分大小寫。**刻意不統一：** SPA 的路由片段（`#/portal/signup`，實測 web-design-case-library
  C01 與 C04 是同站兩個不同頁，丟掉片段會誤合併）；Threads `/share/` 與它轉址後的網址、短網址（要連網才知道，本模組不連網）；
  GitHub repo 以外的路徑大小寫。

  **驗證到哪裡。** `tests/unit/test_caselib.py` 44 個（證據層級 0／1：例子＋列舉的變體表；專案 venv 沒裝 Hypothesis，
  所以沒有層級 2）。known-true：K02 欄位的凍結副本，`.git` 結尾的 repo 網址命中 `[('K02', '.source_url')]`；
  known-false：無關網址 0 命中且確認兩個 case 都讀了。positive control：把 `scan` 的比對拿掉（mutant），known-true 的
  斷言值從 `[('K02', '.source_url')]` 變成 `[]`，44 個中 7 個紅；常駐的對照 `test_the_variant_table_needs_the_normaliser`
  同一次執行比較「有／沒有正規化」的命中數 `(1, 0)`。真實四個庫（motion-video-lab 76、look-mode-lab 18、
  science-explainer-lab 14、web-design-case-library 15，共 123 個 case）自我一致：每個 case 拿自己的 `source_url` 查，
  117 個以網址開頭的全部命中自己（第一版漏了 look-mode-lab K10，它的 `source_url` 後面黏著說明文字，加了「第一個空白之後不算」
  才命中；第一版也把 web-design-case-library C01／C04 誤合併，加了 SPA 路由片段規則才分開）；另找到 3 組真的跨庫重複（look-mode-lab K11＝motion-video-lab C70、
  motion-video-lab C41＝science-explainer-lab C11、C50＝C12）。
  **未驗證：** GUI 沒有這個選項，也不顯示 `caseLibraries`。

  **部署（2026-12-07，同日）。** `build-all.ps1` 在 main `f633270` 4/4 OK（這是作者自己重建的安裝檔，不是 Release 附的 2.2.0 檔案）；使用者自己用 setup `/S /D=` 裝進
  `<install-dir>`，已安裝的 `mfp.exe` 雜湊等於 `release\sidecar\mfp.exe`。舊安裝備份在
  `<install-dir>.bak-20261207-before-2.2.0-f633270`。使用者的 config 已加 `caseLibraries`（四個庫），
  已安裝版只下 `--cases` 時：K02 命中、無關網址 0／123、四庫皆讀到、讀完 config 雜湊不變。
  **順序陷阱（P-91 的同一形狀）：** 舊版 `AppConfig` 是 `extra="forbid"`，遇到不認得的欄位會把整份設定重設成出廠值。
  所以新增設定欄位時，要先裝好認得它的版本，再寫進使用者的 config；順序反過來，只要有東西跑到舊版的 `mfp`
  （PATH 上的那個、`pb.py kit`），就會把新欄位連同其他設定一起洗掉。

- **P-99 NO_PROXY 裡的 `[::1]` 讓 httpx 建不出任何 client；mfp 的三個 client 都改由 `download.new_http_client` 建，原因量到才報 `proxy_env_invalid`（exit 6）。**
  來源：PatentsGrabber 在 Ubuntu 24.04 外部冷跑的 B-1（2026-12-11），同一個上游問題 encode/httpx#2659。本機 httpx 0.28.1 重現：
  `NO_PROXY='localhost,[::1]'` 下 `download.build_client()` 丟 `InvalidURL: Invalid port: ':1]'`，訊息沒提到 NO_PROXY 也沒提到是哪一項。
  `mfp doctor`、`mfp sheet --help`、YouTube `fetch --dry-run` 不建 httpx client，所以沒崩；會崩的是 Instagram adapter、
  `download.transfer_all`、`toolchain._Fetcher`（自動安裝工具）和 Bilibili API 後備。
  **判定方式：** `InvalidURL` 之後才逐項用 httpx 自己的鍵寫法（`all://*<host>`，帶 scheme 的照原樣）問 `httpx.URL`，有項目讀不懂
  才說是 NO_PROXY，並把那幾項放進 `context["entries"]`；沒有就原樣丟出（D-155：不報程式沒判定的原因）。
  exit 6、HTTP 500，跟 `chrome_default_profile` 同類：機器的設定要先改，原樣重試一樣失敗。GUI 的 recovery 是 `none` 加提示，
  不是 `doctor`：doctor 不看 NO_PROXY，送使用者去那裡只會看到一片綠。
  **驗證：** `tests/unit/test_proxy_env.py` 8 個，舊碼 5 紅 3 綠（兩個綠的是 httpx 前提對照和合法 NO_PROXY 對照）、新碼 8 綠；
  全套 2386 passed、9 skipped（多出的 4 個 skip 是 worktree 裡沒有被 gitignore 的 `_raw` 擷取）；`gui npm run check` 491 passed。
  **沒做：** 沒在 Linux 上跑真的 fetch；上游修好（PR #3741）後這段仍無害，那時 `test_httpx_itself_still_refuses_the_entry` 會紅，提醒回來看。

- **P-99 更正（2026-12-11，同日）：判斷 NO_PROXY 是不是原因，改問 httpx 自己，不再抄它的鍵寫法；`cdp.http_get` 也改走 `new_http_client`。**
  發版前的獨立審查找到兩個洞，都已重現：(1) 第一版自己拼 `all://*<項目>` 再問 `httpx.URL`，但 httpx 對 IPv4、IPv6、localhost
  各有分支，裸的 `::1` 在 httpx 是合法的 `all://[::1]`，第一版卻拼成 `all://*::1` 判為讀不懂；於是 `NO_PROXY='localhost,::1'`
  加上一個壞掉的 `HTTP_PROXY='http://proxy:abc'` 時，錯誤訊息怪到無害的 `::1`，真正的原因被藏起來——正是 D-155 不准的事。
  現在用 `httpx._utils.get_environment_proxies()` 產生跟 `Client` 一模一樣的鍵（含 urllib 小寫優先），只看值為 `None`（來自 NO_PROXY）
  的鍵，用 `URLPattern`（`Client` 裡真正丟錯的那個）判斷；這兩個是 httpx 的私有名稱，哪天搬家就回空清單、原樣丟出 `InvalidURL`。
  (2) `adapters/instagram/cdp.py` 的 `http_get` 用 `httpx.get`，自己建一個用完即丟的 client，既沒經過 `new_http_client`，
  `InvalidURL` 也不是 `HTTPError`，所以 P-99 第一版說「每個 client 都在這裡建」不成立。
  另：審查舉的 `fd00::/8` 不是誤判——httpx 自己的鍵 `all://[fd00::/8]` 一樣讀不懂，所以指名它是對的，放在「必須指名」那一側。
  **驗證：** `test_proxy_env.py` 15 個；拿 `44ff309` 跑同一份測試 4 紅 11 綠（`::1` 誤判、兩個「旁邊有壞 proxy 仍要指名」、cdp），新碼 15 綠。
  **第二輪審查補正（同日）：** (a) 旁邊同時有壞掉的 `HTTP_PROXY` 時，訊息原本把 proxy 的錯誤字串當成 NO_PROXY 的說明；現在
  `_unparsable_proxy_env()` 另外列出讀不懂的代理變數名（`ProxyEnvInvalid.context['proxies']`），只在它真的壞時才提，NO_PROXY 那段不再夾 `{exc}`。
  (b) 指名的項目照使用者打的寫法顯示（打 `[::1]` 就顯示 `[::1]`）。(c) `test_capture` 的 cdp 測試釘住 `timeout=HTTP_TIMEOUT_S`。
  **驗證：** `test_proxy_env.py` 17 個全綠；全套 2394 passed, 9 skipped。
  **第三輪審查補正（同日）：** 上一行的「17 個」數錯，`pytest --co` 收到的是 16 個。(a) 變數名照使用者實際設的寫法指名：
  urllib 先讀小寫，Linux 容器常設 `http_proxy`，訊息卻叫人去改 `HTTP_PROXY`——改了不存在或不作數的那個，錯照樣在
  （`_env_name`；Windows 的環境變數不分大小寫，照慣例顯示大寫）。NO_PROXY 那段同理。(b) 探測整段包在 `except Exception`：
  兩個 httpx 私有名稱若改了形狀而不是搬家，原本會在 `except InvalidURL` 裡丟出不相干的 traceback，現在回空清單、原樣丟出 `InvalidURL`。
  (c) 補 `HTTPS_PROXY`、`ALL_PROXY` 壞掉時各自被指名的測試。未處理：`new_http_client(base_url=壞網址)` 在 NO_PROXY 也壞時會被
  算成 NO_PROXY 的錯——目前沒有任何呼叫端傳 `base_url` 或 `trust_env`，記在這裡，有人加的時候要處理。
  名稱查法走模組層的 `_environ` / `_ENV_CASE_INSENSITIVE`，測試只換這兩個，不去改共用的 `os.name`（會連帶改到 pathlib、ssl）；
  大小寫混寫的 `Http_Proxy` urllib 也認，照它的寫法指名。
  **驗證：** `test_proxy_env.py` 26 個；拿 `5d189c8` 跑同一份 8 紅 18 綠，新碼 26 綠（單獨跑 `-k test_the_spelling` 也綠）；全套見 commit。

- **P-100 B 站同一個音軌在兩個鏡像上各有一份，其中一份中間有洞；重試同一個連結永遠過不去，而且失敗被當成成功回報。**
  來源：2026-12-01 解說 BV1DemoY6eG3 時音軌停在剛好 3 MiB，兩次都一樣，`pb.py kit` 卻以 0 結束。
  **量到的原因（2026-12-22）：** 播放資訊每次隨機給一個鏡像，`upos-sz-mirrorcosov.bilivideo.com` 或
  `upos-hz-mirrorakam.akamaized.net`。這條音軌（22,156,850 B）在 Akamai 那份，伺服器每次都在第 3,181,951 個位元組關掉連線；
  4,194,304 以後、10,485,760 以後和最後 100 個位元組都讀得到。所以是那份檔案有洞，不是大小、速率、標頭或分段方式的限制
  （同一個鏡像的另一個 29,909,180 B 檔案完整下載）。看到的 3,145,728 是因為 `.part` 只寫整塊的 256 KiB。
  **修法：** `Variant.backup_urls` 帶著同一份內容的其他鏡像，`transfer_stream` 在第一個連結斷滿三次後，接著 `.part` 往下一個鏡像續傳；
  對方若回報不同的總長度就拒絕接續（會把兩個檔案拼在一起）。來源：官方 API 路徑用 `backupUrl`；yt-dlp 只輸出 `baseUrl`
  （2026-12-22 的 master 也是），所以由網址推出：Akamai 的簽名連結換成 cosov 主機回 206、總長相同；反過來回 403，所以不推。
  不重新 probe：那會多花一次平台請求，而且拿到哪個鏡像是隨機的。
  **對照：** `TestAMirrorWithAHole` 的第一個測試就是沒有第二個鏡像時的原樣故障（同一個位元組停三次）。真站：Akamai 斷三次、停在
  3,145,728／22,156,850，換到 cosov 後 1.9 秒完成，ffmpeg 解碼無錯。
  **審查抓到的（合併前，獨立審查）：** 續傳時對方若從 0 開始回，舊寫法直接離開迴圈，那時還沒讀過總長度，尺寸檢查沒有東西可比，
  3,000／10,240 位元組的半個檔案就被改成正式檔名、回報 `ok`。這個漏洞原本就在，跨鏡像續傳讓它更容易發生。現在當場拒絕並丟掉 `.part`。
  另外，換鏡像或重試之前會先問一次「使用者按停止了沒」。
  **沒涵蓋：** 洞若在 cosov 那份，經 yt-dlp 的路徑沒有備用連結。備用連結的路徑若和原連結不同，會從頭下載而不續傳，
  但總長度仍要和前一個來源說的一樣。

- **D-170 抓取有缺就不是成功：要抓的東西少一項，`mfp brief` 與 `pb.py kit` 都以非 0 結束，並說出是哪一種失敗。**
  P-100 能藏三週，是因為三層各漏一次：`partition_items` 丟掉 `error_code`／`error_detail`，每種原因都變成同一個字 `transfer_failed`；
  `_emit_brief` 只要有一項到手就回 0；`pb.py` 在 stdout 有內容時不看 mfp 的結束碼。
  現在：`BriefSkipped` 帶 `errorCode` 和 `detail`；結束碼照 `fetch_exit_code` 的規則（同一種原因用它的碼，混合用 1）；stderr 每項一行；
  套件照樣印出來，到手的東西不會因為結束碼而遺失。`video_not_fetched`（沒有要求抓影片）仍是 0，不然會把人引去重試。
  新增錯誤碼 `transfer_interrupted`（exit 1、HTTP 502）：斷線和被拒絕（4xx）的下一步不同，前者重新分析會拿到新連結。
  貼文本身讀不到時也一樣：以前 `mfp brief` 一律回 1，文件寫的「4 或 7 要停手」從來不會出現；現在用那個失敗自己的碼。
  工具包 1.3.0：kit 物件多 `exitCode`（`schemaVersion` 4）；遇到比這版舊、少一項卻回 0 的 mfp，工具包自己看 `skipped[]` 改回 1。
  **範圍：** 「一項」指清單上的項目。X 讀頁面時看得到、但沒進清單的東西（沒載入的圖、續文裡的影片）只寫在 `degradedReason`，結束碼仍是 0（P-101 (d)）。

- **P-101 X 的圖片貼文被答成「沒有東西可以下載」；而且頁面改版後，作者的顯示名稱被當成貼文內文，沒有任何東西報錯。**
  (a) yt-dlp 對沒有影片的 X 貼文回「找不到影片」，這是關於影片的陳述，被當成關於貼文的陳述。圖片就在瀏覽器那一層已經打開的頁面上：
  `<img width height>` 後面跟著 `/<帳號>/status/<id>/photo/<n>` 連結。現在 `XAdapter` 從那裡取圖，`fetch` 和 `probe` 也會開頁面
  （沒讀過頁面就說「沒有東西可下載」是猜的），代價是多一次瀏覽器啟動和一個配額。
  **是誰的圖由連結決定**（P-88）：引用貼文的圖連到別人的 id，只計數不取；沒有連結的圖也只計數。頁面上有而沒交出去的，寫進 `degradedReason`。
  尺寸用頁面給的原尺寸計算（large 2048／medium 1200／900x900／small 680 的外框，不放大），兩張不同比例的圖逐一下載比對過。
  (b) 十月量的錨點是「第一個 `<div dir="auto">`」。現在顯示名稱自己就包在一個這樣的 div 裡、放在個人頁連結內，排在內文前面，
  所以每一篇讀到的「內文」都是作者的名字。改成「第一個不在任何連結裡的」。測試當時全綠，因為測試頁是照十月的結構做的：
  結構錨點會過期，能發現的只有真頁面，所以加了一個用未提交的真實頁面比對「內文不等於作者名」的測試。另外，一篇貼文讀起來既沒字也沒媒體，
  現在是 `upstream_structure_change`，不再變成空的內文。回覆數的標記屬性也不見了，改認 `dir="ltr"`。
  (c) 沒有影片但附連結的貼文，yt-dlp 會改去抓**那個連結**，失敗時說的是別的網站的事（實測：一張圖加一個部落格連結，回 `Unsupported URL`，
  被報成 X 的頁面結構改變）。`failed_outside_the_x_post` 看 yt-dlp 的錯誤來源標記和它印出的 id；錯的不是這一則（別的網站，或 X 上的另一則、文章、Space），
  就回頭讀貼文本身。
  (d) 旁邊有讀不到的媒體時（續文裡的影片、沒載入的圖），文字照樣交出去，缺什麼寫在 `degradedReason`；只有一個字都沒有的貼文才回
  `no_media_in_post`。重用已存的結果時，這個註記以前會不見，現在會帶著，桌面版也會顯示。
  (e) 2026-12-22 以前存下的 X 純文字結果不再重用：那個讀取器可能把作者名存成內文，而檔案裡看不出來。新的讀取器會寫 `attempts`，
  沒有這個欄位的就重讀一次。
  **沒涵蓋：** 影片和圖片混在一篇時 yt-dlp 只回影片，頁面不會打開；連結本身抓得到影片時，回來的是連結那邊的影片而不是這則貼文（讀 yt-dlp 原始碼得知，
  未實測）；引用貼文的頁面結構未量過，沒有自己文字的引用貼文可能讀到被引用者的文字；PNG、WebP 原圖未量過。

- **P-102 X 貼文的影片不一定是那則貼文的，而且存下的長文只有前 280 字左右；兩者都回報成功。**
  yt-dlp 對 X 貼文回的是「從這則貼文找得到的影片」：自己的、被引用那則的，都沒有就改抓第一個連結那頁的。前兩種在輸出裡長得一樣
  （來源網站、貼文編號都是原貼文的），第三種連作者、內文、日期都換成別的網頁的。mfp 又只讀第一筆，所以多支影片只拿得到一支。
  還有第四種（審查提出、實測證實）：貼文直接沿用別則貼文的影片，X 把它列在這則的媒體裡，另外用 `source_status_id_str` 記原本那則。
  **量到的（2026-12-22）：** 三種情形各有公開貼文重現，見 `docs/提案單_X貼文認錯影片_20261222.md`。
  **判斷依據：** yt-dlp 為了回答，本來就向 X 要過這則貼文的資料，裡面把自己的媒體、引用的貼文、附的連結分開列。`--write-pages` 讓同一趟把它存下來，
  不多花請求、不開瀏覽器（`x_response.py`）。影片的 `id` 就是媒體清單裡的 `id_str`；廣告影片不在清單裡，編號在 `card` 裡面，
  舊式廣告卡（`promo_video_convo` 等，量過兩則）則是拿貼文編號當影片編號，也算貼文自己的。這只在讀得到 X 的資料時成立：被限流時 yt-dlp 改問另一個介面，會把引用貼文的媒體混進來，也用貼文編號充數。
  **同一份資料順便給出：** 和影片混放的圖片（P-101 沒涵蓋的那一項）；長文的全文在 `note_tweet`，`full_text` 停在 280 字左右而且沒有任何標記說它被截過。
  使用者存檔的 10 筆 X 紀錄裡有 4 筆因此只存了開頭（最嚴重的一筆 308／2,894 字）。
  **會踩到的地方：** 存下的檔名含訪客權杖和本機的網路位址，所以每趟用自己的暫存資料夾，結束就刪；檔名長到加上資料夾會超過 Windows 的 260 字上限，
  讀和刪都要用 `\\?\` 開頭的路徑，不然檔案在卻打不開，也刪不掉，而且 `rmtree(ignore_errors=True)` 不會說。
  連結那頁的內容也會存進同一個資料夾，而那頁寫什麼由對方決定，所以只認檔名標明來自 X、問的是這則貼文的那一份。
  檔名也不是證明（yt-dlp 用網址最後一段開頭，網站可以自己取），所以同時有兩份都自稱是答案時，兩份都不用，當成沒核對。
  剩下的縫：X 拒絕回答、又剛好連到這樣一個網站時，那一份假的會被採用；能造成的是內文和作者名稱寫錯，影片仍標「連結」。
  X 的這份資料不是公開承諾的格式：讀不到或形狀變了，就照原來的方式交出影片，並註明「沒有核對影片是誰的」（D-155）。
  圖片也列進來之後，`mfp stack` 會把 JPEG 也數成影片（ffprobe 把 JPEG 讀成一格影片），改成只看清單上標為影片的項目。
  **沒涵蓋：** 轉貼（repost）的形狀沒量過，一律當成沒核對。連結指向另一則 X 貼文、沿用**別人**影片的貼文，都只用合成資料測過
  （唯一的真實樣本是同一個帳號沿用自己的舊影片，那種不標）。廣告卡裡的圖片不取也不提：量到的三張都是應用程式圖示。
  下載佇列的列不顯示 `degradedReason`，所以「沒有核對」在那裡看不到。

- **D-171 不是這則貼文自己的影片照樣下載，並標明出處（使用者 2026-12-22：「開工，但照樣下載並標出處」）。**
  提案原本建議不下載、只列網址。使用者要的是「從這則貼文拿得到的影片」，錯的是記在誰名下，不是下載本身。
  所以 `MediaItem` 多一個 `origin`（`quoted`／`linked`／`reused`、網址、作者），`null` 就是貼文自己的；檔案和資料夾仍用貼文命名，
  因此每一個會顯示檔案的地方都要帶著它：`fetch` 的列、`_info.txt`、`brief` 的三種清單、佇列的 `origins`、桌面版兩處、工具包的 `read.videos[]`。
  貼文自己有影片時，被引用那則的影片只寫進 `degradedReason`，不另外抓：那則貼文的內容已經齊了，多抓等於替使用者加東西。
  連結那頁若是播放清單只取第一支（D-2）。
  **X 的 `source.id` 改成貼文編號**（以前是影片編號）：檔名因此改變，而 `brief` 用它比對網址裡的編號，所以以前 X 影片貼文從來不會重用已存的結果，現在會（D-164）。
  **舊版程式讀不了新版寫的檔案**：模型遇到不認得的欄位就拒收（`extra="forbid"`），所以裝回舊版時，舊版會把整個佇列檔改名成
  `queue.json.corrupt` 從空的開始。以前每次加欄位都是這樣，這次沒有改變；新版讀舊檔沒有問題。

- **D-172 工具包的 `SKILL.md` 只放每次都要讀的，查得到就好的放 `REFERENCE.md`（使用者 2026-12-22：「開始處理」，回覆「把疑難排解表搬成獨立檔案」的提議）。**
  本機的 `post-brief` 技能是工具包加一段本機專用內容，到 312 行，超過技能檔約 300 行的上限；使用者問能不能豁免。
  規範（`<CLAUDE_HOME>/ops/40-maintenance.md` §3）要先搬出去，連續兩次搬了仍超過才豁免，而工具包從 2026-12-09 起一直沒檢討過（當時裁定「kit 先不動」，這條取代它）。
  搬走的是失敗情況對照表和「為什麼 `mfp` 只抓、技能負責看」。**留在 `SKILL.md` 的是沒有任何訊號會提醒 AI 去查的規則**：
  什麼時候停手、少了東西要講、X 影片可能是別人的。以後工具包要加說明，先問它是不是每則貼文都用得到。
  安裝的檔案因此從兩個變三個。`pb.py` 只在 `mfp` 有說影片是誰的時候才寫 `origin`：`null` 是「貼文自己的」，沒有這個欄位是「`mfp` 太舊，說不出來」，兩者不能混在一起。

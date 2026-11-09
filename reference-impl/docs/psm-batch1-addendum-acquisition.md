# PSM Batch 1 — Addendum: Instagram Acquisition Strategy (revised)

Date: 2026-08-11
Status: **Supersedes `psm-batch1-core.md` §5.2–5.4 and extends §5.6.**
Reason for a separate file: a subagent is concurrently implementing the offline modules against `psm-batch1-core.md`. This addendum is to be folded into §5 once that work lands.
Input: third-party practitioner guidance reported by the user, reconciled against `spike-01-instagram-feasibility.md` (measured, 2026-08-11).

---

## 1. 情報對帳（reconciliation）

| # | 外部建議 | 對帳結果 | 處置 |
|---|---|---|---|
| A | 等頁面渲染完，再從 DOM 取媒體網址 | **與實測部分衝突。** Spike 實測 Reel 頁 `<video>` 元素數為 0、`body.innerText` 僅 232 字元，媒體 URL 卻已完整存在於 `<script>` JSON。等渲染並非必要，且較慢。**但**我方僅測 2 則貼文，無法排除某些貼文型態的資料是 hydration 後才由 XHR 帶入 | **降為第二層**，不作為主路徑 |
| B | 圖片與影片各自拿到來源標籤就直接下載 | 與 PSM §5.6 的未驗證風險直接相關。第三方回報「直接下載可行」為間接證據，仍須 M2 實測 | 風險等級調降，**驗證要求不變** |
| C | 不打私有 API、不硬解簽章；「反爬穩定」與「爬取成功」是同一件事 | **完全同意，與既有設計一致。** 我方亦未採 GraphQL query hash 逆向 | 採納為明文設計原則 |
| D | 等待條件應以「媒體節點出現」為準，不要用固定秒數 | 正確，且是第二層策略的關鍵細節。固定 sleep 既慢又不可靠 | **採納**（用於第二層） |
| E | 影片先找頁面資料裡的完整檔網址；只有分片才走串流清單合併 | **實測完全吻合，且我方兩者都已觀察到**：`video_versions[].url` 是完整 mp4（progressive），另有 `video_dash_manifest`（分片）。詳見 §3 的重要後果 | **採納並細化** |
| F | 專用 profile 先由真人手動登入一次，之後每次接管同一 profile | ⚠️ **與使用者 D-2 裁決（完全不登入）衝突**，且實測顯示核心用途**不需要登入** | **拆成兩半處理，見 §4** |

---

## 2. 修訂後的取得策略（三層）

取代 `psm-batch1-core.md` §5.1 的策略鏈內層。Chrome 啟動與 CDP 連線（§5.2、§5.3）不變，包含所有安全約束（隨機埠、僅綁 `127.0.0.1`、禁用 `--headless`、非預設 `--user-data-dir`、用完即關）。

### Tier 1 — script-JSON（預設，最快）

導航 → 等 `Page.loadEventFired` → 取 `outerHTML` → 依 §5.4 演算法抽 `<script>` JSON。
不等渲染、不等 network idle。**Spike 已證實可行。**

### Tier 2 — 等媒體節點出現後讀 DOM（新增，回退層）

當 Tier 1 解析出 0 個媒體項、且頁面確實載入（含本貼文 shortcode）時啟用。

等待條件（採納建議 D）：**以節點出現為依據，不得使用固定秒數。**

```
poll every 250 ms, hard timeout 15 s, via Runtime.evaluate on a predicate:
  video posts  -> document.querySelector('video[src], video source[src]') != null
  image posts  -> at least one <img> whose src matches the post-media host pattern
                  AND naturalWidth > 320   (excludes avatars and UI sprites)
on timeout -> do NOT fall through silently; raise and continue to Tier 3
```

滿足條件後重新取 `outerHTML`，先跑 Tier 1 的 JSON 抽取（hydration 後 JSON 可能已補齊），仍為 0 才改讀 DOM 節點的 `src` / `srcset` / `currentSrc`。

> 注意：`<video>` 的 `currentSrc` 常為 `blob:` URL，**不可下載**。遇 `blob:` 視為 Tier 2 失敗，進 Tier 3。這正是建議 E 所指的「分片」情況。

### Tier 3 — Open Graph 降級

不變（`psm-batch1-core.md` §5.5）。`degraded: true`，僅預覽級、carousel 只有第一張。

---

## 3. 影片來源優先序（採納建議 E，並修正畫質政策的實作後果）

Spike 觀測到同一則 Reel **同時**提供兩種來源：

| 來源 | 形態 | 觀測到的標記 | 是否需 ffmpeg |
|---|---|---|---|
| `video_versions[].url` | 單一完整 mp4 | `xpv_progressive...CLIPS.C3.**720**.dash_baseline_1_v1` | 否 |
| `video_dash_manifest` | 分片 MPD | `<AdaptationSet>` / `<Representation>` / `SegmentBase` | 是 |

取用優先序：

1. 若 `video_versions` 有滿足畫質政策的項 → **直接用，不碰 ffmpeg**（快、簡單、無外部相依）
2. 否則解析 `video_dash_manifest`，列舉其 `Representation`，選出符合政策者 → 下載影音兩軌 → ffmpeg 封裝合併（不重新編碼）
3. 兩者皆無 → 該項失敗，`errorCode: "media_transfer_failed"`

### ⚠️ 對畫質政策的實際後果（新發現，須寫入實作）

progressive 那支被標為 **720**。DASH manifest 內**可能**含有更高解析度的 Representation——`spike-01` §3 已誠實載明「只確認 MPD 結構存在，未列舉 Representation 數量」。

因此：
- **`best` 政策不得只看 `video_versions`。** 必須同時列舉 DASH Representation 才能確定最高畫質，否則會靜默地只給 720p 卻宣稱是 best。
- `smallest` 與多數 `max-height:N` 情況可直接用 progressive，省掉 ffmpeg。

`policy.py` 的 `choose()` 契約不變（仍是「從 variants 選一個」）——變的是 **`extract.py` 必須把 DASH 的 Representation 也展開成 `Variant` 放進 `variants`**。語意不動，只動橋接，符合 Phase 2 的 semantics-over-implementation 原則。

**M2 新增驗證項：** 列舉該 MPD 的 Representation 數量與各自解析度，回答「IG 影片實際能給幾階畫質」。

---

## 4. 登入態：拆成兩個獨立問題（建議 F）

外部建議把「持久化 profile」與「登入」綁成一件事。**這兩件事必須拆開。**

### 4.1 持久化專用 profile — **採納**

即使不登入，固定使用同一個 `--user-data-dir` 仍有實質好處：cookie / 裝置狀態連續、快取溫熱、指紋一致（每次全新 profile 反而更像自動化）。
→ `config.chrome.profileDir` 維持為持久目錄，**不在每次執行後清除**。此為原設計，不變。

### 4.2 手動登入一次 — **不採納，維持 D-2 裁決**

理由三點：

1. **使用者已裁決**：D-2 明確選擇「完全不登入」，理由是 Meta 帳號被限制／停權的代價大於功能損失。這是 USER-origin 的價值裁決，不得由新情報自動翻案。
2. **實測證明核心用途不需要**：spike 對 Reel 與 13 張 carousel 兩則公開貼文，**登出狀態下全部成功**，未被導向登入頁、未出現登入表單。
3. **外部建議的前提比我們寬**：對方要涵蓋的情境（帳號時間軸、Stories、大量連續抓取）本來就需要登入態；我方已在 D-2 把那些降級或排除。**範圍窄，所以代價可以不付。**

### 4.3 但有一個真正未解的經驗問題 → 交由 M2 量測，而非猜測

登出狀態能撐多少則連續公開貼文才撞 login wall？Spike 只測了 **2 則**。Phase 1 的資料指出登出訪客瀏覽數則後會遇到 login wall——那是針對**帳號頁瀏覽**，未必等同**逐則直開貼文 URL**。

**M2 新增驗證項（耐久度測試）：**
- 以 `budget` 預設節奏（4 s + jitter），連續 probe **20 則**不同的公開貼文 URL
- 記錄：第幾則開始出現 login wall / 空 payload / HTTP 429；或 20 則全數成功
- 全程單一持久 profile、登出狀態

此結果決定 D-2 是否可持續：
- 20 則全過 → D-2 成立，登入完全不需要，議題關閉
- 中途撞牆 → 這是**經驗事實**，屆時再請使用者裁決是否重開 D-2（並附上實測的撞牆門檻作為決策依據）

---

## 5. 對 PSM 的具體修改清單（折回進度）

**2026-08-12 更新：** `spike-02` 的實測結果已直接寫回 `psm-batch1-core.md`。
本清單保留為稽核軌跡，狀態如下。

| 項目 | 狀態 |
|---|---|
| §5.4 演算法 → 影片分支展開 DASH Representation 為 Variant | ✅ 已在主文件（並由 `spike-02` §2 提供實測依據：4 階視訊 + 1 音軌） |
| §5.6 → 直接下載可行性 | ✅ **已驗證並改寫**：純 httpx 可下載，瀏覽器內傳輸的備援設計已撤銷 |
| §12 M2 驗收 → DASH 列舉、登出耐久度 | ✅ 兩項皆已由 `spike-02` §2／§4 完成 |
| §16 O-4（是否重開 D-2） | ✅ **已關閉，維持不登入**（`spike-02` §4：17/17） |
| §2 三層取得策略 | ⏳ **仍待折回 §5.1。** Tier 2（等媒體節點出現後讀 DOM）尚未實作也尚未驗證 —— 注意它與 `spike-02` TRAP-4 有張力：DOM 讀到的 URL 正是被實體編碼汙染的那一份，若要保留 Tier 2，必須明確規定它只取 `currentSrc`（瀏覽器已解碼），不得從 HTML 屬性字串抽取 |

**新增的 PSM 內容（非本文件原有）：** §5.4 步驟 2b／2c（TRAP-4 與 `oh=`/`oe=` 有效性判準）、
§5.7（`expiresAt` 簽章有效期）、§8.1（路徑長度降級階梯）、§14.1（ffmpeg 缺席時的畫質降級）。

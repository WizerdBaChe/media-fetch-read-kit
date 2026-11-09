# Phase 2 — Systems-Engineering Architecture

專案代號：`media-fetch-pipeline`
撰寫日期：2026-08-11
上游：`phase1-prior-art-sweep.md`（D-1 包現成執行檔 / D-2 IG 不登入 + 降級宣告）
語言規則：PIM 層 → 中文論理 + 英文契約識別字逐字保留

---

## 1. 架構骨架

```
   [GUI Web App]      [Skill → Agent]      [CLI 人工直用]
          \                  |                   /
           +-----------------+------------------+
                             |
                      core CLI (單一進入點)
                             |
        +--------------------+--------------------+
        |                    |                    |
   URL Router        Quality Policy        Fetch Budget Governor
        |                    |                    |
        +--------------------+--------------------+
                             |
              Platform Adapter (provider interface)
                             |
        +----------+---------+---------+-----------+
        |          |                   |           |
 InstagramAdapter  YtdlpAdapter  GalleryDlAdapter  (future)
   (自製 / CDP)    (子行程)         (子行程)
        |          |                   |           |
        +----------+---------+---------+-----------+
                             |
                    Media Manifest（統一契約）
                             |
              Download Engine + Naming Organizer
                             |
                  落地檔案 + result JSON (stdout)
```

**設計重心分配（依 Phase 1 差異化結論）：** InstagramAdapter 吃掉絕大部分工程量；其餘每一塊都薄到極致。

---

## 2. 核心契約（第一天就必須對，之後每加一個平台都不動核心）

### 2.1 Platform Adapter interface

兩個操作，刻意分離：

| 操作 | 語意 | 為什麼分開 |
|---|---|---|
| `probe(url) → Manifest` | 只解析、不下載，成本低 | 批次前可先確認 URL 有效／是圖是影／幾則，再決定是否花取用額度 |
| `fetch(manifest, policy) → FetchResult` | 依政策取得並落地 | 可對同一份 manifest 重跑（換政策免重抓） |

### 2.2 Media Manifest schema

```jsonc
Manifest {
  "schemaVersion": 1,
  "source": {
    "platform": "instagram" | "youtube" | "x" | "bilibili" | ...,
    "url":       string,        // 正規化後的 canonical URL
    "id":        string,        // shortcode / videoId / bvid
    "author":    string | null,
    "caption":   string | null,
    "timestamp": string | null  // ISO-8601
  },
  "items": [ MediaItem ],
  "degraded":       boolean,    // true = 未能取得完整資訊
  "degradedReason": string | null
}

MediaItem {
  "index":   number,                  // carousel 內順序，從 0
  "kind":    "image" | "video",
  "variants": [ Variant ],            // 平台「給了什麼」
  "chosen":  Variant | null,          // 政策「選了什麼」
  "altText": string | null            // 平台自動產生的無障礙描述，選配
}

Variant {
  "url":      string,
  "width":    number | null,
  "height":   number | null,
  "bitrate":  number | null,
  "ext":      string,
  "hasAudio": boolean | null,
  "needsMux": boolean          // true → 需 ffmpeg 與另一條 audio stream 合併
}
```

**關鍵語意（不可為了實作方便而動）：**
`variants` = 平台提供的事實；`chosen` = 政策施加的結果。兩者分離才能讓「全域一鍵設定」與「單項手動覆寫」共用同一份資料 —— 覆寫只是改 `chosen`，不需重新 probe。這正是使用者需求「一鍵設定跟下載，但也可單獨」的語意基礎。

### 2.3 Quality Policy（語意單一，橋接因平台而異）

政策語意（PIM 層）：`best` / `max-height:<N>` / `smallest` / `audio_only`

> 用字統一（2026-08-11 裁定）：一律使用連字號 `max-height:<N>`。本文件原先寫作 `max_height:` 與 PSM §4.1 的 CLI 介面不一致，已更正為連字號。PIM 名稱與 CLI 介面刻意保持字面一致，避免兩層各有寫法。

橋接策略（PSM 層，因平台不同）：

| 平台 | 橋接方式 |
|---|---|
| Instagram | 直接在自解析的 `variants` 上套選擇函式 |
| YouTube / X / Bilibili | 翻譯成 yt-dlp format selector 字串（例：`best` → `bv*+ba/b`；`max_height:1080` → `bv*[height<=1080]+ba/b[height<=1080]`），mux 由 yt-dlp + ffmpeg 完成 |
| 圖片站 | gallery-dl 的尺寸選項 |

→ 符合「semantics over implementation」：政策語意只有一套，彎的是各平台的橋，不是語意本身。

### 2.4 Fetch Budget Governor

使用者指定要求的落實。**不得以散落各處的 `sleep` 實作**，必須是一個可設定、可觀測的元件。

```jsonc
BudgetConfig {          // 每平台一組
  "maxRequestsPerHour": number,
  "maxRequestsPerRun":  number,   // 硬上限，防止一次跑到觸發封鎖
  "minIntervalMs":      number,
  "jitterMs":           number,   // 避免等距節奏本身成為指紋
  "cooldownOnBlockMs":  number
}
```

行為：
- 逼近軟上限 → 自動拉長間隔並發出通知事件
- 偵測到封鎖訊號（login wall / HTTP 429 / 空回應）→ **立即停止該平台**、進入冷卻、通知
- **配額狀態須持久化到磁碟**（否則重開程式即歸零 → 限流形同虛設）
- 對外一律以事件流回報：GUI 顯示、CLI 寫 stderr、result JSON 帶 `stopReason` 與剩餘額度

### 2.5 Instagram Adapter — 策略鏈（可抽換弱點）

IG 是本專案最脆弱的一環（Meta 隨時改版），因此**必須**放在 provider interface 之後，且內部再分策略，依序嘗試：

| 順序 | 策略 | 成本 | 說明 |
|---|---|---|---|
| 1 | `ytdlp` | 極低 | 先試現成的；若哪天 yt-dlp 修好了 IG，本專案自動受益 |
| 2 | `cdp-real-chrome` | 中（要開瀏覽器，但不需等渲染） | 專案的護城河。**⚠️ 技術路線已由 Spike 01 修正：不讀渲染後 DOM，改抽 `<script>` 內嵌 JSON**（Reel 頁 `<video>` 元素數為 0，資料卻已完整存在）。瀏覽器的作用是「取得那份 HTML」，不是「渲染它」——被 TLS 指紋與 IP 擋住的是取得那一步。詳見 `spike-01-instagram-feasibility.md` §4 |
| 3 | `og-metadata` | 低 | **降級 fallback**：只取 Open Graph 預覽圖 + 貼文資訊，`degraded: true` |

**og-metadata 的定位（已裁定）：** Open Graph 本質是「貼連結時的預覽圖」——預覽級畫質、carousel 只給第一張，且讀它一樣要先成功抓到頁面，不繞過任何反爬。因此它**不是下載主路徑**，只作降級與輕量探測。

**altText 的定位（已裁定）：** 取得成本為零（同一份 DOM），用於檔名素材、本機搜尋索引、餵給下游 Agent、carousel 對位。**必為選配欄位**，缺席不得造成失敗。

---

## 3. 自我可檢查性（self-checkable）

| 機制 | 內容 |
|---|---|
| `doctor` 子指令 | 檢查 yt-dlp / ~~gallery-dl /~~ ffmpeg 是否存在與版本、Chrome 可執行檔路徑、專用 profile 目錄、debug 埠可否連通、輸出目錄可寫。*（2026-08-30 更正：gallery-dl 已完全不再檢查 —— D-138，產品裡沒有任何路徑會呼叫它。實際五項為 `yt-dlp` / `ffmpeg` / `javascript-runtime` / `chrome` / `asr`，必要的只有第一、二、四項。）* |
| UNIT | manifest parser（**吃離線 DOM 快照 fixture，不打網路**）、policy 選擇函式、檔名清洗器、budget governor 狀態機 |
| SIT | adapter ↔ 子行程整合（yt-dlp `--dump-json` 輸出解析）、CDP 連線建立與關閉 |
| UAT | 人工驗收清單（見 PSM 階段產出） |

> **IG parser 的測試必須用存檔的 DOM 快照**：拿真實貼文當測試會過期、會消耗取用額度、會使測試結果不可重現。

---

## 4. 資安內建（threat-model lite）

本產品為**本機單人工具、無帳號、無登入態**，故篇幅一段為度，但以下四項是實質風險，非形式填空。

### 4.1 資產與最大實際風險

要保護的：使用者檔案系統、專用 Chrome profile、以及 **CDP debug 埠**。

> ⚠️ **最大的實際風險是 CDP debug 埠本身是無認證的本機通道。** 任何能在本機執行程式的東西都能接上去操控那個瀏覽器。
> 設計要求：**只綁 `127.0.0.1`、使用隨機埠、用完立即關閉瀏覽器行程、絕不長期常駐開著**。這是本專案唯一新增的攻擊面。

### 4.2 不可信輸入進入點（全部列出）

| # | 進入點 | 最壞濫用情境 | 防護（設計層決定） |
|---|---|---|---|
| E1 | 使用者貼上的 URL | `file://`、內網位址、超長字串、命令注入 | 平台 **allowlist** + 嚴格 URL 解析與正規化；只接受已知平台的已知路徑形態 |
| E2 | **從 DOM 取得的 caption / altText / 作者名** | **直接拿來當檔名 → 路徑穿越 `../`、Windows 保留字（`CON`/`NUL`/`AUX`…）、控制字元、超長路徑、尾端點與空白** | **單一集中的檔名清洗層**（allowlist 字元集 + 長度上限 + 保留字檢查 + 最終路徑須落在輸出根目錄內），任何檔名都必須經過它 |
| E3 | 子行程（yt-dlp / gallery-dl）的 stdout JSON | 畸形 JSON、非預期欄位 | schema 驗證後才進入 manifest；驗證失敗 → 走降級路徑，不猜 |

**命令注入的具體禁令：** 呼叫 yt-dlp / gallery-dl / ffmpeg **一律以 argv 陣列傳參，禁止 shell 字串拼接**。（Windows 上這點尤其容易出事。）

### 4.3 失敗封閉（fail closed）

- 解析失敗 → 明確回報失敗，**絕不「盡力猜一個 URL 去下載」**
- 部分失敗 → 已成功的項目保留，失敗項目在 result JSON 逐項列出原因；不做全有全無
- 落地採「先寫暫存檔、完成後才改名」，避免中斷留下半截檔案冒充成品

### 4.4 秘密與日誌

- 本版**無任何 credential**（不登入是設計決策的副產物，也是資安上的淨收益）；設定檔不得出現任何 token/cookie 欄位
- 日誌**不得整包寫入 DOM 原始內容**；記錄 URL、決策、錯誤即可

### 4.5 相依套件納管

`yt-dlp` / `gallery-dl` / `ffmpeg` 版本**釘選並記錄於 manifest 檔**；升級為明確動作（因為 yt-dlp 的行為會隨版本改變，這同時是可重現性需求）。

---

## 5. 可觀測性與失敗自我宣告

依全域規則「執行期可能失敗的交付物，失敗必須自己喊出來」：

- 每次執行輸出 **result JSON**：每項媒體的成功／失敗／降級與原因、耗用額度、`stopReason`
- GUI 具**即時進度與額度儀表**（剩餘請求數、下次可請求時間、目前狀態）
- 沉默的空結果視為缺陷：`probe` 回 0 項必須帶 `degradedReason`

---

## 6. 擴充點（保留介面，本輪不實作）

| 擴充 | 保留方式 |
|---|---|
| 新平台（FB、TikTok…） | Platform Adapter interface 已足夠，新增一顆即可 |
| 遠端存取（Cloudflare Tunnel） | GUI 為本機 HTTP 服務，天然可被 tunnel 前置 |
| MCP 封裝 | core CLI 已是無互動 + JSON 契約，加一層殼即可 |
| 下載歷史與去重 | manifest 帶 `source.id`，預留為索引鍵 |

---

## 7. 互動語意裁決（Phase 2 出口，已決）

### U-1 主流程 — **先 probe 出清單，確認後才 fetch**
`貼上 URL → probe → 顯示媒體清單（項數／型別／各項可得畫質）→ 使用者確認或取消勾選個別項目 → 下載`

設計後果（正面）：
- 與 §2.1 的 `probe` / `fetch` 分離**天然對齊**，不需額外流程設計
- 單項畫質覆寫有自然的落點（就在清單那一畫面）
- 貼錯連結不會浪費取用額度

設計後果（必須處理）：
- probe 本身也消耗額度 → budget governor 必須同時管住 probe 與 fetch 兩類請求
- 清單畫面即為「一鍵」的施力點：**必須有「全選 + 套用全域政策 + 開始」的單一按鈕**，否則「先確認」會退化成「每次都要操作很多下」，反而製造新的痛點

### U-2 檔案落地 — **平台 / 作者 / 貼文**
```
<輸出根目錄>/
  instagram/
    <作者>/
      2026-08-11_<shortcode>/
        00.jpg
        01.mp4
        manifest.json      // 同貼文的完整 manifest，含 caption 與 altText
```
理由：carousel 天然聚在一起、不撞名、之後要去重或依作者檢索都容易。
`manifest.json` 隨貼文落地，使「本機搜尋索引」與「餵給下游 Agent」不需另建資料庫。

**所有路徑片段（作者名、shortcode）必須經 §4.2 的集中檔名清洗層**；作者名來自 DOM，屬不可信輸入。

### U-3 介面語言 — **繁體中文單語**
GUI 介面與訊息全繁中（技術詞附英文）。**CLI 參數、JSON 欄位名、日誌鍵值一律英文**（機器讀取內容，依全域語言規則）。不建立 i18n 語言檔——列為擴充點，未來要分享出去時再拉出。

### 視覺方向（anti-slop styling）
使用者將提供 portable GUI 樣本，待樣本到位後定案。**在此之前不得套用任何框架預設風格**。

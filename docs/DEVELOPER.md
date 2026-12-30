# 開發者說明（DEVELOPER）

給想改造、重建或驗證這個 repo 的人。給 agent 的入口是 [`AGENTS.md`](../AGENTS.md)，規格是 [`BUILD-SPEC.md`](BUILD-SPEC.md)，
證據與強制對照是 [`EVIDENCE.md`](EVIDENCE.md)。路徑除特別標明外都在 `reference-impl/` 之下；`reference-impl/` 是原始 repo 的位元組副本
（宣告修改見 BUILD-SPEC 第 9 節），不要在這裡手改。

## 結構樹

```text
media-fetch-read-kit/
├── README.md · README.en.md        宣傳頁（繁體中文 / English）
├── AGENTS.md · llms.txt            給 agent 的入口與機器索引
├── CHANGELOG.md · LICENSE · LICENSE-DOCS · THIRD_PARTY_NOTICES.md
├── docs/
│   ├── DEVELOPER.md · BUILD-SPEC.md · EVIDENCE.md
│   └── assets/                      README 圖片與重產它們的腳本
│       ├── build_assets.py          一個指令重產全部圖片（flow / hero / gui）
│       ├── flow.build.mjs           流程圖（含幾何自檢與故意畫壞的對照）
│       ├── src/                     hero 的頁面與樣式
│       └── demo/                    示範影片與為示範另寫的字幕檔
├── verify/
│   ├── run_controls.py              雙側驗收（K1–K5）
│   ├── requirements.txt             驗收與執行需要的 Python 套件
│   ├── controls_run.txt             驗收的實際輸出紀錄
│   ├── fresh_clone_run.txt          全新 clone、空 HOME 的執行紀錄
│   └── unshipped_paths.txt          出貨文字引用但刻意不出貨的路徑
└── reference-impl/                  原始 repo 的位元組副本（318 個檔案）
    ├── src/mfp/                     Python 程式（核心、擴充、本機 API）
    │   ├── cli.py                   14 個動詞的入口
    │   ├── pipeline.py · download.py · policy.py · budget.py · naming.py · index.py · runs.py · queue.py
    │   ├── toolchain.py · mediatool.py       外部程式（yt-dlp、ffmpeg）的解析、安裝、指紋驗證
    │   ├── sheet.py · stack.py · brief.py · captions.py · cues.py   分析側
    │   ├── serve.py · server/                本機 HTTP API（只綁回送位址）
    │   └── adapters/                          各平台讀取（instagram、x、x_response、bilibili_api、ytdlp）
    ├── gui/                         React 19 + zustand + vite，feature-sliced 分層
    │   ├── src/{app,pages,widgets,features,entities,shared}
    │   └── e2e/                     playwright 規格（需要真正的瀏覽器與伺服器）
    ├── electron/                    桌面殼（主程序、preload、sidecar 啟動、視窗幾何）
    ├── kits/post-brief/             給 AI 助理的引導套件（kit.json 列出它的檔案）
    ├── skill/                       agent 呼叫契約（SKILL.md、extensions/）
    ├── scripts/                     建置、示範資料、開發輔助
    ├── tests/unit/                  66 個測試檔；合成資料，無真實貼文頁面
    ├── docs/ · references/          設計紀錄、決策紀錄（D-nn / P-nn，最新在最後）
    └── pyproject.toml · deps.lock.json
```

## 元件圖

```mermaid
flowchart LR
  user([使用者 / agent]) --> CLI[cli.py 14 個動詞]
  user --> GUI[gui React]
  GUI -->|loopback /v1| API[serve.py + server/]
  Shell[electron 殼] -->|啟動 sidecar| API
  CLI --> CORE[核心 pipeline download policy budget naming index runs]
  API --> CORE
  CORE --> AD[adapters 各平台]
  CORE --> TC[toolchain mediatool]
  TC --> YT[(yt-dlp)]
  TC --> FF[(ffmpeg)]
  CLI --> EXT[擴充 sheet stack brief]
  API --> EXT
  EXT --> CORE
  EXT --> FF
  AI([呼叫者的 AI]) -.->|讀 PNG 與 .md 清單，自己解讀| EXT
```

方向規則：擴充可以用核心，核心不可以知道擴充存在（`tests/unit/test_layering.py`）。`mfp` 裡沒有任何呼叫模型的程式碼；
圖中虛線是呼叫者的 AI 在 `mfp` 之外讀取產出。

## 工作流程圖

```mermaid
flowchart TD
  A[probe：只讀頁面] --> B{可下載嗎}
  B -- 否 --> X[結束碼與原因：登入牆、不支援、yt-dlp 太舊]
  B -- 是 --> C[fetch：挑畫質、傳輸、命名、寫索引]
  C --> D{有影片嗎}
  D -- 否 --> E[brief：圖片與貼文文字交給呼叫者]
  D -- 是 --> F[sheet：掃剪接、配格、取幀、排版、掛字幕行]
  F --> G[呼叫者的 AI 讀 PNG 與 .md]
  E --> G
  G -->|不夠清楚| F
  G -->|看清楚了| H[brief-save：解說附加到貼文的分析檔]
  H --> I[analyzed：下次先查]
```

## README 流程圖對照

README 的流程圖由 [`assets/flow.build.mjs`](assets/flow.build.mjs) 產生；下列兩張表是 `node docs/assets/flow.build.mjs --mapping` 的輸出，
每個節點與連線都對回一處來源，畫面上省略或合併了什麼也寫在表裡。

| 節點 | 描繪的來源（reference-impl/…） | 省略或合併 |
|---|---|---|
| 貼文網址 | skill/SKILL.md (probe and fetch take one public post URL); src/mfp/cli.py verb sheet (takes a local video file) | two inputs drawn as one capsule |
| 分析 | src/mfp/cli.py verb probe; skill/SKILL.md (a probe reads and reports, never transfers) | — |
| 存下檔案 | src/mfp/cli.py verb fetch; src/mfp/download.py | engines (yt-dlp, ffmpeg) and the digest-verified install are not drawn |
| 拆幀成表 | src/mfp/sheet.py module docstring (cells follow the cutting, sharpest frame, numbered cells, audio strip; D-167) | — |
| 有字幕檔嗎 | src/mfp/cli.py verb sheet --subs ("Without it, speech is not covered"); src/mfp/sheet.py | a caption file comes from the post itself (fetch --write-subs) or from any .srt/.vtt the user has |
| 台詞掛上格子 | src/mfp/sheet.py (caption lines attached to cells by time overlap, capped per cell; manifest paged by cell range) | — |
| 看清楚了嗎 | kits/post-brief/SKILL.md (the caller looks, then writes); skill/SKILL.md; D-88 (mfp judges nothing); src/mfp/cli.py verb sheet --from/--to/--cells/--cell-range | the check is the caller's own AI reading the sheet; mfp contains no model (D-88) |
| 寫下解說 | src/mfp/cli.py verb brief-save; kits/post-brief/SKILL.md | — |
| 只看畫面與音量 | src/mfp/sheet.py docstring ("It does no OCR and no speech recognition") | — |
| 下次先查 | src/mfp/cli.py verb analyzed ("whether something has been analysed, and where the run is") | — |

| 線 | 從 → 到 | 來源 |
|---|---|---|
| e1 (1) | 貼文網址 → 分析 | skill/SKILL.md probe takes a post URL |
| e2 (2) 挑畫質下載 | 分析 → 存下檔案 | src/mfp/cli.py fetch: the user picks the quality, then the transfer runs |
| e3 (3) 影片檔 | 存下檔案 → 拆幀成表 | src/mfp/sheet.py: sheet reads a local video file; a fetched video is one |
| s2 自己的影片檔 | 貼文網址 → 拆幀成表 | src/mfp/cli.py sheet: the input is any local video, whether or not mfp fetched it |
| e4 (4) | 拆幀成表 → 有字幕檔嗎 | src/mfp/sheet.py --subs option |
| e5 (5) 有 | 有字幕檔嗎 → 台詞掛上格子 | src/mfp/sheet.py: caption lines assigned to cells by time overlap |
| s3 沒有 | 有字幕檔嗎 → 只看畫面與音量 | src/mfp/sheet.py docstring: speech is not covered without a caption file |
| e6 (6) | 台詞掛上格子 → 看清楚了嗎 | kits/post-brief/SKILL.md: the caller's AI reads picture and data |
| b1 不夠清楚：縮小範圍重拆 | 看清楚了嗎 → 拆幀成表 | src/mfp/cli.py sheet --from/--to/--cells ("Fewer cells over a short window is how to look closer") |
| e7 (7) 看清楚了 | 看清楚了嗎 → 寫下解說 | kits/post-brief/SKILL.md: explain, then save |
| s4 直接讀圖 | 只看畫面與音量 → 寫下解說 | kits/post-brief/SKILL.md: with no caption file the reader still has pictures and the loudness strip |
| e8 (8) 存回同一個資料夾 | 寫下解說 → 存下檔案 | src/mfp/cli.py brief-save appends the explanation to the post's analysis file in its run folder |
| s5 下次先查 | 寫下解說 → 下次先查 | src/mfp/cli.py analyzed: whether something was analysed before, and where |

## 模組對照

| 想改的事 | 看哪裡 |
|---|---|
| 新增或修一個平台的讀取 | `src/mfp/adapters/`（一個平台一個檔案或套件）；`src/mfp/server/platform_gate.py` 決定哪個平台在目前環境可用 |
| 畫質選擇、檔名、不覆蓋 | `src/mfp/policy.py`、`naming.py`、`download.py` |
| 讀頁面的速率預算 | `src/mfp/budget.py`（只管頁面端點，不管 CDN 傳輸，D-34） |
| yt-dlp / ffmpeg 的解析與安裝 | `src/mfp/toolchain.py`、`mediatool.py`（設定 → 受管 → PATH，D-151） |
| 影片拆成編號表 | `src/mfp/sheet.py`（常數與各自的理由在檔案開頭；設計見 D-167） |
| 字幕與逐行規則 | `src/mfp/cues.py`、`captions.py` |
| 解說的備料、存檔、先查 | `src/mfp/brief.py`、`agent.py`；套件 `kits/post-brief/` |
| `analyzed --cases`：查本機案例庫（網址正規化、只回報位置） | `src/mfp/caselib.py`（設計見 D-169）；進入點 `src/mfp/cli.py` 的 `analyzed`；設定欄位 `caseLibraries` 在 `src/mfp/config.py` |
| 本機 API 與它的防護 | `src/mfp/serve.py`、`src/mfp/server/security.py`、`src/mfp/server/routes_*.py` |
| 佇列狀態機 | `src/mfp/queue.py`（`LEGAL_TRANSITIONS` 與 `ACTIONS`；窮舉測試 `tests/unit/test_queue.py`） |
| GUI 的新功能 | `gui/src/features/<名稱>/`；ESLint 的 boundaries 規則擋同層互相 import |
| 桌面殼 | `electron/main.ts`、`sidecar.ts`、`containment.ts` |

## 環境

- Windows 11；Python 3.12（實測 3.12.7）、pytest 9.1.1；Node（實測 v24.22.1，沒試過更舊的版本）用於 `gui/` 與 `electron/`。
- 外部程式：ffmpeg 與 ffprobe 必須在 PATH 上，或用 `mfp tools --install ffmpeg` 由程式下載並驗證；yt-dlp 同理（`deps.lock.json` 的 `minVersion` 是下限）。
- Instagram、Threads，以及 X 上沒有影片的貼文（圖片或純文字）需要本機安裝的 Chrome 來讀公開頁面；X 的影片、YouTube、Bilibili 不需要。
- 預設輸出資料夾是 `D:/output/MediaGrabbed`（`src/mfp/config.py`）；沒有 D 槽的機器請在設定裡改，或每次用 `--out`。
- 不需要任何 API 金鑰；這個程式沒有可以填金鑰的地方。
- 只在 Windows 11 測過；路徑解析（`winpath.py`）、`%APPDATA%` 位置與 PyInstaller 打包都是 Windows 專用。

## 怎麼驗證

```powershell
python -m pip install -r verify/requirements.txt
python -X utf8 verify/run_controls.py $env:TEMP\mfrk-controls-1       # 資料夾必須不存在或是空的
python -X utf8 verify/run_controls.py $env:TEMP\mfrk-controls-2 --node  # 另外跑 gui 與 electron 的 npm ci + npm run check
```

通過的行以 `PASS` 開頭；K1b、K2c、K2d、K3b、K4 印出隨附版與弄壞版兩側的值，其餘（K1a、K2 前提、K2e、K5）只印一個值；最後一行是 `SUMMARY: N/N controls pass`。與 [`verify/controls_run.txt`](../verify/controls_run.txt) 對照。
控制項的內容與兩側的值見 BUILD-SPEC 第 7 節。

## 刻意的設計

- **`mfp` 不跑判斷模型**：它做的事都是「位元組變位元組、且能對回輸入檢查」。要新增動詞時，先問這一步回的是不是意見；是，就屬於 `mfp` 之外。
- **`mfp sheet` 先替 AI 決定該看哪幾格**：固定間隔取樣會把 20 個剪接擠在 6 秒的段落漏掉，也會在 20 秒的靜止畫面上浪費格子。格子依剪接與說話密度的積分分配，
  剪接剛好落在格子邊緣，格數依素材自己的剪接速率決定（6 到 16 格）。
- **不是 OCR、不是語音辨識**：畫面上的燒入字幕與口說內容都不由 `mfp` 讀；字幕行要由呼叫者提供，沒有就明說沒涵蓋。
- **外部程式不隨附**：yt-dlp 每週改版，凍結的副本一個月內就會壞；所以由 `mfp tools --install <名稱>` 取得最新版，並比對發行方公布的指紋。
- **擴充不進核心**：分析側的任何新功能都只能往下依賴核心；這條規則寫成測試，而不是寫成提醒。
- **create-only**：分析側寫出的檔案不覆蓋既有的檔案，因為那可能是人加過註記的。
- **`stdout` 是機器的**：呼叫者解析 stdout；每一行給人看的字都在 stderr。

## 限制

- 只處理公開貼文；不登入、不爬帳號或動態。
- 平台讀取是時間點量測：頁面結構或 yt-dlp 版本變動時可能失效；隨附測試用歷史擷取（公開版不附）與合成資料。
- 公開版略過 40 項需要真實擷取資料的測試；它們驗證的行為在這個 repo 裡沒有證據（見 EVIDENCE「不宣稱」）。
- `mfp sheet` 的常數是經驗值，沒有在大量真實影片上統計驗證；不做 OCR 與語音辨識。
- 安裝檔沒有程式碼簽章、由原作者環境建置；來源與安裝檔的對應只靠建置紀錄的 commit 與雜湊。
- GUI 畫面是瀏覽器渲染，不是 Electron 視窗截圖。
- 只在 Windows 11 + Python 3.12 實測；沒有 macOS 或 Linux 的結果。
- 套件 `kits/post-brief/` 提到一個不隨附的選用語音轉字幕工具（`speech-subtitle-lite`）；沒有它時，影片的口說內容就是沒涵蓋。
- 設定模型禁止未知欄位（`models.py` 的 `extra="forbid"`），不認得的欄位會讓程式重設整份設定。2.2.0 或更早的安裝版不認得 `caseLibraries`；同一台機器上還有舊版時，先更新再寫這個欄位。
- X 影片是誰的，由 X 自己給 yt-dlp 的回應判定（`x_response.py`，P-102）。那份回應不是公開承諾的格式：讀不到或形狀變了，影片照給，並註明沒有核對、旁邊的圖片沒有列出、長文可能不完整；連到的網頁上的影片仍標得出處，那時註明的是貼文自己的文字和圖片缺了。桌面程式的佇列列不顯示這個註記。
- 沒有用真實貼文量過的 X 情形：轉貼（repost）；沿用別人影片的貼文、連到「只引用影片的貼文」的連結（這兩種只有合成資料）；引用別人貼文、但那則沒有影片的版面。廣告卡裡的圖片不取也不提。
- Bilibili 換伺服器只在平台給了備用網址，或 yt-dlp 給的是 Akamai 那一台時才有得換；兩台都有缺口時會以 `transfer_interrupted` 結束並說出停在哪個位元組。
- `--cases` 的網址比對是刻意保守的：不統一 Threads 的 `/share/<code>` 與它轉址的貼文網址、短連結（`b23.tv`、`bit.ly`）、GitHub 倉庫以外路徑的大小寫（見 `caselib.py` 的 `url_key` 說明）；漏掉命中，不誤報。
- Release 的安裝檔應用程式 ID 與本 repo 的 `electron/package.json` 不同（宣告修改）；自己建置會與安裝檔並存。

## 人工驗收

這個 repo 無法靠靜態檢查證明的部分，需要人實際操作。

### A 必驗

1. **安裝檔能裝、能開**：在沒有 Python 的機器用 `media-fetch-pipeline-2.5.0-setup.exe` 安裝並開啟；第一次對話出現，三個需要的程式的狀態與機器實況一致。（Electron 殼，自動化測試只涵蓋它的程式邏輯。）
2. **真實貼文讀取**：對每個你在意的平台，各用一個公開貼文跑 `mfp probe` 與 `mfp fetch`；X 請各試一則影片貼文、一則多圖貼文，和一則引用別人影片的貼文（影片要標明出自被引用的那則）；確認檔案、張數、檔名與畫質符合預期。（隨附測試不含真實頁面。）
3. **拒絕登入牆**：給一個帳號頁或限時動態連結，確認被拒絕（結束碼 3），而不是嘗試登入或爬取。
4. **指紋驗證**：在沒有 ffmpeg 的機器跑 `mfp tools --install ffmpeg`，確認下載後才出現在 `mfp doctor`；（進階）攔截並改一個位元組，確認被刪除而不是安裝。
5. **`mfp sheet` 的對位**：對一支你自己的 3 分鐘以上影片跑 `mfp sheet`，打開 PNG 與 `.md`：每格大號碼、時間範圍、取幀時間互相對得上，音量條的刻度落在你看得到的剪接。
6. **交給 AI 讀**：把整張表交給你的 AI，問一個只有畫面上才看得到的數字，確認它讀得出來並指出是第幾格。
7. **API 不對外**：`mfp serve --host 0.0.0.0` 必須被拒絕並說明原因。

### B 體驗

- 開啟 GUI，貼幾個網址，看佇列每個狀態的呈現與操作；開設定的診斷頁，看三個程式的來源與版本是否說得清楚。
- 用 `mfp agent-register --dry-run` 看它會寫什麼進你的 agent 設定，再決定要不要真的寫。
- 把 `mfp sheet` 拿掉 `--subs` 再跑一次，看清單是否明說沒涵蓋說話內容。

## 重產 README 圖片

```powershell
python -X utf8 docs/assets/build_assets.py              # 全部：flow、hero、gui
python -X utf8 docs/assets/build_assets.py --only flow  # 只有流程圖（含自檢與文字貼合檢查）
python -X utf8 docs/assets/build_assets.py --only hero  # 只有 hero（實際執行 mfp sheet）
python -X utf8 docs/assets/build_assets.py --only gui   # 只有 GUI 畫面（會啟動 mfp serve 與 vite，結束時關閉）
```

需要 playwright 與 chromium（`python -m playwright install chromium`）、Node.js（實測 v24.22.1）、ffmpeg 與 ffprobe；GUI 那一步第一次會在 `_scratch/` 做 `npm ci`，
並需要 47821 與 5173 兩個連接埠是空的。輸出：`docs/assets/{flow.zh-TW,flow.en,hero,gui-queue,gui-first-run,gui-diagnostics,gui-explain}.png`。
hero 的輸入是 `docs/assets/demo/` 的示範影片與字幕檔；字幕檔是為示範另寫的，不是辨識結果。

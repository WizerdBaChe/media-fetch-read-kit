<div align="center">

# media-fetch-read-kit

**存貼文媒體，再把影片拆幀、音頻成一張表，讓 AI 讀圖、讀數據。**

給公開的 Instagram / Threads / YouTube / X / Bilibili 貼文：一個指令存下圖片與影片（永不登入）；另一個指令 `mfp sheet` 把一支影片排成一張有編號、有時間範圍、有音量條、掛好字幕行的表，交給看得懂圖的 AI 一次讀完畫面和資料。`mfp` 自己不跑任何 AI 模型。

**繁體中文** · [English](README.en.md)

[![release](https://img.shields.io/github/v/release/WizerdBaChe/media-fetch-read-kit?style=flat-square)](https://github.com/WizerdBaChe/media-fetch-read-kit/releases/latest)
[![code: MIT](https://img.shields.io/badge/code-MIT-22863a?style=flat-square)](LICENSE)
[![docs: CC BY 4.0](https://img.shields.io/badge/docs-CC_BY_4.0-22863a?style=flat-square)](LICENSE-DOCS)
[![no login](https://img.shields.io/badge/login-never-1f2328?style=flat-square)](docs/EVIDENCE.md)
[![Python 3.12](https://img.shields.io/badge/python-3.12_tested-1f2328?style=flat-square)](docs/DEVELOPER.md#環境)
[![Windows 11](https://img.shields.io/badge/Windows_11-tested-1f2328?style=flat-square)](docs/DEVELOPER.md#環境)

[看範例](#一眼看懂) · [用途](#用途適合拿來做什麼) · [用法](#用法) · [限制](#限制) · [開發者文件](docs/DEVELOPER.md) · [給 agent 的入口](AGENTS.md) · [版本紀錄](CHANGELOG.md)

<img src="docs/assets/hero.png" alt="左側是輸入：一支 56 秒的示範影片的一格畫面、檔案資訊，以及為示範另寫的字幕檔節錄；右側是 mfp sheet 對同一支影片實際產出的整張表：六格縮圖，每格左上燒入大號碼、下緣標時間範圍，最底是一條帶鏡頭切點刻度的音量條，字幕行寫在同名的文字清單裡依時間掛到各格。" width="960">

<sub>上圖由 <code>docs/assets/build_assets.py</code> 實際執行本 repo 的 <code>mfp sheet</code> 產生，輸入是作者自己製作的說明影片（<code>docs/assets/demo/fanout-demo.mp4</code>，重新編碼縮小），不是任何第三方貼文。字幕檔是為示範另寫的六行，不是辨識結果（mfp 不做語音辨識）。影片內的文字為繁體中文。</sub>

</div>

## 它解決什麼

- **存下來**：貼一個公開貼文的網址，把裡面的圖片、影片、字幕存進你指定的資料夾，檔名規則固定、不覆蓋舊檔。永遠不登入、不碰帳號、不抓動態或限時動態；需要登入才看得到的，一律拒絕。
- **讀進去**：AI 很會看圖，但影片是時間軸。直接丟影片常常整支被略過，或只拿到幾張隨機畫面。`mfp sheet` 先替它做完「該看哪幾格」：格子依鏡頭切點與說話密度分配，每格取段內最清楚的一幀、燒入大號碼與時間範圍，底下附音量條，字幕行依時間重疊掛上去。AI 一次讀到畫面與資料，要看更近就縮小時間範圍再拆一次。
- **分工清楚**：`mfp` 只負責「把位元組變成另一種位元組」（yt-dlp 抓檔、ffmpeg 拆幀），不問「這代表什麼」。解讀交給你自己的 AI；`mfp brief` / `brief-save` / `analyzed` 與引導套件 `kits/post-brief/` 只幫它備料、存檔、下次先查有沒有做過。

## 一眼看懂

<table>
<tr>
<td width="50%" valign="top">

**佇列：貼上網址，一目了然每一筆的狀態**<br>
<sub>示範資料每種狀態各一列（待分析、可下載、已暫停、連結過期、已完成、失敗）</sub>

<img src="docs/assets/gui-queue.png" alt="桌面程式的佇列畫面：上方有貼網址的輸入列與延伸工具、設定按鈕；下方一張表，每列是一筆貼文，欄位有平台、來源、項目數、畫質、狀態、進度與操作，涵蓋待分析、可下載、已暫停、連結過期、已完成、下載失敗與已取消等狀態。" width="100%">

</td>
<td width="50%" valign="top">

**第一次開啟：先講清楚它做什麼、不做什麼**<br>
<sub>全在本機處理、不登入、不送到別處；需要的程式列出來並標明來源</sub>

<img src="docs/assets/gui-first-run.png" alt="第一次開啟時的歡迎對話框：說明這個程式把貼文裡的影片或圖片存到電腦、全部在本機處理、不登入任何帳號；下方列出影片下載引擎 yt-dlp、影音合併工具 ffmpeg 與 Chrome 瀏覽器三項需要的程式，各標示已就緒與版本，並有開始使用按鈕。" width="100%">

</td>
</tr>
<tr>
<td width="50%" valign="top">

**診斷：這台機器現在用的是哪一份程式**<br>
<sub>同一支程式可能有三份在機器上，畫面寫明實際跑的是哪一份、版本多少</sub>

<img src="docs/assets/gui-diagnostics.png" alt="設定畫面的診斷分頁：列出 yt-dlp、ffmpeg 與 Chrome 三個需要的程式，各自標示已就緒、來源（使用系統上原本就有的）與版本，並有更新到最新版與官方頁面按鈕；下方是不可調整的同時下載數與速率上限。" width="100%">

</td>
<td width="50%" valign="top">

**貼文解說：把材料備齊，解讀交給你的 AI**<br>
<sub>程式只抓圖、抓文字、（可選）抓影片，並明說它不會自己看懂</sub>

<img src="docs/assets/gui-explain.png" alt="延伸工具裡的貼文解說頁：一個貼文網址輸入框與抓下來按鈕，內容與視覺兩個選項，以及影片也抓下來的勾選項，說明影片會存在分析資料夾裡、這個工具不做語音辨識。" width="100%">

</td>
</tr>
</table>

<sub>四張是真實的桌面介面畫面，由 <code>docs/assets/build_assets.py</code> 啟動 <code>mfp serve</code> 與 GUI 的 vite 開發伺服器、載入 <code>scripts/seed_demo.py</code> 的示範資料後，用 playwright 在瀏覽器中擷取。它們是<b>瀏覽器渲染的 React 畫面，不是 Electron 視窗截圖</b>；畫面底部的狀態列含本機資料夾路徑，已裁掉。畫面文字為繁體中文。</sub>

## 用途（適合拿來做什麼）

- **請 AI 解說一支影片**：「這支影片在講什麼？」「第 3 格到第 5 格的圖表數字是多少？」先跑 `mfp sheet`，把整張表交給 AI；看不清的段落縮小範圍再拆。
- **存下公開貼文的圖片與影片**：單篇或一次貼多篇；可選畫質（最佳、最小、短邊上限）；輪播圖可指定第幾張。
- **讓 agent 會用它**：`mfp agent-guide` 印出呼叫契約（結束碼、哪些輸出可信）；`mfp agent-register` 把用法寫進 agent 的設定。
- **解說過的貼文不重做**：`mfp analyzed` 回答「這篇有沒有分析過、放哪」，但不回答分析說了什麼。
- **自己的影片也能拆**：`mfp sheet` 只讀本機檔案，不需要網址；示範圖就是這樣做的。

**不適合**：帳號頁、動態消息、限時動態、任何要登入或私人的內容（`mfp` 會直接拒絕，不是 bug）；要它自己「看懂」影片（它不跑任何 AI 模型）；OCR 或語音辨識（沒有）。

**要影片講的字，又沒有字幕？** 先用 `--write-subs` 找上傳者字幕；真的沒有，可以另外裝 [local-transcript-kit](https://github.com/WizerdBaChe/local-transcript-kit)（選用，不是必要的）在本機轉成逐字稿，並標出哪幾句不可信：`mfp fetch --json` 存下影片，再 `ltm intake <檔案> --from-url <網址>`。**界線**：兩個工具各自安裝、各自運作，彼此不讀對方的資料夾，串接由你或你的 agent 做；mfp 仍然不做語音辨識。

## 用法

### 交給你的 agent 安裝

把下面這段貼給 Claude Code（或其他能讀檔、跑 Python 的 agent）：

```text
請讀 https://github.com/WizerdBaChe/media-fetch-read-kit/tree/v2.5.1 的 AGENTS.md（固定用 v2.5.1 這個版本，不要用 main），照它的步驟：
1. 先跑 verify/run_controls.py，把結果和 verify/controls_run.txt 對照後告訴我；
2. 告訴我你打算怎麼裝（原始碼跑，或用 Release 附的安裝檔），等我確認；
3. 確認後設定好 mfp，並用 `mfp agent-register` 讓你自己學會用它。
不要改任何檢查的判定；有不一致就回報給我。
```

### 不裝 agent，自己試一次 `mfp sheet`

需要 Python 3.12 以上與 ffmpeg / ffprobe（在 PATH 上，或之後用 `mfp tools --install ffmpeg` 由程式下載並驗證指紋）。不需要 API 金鑰、不需要網路。在 repo 根目錄：

```powershell
python -m pip install -r verify/requirements.txt
$env:PYTHONPATH = "reference-impl/src"
python -X utf8 -m mfp sheet docs/assets/demo/fanout-demo.mp4 --subs docs/assets/demo/fanout-demo.srt --out sheet.png
```

會得到 `sheet.png`（整張表）與同名的 `sheet.md`（每格的時間、取幀位置與字幕行），旁邊還有一個隱藏的掃描快取 `.sheet.scan.json`（三個檔都落在你執行指令的資料夾，用完可刪）。拿掉 `--subs` 再跑一次，清單會寫明 `speech NOT covered`——沒有給字幕就不假裝聽過。

### 直接裝桌面程式（不碰 Python）

到 [Releases](https://github.com/WizerdBaChe/media-fetch-read-kit/releases/latest) 下載 `media-fetch-pipeline-2.5.0-setup.exe`（安裝版）或 `-portable.exe`（免安裝）。要讓 AI 助理也會用，下載 `-ai-kit.zip`（引導套件加安裝檔加 SHA256SUMS）。安裝檔與原始碼的對應與雜湊見 [`docs/EVIDENCE.md`](docs/EVIDENCE.md)。

Release 的三個檔案和這份原始碼出自同一個 commit，功能相同。**讀 Instagram、Threads，以及 X 的圖片和純文字貼文，需要電腦上有 Chrome**（不登入）；X 的影片、YouTube 和 Bilibili 不需要。如果你裝過 2.2.0 或更早的版本，先更新再使用 `caseLibraries` 設定：舊版不認得這個欄位，會把整份設定重設為預設值。下載佇列也一樣：2.5.0 寫過的佇列，舊版讀不了，裝回舊版時佇列會從空的開始（原檔留著，改名為 `queue.json.corrupt`）；2.5.0 存下的 `manifest.json` 拿給舊版的 `mfp fetch --manifest` 也會被拒絕。

### 常用指令

```powershell
mfp probe <網址> --json          # 只讀頁面，列出可下載的項目與畫質（不下載）
mfp fetch <網址> --json          # 讀並下載
mfp sheet <影片> --subs <.srt>   # 影片 -> 一張編號表（要看更近：--from/--to/--cells）
mfp brief <網址>                 # 抓圖並告訴你把解說寫在哪（解讀由你的 AI 做）
mfp analyzed <網址>              # 這篇分析過了嗎、放哪
mfp doctor                       # 需要的外部程式有沒有、用的是哪一份
mfp tools --install yt-dlp       # 下載並驗證 yt-dlp；本程式裝過的舊版會換成最新正式版
mfp tools --install ffmpeg       # 下載並驗證 ffmpeg（兩個都不隨附於本 repo 或安裝檔）
```

### YouTube 突然抓不到

最常見的原因是 yt-dlp 太舊：YouTube 常改版，yt-dlp 要跟著更新。

1. 先看失敗時的結束碼。**7** 是本機的抓取配額用完或還在冷卻，等它說的時間到了再抓。**4** 是平台擋下或限流，先停手，不要連續重試。
2. 更新 yt-dlp：跑 `mfp tools --install yt-dlp`。`mfp doctor` 就算顯示 OK，也可能只是舊版還在，所以不用看它決定要不要更新。用桌面程式的話，按「設定」→「診斷」裡的「更新到最新版」。
3. 再跑 `mfp doctor`，確認用的是新版本（如果你在設定檔指定過 yt-dlp 的路徑，會繼續用你指定的那份），然後只重抓一次。
4. 還是不行就回報問題，附上 `mfp doctor --json` 的輸出和完整的錯誤訊息。裡面會有你電腦上的資料夾路徑（可能含使用者名稱），貼出去前先看一下。

找不到 `mfp` 指令時，它在安裝資料夾的 `resources\sidecar\mfp.exe`，用完整路徑執行即可。

## 運作流程

<img src="docs/assets/flow.zh-TW.png" alt="運作流程圖：貼文網址先分析（只讀不下載、列畫質），挑畫質後存下圖片、影片、字幕；影片檔交給拆幀成表，依剪接與說話分格；你自己的影片檔也可直接從這裡進來。判斷有沒有字幕檔：有就把台詞掛上格子並另加音量條與格號；沒有就只看畫面與音量，沒字幕聽不到內容。接著判斷看清楚了嗎：不夠清楚就縮小範圍重拆（紅色虛線退回），看清楚了就寫下解說存回貼文資料夾，下次先查 mfp analyzed。藍色主路徑標 1 到 8 號，灰色是旁支。" width="100%">

<sub>圖由 <a href="docs/assets/flow.build.mjs"><code>docs/assets/flow.build.mjs</code></a> 產生：每個節點與連線都對應原始碼或設計紀錄的段落（對照表在 <a href="docs/DEVELOPER.md#readme-流程圖對照">開發者文件</a>），並附幾何自檢與故意畫壞的對照。</sub>

<details><summary>文字版（mermaid）</summary>

```mermaid
flowchart LR
  U[貼文網址] -->|1| P[分析：只讀不下載]
  P -->|2 挑畫質| F[存下檔案]
  F -->|3 影片檔| S[拆幀成表]
  M[你自己的影片] --> S
  S -->|4| C{有字幕檔嗎}
  C -->|5 有| W[台詞掛上格子]
  C -->|沒有| V[只看畫面與音量]
  W -->|6| R{看清楚了嗎}
  R -.->|不夠清楚：縮小範圍重拆| S
  R -->|7 看清楚了| B[寫下解說]
  V -->|直接讀圖| B
  B -->|8 存回貼文資料夾| F
  B -->|下次先查| A[mfp analyzed]
```

</details>

## 這版有什麼（v2.5.1）

- **改正安裝外部程式的指令**：上一版寫的 `mfp tools --install` 少了程式名稱，照抄會直接報錯。正確寫法是 `mfp tools --install yt-dlp` 和 `mfp tools --install ffmpeg`。
- **新增「YouTube 突然抓不到」的處理步驟**，在[常用指令](#常用指令)下面。
- 程式沒有改動，安裝檔仍是 2.5.0，已經裝好的不用重裝。

v2.5.0：

- **X 貼文裡的影片，現在會說是誰的**：以前影片其實在被引用的貼文裡，或是別人發過又貼了一次，也會算在發文者名下；影片在貼文連到的網頁上時，則連作者和內文都換成那個網頁的，不會說明。現在照樣下載，但會標明出自哪一頁（`origin`）；指令的輸出、影片旁的 `_info.txt`、桌面程式和引導套件都看得到，`--json` 和引導套件還會給出處那一頁的作者名稱。
- **有影片的 X 貼文，內容拿得更完整**：好幾支影片會全部列出（以前只有第一支）；和影片放在一起的圖片也抓得到；長文會存全文（以前只有開頭約 280 字）。這些都不需要 Chrome。
- **沒辦法確認是誰的，會明說**：讀不到 X 的原始回應時，影片照樣給你，但沒辦法核對是誰的，旁邊的圖片拿不到，長文也可能不完整；附註（`degradedReason`）會寫明這幾件事。貼文連到的網頁上的影片例外，照樣標得出來；那時少的是貼文自己的文字和圖片，附註也會寫明。桌面程式的下載佇列目前不顯示這個附註。
- **引導套件 1.5.0**：出狀況時才要查的對照表搬到新檔 `REFERENCE.md`，AI 平常要讀的變少。搭配舊版 `mfp`、看不出影片是誰的時候，套件不會把影片算給發文者。
- **X 影片的檔名改用貼文編號**（以前是影片編號）：以前抓過的貼文再抓一次，會多出一個新檔名的檔案，舊檔不會動。

v2.4.0：

- **X 的圖片貼文，現在抓得到圖片**：以前只有影片貼文能抓，圖片貼文會得到「沒有東西可以下載」。現在直接從貼文頁面讀圖，作者自己接著發的貼文也算在內；讀頁面時有哪些沒拿到（例如引用別人貼文的圖）會寫在附註（`degradedReason`）。同時有影片和圖片的貼文，從 2.5.0 起兩種都拿得到。需要 Chrome，不登入。頁面改版後，作者名稱被當成貼文內文的問題也一併修正。
- **Bilibili 影片下載到一半卡住，現在有第二台伺服器時會換過去接著下載**：同一個檔案放在兩台伺服器，其中一台的檔案可能有缺口，重試幾次都停在同一個位置。拿不到第二台的位址時，會明說斷在哪裡（`transfer_interrupted`）。
- **下載失敗，就不再回報成功**：`mfp brief` 與引導套件只要有一個列出的項目沒下載到，結束碼就不是 0，並指名是哪一項、哪一種失敗。讀 X 頁面時沒能列出的東西（例如沒載入的圖）不算在內：只要貼文還有文字或圖可以交出來，結束碼仍是 0，缺的只寫在附註。
- **如果你有腳本會看結束碼，請留意**：除了上一項，`mfp brief` 讀不到貼文時，現在用該失敗自己的代碼，不再一律是 1；`mfp fetch` 與 `mfp probe` 在 yt-dlp 說 X 貼文沒有影片時會去開頁面，多用一次本機抓取配額，所以以前回 3 的地方，現在也可能是 6（沒裝 Chrome）、4（被平台擋下）、7（配額用完），或 5（頁面上找不到這則貼文：已刪除、要登入才看得到，或頁面改版）。
- **安裝檔和原始碼從這版起出自同一個 commit**：程式版號也從這版起和本 repo 一致，所以程式沒有 2.3 版。
- **修掉在 Linux／macOS 上從原始碼跑會一啟動就崩潰的原因**：原本 `doctor.py` 一載入就需要 Windows 登錄檔模組（外部在 Ubuntu 24.04 冷跑時找到）。修正後只在 Windows 上模擬過，還沒有在 Linux 或 macOS 重跑。
- **環境變數 `NO_PROXY` 裡有 `[::1]` 這類位址時**（容器與雲端 VM 常見），現在會指出是哪一項造成連線失敗（錯誤碼 `proxy_env_invalid`，exit 6），不再只丟出看不懂的 `Invalid port`。

（最後兩項原本屬於 2.3.1，那一版沒有發佈。）

v2.3.0：

- **`mfp analyzed --cases`**（D-169）：「有沒有分析過」除了查 mfp 自己的紀錄，也能查你本機的案例庫（`<資料夾>/*/case.json`，資料夾寫在設定的 `caseLibraries`，或每次用 `--case-root` 指定）。貼文網址與每個 `--link` 會先正規化再比對（同一篇貼文的不同寫法、GitHub／Hugging Face 倉庫底下的子頁都算同一個；**刻意不統一**：Threads 的 `/share/<code>` 短連結與它轉址到的貼文網址、`b23.tv`／`bit.ly` 這類短連結（要判斷需要連網，這個模組不連網），以及 GitHub 倉庫以外路徑的大小寫——這些會漏掉命中，不會誤報）；命中只回報位置（案例庫、案例編號、檔案、欄位）。沒設定任何案例庫時會直接拒絕（exit 2），不會回「查無」。`--json` 不加新選項時維持原樣；加了就變成 `{runs, cases, libraries}` 物件。

v2.2.1（打包修訂）：

- **打包修訂**：程式原始碼更新到 2.2.0 之後的 4 個 commit——Threads「此內容並未開放所有人查看」頁改判為貼文無法讀取（exit 3，原本誤報為頁面結構改變）；技能檔被問到影片講什麼時，先找字幕、再提選用的 [local-transcript-kit](https://github.com/WizerdBaChe/local-transcript-kit)。
- 新增「沒字幕時轉逐字稿」的選用導引與界線說明（上面「用途」一節）。

v2.2.0 起的內容：

- **`mfp sheet`**（D-167）：影片 -> 一張編號表。格子依鏡頭切點與說話密度分配、取段內最清楚的一幀、燒入大號碼與時間、附音量條與切點刻度、字幕行依時間重疊掛上；清單依格範圍分頁，長片可逐段讀字。只讀本機檔案，不做 OCR 或語音辨識。
- **post-brief 引導套件**（`kits/post-brief/`）：把「備料 -> 讀圖 -> 存解說 -> 下次先查」做成給 AI 助理的一組檔案，隨 ai-kit zip 一起發。
- **Bilibili 官方 API 備援**（D-168）：yt-dlp 讀不到頁面狀態時改讀官方 API。
- 圖與驗收：本 repo 的 README 圖、GUI 畫面、驗收腳本都由腳本重產；驗收 11 項全過（不含 Node 檢查；加 `--node` 為 13 項；其中幾項附有故意弄壞的對照，其餘只量一個值）。

## 你想要……就讀……

| 你想要 | 讀 |
|---|---|
| 知道哪些規則是程式擋的、哪些靠 agent 自律 | [`docs/EVIDENCE.md`](docs/EVIDENCE.md) 的 Enforcement map |
| 看驗收實際跑出什麼 | [`verify/controls_run.txt`](verify/controls_run.txt) |
| 改造成自己的版本、看結構圖 | [`docs/DEVELOPER.md`](docs/DEVELOPER.md)、[`docs/BUILD-SPEC.md`](docs/BUILD-SPEC.md) |
| 讓 agent 安裝 | [`AGENTS.md`](AGENTS.md) |
| 只讀不執行的 agent 入口 | [`llms.txt`](llms.txt) 的 Read-only route |
| `mfp sheet` 為什麼這樣設計 | [`reference-impl/references/media-fetch-pipeline-decisions.md`](reference-impl/references/media-fetch-pipeline-decisions.md) 的 D-167 |
| 給 AI 助理的呼叫契約 | [`reference-impl/skill/SKILL.md`](reference-impl/skill/SKILL.md)、[`reference-impl/kits/post-brief/`](reference-impl/kits/post-brief) |
| 沒有字幕時把影片轉成逐字稿（選用的另一個工具） | [local-transcript-kit](https://github.com/WizerdBaChe/local-transcript-kit) 的 AGENTS.md「Starting from a post URL」 |
| 第三方程式的授權 | [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) |

## 限制

- **只處理公開貼文**：不登入、不爬帳號或動態。平台改版或加強防護時，讀頁面可能失敗；yt-dlp 太舊時，某些平台會在動作前就被拒絕並說明原因。X 在未登入時能讀到的內容有限：影片是誰的，多半要看 X 當下有沒有給完整資料，沒有時只會註明沒有核對；轉貼（repost）沒有用真實貼文量過，沿用別人影片的貼文只用合成資料測過。細節在 [`reference-impl/docs/`](reference-impl/docs) 與決策紀錄。
- **`mfp sheet` 不是理解，是排版**：它不做 OCR、不做語音辨識，燒進畫面的字幕不會被它讀出；要字幕行就得自己提供 `.srt` / `.vtt`。表上讀到什麼，取決於你的 AI。
- **防粗心，不防刻意繞路**：測試與閘門擋得住誤設與回歸；它們不是對抗性安全證明。伺服器只綁回送位址、拒絕跨站請求，但這是單機單人工具，不是多人服務。強制對照見 [`docs/EVIDENCE.md`](docs/EVIDENCE.md)。
- **engines 不隨附**：yt-dlp 與 ffmpeg 由 `mfp tools --install <名稱>` 下載、比對發行方公布的指紋後才安裝；本 repo 與安裝檔都不內含。下載需要網路。
- **只在 Windows 11 + Python 3.12 實測**（GUI 用 Node v24.22.1 建置與測試，沒試過更舊的版本）。隨附測試中 40 項（需要真實擷取的貼文資料）在公開版會略過，因為這些資料屬第三方內容、沒有隨附；驗收腳本記錄實際略過數。
- **GUI 畫面是瀏覽器渲染**，不是 Electron 視窗截圖；Electron 殼的行為以隨附測試與 Release 的安裝檔為準，這裡沒有逐一人工確認。
- **安裝檔**由原作者環境建置（見 EVIDENCE），其應用程式 ID 與本 repo `electron/package.json` 裡的不同（後者是公開版的宣告修改）；你自己建置的版本因此不會覆蓋 Release 的安裝檔，而是並存。
- 更多限制與人工驗收清單：[`docs/DEVELOPER.md`](docs/DEVELOPER.md#限制)。

## 作者

巴哲 BaChe · [GitHub](https://github.com/WizerdBaChe) · [網站](https://wizerdbache.com/) · [YouTube](https://www.youtube.com/@wizerdbache) · [Threads](https://www.threads.com/@wizerd.bache)

## 授權

程式碼 [MIT](LICENSE)；文件與圖片 [CC BY 4.0](LICENSE-DOCS)；第三方材料見 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。

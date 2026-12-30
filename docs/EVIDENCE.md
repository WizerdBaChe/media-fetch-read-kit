# 證據（EVIDENCE）

這份文件回答三件事：這一版實際量到了什麼、每條規則的出處在哪、哪些規則是程式強制的而哪些只是流程規則。
除了標明「手動」的一節，數字全部來自 `verify/` 裡的實際執行紀錄（[`controls_run.txt`](../verify/controls_run.txt)、[`fresh_clone_run.txt`](../verify/fresh_clone_run.txt)、[`no_winreg_run.txt`](../verify/no_winreg_run.txt)，各列標明是哪一份）；路徑除特別標明外都在 `reference-impl/` 之下。

## 實測（v2.5.1；程式同 v2.5.0）

環境：Windows 11、Python 3.12.7、pytest 9.1.1、Node v24.22.1（vitest）、ffmpeg 與 ffprobe 在 PATH 上。

| 項目 | 結果 | 出處 |
|---|---|---|
| 隨附 Python 測試（複製到暫存資料夾、`git init` 後執行） | 2458 通過、0 失敗、40 略過 | `verify/controls_run.txt` K1a |
| 沒有 `winreg` 時（模擬非 Windows 的 import 層） | v2.3.0 的樹 `import mfp.doctor` 失敗（exit 1）；本版 11 項全部通過 | `verify/no_winreg_run.txt` |
| 略過的 40 項是什麼 | 需要真實擷取的第三方貼文頁面、X 的真實回應或格式清單的測試；公開版不附這些資料，缺檔時略過（BUILD-SPEC 第 9 節） | `docs/BUILD-SPEC.md` §9 |
| 分層測試的兩側 | 隨附版 `failed=0 passed=22`；弄壞版（核心模組 import `mfp.sheet`）`failed=1 passed=21` | K1b |
| `mfp sheet` 找已知剪接 | 8 色影片每段 2 秒：找到 `[2, 4, 6, 8, 10, 12, 14]`，8 格 | K2a |
| `mfp sheet` 靜態影片 | 12 秒靜態：0 個剪接 | K2b |
| 字幕行只在給了字幕時掛上 | 有 `--subs`：清單含字幕行；沒有：不含，且標明 `speech NOT covered` | K2c |
| 正向對照有效 | 隨附版 7 個剪接；弄壞版（`CUT_SCORE_FLOOR = 250`）0 個 | K2d |
| 套件檔案集 | `kit.json` 宣告 7 個、實際 7 個；多放一個檔案後實際 8 個 | K3a、K3b |
| 沒有 AI 模型 SDK | `src/`（57 個 .py）命中 0；植入 `import anthropic` 命中 1 | K4 |
| GUI 測試（`npm run check`） | 34 個測試檔、509 項通過 | K5（`--node`；`verify/fresh_clone_run.txt` 變體 A，本版 commit 的全新 clone） |
| Electron 殼測試（`npm run check`） | 3 個測試檔、35 項通過 | K5（`--node`；同上） |
| 驗收總結 | 加 `--node` 13 項全部通過（`verify/fresh_clone_run.txt` 變體 A）；不加 `--node` 11 項全部通過（`verify/controls_run.txt` 最後一行；擋掉 `winreg` 時同樣 11 項，變體 B） | 兩個檔案的 `SUMMARY` 行 |

### YouTube 抽查（2026-12-31，手動，不在 `verify/` 裡）

用 Release 的 2.5.0 安裝版搭配 yt-dlp 2026.12.12（由 `mfp tools --install yt-dlp` 從 2026.11.23 更新）抓兩支公開影片：兩支都存成 1080p、有聲音的檔案，影像與聲音完整解碼沒有錯誤。
同一天執行沒有名稱的 `mfp tools --install`：結束碼 2，`expected one argument`。這是單日、單機的結果，不代表之後的 YouTube 仍然相同。

### 發行安裝檔

下列三個檔案由原始碼的來源 repo 在 2026-12-22 建置，建置紀錄（`BUILD.json`）的 commit 是
`18b34c4586eb0c7592b96354df97c326938013a4`（程式 2.5.0），建置時工作樹無未提交的變更；`reference-impl/` 複製自同一個 commit。
兩者的差異只有 `docs/BUILD-SPEC.md` 第 9 節宣告的那些（263 個檔案位元組相同、55 個有宣告修改，換行正規化後比對，2026-12-22 量測）；安裝檔是用未修改的原始碼建置的。

| 檔案 | 大小（位元組） | sha256 |
|---|---|---|
| `media-fetch-pipeline-2.5.0-setup.exe` | 107,169,212 | `a2a00ad070733ed251ad526440daadf6ed1232632af6d63381892292acff062e` |
| `media-fetch-pipeline-2.5.0-portable.exe` | 106,948,967 | `926bb9c3231207487c6d1d022614292c064d47edade85ad4c135b68e677139bf` |
| `media-fetch-pipeline-2.5.0-ai-kit.zip` | 107,194,149 | `abaa9fd7274ee1192a8d9e1faa3e49c8835037ceccac5b680b91c0fa2d97bb66` |

對解開的安裝內容、ai-kit zip 的每個成員，以及壓縮在執行檔裡的程式模組做過字串搜尋（紀錄在 [`verify/installer_string_scan.txt`](../verify/installer_string_scan.txt)；掃描器讀的是維護者的私人名單，所以不隨附）：
作者自己寫的內容（程式模組、介面、技能檔、工具包）0 命中；第三方二進位檔裡有幾處巧合的子字串，逐一看過前後內容，都不是路徑、代號或作者設定的名稱。安裝檔內含 Electron 與 Chromium、PyInstaller 打包的 Python 執行環境與相依套件；**不含 yt-dlp 與 ffmpeg**。
安裝檔沒有程式碼簽章；Windows SmartScreen 可能警告。

## 規則來源（origin records）

下列識別碼是原專案決策紀錄（`references/media-fetch-pipeline-decisions.md`）的編號；全文在該檔，這裡只記規則與它被量到的原因。

| 識別碼 | 規則 | 來源 |
|---|---|---|
| D-2 | 永不登入：不帶、不存、不要求任何憑證 | 設計原則，決策紀錄 |
| D-34 | 讀頁面消耗速率預算，傳輸不消耗 | 決策紀錄；把下載並行數接到速率限制會毀掉吞吐量卻不增加安全 |
| D-88、D-149 | 只跑引擎，不跑判斷模型 | 決策紀錄；新動詞用「這一步回的是不是意見」判斷放哪裡 |
| D-146 | 擴充功能可以依賴核心，核心不可以知道擴充存在 | 2026-09-01 的量測：19 個動詞裡 8 個是核心，轉寫家族一個就是 7 個動詞、約 5,866 行 |
| D-151 | 實際執行哪份 yt-dlp / ffmpeg 由 `toolchain` 回答並附來源 | 一個呼叫點用 `shutil.which` 重推，一年都忽略了設定 |
| D-162 | 移除逐字稿家族（為範圍，不是越界） | 2026-09-16 |
| D-167 | `mfp sheet`：一張編號縮圖表，格子依剪接與說話密度、取段內最清楚一幀 | 2026-10-29 |
| D-168 | yt-dlp 讀不到頁面狀態時，Bilibili 改讀官方 API | 2026-10-29；上游修正的 PR 當時尚未合併 |
| D-169 | `mfp analyzed --cases`：用正規化網址查本機案例庫，只回報位置；沒設定案例庫就拒絕，不回「查無」 | 2026-12-07；`caselib` 歸核心模組，由分層測試強制分類 |
| P-100 | Bilibili 同一個音軌放在兩台伺服器，其中一份中間有缺口：重試同一個網址永遠停在同一個位元組，所以斷滿次數後，有另一個來源的位址時就換過去，從斷點接著下載 | 2026-12-22 實測：在 3,181,951 位元組斷線 3 次，換來源後 22,156,850 位元組完整、解碼無誤 |
| D-170 | 列出的項目缺了一個就不是成功：結束碼不為 0，並指名失敗類別（X 頁面上看得到、但沒能列出的東西不算，只寫在 `degradedReason`） | 2026-12-22；上面那次斷線原本以 exit 0 結束 |
| P-101 | X 的圖片由貼文頁面讀取，用貼文編號認身分；頁面上有、但沒拿到的東西要明說 | 2026-12-22 實測：一則 20 張圖的公開貼文，20 張全部取得 |
| P-102 | X 貼文的影片不一定是那則貼文的：可能在被引用的貼文、連到的網頁，或是別人的影片又貼一次。歸屬由 X 自己給 yt-dlp 的回應判定，讀不到就註明沒有核對 | 2026-12-22 實測：九則公開貼文（連結、引用、多支影片、圖片加影片、沿用**自己的**舊影片、長文等），結果都符合預期。沿用別人影片、連到「只引用影片的貼文」只用合成資料測過；轉貼（repost）沒有用真實貼文量過 |
| D-171 | 不是貼文自己的影片照樣下載，並標明出處；每一個會顯示檔案的地方都要帶著出處 | 2026-12-22，作者裁定 |
| D-172 | 引導套件的 `SKILL.md` 只放每則貼文都用得到的，出狀況才查的放 `REFERENCE.md`；沒有任何訊號會提醒 AI 去查的規則留在 `SKILL.md` | 2026-12-22 |
| O-3 | 本機 API 只綁回送位址、拒絕跨站請求 | 設計決定 |
| P-62 | 分析側輸出一律 create-only | 決策紀錄的陷阱條目 |

## 強制對照表（Enforcement map）

「程式強制」= 違反時測試、腳本或程式本身失敗；「流程規則」= 寫在 `SKILL.md`、`CLAUDE.md` 或決策紀錄裡，靠呼叫者遵守，沒有程式判；
「不宣稱」= 本 repo 沒有證據，也不主張。路徑都在 `reference-impl/` 之下，`verify/` 與 `docs/` 例外時會標明。

| 規則（出處） | 強制方式 | 位置 |
|---|---|---|
| stdout 給機器、stderr 給人（SKILL.md、CLAUDE.md） | 程式強制（測試）：`--json` 時 stdout 只有 JSON，人類輸出不碰 stdout | `tests/unit/test_cli_probe_fetch.py:64`、`:75`、`:137`；`tests/unit/test_cli.py:19`、`:28` |
| 永不登入（D-2） | 部分：測試證明 `Cookie` 標頭不會被帶出；「整個程式沒有登入流程」靠搜尋原始碼得出，不是閘門 | `tests/unit/test_ytdlp.py:840`；`src/mfp/models.py:70` 只是註解 |
| 只綁回送位址（O-3） | 程式強制：非回送位址直接拒絕啟動 | `src/mfp/serve.py:684-685`（拒絕）；`tests/unit/test_server_security.py:50`、`:61`、`:78`（跨站、DNS 重綁、跨站取用中繼資料） |
| 核心不依賴擴充（D-146） | 程式強制（測試）：每個核心模組不得 import 擴充；每個模組都要被分類；閘門有自己的正向對照 | `tests/unit/test_layering.py:97`、`:113`、`:136`；`verify/run_controls.py` K1b |
| 抓回的執行檔要比對發行方公布的指紋，不符就刪除（toolchain） | 程式強制：不符時刪除暫存檔並丟出錯誤；整份 ai-kit 的位元組變動也被測試抓到 | `src/mfp/toolchain.py:663`；`tests/unit/test_build_ai_kit.py:94` |
| mfp 不跑判斷模型（D-88） | 部分：`src/` 沒有 import 任何模型 SDK 由驗收腳本檢查（含植入的正向對照）；「不問這代表什麼」的設計準則是流程規則 | `verify/run_controls.py:202`（K4）；`src/mfp/brief.py:3`（宣告） |
| 分析側輸出 create-only（P-62） | 部分：貼文文字檔存在就不覆寫（程式）；其他分析檔的覆寫由 `brief-save` 以附加方式處理，不是通用閘門 | `src/mfp/brief.py:545`（說明）、`:556`（`path.exists()` 檢查） |
| `mfp sheet` 找得到剪接、靜態影片不產生剪接 | 程式強制（測試）：已知剪接清單與靜態負向對照 | `tests/unit/test_sheet.py:224`、`:249`；`verify/run_controls.py` K2a、K2b、K2d |
| 沒給字幕就明說沒聽過 | 程式強制：清單寫入 `speech NOT covered`；驗收 K2c 兩側印出 | `src/mfp/sheet.py:435`；`verify/run_controls.py` K2c |
| `mfp sheet` 只讀本機檔案、不做 OCR 或語音辨識 | 部分：模組只 import 標準函式庫、`mfp` 自己的模組與 ffmpeg 子行程，沒有網路或模型程式庫（可由 import 清單讀出）；沒有專門測試鎖住這點 | `src/mfp/sheet.py:37-52`（import 清單）；另有 Pillow（`:54-55`，影像合成用，非網路或模型） |
| 列出的項目沒抓到，結束碼就不是 0，並指名類別（D-170） | 程式強制（測試） | `tests/unit/test_brief_cli.py:749`、`:1127`；`tests/unit/test_post_brief_kit.py:247` |
| 換伺服器只接同一份檔案：總長度不同、或回應不是從斷點開始，就不接（P-100） | 程式強制（測試，含本機假伺服器）；平台是否真的給得出另一台不在測試範圍 | `tests/unit/test_download.py:486`、`:538`、`:556` |
| X 貼文只拿自己的圖，不拿引用貼文或別人回覆的圖（P-101） | 程式強制（測試，用合成頁面）；X 改版後是否仍成立不宣稱 | `tests/unit/test_extract_x.py:135`、`:248` |
| X 影片不是貼文自己的就標出處，讀不到 X 的回應就註明沒有核對、圖片沒有列出（連結的影片仍標出處，註明缺的是貼文自己的文字和圖片；P-102、D-171） | 程式強制（測試，用合成的回應）：引用、連結、沿用三種各有測試，輸出、`_info.txt` 與引導套件也有；X 改變格式後是否仍成立、轉貼（repost）怎麼算，不宣稱 | `tests/unit/test_x_response.py:269`、`:303`、`:349`、`:437`；`tests/unit/test_origin_reporting.py:87`、`:127`；`tests/unit/test_post_brief_kit.py:115` |
| 一張表讀到的東西對不對 | **不宣稱**：取決於呼叫者的 AI；程式只保證格子、時間、號碼、字幕行的對應 | n/a |
| 解說內容的正確性、是否已分析的判斷品質 | **流程規則**：`mfp analyzed` 只回答有沒有、在哪，不回答內容；引導套件靠 AI 助理遵守 | `kits/post-brief/START-HERE.md`、`skill/SKILL.md` |
| `analyzed --cases` 的網址比對（D-169）只認同一個位址的不同寫法，不把不同位址併成一個 | 證據等級 0 到 1：範例測試加兩張列舉表（寫法不同但相同的 `SAME`、看似相近但不同的 `DIFFERENT`），沒有屬性測試（property-based test）；`tests/unit/test_caselib.py:161` 的測試讓表在沒有正規化函式時失敗（正向對照）。原 repo 決策紀錄裡「對真實案例庫自我一致」的數字來自作者自己的案例庫，讀者無法重現，這裡不當證據 | `tests/unit/test_caselib.py:61`、`:89`、`:161` |
| 各平台的讀取在現在的真實網站上仍然有效 | **不宣稱**：隨附測試用的是歷史擷取的頁面（公開版不附）與合成資料；平台改版後可能失效 | n/a |
| Electron 殼的視窗行為 | **不宣稱**：測試 35 項涵蓋殼的程式邏輯；沒有在本 repo 內逐一手動驅動視窗 | `electron/`；n/a |

## 不宣稱

- **不是對抗性安全證明**：閘門擋得住誤設、回歸與疏忽；刻意繞過的人不在威脅模型內。本機 API 沒有認證，設計上只給同一台機器的同一個使用者。
- **平台相容性是時間點量測**：Instagram、Threads、X、Bilibili、YouTube 的讀取依賴頁面結構與 yt-dlp 版本；隨附測試證明「對當時擷取的頁面正確」，不證明現在的網站仍然相同。
- **GUI 圖片是瀏覽器渲染**：README 的四張畫面由 vite 開發伺服器在瀏覽器擷取，不是 Electron 視窗的截圖。
- **安裝檔未簽章、由原作者環境建置**：本 repo 沒有可重現建置的宣稱；來源與安裝檔的對應只靠 `BUILD.json` 的 commit 與本文件的雜湊。
- **公開版略過的 40 項測試**所驗證的行為（對真實貼文資料的解析）在這個 repo 裡沒有證據；它們在原 repo 通過。
- **`mfp sheet` 的格數、閾值是經驗值**：常數與其理由寫在 `src/mfp/sheet.py` 與 D-167，沒有在大量真實影片上做統計驗證。

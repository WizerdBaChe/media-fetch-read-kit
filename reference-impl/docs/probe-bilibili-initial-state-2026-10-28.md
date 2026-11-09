# Bilibili 抓取失效調查（2026-10-28）

## 結論

- 失效點在**取得影片資訊 (metadata extraction)** 這一步，不在 CDN 傳輸。yt-dlp 讀不到頁面裡的 `window.__INITIAL_STATE__`，連下載網址都還沒拿到就停了。
- **不需要走 CDN 換線，也不需要公開中繼 (public relay / 解析站)。** 上游已有修補方向：改從 Bilibili 自己的 API `x/web-interface/wbi/view/detail`（WBI 簽章）拿影片資料，不再依賴頁面內嵌狀態。
- 修補尚未進 yt-dlp 正式版：PR [#17898](https://github.com/yt-dlp/yt-dlp/pull/17898)（pr_author，`pr_author:fix/bilibili`，開啟、待審，需 2 位 approve）；問題單 [#17894](https://github.com/yt-dlp/yt-dlp/issues/17894)（2026-10-22 開，澳洲等地回報同症狀）。

## 本機實測

| 測項 | 結果 |
|---|---|
| `mfp probe BV1DemoV4ex1`（PATH 上的 yt-dlp 2026.08.18） | FAIL `upstream_structure_change`：`Unable to extract initial state` |
| yt-dlp 2026.08.18，`BV1DemoX7eB2` | 同上 |
| yt-dlp **2026.10.26**（最新穩定版，scratch venv），`BV1DemoV4ex1` / `BV1DemoX7eB2` / `BV1Demo9x7Gj` | 3/3 同樣失敗 |
| 直接 GET 影片頁（無 cookie） | HTTP 200，解壓後僅約 10 KB，`<title>` 為空，頁面只有 `window.__INITIAL_STATE__` 的**讀取**、沒有**賦值**，並載入 `risk-captcha-sdk`；即伺服器回的是空殼頁 |

判讀：不是版本過舊（最新版同樣失敗），也不是 mfp 的程式問題；是 Bilibili 對非瀏覽器請求不再於頁面內嵌資料。上游貢獻者也判讀為機器人偵測 (bot detection)，且 cookie、偽裝 (impersonation) 對部分回報者無效。

## 與 CDN／中繼的關係

- 另一條上游問題 [#17847](https://github.com/yt-dlp/yt-dlp/issues/17847)：`upos-sz-mirrorcosov.bilivideo.com` 回 HTTP 567（Tencent EdgeOne 防火牆頁），解法是帶 `Range: bytes=0-` 或改用 `akamaized.net` 主線。mfp 的 `download.py` 每個請求本來就自帶 `Range`（`download.py:648`）並沿用來源 headers（D-73），這條**大概率不影響我們**——但因 probe 階段已失敗，本輪無法實測，屬推論。
- D-139（換 CDN 鏡像改善台灣速度）仍是「評估未建」，與本次失效無關。
- 公開中繼／第三方解析站：會把使用者的請求與網址交給不明第三方，與本專案「不登入、本機優先」的立場 (D-2) 衝突，且修補路徑已存在，不建議。

## 本輪未做（與原因）

- 帶 cookie 預熱、改 UA 重打頁面與 API：被自動權限檢查判為規避機器人偵測而拒絕，未執行。
- 安裝 PR #17898 分支來驗證修補：第一次被權限檢查拒絕；之後經使用者同意已執行，結果見「追測」一節。

## 追測：PR #17898 分支（使用者同意後，同日）

隔離 venv 安裝 `git+https://github.com/pr_author/yt-dlp@fix/bilibili`，分支頭 `e88263195a928487cd1802f1a626931f738db5e3`，版本字串 2026.10.21。未改 mfp、未動 mfp 設定。

**探測 (`-J --skip-download`)：3/3 成功**

| 影片 | 結果 |
|---|---|
| `BV1DemoV4ex1` | rc=0，764.6 s，15 種格式，最高 1080p |
| `BV1DemoX7eB2` | rc=0，409.4 s，15 種格式，最高 1080p |
| `BV1Demo9x7Gj` | rc=0，776.8 s，15 種格式，最高 1080p |

**傳輸（照 mfp 的做法：用格式自帶的 headers、不帶 Cookie，每台主機抓 1 MB）**

| 主機 | 帶 `Range: bytes=0-1048575` | 不帶 Range |
|---|---|---|
| `upos-sz-mirrorcosov.bilivideo.com` | 206，1.0–2.6 s／MB（3/3） | **HTTP 567**（3/3） |
| `upos-hz-mirrorakam.akamaized.net` | 206，0.3–0.4 s／MB（3/3） | 200（3/3） |

判讀：
- #17847 的 567 在台灣也出現，觸發條件就是**沒帶 Range**。mfp 的 `transfer_stream` 每個分段都帶 Range（`download.py:648`），`probe_total_bytes` 也帶 `bytes=0-0`（`download.py:472`），所以**mfp 的傳輸端不受 567 影響**：路徑已驗證，但還沒在 mfp 本身跑過端到端。
- `akamaized.net` 在這三次都比 `mirrorcosov` 快約 3–8 倍。各只取一次樣，只能當 D-139 的初步資料，不能拿來下結論。
- 結論不變：**修好探測（等 PR 合併）就夠了，不需要換 CDN 或找中繼。**

## PR #17898 具體改了什麼

拿兩個已安裝版本的 `yt_dlp/extractor/bilibili.py` 直接比對（2026.10.26 穩定版 vs 分支頭 `e8826319`），改動只在 `BiliBiliIE`：

1. **頁面沒資料時，改用 API 的回應當資料來源。** 舊程式碼在找不到 `__INITIAL_STATE__` 時，其實**已經**會呼叫 `x/web-interface/wbi/view/detail`（帶 WBI 簽章），但只拿它的 `redirect_url` 判斷是不是番劇，不是就直接丟出 `Unable to extract initial state`。新程式碼把同一份回應的 `data.View` 當成 `video_data`，`data.Tags` 拿來當標籤，然後照常往下走。換句話說，修補沒有新增任何請求，只是不再把已經拿到的資料丟掉。
2. **欄位改從 `video_data` 讀。** 上傳者、按讚數、縮圖、長度原本讀 `initial_state['upData']`、`initial_state['videoData']`，現在從 API 的 `owner`、`stat`、`pic`、`duration` 讀，兩條路徑共用。
3. **分 P 清單**：`video_data` 本身帶 `pages` 就直接用，沒有才另外呼叫 `x/player/pagelist`；每一 P 的組裝拆成新方法 `_extract_part`，播放清單改成懶載入（`InAdvancePagedList`）。
4. **網址比對放寬**：`_VALID_URL` 接受 `/en/video/…`、`/zh-Hans/video/…` 這類語系前綴（對應 #17879）。
5. **格式的 `http_headers`** 從 `{'Referer': <影片網址>}` 改成固定的 `{'Referer': 'https://www.bilibili.com/'}`。mfp 透過 D-73 的白名單帶 `Referer`，不受影響。
6. **代價**：節慶頁 (festival) 只能在頁面資料還在時才認得出來；走 API 路徑時一律當成一般影片。
7. **沒有改的**：播放網址仍走 `x/player/wbi/playurl`。這個分支**沒有**加 `Range` 標頭（#17847 裡的 Range 修補只是 pr_author 本機的實驗），所以 yt-dlp 自己下載時仍可能在 `mirrorcosov` 碰到 567。mfp 的傳輸是自己做的，不受影響。

## 可選路線

1. **等上游合併**（最省事）：合併後 `pip install -U --pre yt-dlp`，再跑上面三支影片。
2. **使用者同意後，在隔離 venv 試裝 PR #17898**，驗證修補對台灣 IP 是否有效。
3. **自建後備路徑**：在 `ytdlp` adapter 遇到 `Unable to extract initial state` 時，改走 Bilibili 官方 API（同 PR 的做法）。屬新功能，需要設計與裁定，且會跟上游重工。

**2026-10-29 更新：已採路線 3**（使用者：「先照那個做法改一下，我會用到，要等太久了」），見 D-168 與
`src/mfp/adapters/bilibili_api.py`。PR #17898 當天仍未合併。上游合併並升級 yt-dlp 後，這條後備路徑不會再被觸發，不必拆除。

## 來源

- https://github.com/yt-dlp/yt-dlp/issues/17894
- https://github.com/yt-dlp/yt-dlp/pull/17898
- https://github.com/yt-dlp/yt-dlp/pull/15135
- https://github.com/yt-dlp/yt-dlp/issues/17847

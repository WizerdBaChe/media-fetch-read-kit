# PIM + 語意契約 — 輸出來源分流與工具分級

- 日期：2026-09-01
- 分級 (tier)：**全梯 Full-ladder** — 驅動因子：多子系統、磁碟資料搬遷、第二執行者（後續 session 施工）
- 上游：`docs/concept-output-provenance-2026-09-01.md`（CIM 位置，四項裁決＋完整確認）
- 下游：`docs/psm-output-provenance-2026-09-01.md`
- 本文語言：概念與理由用中文（使用者在這裡介入）；glossary 詞、`INV-*` 代號、型別與狀態名用英文（下游逐字引用）

---

## 1. 使用者裁決（本輪已定，不再重開）

| # | 裁決 | 出處 |
|---|---|---|
| R1 | mfp 的 output 只保留使用者手動下載的項目；分析用到與產出的另外放。**判準是來源 (provenance)，不是檔案屬性** | 使用者 2026-09-01 |
| R2 | 全域檢索只做「分析過什麼」的路由，不明示內容 | 同上 |
| R3 | `brief` 要進桌面 | 同上 |
| R4 | UAT 依 `ops/references/uat.md` 重寫 | 同上 |
| R5 | 分岔一＝**C**（brief 抓的圖算分析產物） | 同上 |
| R6 | 分岔二＝**甲**（桌面只做 tool 那一半，D-88 完好） | 同上 |
| R7 | 分岔三解讀正確（只治跨樹分流，不治 D-122 內層） | 同上 |
| R8 | brief 一分為二：mfp 內的 pipeline＋延伸工具，以及一個**反向依賴 mfp** 的獨立 brief 工具 | 同上 |
| R9 | mfp 維持輕量與正確分級，不做一站式 | 同上 |
| R10 | 一次整理＝cleaned raw data，二次整理＝**asset**；兩者目標點位不同、索引標記不同。二次整理的收納要評估是新 skill 還是同 skill 的不同 mode | 使用者 2026-09-01（追加） |

---

## 2. 來源模型 (provenance model) —— 本設計的支點

**一句話的語意**：磁碟上每一個檔案都能回答「**誰要我存在**」，而那個答案決定它在哪棵樹。

| 類別 | 定義（誰要它存在） | 樹 |
|---|---|---|
| **A** manual download | 使用者在佇列裡指名要的東西 | `<outputRoot>/<platform>/<author>/<date>_<postId>/` |
| **B** analysis intermediate | 某個分析動詞為了完成工作才去取得的 | analysis store |
| **C** analysis product | 某個分析動詞產出的 | analysis store |
| **D** refined reference | 使用者手改後沉澱下來、會被後續分析引用的 | reference store |
| **E** engine asset | 引擎要用的模型與權重 | 不屬於輸出，離開 outputRoot |
| **F** user-supplied source | 使用者自己放進來要被分析的來源檔 | inbox |

**B 與 C 同棵樹、不同角色**：兩者都因分析而存在，差別只在一個被消費、一個被產出。
分成兩棵樹會讓「這次分析用到什麼」跨樹，而那正是要能一起看見的東西。

**D 獨立於 C**，這是 R2 的物理基礎：C 是 rough，D 是 reference。
今天 `_glossary.json` 與 `_fillers.json` 跟 rough 產物平放在同一層，是分類錯誤。

---

## 3. 所有權模型 (ownership model) —— R8 / R9 的語意

### 3.1 分級判準：**這一步需不需要模型**

| 層 | 內容 | 跑模型？ |
|---|---|---|
| **mfp core** | `probe` `fetch` `doctor` `serve` `install-path`＋naming／winpath／errors／budget／redact／**analysis store** | 否，且**永不** (INV-P8) |
| **extension**（住在 mfp 裡） | 引用長圖、逐字稿家族、文件翻譯、**brief 的取得與落點** | 否 |
| **standalone tool**（反向依賴 mfp） | **brief 工具**：產品迴圈、AI 契約、lane 語意、精煉層 | 迴圈需要，但**不是由它執行**——由呼叫端的模型執行 |

### 3.2 兩個 brief 的接縫（R8）

| | mfp 內的 brief | 獨立的 brief 工具 |
|---|---|---|
| 是什麼 | 一個 pipeline 階段 ＋ 一個延伸工具的門 | 一個產品 |
| 負責 | **取得 (acquisition) 與落點 (destination)** | **迴圈與它的意義** |
| 具體 | 抓圖、收脈絡、開好分析資料夾、把解說附加進去 | 何時該解說、lane 怎麼判、提示詞、rough→refined |
| 依賴方向 | 被 mfp 擁有 | **呼叫 mfp** |

> **解讀聲明**：R8 的「相同的兩項，但所屬不同」本文讀為「pipeline 與門這兩件事在兩邊各有一份，
> 但 mfp 那份只到取得與落點為止」。
> **隔離點 (isolation point)**：若讀錯，翻轉點是 `brief-save` 這一個 verb——
> 把它從 mfp 移到獨立工具，`mfp brief` 就退化成純粹的「帶脈絡的抓取」。單一 verb 的翻面，不影響其他里程碑。

### 3.3 AI 直接調用掛在哪（本文的評估結論）

**掛在 brief 工具上。** 理由是可量測的，不是偏好：

- 引用長圖／逐字稿／文件翻譯**少了模型仍然完整**；brief **少了模型閉不上迴圈**。
- 所以 brief 的 agent 契約是一個**產品迴圈**，其餘的是**能力**。迴圈屬於產品，能力屬於工具。
- 現況佐證：`skill/SKILL.md` 658 行教 19 個 verb，brief 只佔約 70 行。
  一個 agent 為了解說一篇貼文要讀完整份抓取契約——這就是分級錯誤本身。

**mfp 保留的 agent 面收薄**：只講核心契約（`probe`／`fetch`、輸出佈局、錯誤碼、預算）。
延伸工具在 mfp 的契約裡只**列名與指路**，不教用法。

---

## 4. Glossary（英文詞，下游逐字引用）

| 詞 | 意義 |
|---|---|
| `provenance` | 一個檔案存在的原因，取值 A–F（§2）。決定樹，且**不可由副檔名推得** |
| `download tree` | A 類專屬樹。今天的 `<platform>/<author>/…` |
| `analysis store` | B＋C 的樹。今天 `runs.py` 管的東西，本輪從「逐字稿的家」推廣成「分析的家」 |
| `analysis run` | store 裡的一個資料夾＝一次分析。`_source.json` 是它的身分 |
| `reference store` | D 類的家 |
| `inbox` | F 類的家 |
| `legacy store root` | 只讀、只被索引走訪、永不再寫入的舊 store（`逐字稿/`、`_captions/`） |
| `analysis index` | R2 的路由。三欄，見 §6 |
| `producing verb` | 產出這個 run 的動詞，記在 `_source.json` |

---

## 5. 不變式 (invariants) —— 寫成資產的性質，不是給人的提醒

| ID | 性質 | 為什麼 |
|---|---|---|
| **INV-P1** | download tree 底下的檔案，存在的唯一原因必須是使用者指名下載。**任何工具不得以副作用寫入該樹** | 今天 `stack` 抓的影片與手動下載的影片在磁碟上無法區分（已實測） |
| **INV-P2** | 分析動詞取得或產出的任何檔案，都落在某個 analysis store 內 | R1 |
| **INV-P3** | `--out` 可以換一個 store root，**不得**讓分析產物落在任何 store 之外 | 這條一補，D-136 拒絕索引的主要理由消失（§6） |
| **INV-P4** | 身分在 `_source.json`；資料夾名純給人看，不得有任何東西依賴它 | D-122 保留 |
| **INV-P5** | 重跑永不寫進已存在的 analysis run | D-122 保留 |
| **INV-P6** | analysis index 只有**路由欄位**：來源、producing verb、指標、`tier`、以及升格後的外指指標。**不得含摘要、片段或任何內容** | R2 + R10 |
| **INV-P7** | analysis index 可由走訪 store 完全重建。它是快取，**永遠不是真相** | D-136 反對「第二個會說錯話的東西」；快取語意讓它不能說錯 |
| **INV-P8** | mfp **不執行模型** | D-88，本輪升格為分級判準 |
| **INV-P9** | extension 可以依賴 mfp core；**mfp core 不得指名任何 extension** | R9 的可執行形式：反向指名一出現就是膨脹 |
| **INV-P10** | provenance 不得由副檔名或路徑字串推得，必須由**寫入者宣告** | R1 的「不是檔案屬性」 |
| **INV-P11** | mfp **不得指名任何資產庫**（AssetVault／domain pack／KnowledgeVault／rules）。它只記 `tier` 與一個外指指標，不知道指標的另一端是什麼 | R10：升格的治理已經有主，mfp 抄一份就會過期（INV-P9 的同一形狀，高一層） |

---

## 6. analysis index 契約（R2）

**它回答的唯一問題**：這個來源，有沒有人分析過，用哪個動詞，東西在哪。

```
source_key   ← 解析後的來源路徑或 URL，與 store 的快取鍵同一個
verb         ← producing verb
pointer      ← analysis run 的資料夾路徑
tier         ← "raw" | "asset"          （R10）
promoted_to  ← 升格後東西去了哪，字串指標，可空（R10）
```

**它不回答**：分析出什麼、好不好、摘要是什麼。要知道就順著 pointer 過去。

### 6.1 `tier` —— 一次整理與二次整理在索引眼中的差別（R10）

| tier | 是什麼 | 住哪 | 誰治理 |
|---|---|---|---|
| `raw` | 一次整理的產物＝**cleaned raw data**。brief 的解說、逐字稿、整理稿都在這一層 | analysis store | 本專案 |
| `asset` | 二次整理後**值得被引用**的東西 | **不在本專案**：AssetVault／domain pack 的 `references/`／概念 vault／rules | 各自既有的主 |

**升格 (promotion) 的治理已經有主，mfp 不接手。** 四store分類法（使用者裁決 2026-08-16）
已經指派：具體素材 → `<WORKSPACE>/AssetVault`；任務觸發的專業領域 → knowledge-pack skill，
由各自的 `INTAKE.md` 治理；抽象概念 → 與 AssetVault 刻意分開的概念 vault。
`asset-vault` 技能自己的契約還寫著「三個模式都等明確要求，不自行觸發」。

**所以二次整理是 brief 工具那個 skill 的一個 mode，不是新 skill**（D-148）：
新 skill 得把三個既有主已經持有的治理再寫一遍，而那份副本會過期——
這正是 INV-P9 針對的失效形狀，只是高一層。

**mfp 的貢獻只有一欄。** `tier` 是路由不是內容，所以 INV-P6 成立：
讀的人仍然只知道「有這件事、它是哪一級」，要讀還是得順著指標過去。
**本輪不建任何升格機制**，只建讓它可被表達的那一欄，以及把它擋在 mfp 外面的那道縫（INV-P11）。

**D-136 依它自己寫下的條件重開**：其原文的重開觸發是「有東西需要在不讀資料夾的情況下列舉衍生檔」，
R2 就是那個東西。其反對理由則被 INV-P3 與 INV-P7 各消掉一條：
`--out` 不再能造成部分索引；索引是可重建的快取，不是第二份真相。

**legacy store root 一併被走訪**，所以 `逐字稿/` 與 `_captions/` 裡的舊產物在索引裡看得見——
這是 P-60（`_captions` 被孤立）的正面修補。

---

## 7. 狀態與邊界情形

| 情形 | 語意 |
|---|---|
| 同一來源被分析兩次 | 兩個 analysis run，兩筆索引。INV-P5 保證前一次不被動到 |
| 使用者手動下載了一篇已被 brief 分析過的貼文 | download tree 一份、analysis store 一份。**這是 R5 的已知代價，接受** |
| `--out` 指到 store 之外 | 拒絕（INV-P3），錯誤碼具名 |
| 索引與磁碟不一致 | 磁碟為準，索引重建（INV-P7） |
| 舊 `逐字稿/` 資料夾 | legacy store root：只讀、被索引、永不再寫 |
| `_staging/`（`src/` 內無任何引用、實測為空） | 封存 |

---

## 8. 驗證閘 (verification gate) — 全梯的 HARD gate

### 8.1 追溯矩陣

| 裁決 | 語意落點 | 施工落點（PSM 里程碑） |
|---|---|---|
| R1 | §2 來源模型、INV-P1/P2/P10 | M1, M2 |
| R2 | §6 索引契約、INV-P6/P7 | M3 |
| R3 | §3.2 mfp 側的門 | M4 |
| R4 | — | 每個里程碑的 acceptance |
| R5 | §7 第 2 列 | M2 |
| R6 | INV-P8、§3.1 | M4 |
| R7 | §2 只治跨樹；D-122 內層不動 | M1（明列為非目標） |
| R8 | §3.2 ＋隔離點 | M4, M5 |
| R9 | INV-P9、§3.3 | M5 |
| R10 | §6.1、INV-P6/P11 | M3（`tier` 欄）、M5（`brief.md` 的 promote mode 縫） |

**反向**：M1–M5 每個都對得到至少一項裁決，無孤兒。

### 8.2 語意落差登記 (gap register)

| # | 落差 | 嚴重度 | 處置 |
|---|---|---|---|
| **V-1** | INV-P10 說 provenance 由寫入者宣告，但 `runs.place` 現在**依副檔名**路由 | 需釐清 | **不衝突**：`place` 路由的是 run **內部**的排列（R7 已裁定不治）。但函式的 docstring 現在寫著「by extension and by nothing else」，會被下一個讀者誤讀成跨樹判準——**PSM 必須改寫該 docstring**，否則 INV-P10 與程式碼自述矛盾 |
| **V-2** | D-89「一次抓取、一個階，分析用與保存用同一份」在 R5 之後，那一份落在 analysis store；使用者若日後想「保存」該貼文，A 樹沒有它 | 需使用者裁決 | **本輪不解**。列為 open question §9-1。不阻擋：現況本來也只有一份 |
| **V-3** | `逐字稿` 這個名字命名的是格式，不是來源類別 | 應修 | M1 改名為 analysis store，`逐字稿/` 降為 legacy store root |
| **V-4** | E 類（`_models/`，含指向鄰居專案的 junction）離開 outputRoot 會動到已知的 standing hazard | 應修 | **本輪不做**（concept §6 已列非目標）。E 類的分流延後，不阻擋 A/B/C/D/F |
| **V-5** | F 類 inbox 尚無任何實作，而磁碟上已經有一個 F 類檔案 | 應修 | M1 建立 inbox，並把根目錄那支 `.aac` 列入搬遷報告（不自動搬，見 PSM） |

**閘門判定**：無 (a) 追溯孤兒、無 (b) 矛盾、無 (c) 無法實作的模型缺陷。
V-1 是**文件與程式碼自述的矛盾**，已指派給 M1 的具體動作，不留在模型層。
→ **通過，可進 PSM。**

---

## 9. 開放問題（不阻擋施工，但要使用者知道）

1. **V-2**：被 brief 分析過的貼文，使用者日後想把它當「收藏」時，A 樹裡沒有。
   要不要一個「升格為手動下載」的動作？本輪不做，也不預留格式（R2 的教訓：不為未定案的層預先設計）。
2. **D 類 reference store 的形狀**未設計。R2 只裁定了 rough 與 refined 的分界，
   refined 長什麼樣是另一個題目。本輪只把 `_glossary.json`／`_fillers.json` 移到它自己的層，不改格式。
3. **獨立 brief 工具的落地位置**（獨立 repo？`<WORKSPACE>/` 下的新專案？）尚未裁決——
   PSM 的 M5 只做到「可以被抽出去」的邊界，不做搬遷。

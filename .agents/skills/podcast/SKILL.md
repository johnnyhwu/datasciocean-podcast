---
name: podcast
description: 把 Johnny 部落格的一篇技術文章做成完整的 podcast，預設只出中文版，英文版要使用者明講才做。使用者說「我想把 XXX 文章轉成 podcast」「做一集 XXX」「做個英文版」時使用。涵蓋更新與深讀文章、設計敘事弧線與寫逐字稿 JSON、結構驗證與雙維度冷讀、Gemini TTS 合成、Whisper 回轉驗證、純 numpy 混音與 -19 LUFS 正規化、輸出交付檔與 show notes，以及公開前的發布 dry-run。
---

# 製作一集 DataSci Ocean Podcast

**核心標準：** 前 60 秒強鉤子抓聽眾、口語自然像真人在跟工程師朋友深度聊天而非唸稿、敘事有起承轉合與張力、邊通勤就能真正聽懂核心洞見並想訂閱下一集。

**預設只出中文版。** 沒指定語言就只做中文；英文版要使用者明講才做。下面標「每個語言」的步驟，有出的語言都要各走一次。

`<slug>` 的格式與新編號怎麼取，照 `AGENTS.md`「集數命名規則」。角色分工、授權與紅線也在 `AGENTS.md`，這裡不重複。

```
episodes/<slug>/   meta.json、zh.json、（選用）en.json     進版控
out/<slug>/zh/     音檔、報告、SHOWNOTES.md                不進版控
```

## 工作模式：預設一路做完

**從頭做到步驟 10 才停下來交付總結。** 冷讀與 `validate.py` 通過後直接合成，不停等報價。使用者明講「逐步確認」「逐字稿先給我看」時，才切回逐步模式。
一路做完不代表跳過 gate：`validate.py` 的 `✗`、冷讀共通卡點、`verify.py` 的異常都必須處理乾淨。步驟 7 表中寫「請使用者耳聽」的項目不擋流程，列進交付總結即可。

---

## 步驟 1：更新並深讀部落格文章

每一集開工前先拉最新版 submodule（worktree 與 `.env` 軟連結照 `AGENTS.md`「開工與收工」）：

```bash
git submodule update --init --remote blog
```

`blog` 指標會因此變動，跟這一集一起 commit 即可；`blog/` 裡的檔案絕不修改。

文章在 `blog/content/posts/<category>/<slug>/index.zh-tw.md`（`<category>` 多為 `paper-intro` 或 `ai-concept`，要填入 `meta.json` 才能組對原文連結）。找不到時用：
`find blog/content/posts -name "index.zh-tw.md" | grep -i <關鍵字>`
若仍找不到，先問使用者是否還沒 push，**不要讀外部本機副本**。

**整篇讀完再規劃敘事，重點挖掘四類素材：**
1. **數字與原圖核對：** `{{< image >}}` 的 `alt`/`caption` 常含關鍵數據；**要唸出來的關鍵數字，務必用 Read 看文章目錄裡的原圖核對**，並重算原文的平均、百分比與排序。
2. **表格裡原文沒寫的規律：** 主動從原圖／表格找「一聽就懂」的隱藏規律（例如某模型不管配誰分數差距都不到 0.3%）。這是節目比原文多給的獨家價值，講的時候說明是自己看表格發現的。
3. **作者的批評、質疑與推論：** 這些是 `critique` / `opinion` 的靈魂素材，也是 DataSci Ocean「說論文沒說的真話」的招牌。
4. **原文自相矛盾處（不放進節目）：** 沒有論文全文，不替原文裁決。遇到數字前後不一致、圖說跟原圖對不上、結論與表格衝突，**稿子裡刻意略過那一點**，並記下來於交付總結列出（不要悄悄刪掉，也不要改部落格）。

---

## 步驟 2：讀寫稿心法並先定敘事藍圖

動筆寫 JSON 前，**必讀** `.agents/skills/podcast/reference/` 下的：
- `NARRATION.md`（聽覺敘事與真人聊天心法；出英文版必讀第八節）
- `NORMALIZATION.md`（逐字稿正規化規則）
- `SHOWNOTES.md` 的「章節標題」一節（`chapter` 在寫稿時就要標）

其餘到了該步驟再讀：`COLD-READ.md` 與 `SHOWNOTES.md` 全文（步驟 5.5、5.6）、`GEMINI-TTS.md`（合成異常或額度用完時）。

**先畫藍圖與字數預算，絕不照文章標題平鋪直敘！** 在動筆寫 `zh.json` 前，先確定這五件事：
1. **目標時長與字數預算（避免初稿偏短或灌水）：**
   - 依原文素材量決定目標時長：標準 **20–40 分鐘**（原文若真的偏短如 < 7,000 字，可自然落在 15–20 分鐘，絕不灌水）。
   - **動筆前先配字數：** 中文以約 **300 字元/分鐘**估（20–30 分鐘 → **6,000–9,000 字元**、約 55–75 beats），英文以約 **850 字元/分鐘**估。先依 `NARRATION.md` 第二節的時間占比把總字數分到四幕，避免寫完初稿才發現低於目標。實際長度以 `validate.py` 第一行印出的估算為準。
2. **前 60 秒的衝突鉤子：** 最反直覺的實驗結果、最荒謬的現場插曲、或最顛覆常識的對比是什麼？
3. **四幕劇弧線：** 每一幕各放什麼、第一個小兌現在哪、預期在哪裡埋下又在哪裡打破（`NARRATION.md` 第二節）。
4. **整集要記的三個數字（最多 3 個）：** 帶基準（從多少到多少），其餘數字一律口語模糊化（「將近七成」「快翻倍」）。
5. **最可能讓聽眾滑走的工程細節：** 哪些實作細節該壓成一句比喻？哪些術語跟主線無關直接刪？

---

## 步驟 3：寫中文版 `episodes/<slug>/zh.json`

JSON 陣列格式：
```json
[
  {
    "id": "b00_hook",
    "role": "hook",
    "beat": "簡短說明這段的作用",
    "style": "<骨幹句>。<情境語氣>",
    "text": "<逐字稿>",
    "chapter": "<選填，整集標 3–5 個在主要轉折/signpost 段，00:00 開場章自動補，寫法見 SHOWNOTES.md>"
  }
]
```

### 黃金前 60 秒（`validate.py` 硬檢查前四段 role）

| id | role | 長度 | 一句話標準（完整寫法與範例見 `NARRATION.md` 第一節） |
|---|---|---|---|
| `b00_hook` | `hook` | 20–35 秒 | 第一口氣就丟出衝突或反直覺事實，不劇透、不慢熱。 |
| `b01_identity` | `identity` | 10–15 秒 | 「這裡是 DataSci Ocean，我是 Johnny。」接當集核心問題。**絕不提 AI 語音。** |
| `b02_promise` | `promise` | 15–20 秒 | 聽完會打破什麼直覺、帶走哪 2–3 個真收穫，不套固定句型。 |
| `b03_roadmap` | `signpost` | 10–15 秒 | 2–3 句大弧線加一句安心感，**絕不報 6–7 站流水帳**。 |

**中文稿 `b01_identity` 的 `style` 尾端必須接上 `brand.NAME_HINT` 的原句**（在 `pipeline/brand.py`，直接複製）。沒有它，複製聲音會把節目名念糊；`validate.py` 會擋。

### 篇幅與節奏

- **長度跟著素材走：** 寧願把洞見講透也不要湊時間灌水。
- **打破「第一站／收一下」機械循環：** 滿足 `validate.py` 的結構約束（連續解說 ≤ 4 段、`recap` ≥ 2、`signpost` ≥ 3），但**嚴禁每段都用「第 N 站：…」「收一下：…」開頭**。轉場用問題、反差或鏡頭切換；收攏用一句話定錨 + 開放迴圈（Open Loop）推進下一幕。
- **口語自然度與嵌入式白話：** 像在咖啡廳跟聰明朋友深聊。短句優先、長短交錯；遇到專有名詞用**嵌入式白話**自然帶過，**封殺「先交代一個詞：XXX」**這類課堂說教句型（完整清單見 `NARRATION.md` 第三節）。
- **⚠️ 插完路標必查相鄰重複：** 把每個 `signpost` 結尾和下一段開頭連起來唸一遍，修掉字面重複與**換句話說的跳針**。

### `style` 風格提示（固定骨幹 + 短語氣尾巴）

這一節是 `style` 寫法的唯一規則；為什麼這樣規定見 `GEMINI-TTS.md` 第二節。

- **第一句必須是固定骨幹**，`tts.py` 靠第一個句號切出它來做提示降級；**提示語言必須與正文一致**，否則降級時口音會跑掉。
  - 中文骨幹（32 字）：`請用台灣人的口音說話，像台北的科技 podcast 主持人那樣。`
  - 英文骨幹：`Speak in a neutral American accent, like the host of a tech podcast.`
- **第二句是語氣尾巴**，以下表為基準，**依該段真實情緒微調**（例如「語氣加快，帶點挖到寶的興奮」），不要整集同 role 全部一字不差。
- **長度：** 中文尾巴最多 17 字，整條不超過 50 字（`b01_identity` 因為接 `NAME_HINT`，是唯一例外）。英文尾巴維持下表的長度，不要再加長。

| role | 中文基準語氣（13–15 字） | 英文基準語氣 |
|---|---|---|
| `hook` | 語氣好奇帶驚訝，像丟個謎題。 | Sound curious and intrigued, pitching a puzzle. |
| `identity` | 語氣親切俐落，像跟朋友打招呼。 | Sound warm and crisp, greeting a friend. |
| `promise` | 語氣有精神，像說這集很值得。 | Sound upbeat and confident, telling a friend why to stay. |
| `signpost` | 語氣俐落輕快，自然轉下個話題。 | Sound crisp and brisk, pivoting to the next beat. |
| `context` | 語氣平穩自然，順順鋪開背景。 | Sound steady and conversational, setting the scene. |
| `mechanism` | 語氣耐心清楚，邊比劃邊拆解。 | Sound clear and engaged, explaining how it works. |
| `analogy` | 語氣輕鬆生動，打個生活比方。 | Sound relaxed and vivid, giving an everyday comparison. |
| `evidence` | 語氣篤定乾脆，就事論事報數。 | Sound grounded and matter-of-fact, stating the numbers. |
| `turn` | 語氣帶點驚訝好笑，揭曉反轉。 | Sound surprised and amused, revealing a twist. |
| `recap` | 語氣沉穩收斂，俐落收攏重點。 | Sound calm and grounded, pulling the thread together. |
| `critique` | 語氣存疑犀利，點出隱藏破綻。 | Sound skeptical and sharp, spotting a flaw. |
| `opinion` | 語氣坦率真誠，講自己的真心話。 | Sound candid and genuine, sharing what you think. |
| `payoff` | 語氣篤定放慢，把答案講透。 | Sound certain and resonant, landing the core answer. |
| `outro` | 語氣溫暖從容，留點餘韻收尾。 | Sound warm and unhurried, wrapping up with resonance. |

---

## 步驟 4：寫英文版 `episodes/<slug>/en.json`（僅使用者明講時）

**骨架沿用、內容重寫。** `id` / `role` / `beat` / `chapter` 標記位置跟中文版一對一對齊，其餘照 `reference/NARRATION.md` 第八節重寫。英文版同樣要走步驟 5 到 9（含冷讀）。

---

## 步驟 5：結構驗證（每個語言）

```bash
uv run python pipeline/validate.py episodes/<slug>/zh.json
```

語言自動判斷；第一行會印出估算長度與**預估合成成本**（交付總結要用）。集數命名也在這裡檢查，`meta.json` 還沒寫時只提醒。
- 所有 `✗` 必修，但**用有張力的內容修**（補反問、轉折或生活畫面），絕不用空洞的「小結一下」湊數。
- 檢查中文稿兩條 `⚠`：「英文術語首次出現」（確認已嵌入式白話、通俗或刪掉）與「單段數字超過 3 個」（只留必記數字）。
- 「正文短於提示」的 `⚠` 通常可放行（`tts.py` 會自動降級）。

---

## 步驟 5.5 與 5.6：合成前雙維度冷讀（每個語言）

**一定要在花 TTS 的錢之前完成。** 做法、prompt 範本、輪數上限與判讀方式都照 `reference/COLD-READ.md`。使用者說「做一集」即授權派冷讀用的 subagent（除非他明講「不要冷讀」）。

1. **步驟 5.5：逐字稿聽覺冷讀**（`COLD-READ.md` 第一節）。修完重跑 `validate.py`。
2. **步驟 5.6：Show Notes 文案與冷讀。** 先依 `reference/SHOWNOTES.md` 寫好 `episodes/<slug>/meta.json`，再照 `COLD-READ.md` 第二節冷讀。抓到期待落差時，**回頭一起修稿子**（特別是 hook、payoff 與收尾），修完重跑 `validate.py`。

兩關的回饋都處理完後，**再跑一次 `validate.py`**（這時 `meta.json` 已存在，才會真的核對集數編號），沒有 `✗` 就直接進步驟 6。

---

## 步驟 6：Gemini TTS 合成（每個語言各跑一次）

先靜默確認金鑰存在（exit 0 才繼續；失敗多半是 `.env` 還沒軟連結），再**放背景執行**：
```bash
grep -q '^GEMINI_API_KEY=.' .env
mkdir -p out/<slug>
uv run python pipeline/tts.py episodes/<slug>/zh.json out/<slug>/zh > out/<slug>/tts_zh.log 2>&1
```

- 模型與音色用 `tts.py` 的預設值，**不要帶 `--model` 或 `--voice`**。
- **耗時：** 一集約 15–40 分鐘，等系統通知完成，不要寫輪詢迴圈。需要看進度時，約每 15 分鐘用唯讀指令查一次：
  `ls out/<slug>/zh/b*.wav | wc -l; tail -3 out/<slug>/tts_zh.log`
- **跑完必看 log 結尾：** 出現「⚠ N 段失敗」就要補齊。`assemble.py` 會**默默跳過沒有音檔的段落**，所以 `b*.wav` 的數量必須等於 beat 數。
- **續跑與重骰只用一種做法：** 刪掉要重骰的 `<id>.wav`（中斷續跑就不用刪），同一個指令加 `--resume` 重跑，只會合成缺的段落。**不要用 `--only`**：它會把 `report.json` 覆寫成只剩那幾段，後面的驗證與混音都會缺段。
- **重骰上限：** 同一段重骰 3 次仍失敗或仍有同樣問題，就停止重骰，改寫該段文字或縮短 `style`（重跑 `validate.py`）再試；還是不行就停下回報，不要缺段硬混。
- **額度用完**（log 出現 `spending cap`、`prepayment credits` 或每日限額）：`tts.py` 會自己停下，處理方式見 `reference/GEMINI-TTS.md` 第一節，不要反覆重試。

---

## 步驟 7：Whisper 回轉驗證與精準修補（每個語言）

```bash
uv run python pipeline/verify.py out/<slug>/zh
```

結果寫回 `report.json`。每次重骰後都要重跑這一步，因為 `tts.py` 會重寫 `report.json` 並清掉舊的轉錄結果。語速門檻的數值在 `verify.py` 的 `SPEED`，中英不同，程式會自動切換。

**STT 是篩選器，不是判官。** 看到標記先讀 `report.json` 的 `transcribed` 判斷。表中「重骰」都指步驟 6 的做法：刪 wav，加 `--resume`。

| 標記／現象 | 處理方式 |
|---|---|
| **提示洩漏**（轉錄出現風格提示文字） | 一定是 TTS 把提示唸出來了，不論位置與語速 → **直接重骰** |
| **專有名詞沒聽到：DataSci／Ocean**（節目名檢查） | **必處理！** 確認 `b01` 的 `style` 有接 `NAME_HINT`，重骰 |
| **STT差異大**（相似度 < 0.90） | 只是提醒，沒有單獨的處理方式 → 看 `diffs` 與 `transcribed`，對應到本表其他列 |
| **疑似漏唸**（轉錄比稿子短 ≥10%） | 正常 ≥96%，低於 90% 幾乎必是跳句 → **直接重骰** |
| **失控**（語速低於下限） | 音檔遠長於文字，多半掛了長靜音或幻聽 → **直接重骰，不用問使用者** |
| **尾巴多出本集相關詞或具體數字** | Whisper 不會憑空編出本集數字，不管語速正不正常都是真的 → **直接重骰** |
| **疑似幽靈音**：結尾重複亂碼或無關內容，但語速正常 | 大機率是 Whisper 幻覺（幾百毫秒塞不下上百字）→ 不急著重骰，剪結尾請使用者聽 |
| **疑似幽靈音** + 語速明顯偏慢 | 音檔真的變長 → **直接重骰** |
| **專有名詞命中率偏低（整集 < 70%）** | 轉錄拼法一致多半是 Whisper 不認識（如 Kev→CAV），拼法每次不同才是念不穩 → 剪 2–3 段放 `out/<slug>/listen/` 請使用者耳聽確認，**不要盲目逐段重骰** |
| **偏慢或過快**（超出正常語速區間） | 刻意留白的金句可以慢 → 請使用者耳聽確認 |
| **同音字差異**（在/再、記/計） | 誤報，忽略 |
| **簡繁／數字／標點差異** | 誤報代表規則有漏 → **修 `verify.py`**，再用 `uv run python pipeline/rescore.py <out_dir> --write` 重算（不重跑 STT） |

英文稿沒有節目名與專有名詞的自動檢查，自己讀 `b01_identity` 的 `transcribed` 確認節目名。

**給使用者試聽規範：** 不要直接 `afplay`，存檔放 `out/<slug>/listen/`（如 `01_term_b12-b16.wav`），給完整路徑並寫明依序在聽什麼，收尾時一併清理。
需要手機試聽的短檔或壓縮檔時，用內建 `afconvert` 轉 32 kbps（純語音就夠）；比較音樂或混音品質時要用 96 kbps 以上：
```bash
afconvert -f m4af -d aac -b 32000 <in>.wav <out>.m4a
```

---

## 步驟 8：混音、正規化與輸出 `.m4a`（每個語言）

```bash
uv run python pipeline/stitch.py out/<slug>/zh          # 選用：先聽純人聲節奏
uv run python pipeline/assemble.py out/<slug>/zh \
  --intro music/intro.wav --outro music/outro.wav --sting music/sting.wav
```

一行完成：混音、純 numpy BS.1770-4 響度正規化（44.1kHz 單聲道、**-19 LUFS**、true peak ≤ **-1 dBTP**）、產出 `MIX.json`、無損 `.wav` 與 128k AAC `.m4a`（透過內建 `afconvert`，**不需另外跑 `master.py`**）。看輸出最後的 LUFS 與 dBTP，確認達標。

- **不要手動帶 `--rate`：** 交付速度統一由 `brand.py` 的 `SHIP_RATE`（或 `meta.json` 的 `ship_rate`）控制；手動帶非交付倍率只產試聽檔、不寫 `MIX.json`。非 1.0x 時只在混音前對人聲做 WSOLA 變速，音樂維持原速。
- **轉場次數自動計算：** 約每 9 分鐘一次（下限 2、上限 5），自動挑最均勻的章節點。
- **成品：** 只有 `out/<slug>/<lang>/<slug>-<lang>.m4a`（上傳用）與 `<slug>-<lang>.wav`（試聽母帶）是成品。
- **已知正常現象：** 英文版偶爾停在 `-19.05 LUFS` 是保 true peak 天花板優先，不要調高目標；Gemini PCM16 偶有 0.007% 滿刻度樣本，正規化會往下壓，不用重錄。

---

## 步驟 9：產出 Show Notes（每個語言）

文案在步驟 5.6 就已寫好並冷讀過。**混音完再跑**，章節時間戳才會讀到 `MIX.json` 的真實位置（片頭與轉場會把時間軸往後推）：

```bash
uv run python pipeline/shownotes.py out/<slug>/zh
```

看它印出的截斷預覽、00:00 開場章與 `⚠`，照 `reference/SHOWNOTES.md` 修 `meta.json` 後重跑。原文連結會自動附 UTM（根目錄契約 6）。

---

## 步驟 10：收尾、開 PR 與交付總結

依序做：

1. **清理暫存檔：** 刪除本次實驗腳本、`out/<slug>/tts_*.log`、`out/<slug>/<lang>/TIMELINE.md`（跑過 `stitch.py` 才有）、`out/<slug>/listen/`（還要請使用者試聽就留著，總結裡註明）、重複母帶、`.DS_Store`（刪前先 `ls` 確認）。
   **保留** `b*.wav`（重骰用）、`report.json`、`MIX.json`、`SHOWNOTES.md`、最終 `.m4a` 與 `.wav`。
2. **成品移到主 clone：** 在 worktree 裡做的，把整個 `out/<slug>` 移到主 clone 的 `out/`。目的地已有同名目錄就停下來問，不要覆蓋：
   ```bash
   MAIN=/Users/johnnyhwu/Desktop/datasciocean/repos/datasciocean-podcast
   [ -e "$MAIN/out/<slug>" ] && echo "已存在，先確認" || mv out/<slug> "$MAIN/out/<slug>"
   ```
   之後要重骰或重混，指令裡的 `out/<slug>/<lang>` 改用這個絕對路徑。
3. **發布 dry-run：** 照 `docs/DISTRIBUTION.md` 第六節步驟 1，驗證 feed 並取得預定上架時間。不需要同意，也不會上傳任何東西。
4. **commit 與 PR：** `git status` 應只剩 `episodes/<slug>/`、`blog` 指標，以及這次有意修改的 skill 或 pipeline。有授權才 commit、合併 `origin/main`、推分支、開 PR（`AGENTS.md`「誰負責什麼」）；沒有授權就留在工作區。
5. **交付總結，然後停下。** 不 merge、不刪 worktree、不加 `--confirm`。

### 交付總結要寫什麼（繁體中文，雙語版分開報；PR 說明也放同樣重點）

1. **最終交付檔：** `.m4a`（上傳用）與 `.wav`（試聽母帶）的**完整絕對路徑**、總長、響度（LUFS 與 true peak）。
2. **驗證報告：** 通過率、平均相似度、重骰了哪幾段、**還有哪幾段請他用耳朵確認以及原因**。
3. **估算花費：** 實際合成的音訊分鐘數 × `COST_PER_MIN`（含重骰），提醒到 Google AI Studio 的 billing 頁看實際金額。
4. **略過了什麼：** 原文矛盾或疑慮處（節目沒講的點），供決定是否回修部落格。
5. **冷讀摘要：** 跑了幾個 agent、抓到什麼共通卡點、修了什麼、哪些改動沒有再驗證、哪些詞拿不準是否通俗。
6. **發布 dry-run 結果**與預定上架時間，並請他決定是否同意發布。
7. **流程反思：** 這次遇到的問題，以及 skill 或 pipeline 可再改進之處。

---

## 交付之後：發布與回執

都照 `docs/DISTRIBUTION.md` 第六節，這裡只記時機：

- **Johnny 明確同意這一集**之後，才執行 `--confirm`。
- **平台出現該集之後**，才產出 `publish-receipt.json`（根目錄契約 1B）。部落格 front matter 由根目錄 `distribute` skill 回補，本 repo 不碰。

---
name: podcast
description: 把 Johnny 部落格的一篇技術文章做成完整的 podcast，預設只出中文版，英文版要使用者明講才做。使用者說「我想把 XXX 文章轉成 podcast」「做一集 XXX」「做個英文版」時使用。涵蓋更新與深讀文章、設計敘事弧線與寫 beats.json 逐字稿、結構驗證與雙維度冷讀、Gemini TTS 合成、Whisper 回轉驗證、純 numpy 混音與 -19 LUFS 正規化、輸出交付檔與 show notes。
---

# 製作一集 DataSci Ocean Podcast

**核心標準：** 前 60 秒強鉤子抓聽眾、口語自然像真人在跟工程師朋友深度聊天而非唸稿、敘事有起承轉合與張力、邊通勤就能真正聽懂核心洞見並想訂閱下一集。

**預設只出中文版。** 沒指定語言就只做中文，`meta.json` 只留 `zh` 區塊；英文版要使用者明講才做。出兩版時，**每個語言都要走完 validate、冷讀與 verify**（下面標「兩版都要」代表「有出的語言都要」）。

一集一個 slug，格式 **`ep<三位數>-<短名>`**（例如 `ep011-is-bash-all-you-need`），短名用小寫英數與連字號、通常對齊部落格文章目錄名；**三位數必須等於 `meta.json` 的 `number`**（`validate.py` 硬檢查）。新集數的編號是現有最大編號 +1：

```
episodes/<slug>/zh.json   episodes/<slug>/en.json   episodes/<slug>/meta.json
out/<slug>/zh/            out/<slug>/en/
```

**路徑形狀不可更動：** `assemble.py` 與 `shownotes.py` 會從 `out/<slug>/<lang>` 反推 slug 與語言去讀 `episodes/<slug>/<lang>.json`。

## 工作模式：預設一路做完

**預設從頭做到尾**，只在**全部做完之後**停下來交付總結（見文末「交付時要告訴使用者」，務必包含實際 TTS 估算費用與本機最終 `.m4a`／`.wav` 完整絕對路徑）。
Gemini TTS 已獲使用者長期授權（2026-12-02），冷讀與 `validate.py` 通過後**直接執行步驟 6 合成，不必停等報價確認**。

使用者明講「逐步確認」「逐字稿先給我看」時，才切回逐步模式。一路做完絕不跳過任何 gate —— `validate.py` 的 `✗`、冷讀共通卡點、`verify.py` 的異常都必須處理乾淨。

---

## 步驟 1：更新並深讀部落格文章

每一集開工前先拉最新版 submodule：

```bash
git submodule update --init --remote blog
```

文章在 `blog/content/posts/<category>/<slug>/index.zh-tw.md`（`<category>` 多為 `paper-intro` 或 `ai-concept`，要填入 `meta.json` 才能組對原文連結）。找不到時用：
`find blog/content -name "*.zh-tw.md" | grep -i <關鍵字>`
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
- 做冷讀前再讀 `COLD-READ.md`；遇到 TTS 異常看 `GEMINI-TTS.md`

**先畫藍圖與字數預算，絕不照文章標題平鋪直敘！** 在動筆寫 `zh.json` 前，先確定這五件事：
1. **目標時長與字數預算（避免初稿偏短或灌水）：**
   - 依原文素材量決定目標時長：標準 **20–40 分鐘**（原文若真的偏短如 < 7,000 字，可自然落在 15–20 分鐘，絕不灌水）。
   - **動筆前先配字數：** 中文約 **300 字元/分鐘**（目標 20–30 分鐘 → 規劃 **6,000–9,000 字元**、約 55–75 beats）；英文約 **850 字元/分鐘**（17,000–25,500 字元）。把總字數先分到四幕（第一幕 20–25%、第二幕 30–35%、第三幕 25–30%、第四幕 15–20%），避免寫完初稿才發現低於目標下限。
2. **前 60 秒的衝突鉤子：** 最反直覺的實驗結果、最荒謬的現場插曲、或最顛覆常識的對比是什麼？
3. **四幕劇弧線：**
   - 第一幕（0–8 分）：現場、賭注 + **前 5–8 分鐘先給一個小兌現**（不能全是背景鋪陳）
   - 第二幕（8–18 分）：核心機制拆解（用生活畫面）+ **埋下一個聽起來合理的預期**
   - 第三幕（18–26 分）：**打破預期、拆論文的台**（實驗設計的洞、隱藏限制、表格裡的真相）
   - 第四幕（26–35 分）：回收開場鉤子 + **提煉聽眾明天就能用的心智模型** + 留餘韻與下集期待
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
    "chapter": "<選填，僅標在主要轉折/signpost 段>"
  }
]
```

### 黃金前 60 秒（`validate.py` 硬檢查前四段 role）

| id | role | 寫法標準（詳見 `NARRATION.md` 第一節） |
|---|---|---|
| `b00_hook` | `hook` | **20–35 秒強鉤子，不劇透。** 禁止「假設你…第一種…第二種…」慢熱情境題；直接把衝突現場或反直覺事實丟進第一口氣。 |
| `b01_identity` | `identity` | **10–15 秒俐落進題：**「這裡是 DataSci Ocean，我是 Johnny。」接當集核心問題。**`style` 必接 `brand.NAME_HINT`**（見下）。**絕不提 AI 語音。** |
| `b02_promise` | `promise` | **15–20 秒高價值承諾：** 口語點出聽完會打破什麼直覺、帶走哪 2–3 個真收穫，不套「這集聽完你會拿到三樣東西。第一、第二、第三」死板句型。 |
| `b03_roadmap` | `signpost` | **10–15 秒三幕精簡路標：** **絕不報 6–7 站流水帳！** 只用 2–3 句交代整集的大弧線，順帶一句輕鬆的安心感（「中間就算分心，每段轉彎我都幫你拉回來」）。 |

### 篇幅與節奏

- **長度跟著素材走：** 寧願把洞見講透也不要湊時間灌水。中文約 260–330 字元/分鐘（30 分鐘 ≈ 9,000 字元），英文約 760–950 字元/分鐘（30 分鐘 ≈ 26,000 字元）。beat 數視素材而定，常見 40–70 段。
- **打破「第一站／收一下」機械循環：** 滿足 `validate.py` 的結構約束（連續解說 ≤ 4、`recap` ≥ 2、`signpost` ≥ 3），但**嚴禁每段都用「第 N 站：…」「收一下：…」開頭**。轉場用問題、反差或鏡頭切換；收攏用一句話定錨 + 開放迴圈（Open Loop）推進下一幕。
- **口語自然度與嵌入式白話：** 像在咖啡廳跟聰明朋友深聊。短句優先（15–25 字）、長短交錯；遇到專有名詞用**嵌入式白話**自然帶過，**封殺「先交代一個詞：XXX」**這類課堂說教句型（完整清單見 `NARRATION.md` 第四節）。
- **⚠️ 插完路標必查相鄰重複：** 把每個 `signpost` 結尾和下一段開頭連起來唸一遍，修掉字面重複與**換句話說的跳針**。

### `style` 風格提示（骨幹固定 + 短語氣尾巴，總長 ≤ 50 字）

提示相對正文太長會讓 Gemini 回空音訊（`tts.py` 靠第一句的句號切出骨幹做降級，所以**第一句必須是固定骨幹**，且**提示語言必須與正文一致**）：

- **中文骨幹（32 字）：** `請用台灣人的口音說話，像台北的科技 podcast 主持人那樣。`
- **英文骨幹：** `Speak in a neutral American accent, like the host of a tech podcast.`

下表 14 種 role 的中文尾巴皆控制在 **13–15 字**（合計 **45–47 字**，穩壓 50 字上限內；僅 `b01_identity` 因必接 `brand.NAME_HINT` 為例外）。**允許依該段真實情緒微調第二句**（例如「語氣加快，帶點挖到寶的興奮」），但中文尾巴勿超過 17 字：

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

**b01 節目名強制規則（`validate.py` 會擋）：**
`b01_identity` 的 `style` 尾端必須接上 `brand.NAME_HINT`：
`「DataSci Ocean」是節目名，用英文清楚地念，Data 和 Sci 分開。`
（避免複製聲音把 DataSci Ocean 念糊。）

### `chapter` 欄位（建議 6–10 個，至少 4 個）

標在主要的轉折／`signpost` 段上，`shownotes.py` 會配時間戳。
- 用**人話、問句或反差**（例如「命令列贏在哪？AI 其實在當場寫小程式」），**不帶「第一站／第二站」前綴**，也不用「總結／結語／進階架構」這類書面或內部詞。
- 不放未在標題或摘要定義過的論文內部名詞。章節標題只是標籤，合成後仍可安全修改。

---

## 步驟 4：寫英文版 `episodes/<slug>/en.json`（僅使用者明講時）

**骨架沿用、內容重寫。** `id` / `role` / `beat` / `chapter` 標記位置跟中文版一對一對齊（`chapter` 文字重寫成自然英文），`text` 重寫不直譯，`style` 換英文骨幹。文化類比、中文詞義解釋、數字寫法與門檻換算見 `reference/NARRATION.md` 第八節。英文版同樣要跑步驟 5、5.5/5.6 冷讀、6、7、8、9。

---

## 步驟 5：結構驗證（兩版都要）

```bash
uv run python pipeline/validate.py episodes/<slug>/zh.json
uv run python pipeline/validate.py episodes/<slug>/en.json   # 若有英文版
```

語言自動判斷；第一行會印出依交付速度換算的長度與**預估合成成本**。同時檢查集數目錄是否符合 `ep<三位數>-<短名>`、編號是否與 `meta.json` 的 `number` 一致（`meta.json` 還沒寫時只提醒）。
- 所有 `✗` 必修，但**用有張力的內容修**（補反問、轉折或生活畫面），絕不用空洞的「小結一下」湊數。
- 檢查中文稿兩條 `⚠`：「英文術語首次出現」（確認已嵌入式白話、通俗或刪掉）與「單段數字超過 3 個」（只留必記數字）。
- 「正文短於提示」的 `⚠` 通常可放行（`tts.py` 會自動降級）。

---

## 步驟 5.5 & 5.6：合成前雙維度冷讀

**一定要在花 TTS 的錢之前完成！** 詳見 `reference/COLD-READ.md`。使用者說「做一集」即授權跑冷讀（除非他明講「不要冷讀」）。

1. **步驟 5.5：逐字稿聽覺冷讀（1 位全新 subagent，1 輪）**
   - 依序貼上 `text`（不給 `style`/`beat`/`role`），請它扮演「邊通勤邊聽的聰明朋友」，從四個維度抓問題：**前 60 秒留存力**、**唸稿感／AI 腔**、**未交代術語或理解斷點**、**聽完帶走的 1–2 個核心洞見**。
   - 拿不準是否通俗的詞，記錄並在最終交付總結中列出請 Johnny 確認；他核准通俗的詞，直接加入 `pipeline/validate.py` 的 `COMMON_TERMS`。
2. **步驟 5.6：Show Notes 文案與冷讀（最多 2 輪，合計最多 6 個 subagent）**
   - 依步驟 9 規則先寫好 `episodes/<slug>/meta.json`（標題、摘要、重點）並帶上 `chapter` 清單做冷讀。
   - 若冷讀抓到「像給純工程師的講義」「看不出跟我有什麼關係」「期待落差」，**回頭一起修稿子（特別是 hook、payoff 與收尾）**，修完重跑 `validate.py`。
3. **進入步驟 6：**
   - Gemini TTS 已獲長期授權，冷讀回饋修完且 `validate.py` 全過後，**直接執行步驟 6 合成，不必停等報價確認**（冷讀摘要與實際估算費用留待步驟 10 交付總結一次回報）。

---

## 步驟 6：Gemini TTS 合成（兩版各跑一次）

開跑前先靜默確認金鑰存在（**絕不印出金鑰內容**）：
```bash
grep -q '^GEMINI_API_KEY=.' .env
```

背景啟動合成，將 log 導到 `out/<slug>/tts_<lang>.log`：
```bash
uv run python pipeline/tts.py episodes/<slug>/zh.json out/<slug>/zh > out/<slug>/tts_zh.log 2>&1
```

- **預設引擎與音色：** 直連 Gemini interactions API、`gemini-3.8-flash-tts` + Johnny 複製聲音 `voice_671rii51x0an`（已寫死在 `tts.py` 預設值，不用額外帶參數）。
- **耗時與背景監控：** 一集約 15–40 分鐘，放背景執行（系統會在完成時通知）。若需定期看進度，約每 15 分鐘用**唯讀指令**查一次：
  `ls out/<slug>/<lang>/b*.wav | wc -l; tail -3 out/<slug>/tts_<lang>.log`
  不要寫輪詢迴圈；若排定時器檢查，**同一時間只留一個**，完成後不再排。
- **斷線續跑：** 中斷後加 `--resume` 沿用已有音檔；單段重骰可先刪該段 `.wav` 再加 `--resume`，或用 `--only bXX_id`。

---

## 步驟 7：Whisper 回轉驗證與精準修補（兩版都要）

```bash
uv run python pipeline/verify.py out/<slug>/zh
```

**STT 是篩選器，不是判官。** 看到標記先讀 `out/<slug>/<lang>/report.json` 的 `transcribed` 判斷：

| 標記／現象 | 處理方式 |
|---|---|
| **提示洩漏**（轉錄出現風格提示文字） | 一定是 TTS 把提示唸出來了，不論位置與語速 → **刪 wav，加 `--resume` 重骰** |
| **節目名沒聽到**（`BRAND_NAMES` 檢查失敗） | **必處理！** 確認 `b01` 的 `style` 有接 `NAME_HINT`，刪 wav 重骰 |
| **疑似漏唸**（轉錄比稿子短 ≥10%） | 正常 ≥96%，低於 90% 幾乎必是跳句 → **直接重骰** |
| **失控語速**（中 < 3.5、英 < 9.0 字元/秒） | 音檔遠長於文字，多半掛了長靜音或幻聽 → **直接重骰，不用問使用者** |
| **尾巴多出本集相關詞或具體數字** | Whisper 不會憑空編出本集數字，不管語速正不正常都是真的 → **直接重骰** |
| **結尾重複亂碼／無關幽靈音，但語速正常** | 大機率是 Whisper 幻覺（幾百毫秒塞不下上百字）→ 不急著重骰，剪結尾請使用者聽 |
| **結尾幽靈音 + 語速明顯偏慢** | 音檔真的變長 → **刪 wav 重骰** |
| **專有名詞命中率偏低（整集 < 70%）** | 轉錄拼法一致多半是 Whisper 不認識（如 Kev→CAV），拼法每次不同才是念不穩 → 剪 2–3 段放 `out/<slug>/listen/` 請使用者耳聽確認，**不要盲目逐段重骰** |
| **偏慢或過快**（中 4.0–9.5、英 11.0–20.0 外） | 刻意留白的金句可以慢 → 請使用者耳聽確認 |
| **同音字差異**（在/再、記/計） | 誤報，忽略 |
| **簡繁／數字／標點差異** | 誤報代表規則有漏 → **修 `verify.py`**，再用 `uv run python pipeline/rescore.py <out_dir> --write` 重算（不重跑 STT；有雙語版時順手 rescore 另一版） |

**給使用者試聽規範：** 不要直接 `afplay`，存檔放 `out/<slug>/listen/`（如 `01_term_b12-b16.wav`），給完整路徑並寫明依序在聽什麼，收尾時一併清理。
需要手機試聽的短檔或壓縮檔時，用內建 `afconvert` 轉 32 kbps（純語音就夠）；比較音樂或混音品質時要用 96 kbps 以上：
```bash
afconvert -f m4af -d aac -b 32000 <in>.wav <out>.m4a
```

---

## 步驟 8：混音、正規化與輸出 `.m4a`（兩版都要）

```bash
uv run python pipeline/stitch.py out/<slug>/zh          # 選用：先聽純人聲節奏
uv run python pipeline/assemble.py out/<slug>/zh \
  --intro music/intro.wav --outro music/outro.wav --sting music/sting.wav
```

一行完成：混音、純 numpy BS.1770-4 響度正規化（44.1kHz 單聲道、**-19 LUFS**、true peak ≤ **-1 dBTP**）、產出 `MIX.json`、無損 `.wav` 與 128k AAC `.m4a`（透過內建 `afconvert`，**不需另外跑 `master.py`**）。

- **不要手動帶 `--rate`：** 交付速度統一由 `brand.py` 的 `SHIP_RATE`（或 `meta.json` 的 `ship_rate`）控制；手動帶非交付倍率只產試聽檔、不寫 `MIX.json`。非 1.0x 時只在混音前對人聲做 WSOLA 變速，音樂維持原速。
- **轉場次數自動計算：** 約每 9 分鐘一次（下限 2、上限 5），自動挑最均勻的章節點。
- **交付判準：** 只有 `out/<slug>/<lang>/<slug>-<lang>.m4a`（上傳用）與 `<slug>-<lang>.wav`（試聽母帶）是成品。
- **已知正常現象：** 英文版偶爾停在 `-19.05 LUFS` 是保 true peak 天花板優先，不要調高目標；Gemini PCM16 偶有 0.007% 滿刻度樣本，正規化會往下壓，不用重錄。

---

## 步驟 9：Show Notes 文案規則與產出（兩版都要）

文案在步驟 5.6 就已寫進 `episodes/<slug>/meta.json` 並通過冷讀；**混音完再跑 `shownotes.py`**，才能讀到 `MIX.json` 的真實時間戳（片頭推後約 6.5 秒、每次轉場推後約 5.4 秒）：

```bash
uv run python pipeline/shownotes.py out/<slug>/zh
uv run python pipeline/shownotes.py out/<slug>/en   # 若有英文版
```

### `meta.json` 結構

```json
{
  "number": 12,
  "article": "blog-article-dir-name",
  "category": "paper-intro",
  "zh": {
    "title": "【名稱】具體且有張力的白話問句或反差",
    "summary": "…",
    "bullets": ["…", "…", "…", "這集沒有做什麼：…"]
  }
}
```
- `article` 是部落格文章目錄名（非 slug）；`category` 預設 `paper-intro`；`ship_rate` 選填。
- 章節少於 4 個會擋掉不產出。

### 文案三道關卡（缺一不可）

1. **不誇大，具體勝過強烈：** 每個標題鉤子與每條重點，都要能指出它在**第幾分鐘被兌現**。禁用「徹底顛覆／最強／震驚／太扯了」等空泛情緒詞；用真實數字、具體反差與實驗矛盾製造張力。
2. **聽得懂（新手與跨領域測試）：** 沒有假設聽眾先看過論文。標題、摘要、重點、章節標題不塞未定義的論文內部名詞。
3. **跟我有什麼關係：** 標題或摘要要能扣回聽眾自己的真實處境（不管是日常用 AI 還是工作做開發），讓人知道為什麼值得花 20–40 分鐘。

### 標題、摘要、重點與標點細則

- **標題：**
  - `【名稱】`放頭端（只放名稱，不加「論文／解析」），方便搜尋與品牌識別；後方立刻接**白話問題或完整反差**（不接第二個術語、不放沒鋪墊的謎語半句）。
  - **截斷比總字數重要：** 看 `shownotes.py` 印出的列表截斷預覽（中文前 25 字、英文前 45 字，**包含開頭 `【名稱】` 在內**），第一個子句要在這個總字數內收尾；若括號內名稱本身很長，後面接的第一句鉤子就必須更精短。
  - 數字必須帶基準，塞不下就放到摘要；不要跟部落格標題一模一樣。
- **摘要（`summary`，約 250 字內）：**
  1. 第一句直接講現象或衝突（能單獨站著，**禁用「這集我們要來聊聊…」**）。
  2. 第二、三句給答案與前提（不吊胃口），同時白話交代標題裡的 `【名稱】` 是什麼，並帶出一個範疇關鍵字。
  3. 一句話扣回聽眾自己 + 校正期待（明講這集不是什麼）+ 最後一句交代先備知識（不需讀過論文或會寫程式）。
  4. 列舉範圍就列全，不要寫「…等四類」卻只列三類。
- **重點條列（`bullets`，3–5 條）：** 每條開頭放現象或問題（不放「我們會討論」），一條最多一個新詞；**最後一條放「這集沒有做什麼」**建立信任感。
- **標點：** 中文 show notes 一律全形標點（`，。？！：；（）`，時間戳、小數點、網址除外）；英文用半形。逐字稿 `text` 不受此限（別為標點重合成）。

---

## 步驟 10：收尾清理與交付總結

**清理暫存檔：** 刪除本次實驗腳本、`out/<slug>/tts_*.log`、`out/<slug>/listen/`、重複母帶、`.DS_Store`（刪前先 `ls` 確認）。
**保留：** `out/<slug>/<lang>/b*.wav`（重骰用）、`report.json`、`MIX.json`、`SHOWNOTES.md`、最終 `.m4a` 與 `.wav`、以及 `episodes/<slug>/`。
`git status` 應只剩本集應 commit 的檔案。**正式 commit 等使用者確認**（除非使用者已明確授權）。

### 交付時要告訴使用者（繁體中文，雙語版分開報）

1. **最終交付檔：** `.m4a`（上傳用）與 `.wav`（試聽母帶）完整路徑、總長、響度（LUFS 與 true peak）。
2. **驗證報告：** 通過率、平均相似度、重骰了哪幾段、**還有哪幾段請他用耳朵確認以及原因**。
3. **預估花費：** 本集估計費用，提醒到 Google AI Studio billing 頁看實際金額。
4. **略過了什麼：** 原文矛盾或疑慮處（節目沒講的點），供決定是否回修部落格。
5. **冷讀摘要：** 跑了幾個 agent、抓到什麼共通卡點（前 60 秒／唸稿感／術語／期待落差）、修了什麼、哪些未再驗證。
6. **流程反思：** 這次遇到的問題，以及 skill / pipeline 可再改進之處。

### 上架（自管 RSS，對外發布要 Johnny 明確同意）

交付總結後，**先跑 dry-run** 讓 feed 能被檢查（不需要同意）：
```bash
uv run python pipeline/publish_rss.py --episode <slug> --lang zh --out-dir <主 clone 絕對路徑>/out
```
把驗證結果和排定的上架時間放進交付總結（新集數預設排到下一個週六台北 09:00）。**Johnny 明確同意後**才加 `--confirm`：先上傳 GitHub Release，把排程寫進發布 repo，更新 `feed/state.json`；到期時由發布 repo 的 Actions 自動編進 feed。架構與設定值見 `docs/DISTRIBUTION.md`。

### 上架後產出發布回執（`publish-receipt.json`）

平台出現該集、取得公開單集連結後，用 `uv run python pipeline/publish_rss.py --episode <slug> --receipt-url <連結>` 產生回執，寫進 `episodes/<slug>/publish-receipt.json`，連同 `feed/state.json` 一起 commit。**欄位以根目錄 `docs/contracts.md` 契約 1B 為唯一來源**，不要照記憶寫：`lang` 填 `zh-tw`／`en`，`duration` 寫成 `"NN min"`。**絕不跨 repo 修改 `johnnyhwu.github.io`**，部落格 front matter 由根目錄 `distribute` skill 回補。

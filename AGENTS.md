# DataSci Ocean Podcast

把 Johnny 的中文技術部落格文章，做成 **20–40 分鐘單人旁白 Podcast**（原文短就做短，絕不灌水）。
**預設只出中文版；英文版要 Johnny 明講才做。** 出兩版時，中英是兩個獨立節目（見「中英兩版與開場」）。

## 北極星目標

每一集都要做到四件事：
1. **前 60 秒強鉤子抓聽眾** —— 開門見山丟衝突、反直覺現場或真實插曲，不慢熱、不唸簡報目錄。
2. **像真人在跟工程師朋友深度聊天，而不是唸稿** —— 有呼吸感、有觀點、有現場反應，絕不說教或套 AI 摘要模板。
3. **敘事有起承轉合與張力** —— 用四幕劇推進（現場與小兌現 → 拆引擎與埋預期 → 破案反轉與拆論文的台 → 解謎與帶走的心智模型）。
4. **邊通勤就能真正聽懂核心洞見，而且想訂閱下一集** —— 聽眾看不到圖表也無法倒帶，卻能帶走 1–2 個明天就用得上的判斷框架。

**聽眾設定：** 對 AI 有好奇心、平常有在用 AI 工具（含工程師朋友與非開發者）、但沒空啃 20 頁論文的聰明人。**不賣弄術語，但也絕不把聽眾當小學生說教。**

**要做一集時，直接呼叫 `podcast` skill**（`.agents/skills/podcast/SKILL.md`）—— 完整步驟、寫稿心法、冷讀與驗證判準都在那裡；這份文件只鎖定專案架構與不可違反的紅線。

---

## 一句話流程

更新 `blog/` submodule 並深讀文章 → 定敘事弧線與寫 `beats.json` → `validate.py` 擋錯 → 合成前雙維度冷讀（逐字稿聽覺診斷 + show notes 文案冷讀，回饋一起修稿）→ Gemini TTS 逐段合成（已獲長期授權，不必停等報價）→ Whisper 回轉驗證與修補 → 純 numpy/scipy 混音與 `-19 LUFS` 正規化 + `afconvert` 轉 `.m4a` → 產出 `SHOWNOTES.md` → 清理暫存與交付總結（含實際 TTS 費用與本機音檔完整絕對路徑）。
有出的語言各走一次，**每個語言都要驗證**。

---

## 技術紅線與環境規範（嚴禁違反）

- **絕不弄髒系統：** 一律使用 `uv run`，套件記在 `pyproject.toml`，Python 版本由 `.python-version` 指定。**嚴禁 `pip install`。**
- **部落格原文一律讀 `blog/` submodule：** 開工前先跑 `git submodule update --init --remote blog`。**不要讀外部本機副本** —— 原文連結指向已發布的版本。
- **零外部音訊系統依賴：** 響度正規化（BS.1770-4）、WSOLA 變速、混音全部由 `numpy + scipy` 自研實作，格式轉換用 macOS 內建 `afconvert`。**嚴禁引入 `ffmpeg`、`sox`、`rubberband`、`pydub`。**
- **TTS 長期授權與成本回報：** Gemini TTS（約 US$0.015/分鐘）已獲使用者長期授權（2026-12-02），**完成冷讀後可直接執行合成，不必停等報價確認**；完成時務必於交付總結與 PR 回報實際預估費用與**本機最終 `.m4a`／`.wav` 完整絕對路徑**。其餘未授權的付費外部 API 仍須先報價再執行。
- **金鑰安全：** 金鑰放在 `.env`（已 gitignore），腳本自動讀取。只需 `GEMINI_API_KEY`；檢查存在時只用 `grep -q '^GEMINI_API_KEY=.' .env`，**絕不印出或改動 `.env` / secrets**。
- **Skill 路徑相容：** `.agents/skills/podcast/` 是唯一來源，**保留 `.claude/skills -> ../.agents/skills` symlink**。
- **權重管理：** Whisper 模型權重放 `~/.cache/huggingface` 共用；若曾測試落選權重，定案後必須刪除。

---

## 定案的技術選擇（不要重新評估）

| 項目 | 定案選擇 | 原因 |
|---|---|---|
| TTS | `gemini-3.8-flash-tts`（直連 Gemini interactions API，`GEMINI_API_KEY`） | 八個引擎實測分數最高；複製聲音只能直連（OpenRouter 已不用） |
| 音色 | Johnny 的複製聲音 `voice_671rii51x0an` | 2026-11-21 定案，以後固定沿用；舊 prebuilt `Zubenelgenubi` 退役 |
| Show notes 文案 | Agent 寫（依 skill 規則 + 冷讀驗證） | 實測比獨立丟給 Gemini 寫更貼合逐字稿、不捏造未講細節 |
| STT 驗證 | `openai/whisper-large-v3-turbo`（走 `mlx_audio`） | 輸出繁體、精度足夠、不拉進 torch |
| 音樂資產 | Jonas Blakewood / Presentation（Pixabay） | 三輪盲測定案，片頭／轉場／片尾同源，見 `docs/MUSIC.md` |
| 響度標準 | `-19 LUFS` 單聲道、true peak ≤ `-1 dBTP` | `-16 LUFS` 是立體聲標準；留 1 dB 餘裕給 AAC 編碼峰值抬升（實測吃 0.2–0.4 dB） |
| 交付速度 | 中英預設皆為 `1.0x`（`brand.py` 的 `SHIP_RATE`；單集用 `meta.json` 的 `ship_rate` 覆寫） | 非 1.0x 時只對人聲做 WSOLA 變速，音樂維持原速 |

**四個絕對不要：**
- **不要用 `mlx-whisper`** —— 會拉進 torch 並要求 ffmpeg。
- **不要用 Breeze-TTS-2** —— 權重非商業授權，營利即違約。
- **不要重評 voice cloning 引擎** —— Gemini 複製聲音是唯一過關並已定案的方案。
- **不要重建 ACE-Step 環境** —— 音樂生成經五輪盲測人耳否決，環境已刪除。

---

## 目錄地圖

```
pipeline/            整條音訊與驗證管線（每支檔頭註解即文件）
  validate.py        beats.json 結構與節奏檢查 —— 合成前擋錯
  tts.py             直連 Gemini TTS 逐段合成（含重試與提示降級）
  verify.py          Whisper 回轉驗證（自動辨識中英、查節目名／專有名詞／漏唸／洩漏）
  rescore.py         改正規化規則後重算分數，不必重跑 STT
  stitch.py          純人聲拼接 + 依 role 加停頓（試聽節奏用）
  assemble.py        混音 + 正規化 + afconvert 轉 .m4a（人聲 + 片頭／轉場／片尾）
  master.py          純 numpy BS.1770-4 響度量測與正規化（含 --measure）
  speedup.py         純 numpy WSOLA 變速（assemble.py 引用）
  shownotes.py       產出 SHOWNOTES.md（原文連結自動附標準 UTM，見根目錄契約 6）+ 發布前章節與截斷檢查
  brand.py           節目層級常數：名稱、網址、簡介、NAME_HINT、交付速度
.agents/skills/podcast/
  SKILL.md           做一集的完整 10 步驟 SOP 與指令
  reference/         寫稿、冷讀、正規化與 TTS 實戰判準（寫稿前必讀）
    NARRATION.md     聽覺敘事與真人聊天心法（含前 60 秒、四幕劇、英文版重寫）
    NORMALIZATION.md 逐字稿正規化規則（哪些改寫、哪些不改）
    COLD-READ.md     合成前雙維度冷讀（逐字稿聽覺診斷 + show notes 文案冷讀）
    GEMINI-TTS.md    Gemini 3.8 Flash TTS + 複製聲音實戰筆記與陷阱對策
.claude/skills       symlink -> ../.agents/skills（必保留）
blog/                部落格原文，git submodule（johnnyhwu.github.io main 淺層）
episodes/<slug>/     一集一目錄：meta.json、zh.json、（選用）en.json
out/<slug>/{zh,en}/  該集產出（gitignore）：wav/m4a、MIX.json、report.json、SHOWNOTES.md
music/               片頭、轉場、片尾成品（進版控）；source/ 為授權原曲與 cut.py
thumbnail/           節目封面，中英共用；cover-3000.jpg 上傳用
docs/                選型紀錄與決策（執行流程不需讀取；PLAN.md 僅第七、九章仍有用）
```

---

## 中英兩版、開場結構與合規

- **共用骨架，不共用逐字稿：** `id` / `role` / `beat` / `chapter` 標記位置一對一對齊，`text` 與 `style` 依文化與聽覺習慣重寫，絕不逐句直譯（見 `reference/NARRATION.md` 第八節）。
- **兩版是兩個獨立節目：** RSS `<language>` 為節目層級單一欄位，混語言會被平台退件。
- **開場四段固定 role（`validate.py` 硬檢查）：** `hook` → `identity` → `promise` → `signpost`（`b00_hook` 到 `b03_roadmap`），`b04` 起為正文。開場每集由 TTS 重新生成；`b01_identity` 的 `style` 必須接 `brand.NAME_HINT` 防節目名念糊。
- **不提 AI 語音：** 節目用 Johnny 自己的複製聲音，音訊與 show notes 一律不寫 AI 合成（2026-11-21 決定；目前只上 Spotify，Apple Podcasts 1.11 風險由他自負；日後上 Apple 前須先重新確認）。

---

## 五個核心設計原則

1. **Single source of truth** —— `beats.json` 的 `text` 就是最終逐字稿，下游不再改寫；要改就改 JSON 並重合成該段。
2. **Fail fast** —— 合成一集需 15–40 分鐘，所有能靠讀稿發現的問題（結構、唸稿感、前 60 秒無聊、漏交代術語）都在合成前靠 `validate.py` + 雙維度冷讀攔下。
3. **結構約束 + 敘事靈魂並重** —— Schema 逼出節奏變化，但絕不用空洞的「第一站／收一下」湊格式；每個轉折與收攏都要推動張力。
4. **檢查點越早越好** —— 單段驗證在合成後立刻做，不等整集混完才抓錯。
5. **平均分數會藏住關鍵的錯** —— 節目名、核心術語、尾巴多出的具體數字都要逐項看，不能只看整段相似度；新增檢查前須先量誤報率。

---

## 跟使用者互動

- 一律使用**繁體中文**溝通與回覆。
- **Johnny 的耳朵是最終判準：** STT 分數與量測只是篩選器，不能推翻「好不好聽」。
- **預設一路做完：** 冷讀與 `validate.py` 全過後直接合成與混音，**全部完成後**一次交付總結（含本機最終音檔絕對路徑與 TTS 費用）供使用者收聽驗收；使用者明講「逐步確認」才改為每步回報。
- **原文有矛盾時：** 節目裡刻意略過不講，在交付總結裡明確列出，不悄悄刪掉、也不去改部落格。
- **收尾乾淨：** 刪掉本次實驗與暫存檔，明確告知最終交付檔路徑。
- **上架後產出發布回執（不跨 repo 改部落格）：** 本 repo 只管 Podcast 製作，**絕不跨 repo 修改 `johnnyhwu.github.io`**。單集正式上架 Spotify / Apple Podcasts 並取得公開單集連結後，依根目錄 `docs/contracts.md` 契約 1B 在 `episodes/<slug>/publish-receipt.json` 寫入標準發布回執（必填 `schema_version`、`type: "podcast_episode"`、`episode_slug`、`category`、`article`、`lang`、`title`、`url`、`duration`、`published_at`），後續由根目錄主控代理（`distribute` skill）統一回補部落格 front matter（`podcastUrl` / `podcastEpisodes`）。
- **Worktree 並發環境與文件同步**：在 `.worktrees/<task-slug>` 開工時，須初始化 `blog/` submodule（`git submodule update --init --remote blog`，唯讀切勿修改）並軟連結主 clone 的 `.env`；移除 worktree 前務必先將未版控 `out/<slug>` 移回主 clone 並 `rm -f .env`。若本 PR 修改 skill、腳本或跨 repo 交接契約，須於同 PR 同步更新本檔 `AGENTS.md`。

## 尚未完成（非技術事項）

- **Spotify for Creators 帳號：** 中英兩個獨立 show（初期手動上傳，自動產生的 feed 可提交給 Apple）。
- **Pixabay 授權條款快照：** 將 `docs/MUSIC.md` 內三個 Pixabay 網址各存一份截圖或 PDF 留證。

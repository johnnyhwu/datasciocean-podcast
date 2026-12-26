# DataSci Ocean Podcast

把 Johnny 的中文技術部落格文章，做成 **20–40 分鐘單人旁白 Podcast**（原文短就做短，絕不灌水）。
**預設只出中文版；英文版要 Johnny 明講才做。** 出兩版時，中英是兩個獨立節目（見下方「中英兩版」）。

**要做一集時，直接呼叫 `podcast` skill**（`.agents/skills/podcast/SKILL.md`）。北極星目標、完整 10 步驟、寫稿心法、冷讀與驗證判準都在 skill 與 `reference/` 裡。這份文件只鎖定**專案架構、命名規則與不可違反的紅線**。

> 跨 repo 共通規範（worktree 並發、憑證、對外發布同意、交接契約）以根目錄 `AGENTS.md`、`docs/concurrency-and-herdr.md`、`docs/contracts.md` 為準，本檔只寫 podcast 特有的差異。

---

## 一句話流程

更新 `blog/` submodule 並深讀文章 → 寫 `zh.json` 逐字稿 → `validate.py` → 合成前雙維度冷讀 → Gemini TTS 逐段合成 → Whisper 回轉驗證 → 混音與 `-19 LUFS` 正規化，輸出 `.m4a` → `SHOWNOTES.md` → 清理並交付總結。
有出的語言各走一次，**每個語言都要驗證**。

---

## 技術紅線（嚴禁違反）

- **環境：** 一律 `uv run`，套件記在 `pyproject.toml`，Python 版本由 `.python-version` 指定。**嚴禁 `pip install`。**
- **原文只讀 `blog/` submodule：** 開工先跑 `git submodule update --init --remote blog`（唯讀）。**不讀外部本機副本**，因為原文連結指向已發布的版本。
- **零外部音訊依賴：** 響度正規化（BS.1770-4）、WSOLA 變速、混音全用 `numpy + scipy` 自研，格式轉換用 macOS 內建 `afconvert`。**嚴禁 `ffmpeg`、`sox`、`rubberband`、`pydub`。**
- **TTS 授權與成本：** Gemini TTS 已獲長期授權（2026-12-02），冷讀與 `validate.py` 通過後直接合成，不必停等報價。費率估 **US$0.015/分鐘**（`validate.py` 的 `COST_PER_MIN`），**2027-01-01 起可能調整（據稱加倍），屆時以帳單為準並同步更新**。交付總結與 PR 要回報實際估算費用與**本機最終 `.m4a`／`.wav` 完整絕對路徑**。其他未授權的付費 API 仍須先報價。撞到 Google 專案**每月支出上限**（429 `spending cap`）或**預付額度用完**（402 `prepayment credits are depleted`）時 `tts.py` 會停下，調高上限或儲值要 Johnny 本人到 AI Studio 操作，之後加 `--resume` 續跑。
- **金鑰：** 唯一的金鑰是 `GEMINI_API_KEY`，放在 `.env`（已 gitignore）。檢查存在時只用 `grep -q '^GEMINI_API_KEY=.' .env`，**絕不印出或改動 `.env`**。發布用的 `PODCAST_OWNER_EMAIL` 不是機密，也放 `.env`。發布走本機已登入的 `gh` CLI，不另外加金鑰。
- **Skill 路徑：** `.agents/skills/podcast/` 是唯一來源，**保留 `.claude/skills -> ../.agents/skills` symlink**。
- **權重：** Whisper 權重放 `~/.cache/huggingface` 共用；測試落選的權重定案後要刪除。
- **發布紅線：** `publish_rss.py` 預設 dry-run。**加 `--confirm`（上傳 Release、推送公開 feed）屬對外公開發布，每次都要 Johnny 明確同意。** `feed/state.json` 裡已發布的 `guid` **永不修改**，改了平台會產生重複集數。

---

## 集數命名規則（`validate.py` 硬檢查）

- 一集一個 slug：**`ep<三位數>-<短名>`**，短名用小寫英數與連字號，通常對齊部落格文章目錄名（例：`ep014-coding-agents-spend-your-money`）。
- 三位數**必須等於 `meta.json` 的 `number`**。
- slug 同時是 `out/<slug>/` 路徑、根目錄契約 6 的 UTM `utm_campaign`，以及根目錄契約 1B `publish-receipt.json` 的 `episode_slug`。**發布後不改名。**
- 路徑形狀不可更動：`assemble.py` 與 `shownotes.py` 會從 `out/<slug>/<lang>` 反推 slug 與語言。

---

## 定案的技術選擇（不要重新評估）

| 項目 | 定案 | 備註 |
|---|---|---|
| TTS | `gemini-3.8-flash-tts`，直連 Gemini interactions API | 八個引擎實測最高分；複製聲音只能直連 |
| 音色 | Johnny 的複製聲音 `voice_671rii51x0an` | 2026-11-21 定案 |
| Show notes 文案 | Agent 依 skill 規則寫，並做冷讀 | 比交給 Gemini 寫更貼合逐字稿 |
| STT 驗證 | `openai/whisper-large-v3-turbo`（`mlx_audio`） | 輸出繁體、不拉進 torch |
| 音樂 | Jonas Blakewood / Presentation（Pixabay） | 見 `docs/MUSIC.md` |
| 響度 | `-19 LUFS` 單聲道、true peak ≤ `-1 dBTP` | `-16` 是立體聲標準 |
| 交付速度 | 預設 `1.0x`（`brand.SHIP_RATE`，單集用 `meta.json` 的 `ship_rate` 覆寫） | 只對人聲做 WSOLA，音樂維持原速 |

**絕對不要：** 用 `mlx-whisper`（會拉進 torch 與 ffmpeg）、用 Breeze-TTS-2（非商業授權）、重評 voice cloning 引擎、重建 ACE-Step 音樂生成環境（已經人耳否決）。選型過程見 `docs/RESEARCH-HISTORY.md`。

---

## 目錄地圖

```
pipeline/            整條音訊與驗證管線（每支檔頭註解即文件）
  validate.py        逐字稿結構、節奏與集數命名檢查（合成前擋錯）
  tts.py             直連 Gemini TTS 逐段合成（含重試與提示降級）
  verify.py          Whisper 回轉驗證（節目名、專有名詞、漏唸、提示洩漏）
  rescore.py         改正規化規則後重算分數，不必重跑 STT
  stitch.py          純人聲拼接 + 依 role 加停頓
  assemble.py        混音 + 正規化 + afconvert 轉 .m4a
  master.py          純 numpy BS.1770-4 響度量測與正規化
  speedup.py         純 numpy WSOLA 變速
  shownotes.py       產出 SHOWNOTES.md（原文連結自動附 UTM）+ 章節與截斷檢查
  brand.py           節目層級常數：名稱、網址、簡介、NAME_HINT、交付速度
  publish_rss.py     自管 RSS：GitHub Releases 放音檔、GitHub Pages 放 feed.xml、週六排程（預設 dry-run + 結構驗證）
  feed_render.py     RSS 渲染與驗證（純標準庫），--confirm 時複製到發布 repo 給 Actions 用
  feed_repo_template/ 發布 repo 的 publish-due.yml（每週六台北 09:00）與 README 範本
feed/state.json      已發布紀錄（guid／pubDate／發布時標題／Release tag／大小／長度），進版控
feed/<lang>/         dry-run 預覽（gitignore）；公開版本在 johnnyhwu/datasciocean-podcast-feed
.agents/skills/podcast/
  SKILL.md           做一集的完整 SOP
  reference/         NARRATION / NORMALIZATION / COLD-READ / GEMINI-TTS（寫稿前必讀）
.claude/skills       symlink -> ../.agents/skills（必保留）
blog/                部落格原文 submodule（唯讀）
episodes/<slug>/     meta.json、zh.json、（選用）en.json、（上架後）publish-receipt.json
out/<slug>/<lang>/   產出（gitignore）：b*.wav、report.json、MIX.json、SHOWNOTES.md、最終 .m4a/.wav
music/               片頭、轉場、片尾成品；source/ 為授權原曲與 cut.py
thumbnail/           節目封面（中英共用），cover-3000.jpg 為上傳用
docs/                DISTRIBUTION.md（發布與 RSS 規範）＋選型與研究紀錄（製作流程不需讀）
```

---

## 中英兩版與開場結構

- **共用骨架，不共用逐字稿：** `id` / `role` / `beat` / `chapter` 位置一對一對齊，`text` 與 `style` 依文化重寫，絕不逐句直譯（`reference/NARRATION.md` 第八節）。
- **兩版是兩個獨立節目、兩個獨立 feed：** RSS `<language>` 是節目層級的單一欄位（見 `docs/DISTRIBUTION.md`）。
- **開場四段固定 role（`validate.py` 硬檢查）：** `hook` → `identity` → `promise` → `signpost`（`b00_hook`–`b03_roadmap`）。`b01_identity` 的 `style` 必須接 `brand.NAME_HINT`。

---

## 發布現況與合規

- **平台：同時上 Spotify 與 Apple Podcasts**（2026-12-12 拍板），用**自管 RSS**：
  - 音檔放公開 repo `johnnyhwu/datasciocean-podcast-feed` 的 GitHub Releases，每集一個 tag（例 `ep014-zh`）。
  - feed 網址是 **`https://podcast.datasciocean.com/zh/feed.xml`**，由 GitHub Pages 提供（自訂網域，CNAME 在發布 repo 裡）。
  - 架構、設定值、遷移手冊與日常指令見 **`docs/DISTRIBUTION.md`**。
- **每週六排程：** 新集數自動排到下一個週六台北 09:00。`--confirm` 時就先上傳音檔，但 `feed.xml` 只放 `pubDate <= 現在` 的集數；到期時由發布 repo 的 GitHub Actions（`publish-due.yml`）自動編進 feed，不需要手動操作。
- **遷移狀態（2026-12-12）：** ep001–ep014 已全部上傳到 Release。feed 公開 ep001–ep013（guid 與舊 Spotify feed 完全一致），ep014 排在 2026-12-19 09:00。待辦：Cloudflare DNS、Spotify for Creators 轉址、提交 Apple Podcasts Connect（見 `docs/DISTRIBUTION.md` 第五節）。
- **不揭露 AI 語音：** 節目用 Johnny 的複製聲音，音訊與 show notes 一律不寫 AI 合成。Johnny 已知 Apple Podcasts 準則 1.11，**明確確認維持不揭露、風險自負**（2026-11-21 決定，2026-12-12 擴及 Apple 時再次確認）。
- **對外發布要先取得同意：** 上傳音檔、更新公開 feed 都屬對外公開發布，比照根目錄 §4.3，須 Johnny 明確同意才能執行。
- **上架後寫發布回執：** 取得公開單集連結後，依根目錄 `docs/contracts.md` **契約 1B** 寫 `episodes/<slug>/publish-receipt.json`（用 `publish_rss.py --episode <slug> --receipt-url <連結>` 產生）。部落格 front matter 由根目錄 `distribute` skill 回補，**本 repo 絕不跨 repo 修改 `johnnyhwu.github.io`**。

---

## 設計原則

1. **Single source of truth：** `<lang>.json` 的 `text` 就是最終逐字稿，下游不改寫；要改就改 JSON，重合成該段。
2. **Fail fast：** 合成一集要 15–40 分鐘，能靠讀稿發現的問題都在 `validate.py` 加冷讀這一關攔下。
3. **結構約束與敘事並重：** Schema 逼出節奏變化，但絕不用空洞的「第一站／收一下」湊格式。
4. **檢查點越早越好：** 合成完立刻做單段驗證，不等整集混完。
5. **平均分數會藏住關鍵的錯：** 節目名、核心術語、尾巴多出的數字要逐項看；新增檢查前先量誤報率。

---

## 跟使用者互動

- 一律用**繁體中文**。**Johnny 的耳朵是最終判準**：STT 分數只是篩選器。
- **預設一路做完**，全部完成後一次交付總結；Johnny 明講「逐步確認」才逐步回報。
- **原文有矛盾**：節目裡略過不講，在交付總結裡列出，不悄悄刪掉，也不改部落格。
- **收尾乾淨**：刪掉實驗與暫存檔，明確告知最終交付檔路徑。

---

## Worktree 開工（podcast 特有差異）

通用流程照根目錄 `docs/concurrency-and-herdr.md`。本 repo 額外三件事：
1. 開工後初始化 `blog/` submodule：`git submodule update --init --remote blog`（唯讀）。
2. 軟連結主 clone 的 `.env`，TTS 才讀得到金鑰。
3. 移除 worktree 前，把未版控的 `out/<slug>` 移回主 clone，再 `rm -f .env`。

修改 skill、腳本或跨 repo 交接契約的 PR，**同一個 PR 要同步更新本檔**。

---

## 尚未完成（非技術事項）

- **自管 RSS 上線（剩平台端）：** Cloudflare 加 `CNAME podcast → johnnyhwu.github.io`（DNS only）→ 開 HTTPS enforce → Spotify for Creators 設轉址 → 提交 Apple Podcasts Connect（見 `docs/DISTRIBUTION.md` 第五節）。
- **Pixabay 授權條款快照：** 把 `docs/MUSIC.md` 內三個 Pixabay 網址各存一份截圖或 PDF 留證，這件只有 Johnny 能做。

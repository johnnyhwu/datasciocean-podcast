# DataSci Ocean Podcast（`AGENTS.md`）

把 Johnny 的中文技術部落格文章，做成 **20–40 分鐘單人旁白 Podcast**（原文短就做短，絕不灌水）。
**預設只出中文版；英文版要 Johnny 明講才做。**

這份只放**權責、紅線與去處**，做法都在 skill 與 docs。**同一條規則只寫一處**：看到「見某檔」就去讀那一份，不要在這裡補抄。跨 repo 規範（worktree 並發、憑證、交接契約）以根目錄 `AGENTS.md`、`docs/concurrency-and-herdr.md`、`docs/contracts.md` 為準；其中「清理 worktree」一條，在本 repo 由 Root 執行，不是 Repo Agent。文中寫「根目錄」都指 `/Users/johnnyhwu/Desktop/datasciocean/`，其他路徑都相對於本 repo。

---

## 誰負責什麼

| 角色 | 負責 | 不做 |
|---|---|---|
| **Repo Agent**（你） | 在自己的 worktree 寫稿、冷讀、合成、驗證、混音、推分支、開 PR；發布 dry-run；Johnny 同意後才執行 `--confirm`；寫發布回執 | **停在 PR：不自行 merge、不刪 worktree 或分支**；不改其他 repo、`blog/` submodule 內容與根目錄文件 |
| **Root Main Agent** | 派工、開與收 worktree、PR 把關與合併；用 `distribute` 把回執回補到部落格 front matter | 不代寫本 repo 的內容與程式 |
| **人（Johnny）** | 試聽（**他的耳朵是最終判準**）、同意公開發布、各平台後台操作 | — |

- **commit、push、開 PR 要有授權**：Johnny 明講，或 Root 派工簡報寫明「開 PR」。都沒有就停在驗證完的工作區並回報。一律走分支與 PR，不直接推 `main`。
- **公開發布的同意只來自 Johnny，而且每次都要**：派工簡報要寫明「Johnny 已同意發布 `<slug>`」才算數，寫「開 PR」不等於同意發布。
- 發現原文、契約或其他 repo 有錯：不動手修，寫進回報。

---

## 要做什麼就讀什麼

| 要做的事 | 讀 |
|---|---|
| 做一集（中文或英文） | `podcast` skill：`.agents/skills/podcast/SKILL.md`，寫稿前必讀的 reference 由它指引 |
| 發布、排程、寫回執、RSS 欄位、平台現況、線上變更紀錄 | `docs/DISTRIBUTION.md` |
| 抓每週量測快照、看下載數與增量 | `docs/DISTRIBUTION.md` 第八節 |
| 重切片頭、轉場、片尾，查音樂授權 | `docs/MUSIC.md` |
| 改節目封面 | `docs/COVER-ART.md` |
| 了解當初為什麼這樣選（**歷史紀錄，不是規範**） | `docs/RESEARCH-HISTORY.md`、`docs/TTS-VENDOR-SURVEY.md`、`docs/TTS-TEST-SUITE.md`、`docs/MUSIC-MODEL-SURVEY.md` |

---

## 紅線（嚴禁違反）

**安全與授權**
- **Johnny 的原音：** `assets/voice/*.wav` 是聲音複製的來源，而本 repo 是公開的，**絕不 commit、不外傳**（`.gitignore` 已擋）。正本在主 clone。
- **憑證：** 做一集不需要任何金鑰。`.env` 只有發布時用到，**絕不印出、`cat` 或改動**，也不 commit。發布用本機已登入的 `gh`，不另加金鑰。
- **公開發布：** `publish_rss.py` 預設 dry-run；**加 `--confirm` 就是對外公開**（上傳 Release、推送公開 feed），沒有 Johnny 對該集的明確同意絕不執行。
- **付費 API：** 本 repo 不使用付費 API，真有需要先報價。TTS 在本機免費跑，冷讀與 `validate.py` 通過後直接合成。
- **`feed/state.json` 裡的 `guid` 永不修改**，`slug` 發布後不改名；改了平台會出現重複集數。

**品質**
- **每個有出的語言都要通過** `validate.py`、合成前冷讀、`verify.py`（Whisper 回轉驗證），任何一關都不跳過。
- **響度：-19 LUFS 單聲道、true peak ≤ -1 dBTP**（`pipeline/master.py`；`-16` 是立體聲標準，不適用）。
- **不揭露 AI 語音：** 音訊與 show notes 一律不提 AI 合成。這是 Johnny 知情後的決定（`docs/DISTRIBUTION.md` 第一節），不要自行加註，也不要重新提問。

**環境**
- **一律 `uv run`，嚴禁 `pip install`。** 套件記在 `pyproject.toml`。
- **零外部音訊依賴：** 響度、變速、混音全用 `numpy + scipy` 自研，轉檔用 macOS 內建 `afconvert`。**嚴禁 `ffmpeg`、`sox`、`rubberband`、`pydub`、`mlx-whisper`**（後者依賴 ffmpeg）。
- **`torch` 只准 `tts.py` 的 `Judge` 用**（算聲紋相似度，跑 CPU）。其他模型一律走 MLX，其他腳本不得 import。
- **原文只讀 `blog/` submodule，** 不讀外部本機副本，因為原文連結指向已發布的版本。
- 模型權重放 `~/.cache/huggingface` 共用；測試落選的權重定案後刪除。

---

## 集數命名規則

- 一集一個 slug：**`ep<三位數>-<短名>`**，短名用小寫英數與連字號，通常對齊部落格文章目錄名（例：`ep014-coding-agents-spend-your-money`）。三位數**必須等於 `meta.json` 的 `number`**（`validate.py` 硬檢查）。
- **新編號 = 現有最大編號 + 1。** 查 `origin/main` 的 `episodes/`，也要查其他進行中的 worktree 分支，避免兩個 session 撞號。
- slug 也是 `out/<slug>/` 路徑、UTM 的 `utm_campaign` 與回執的 `episode_slug`。
- **路徑形狀不可更動：** `assemble.py` 與 `shownotes.py` 會從 `out/<slug>/<lang>` 反推 slug 與語言，去讀 `episodes/<slug>/<lang>.json`。

---

## 定案的技術選擇（不要重新評估）

型號、音色、費率等會變的值**只寫在程式裡**，文件不抄。

| 項目 | 定案 | 值在哪裡 |
|---|---|---|
| TTS | 本機 VoxCPM2（MLX），每段抽多軌自動挑最好的 | `pipeline/tts.py` 開頭的常數 |
| 音色 | 用 Johnny 的原音複製，中英共用 | `pipeline/tts.py` 的 `REF_AUDIO`、`REF_TEXT` |
| 合成時間 | 免費，只估時間 | `pipeline/validate.py` 的 `SYNTH_RATIO` |
| STT 驗證 | Whisper，用 `mlx_audio` 跑（輸出繁體） | `pipeline/verify.py` 的 `STT_MODEL` |
| 交付速度 | 預設不加速；只對人聲變速，音樂維持原速 | `pipeline/brand.py` 的 `SHIP_RATE`，單集用 `meta.json` 的 `ship_rate` 覆寫 |
| 音樂 | Jonas Blakewood / Presentation（Pixabay），只當標點、不鋪底 | `docs/MUSIC.md` |
| Show notes 文案 | Agent 依 skill 規則寫，並做冷讀 | `.agents/skills/podcast/reference/SHOWNOTES.md` |

**絕對不要：** 重新評估 voice cloning 引擎、使用 Breeze-TTS-2（非商業授權）、重建 ACE-Step 音樂生成環境（人耳否決過五輪）。

---

## 目錄地圖

```
.agents/skills/podcast/   做一集的 SOP（SKILL.md）與 reference/：NARRATION、NORMALIZATION、COLD-READ、VOXCPM2-TTS、SHOWNOTES
.claude/skills            symlink -> ../.agents/skills（必保留；.agents 是唯一來源）
blog/                     部落格原文 submodule（唯讀）
episodes/<slug>/          meta.json、zh.json、（選用）en.json、（公開後）publish-receipt.json
out/<slug>/<lang>/        產出（gitignore）：b*.wav、report.json、MIX.json、SHOWNOTES.md、chapters.json、逐字稿 .vtt/.txt、最終 .m4a/.wav
pipeline/                 音訊與驗證管線（每支檔頭註解即文件）
  validate.py             逐字稿結構、節奏、集數命名與標題搜尋化檢查（第 19 集起），並估長度與合成時間
  tts.py                  本機 VoxCPM2 逐段合成（抽多軌，依 Whisper、聲紋、健康度挑軌）
  verify.py               Whisper 回轉驗證（節目名、專有名詞、漏唸）
  rescore.py              改正規化規則後重算分數，不必重跑 STT
  stitch.py               純人聲拼接，依 role 加停頓
  assemble.py             混音 + 正規化 + 轉 .m4a
  master.py               BS.1770-4 響度量測與正規化
  speedup.py              WSOLA 變速（給 assemble.py 用）
  shownotes.py            產出 SHOWNOTES.md（原文連結附 UTM，契約 6）、chapters.json 與章節硬檢查（首章必為 00:00；三種章節來源零誤差）
  transcript.py           產出 WebVTT／純文字逐字稿（時間取自 MIX.json）與檢查
  brand.py                節目層級常數：口播名 name 與上架名 feed_title（分開，見 docs/DISTRIBUTION.md 第二節）、網址、簡介、交付速度
  publish_rss.py          自管 RSS 發布與回執（預設 dry-run）
  feed_render.py          RSS 渲染與驗證；feed_repo_template/ 是發布 repo 的範本
  analytics.py            每週量測快照（唯讀 gh API＋選填平台 CSV）、--summary、--diff
metrics/snapshots/        每週快照 YYYY-MM-DD.json（進版控），供根目錄 analytics 唯讀彙整
feed/state.json           發布紀錄（進版控）；feed/<lang>/ 是 dry-run 預覽（gitignore）
tests/                    單元測試（pytest，不花錢、不連網）
assets/voice/             Johnny 的原音（gitignore，正本在主 clone）
music/                    片頭、轉場、片尾成品；source/ 為授權原曲，cut.py 重切
thumbnail/                節目封面（中英共用），cover-3000.jpg 為上傳用
docs/                     見上方「要做什麼就讀什麼」
```

---

## 設計原則

1. **Single source of truth：** `<lang>.json` 的 `text` 就是最終逐字稿，下游不改寫；要改就改 JSON，再重合成該段。
2. **Fail fast：** 合成一集約一小時，能靠讀稿發現的問題都在 `validate.py` 加冷讀這一關攔下；合成完立刻逐段驗證，不等整集混完。
3. **結構約束與敘事並重：** Schema 逼出節奏變化，但絕不用空洞的「第一站／收一下」湊格式。
4. **平均分數會藏住關鍵的錯：** 節目名、核心術語、尾巴多出的數字要逐項看；新增檢查前先量誤報率。
5. **中英是兩個獨立節目：** 共用骨架、不共用逐字稿（`.agents/skills/podcast/reference/NARRATION.md` 第八節），也不共用 feed（`docs/DISTRIBUTION.md` 第二節）。

---

## 開工與收工（podcast 特有差異）

通用流程照根目錄 `docs/concurrency-and-herdr.md`。本 repo 另外注意：

1. **開工**（派工時 Root 可能已備好 worktree，先檢查；Johnny 直接指派而沒有 worktree 時，照根目錄 `AGENTS.md` §3 自己開）：在 worktree 裡 `git submodule update --init --remote blog`；軟連結主 clone 的原音，TTS 才能合成：`mkdir -p assets/voice && ln -s /Users/johnnyhwu/Desktop/datasciocean/repos/datasciocean-podcast/assets/voice/reference1.wav assets/voice/`。`.env` 等發布時再連（`docs/DISTRIBUTION.md` 第六節）。
2. **開 PR 前：** `git fetch origin && git merge origin/main`。改了 skill、腳本或跨 repo 介面，**同一個 PR 同步更新本檔**。
3. **檢查：** 單元測試只涵蓋標題規則、章節規則、逐字稿、RSS 逐字稿與章節標籤、排程範本、量測快照與 TTS 前處理和挑軌：`uv run python -m pytest`。其餘沒有自動測試，改了 `pipeline/` 就拿既有集數比對改動前後的輸出。`validate.py`、`rescore.py`（不加 `--write`）、`shownotes.py --check`、`transcript.py --check`、`publish_rss.py`（不加 `--confirm`）不會動到成品；**`verify.py`、`stitch.py`、`assemble.py`、`shownotes.py`、`transcript.py` 會就地覆寫**，先把 `out/<slug>/<lang>` 複製到暫存目錄（保留 `<slug>/<lang>` 形狀）再對副本跑。已發布的 `.m4a` 絕不重混覆寫：大小一變，Release 核對就會失敗，之後每一集都發布不了。`tts.py` 要實測就用 `--only` 輸出到暫存目錄。較舊的已發布集數（ep001–ep009）早於現行規則，`validate.py` 不過是正常的，**不要回頭改稿**。
4. **收工：** 成品照 SKILL 步驟 10 移到主 clone 的 `out/<slug>/`，用 `rm` 移除 `.env` 與原音的軟連結（先 `ls -l` 確認是連結，不是正本），回報 PR 網址後停下。合併與移除 worktree 由 Root 做。

一律用**繁體中文**與 Johnny 溝通。**預設一路做完，最後一次交付總結**；他明講「逐步確認」才逐步回報。

---

## 只有 Johnny 能做的待辦

- **Pixabay 授權條款快照：** 把 `docs/MUSIC.md`「授權存證」的三個網址各存一份截圖或 PDF。

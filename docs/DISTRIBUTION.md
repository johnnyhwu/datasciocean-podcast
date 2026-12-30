# 發布與 RSS 規範

> **發布層的唯一規範**：平台、合規、RSS 欄位、排程、日常發布指令與成效量測。
> 製作流程看 `.agents/skills/podcast/SKILL.md`；節目層級字串的唯一來源是 `pipeline/brand.py`。

---

## 一、平台範圍與合規（現況）

| 項目 | 決定 |
|---|---|
| 平台 | **同時上架 Spotify 與 Apple Podcasts**（2026-12-12 Johnny 拍板） |
| AI 語音揭露 | **維持不揭露**：節目用 Johnny 自己的複製聲音，音訊與 show notes 都不提 AI 合成。Johnny 已知 Apple Podcasts 準則 1.11 的要求，**明確確認風險自負**（2026-11-21 決定，2026-12-12 擴及 Apple 時再次確認） |
| 版權音樂 | Pixabay Content License（可商用、免署名），存證見 `docs/MUSIC.md` |

---

## 二、中英必須是兩個獨立 feed（硬性限制）

RSS 的 `<language>` 是**節目層級的單一欄位**，只能填一個值。實務上已有創作者因節目混用多種語言，被 Apple 以「Incorrect Language」退件。所以雙語一定是兩個獨立節目：

```
DataSci Ocean｜AI 論文白話拆解  (zh-TW)  <- 中文節目，獨立 feed
DataSci Ocean [English]          (en)     <- 英文節目，獨立 feed、獨立提交
```

兩邊各自上架、各自累積訂閱，聽眾不會互相看到。這是平台限制，沒有繞路方式。節目名、簡介、網址都在 `brand.SHOW` / `brand.DESCRIPTION`，各語言一份。

**上架名與口播名是分開的（2026-12-27 起）：** `brand.SHOW[lang]["feed_title"]` 只進 RSS 的節目 `title`，可以帶搜尋關鍵字；`brand.SHOW[lang]["name"]` 是口播與驗證名，中文維持 `DataSci Ocean`。逐字稿、`verify.py` 與既有音檔都跟著口播名，**改上架名不要動到它們，稿子裡也不要念上架名的後綴**。

---

## 三、RSS 欄位

### 節目層級（channel，設定一次）

| 欄位 | 值 | 注意 |
|---|---|---|
| `title` | `DataSci Ocean｜AI 論文白話拆解` | 上架顯示名 `feed_title`，不是口播名（第二節）；英文版另一個節目 |
| `description` / `itunes:summary` | `brand.DESCRIPTION[lang]` | Spotify 上限 600 字元，`brand.py` 匯入時就擋 |
| `language` | `zh-TW` | **勿填 `zh-CN`**：填錯會影響平台分類與推薦，而多數範例寫的是 `zh-CN` |
| `itunes:category` | `Technology` | |
| `itunes:explicit` | `false` | |
| `itunes:author` | `DataSci Ocean` | |
| `itunes:owner` | 名稱 + email | Apple 驗證節目所有權用（email 會公開在 feed 裡） |
| `itunes:image` | 3000×3000、RGB 的 `thumbnail/cover-3000.jpg` | Apple 不收 CMYK |
| `itunes:type` | `episodic` | |

### 單集層級（item，每集）

| 欄位 | 注意 |
|---|---|
| `title` | 單集標題（`meta.json` 的 `<lang>.title`） |
| `description` | show notes（含章節時間戳與原文連結，連結附 UTM，見根目錄契約 6） |
| `pubDate` | RFC 2822 |
| `guid` | **一經發布永遠不能改**：平台用它判斷是不是同一集，改了會變成重複集數 |
| `enclosure` | 音檔 URL + 檔案大小（bytes）+ MIME type（`.m4a` 為 `audio/x-m4a`） |
| `itunes:duration` | `HH:MM:SS` |
| `itunes:episode` | 集數編號，等於目錄 `epNNN` 的數字與 `meta.json` 的 `number` |
| `itunes:episodeType` | `full` |
| `podcast:transcript` | WebVTT 逐字稿網址，`type="text/vtt"`、`language` 同節目層級 |
| `podcast:chapters` | JSON Chapters 1.2.0 網址，`type="application/json+chapters"` |
| `psc:chapters` | Podlove Simple Chapters，直接寫在 item 裡，`start` 為 `HH:MM:SS.mmm` |

後三個標籤只有備齊逐字稿與章節檔的集數才有（第四節「逐字稿與章節檔」）。

---

## 四、自管 RSS 架構：GitHub Releases + GitHub Pages + 週六排程（2026-12-12 拍板）

不用信用卡、不加新金鑰，直接用本機已登入的 `gh` CLI。腳本是 `pipeline/publish_rss.py`，渲染與驗證邏輯在 `pipeline/feed_render.py`（純標準庫）。

| 東西 | 放哪裡 | 網址 |
|---|---|---|
| 音檔 `.m4a` | 公開 repo `johnnyhwu/datasciocean-podcast-feed` 的 **Releases**，每集每語言一個 tag（`ep014-zh`） | `https://github.com/johnnyhwu/datasciocean-podcast-feed/releases/download/ep014-zh/ep014-coding-agents-spend-your-money-zh.m4a` |
| `feed.xml` | 發布 repo 的 `<lang>/feed.xml`，**只含 `pubDate <= 現在` 的集數**，由 **GitHub Pages**（`main` 分支 `/`）提供 | `https://podcast.datasciocean.com/zh/feed.xml` |
| 逐字稿、JSON 章節 | 發布 repo 的 `<lang>/transcripts/<slug>-<lang>.vtt`、`.txt` 與 `<lang>/chapters/<slug>-<lang>.json` | `https://podcast.datasciocean.com/zh/transcripts/<slug>-zh.vtt` |
| 排程清單 | 發布 repo 的 `<lang>/episodes.json`（全部已上傳的集數，含排程中的）＋ `<lang>/channel.json` | — |
| 排程器 | 發布 repo 的 `.github/workflows/publish-due.yml` ＋ `scripts/build_feed.py`（本 repo `feed_render.py` 的副本） | — |
| 封面 | 發布 repo 根目錄的 `cover-3000.jpg`（來源：本 repo `thumbnail/`） | `https://podcast.datasciocean.com/cover-3000.jpg` |
| 自訂網域 | 發布 repo 根目錄的 `CNAME`（`podcast.datasciocean.com`）＋ Pages custom domain 設定 | — |
| 已發布紀錄 | **本 repo** 的 `feed/state.json`（進版控） | — |

- **自訂網域 `podcast.datasciocean.com`（2026-12-12 定案）：** `--confirm` 時會寫入 `CNAME`，並用 `gh api` 設定 Pages custom domain。DNS 在 Cloudflare，是 DNS only 的 `CNAME podcast → johnnyhwu.github.io`（不要開橘雲代理，GitHub 才能續簽 HTTPS 憑證），HTTPS enforce 已開啟。網域可用 `--base-url` 或 `PODCAST_FEED_BASE_URL` 覆寫，發布 repo 可用 `--feed-repo` 或 `PODCAST_FEED_REPO` 覆寫。
- **⚠️ feed 網址是節目在平台上的身分。** 已經提交給 Spotify 與 Apple，不要再改網址。真的要改，需要舊網址回 301 加上 `<itunes:new-feed-url>`，而 GitHub Pages 做不到逐路徑 301。
- **`feed/state.json` 是唯一的發布紀錄：** 每集存 `guid`、`pub_date`（RFC 2822 字串）、**發布時的標題**（之後改 `meta.json` 不會改到已發布集數的標題）、`release_tag`、`length`、`duration_s`、`uploaded`，有逐字稿與章節檔的另有 `text_assets: true`。遷移來的集數另外存 `spotify_url`、`anchor_duration`、`anchor_length`。
- **⚠️ 說明欄不會凍結：** 每次發布都從主 clone `out/` 的 `SHOWNOTES.md` 重組所有集數的說明。對已發布的集數重跑 `shownotes.py`，下次 `--confirm` 就會改到線上內容；不是刻意要改就不要重跑。
- **新集數的 guid** 是 `uuid5(NAMESPACE_URL, "<base>/<lang>/<slug>")`，dry-run 和正式發布算出來一樣；寫進 state 之後就凍結，之後換網域也不會變。
- **內建驗證**（本 repo 每次跑，Actions 每次也跑）：必填的 RSS／iTunes 標籤、`<language>` 等於 `brand.SHOW`、`enclosure` 是 https 且 length 為正整數、type 是 `audio/x-m4a`、`itunes:duration` 是 `HH:MM:SS`、guid／enclosure／集數不重複、**已到期的 state guid 都原封不動出現在 feed 裡**（遷移保真）、owner email（dry-run 時是警告，`--confirm` 時是錯誤）。`--confirm` 上傳後還會逐一核對每個 Release 資產的檔名與大小，全對才推送 feed。

### 逐字稿與章節檔（POD-P1-1、POD-P1-7）

- **來源：** `transcript.py` 產 `.vtt`、`.txt`，`shownotes.py` 產 `chapters.json`（`SKILL.md` 步驟 9），都在 `out/<slug>/<lang>/`。RSS 只引用 `.vtt`；`.txt` 一併上傳，但沒有標籤指向它。
- **放 Pages 不放 Release：** Release 一律回 `application/octet-stream` 附件，也沒有 CORS 標頭，網頁播放器讀不到；Pages 有（2026-12-29 實測）。檔案和 `feed.xml` 同一個 commit 推送，所以**排程中集數的逐字稿會比音檔上架早公開**在發布 repo 裡，和已先上傳的音檔一樣，只是 feed 還沒連過去。
- **章節零誤差：** `SHOWNOTES.md` 的文字章節是唯一來源（整數秒）。每次執行都從渲染好的 RSS 讀回 `psc:chapters`，和 `SHOWNOTES.md`、`chapters.json` 逐章比對時間與標題，任何差異都擋下。
- **缺檔規則：** 新集數三個檔必備。線上已經有標籤的集數（`text_assets`）缺檔也會擋下，免得標籤默默消失。其餘舊集數三個都沒有就不輸出標籤。
- **舊集數補產（會改到線上內容，要 Johnny 同意）：** 對主 clone 的 `out/<slug>/<lang>` 跑下面兩行，**下一次 `--confirm` 就會一起上線**。不會動到 `SHOWNOTES.md` 與音檔：
  ```bash
  uv run python pipeline/transcript.py <主 clone>/out/<slug>/zh
  uv run python pipeline/shownotes.py --chapters-only <主 clone>/out/<slug>/zh
  ```

### 每週六排程

- **排程規則：** 新集數沒帶 `--pub-date` 時，自動排到「最後一集與現在兩者之後的下一個週六台北 09:00」。一次加多集就依序排到之後的週六。`--pub-date 2026-12-26T09:00:00+08:00` 可以指定時間，`--pub-date now` 表示立刻公開。
- **為什麼 feed 只放到期的集數：** Spotify 有時會無視 `<item>` 的未來日期，一看到就直接公開。所以排程中的集數只放在 `episodes.json`，**音檔在 `--confirm` 時就先上傳到 Release**。
- **自動上架：** `publish-due.yml` 每週六台北 08:37 起每 30 分鐘檢查一次，到 18:37 為止（UTC 00:37–10:37，避開負載最高的整點）。08:37 那次早於 09:00 的 `pubDate`，準時執行時不會上架，作用是延遲時補位。重跑是冪等的：每次從最新的 `main` 重算，沒有新到期的集數就不 commit。也可以從 Actions 頁面手動 `workflow_dispatch`（只會編入 `pubDate` 已到的集數，不會提早公開，所以 Johnny 同意過的集數補跑不用再問）。**GitHub 的排程常延遲數小時**：舊排程（一天兩次）在 2026-12-19 與 12-26 都到台北 14:00–17:00 才實際執行。多排幾次能提高早點上架的機會，但不保證準時，當天早上還沒出現不代表失敗。到台北 18:00 還沒有，依序查：Actions 的 `publish-due` 執行紀錄 → 線上 `feed.xml` 有沒有該集（沒有就手動 `workflow_dispatch`）→ 平台（feed 有而平台沒有，就是平台還沒抓，等隔天再看）。它執行 `scripts/build_feed.py`，feed 有變才 commit、push，並觸發 Pages 重建。沒有新集數時產出逐位元相同（`lastBuildDate` 取最新一集的 pubDate），不會產生空 commit。
- **改了 `feed_render.py` 或 `feed_repo_template/`，發布 repo 裡的副本要同步才會生效**，步驟見下一小節。
- **GitHub 會停用 60 天沒有活動的 repo 的排程 workflow。** 如果超過兩個月沒發新集，要到 Actions 頁面重新啟用。

### 同步範本到公開發布 repo（**要 Johnny 明確同意**）

合併到本 repo 的 `main` 不會改到線上的排程。Repo Agent 不可自行推送，同意後擇一：

- **搭下一集的 `--confirm` 一起同步（預設）：** 第六節步驟 2 本來就會複製這三個檔案，不用另外做事。
- **只同步範本、不發新集：** 從本 repo 最新的 `origin/main` 執行，只動這三個檔案，不碰 `episodes.json`、`feed.xml` 與音檔：
  ```bash
  SYNC=$(mktemp -d)/feed-repo
  gh repo clone johnnyhwu/datasciocean-podcast-feed "$SYNC"
  cp pipeline/feed_repo_template/publish-due.yml "$SYNC/.github/workflows/publish-due.yml"
  cp pipeline/feed_repo_template/README.md "$SYNC/README.md"
  cp pipeline/feed_render.py "$SYNC/scripts/build_feed.py"
  git -C "$SYNC" diff                 # 先看差異，應該只有這三個檔案
  # ↓ 對外公開，同意後才執行
  git -C "$SYNC" commit -am "chore: sync publish-due workflow template"
  git -C "$SYNC" push origin HEAD:main
  ```
  推送 workflow 檔需要 `gh` 的 token 有 `workflow` scope（用 `gh auth status` 看；沒有就請 Johnny 執行 `gh auth refresh -s workflow`）。

同步後驗證：`gh workflow run publish-due.yml -R johnnyhwu/datasciocean-podcast-feed` 手動跑一次，應該成功，而且沒有到期集數時不會多出 commit。

### 設定值

| 名稱 | 用途 | 放哪裡 |
|---|---|---|
| `PODCAST_OWNER_EMAIL` | `<itunes:owner><itunes:email>`，Apple 驗證節目所有權用（會公開在 feed 裡） | `.env`（非機密，但不進版控）或 `--owner-email` |
| `PODCAST_FEED_BASE_URL` | 公開網址，預設 `https://podcast.datasciocean.com` | 環境變數或 `--base-url` |
| `PODCAST_FEED_REPO` | 公開發布 repo | 環境變數或 `--feed-repo` |
| `PODCAST_OUT_DIR` | 成品目錄（worktree 裡要指到主 clone 的 `out/`） | 環境變數或 `--out-dir` |

---

## 五、平台現況（2026-12-26 實測）

從 Spotify for Creators 遷移到自管 RSS 已完成，**沒有待辦**：

| 項目 | 狀態 |
|---|---|
| DNS、HTTPS enforce | 已生效 |
| 舊 feed `https://anchor.fm/s/117744fec/podcast/rss` | 已 301 轉到新 feed |
| Spotify | ep001–ep013 的 guid 沿用舊 feed，沒有重複集數；回執裡的 `podcasters.spotify.com` 連結仍會轉到 `open.spotify.com` 的單集頁 |
| Apple Podcasts | 已上架，節目 ID `6816790612` |

各集的上傳與排程狀態以 `feed/state.json` 為準，這裡不抄。日後若舊的 `podcasters.spotify.com` 連結失效，用 `--episode <slug> --receipt-url <新連結> --force` 重寫回執，並回報 Root 更新部落格。

`--migrate-from-rss` 是當時的一次性遷移工具，**不要再執行**。

---

## 六、日常發布（新的一集）

`<主 clone>` 是 `/Users/johnnyhwu/Desktop/datasciocean/repos/datasciocean-podcast`。**`--out-dir` 必填主 clone 的 `out/`**：腳本每次都重組整份 feed，需要所有集數的 `SHOWNOTES.md`，worktree 裡沒有。新集數的成品要先移過去（`SKILL.md` 步驟 10）。

### 步驟 1：dry-run（不需要同意，不上傳）

```bash
uv run python pipeline/publish_rss.py --episode <slug> --lang zh --out-dir <主 clone>/out
```

產出 `feed/zh/` 預覽並驗證。看預定上架時間（新集數自動排到下一個空的週六 09:00）與是否有 `✗`。

### 步驟 2：正式發布（**每一集都要 Johnny 明確同意**）

1. **準備工作區：** 製作 PR 要先合併，再從最新的 `origin/main` 開 worktree，軟連結 `.env`。沿用原 worktree 就先 `git fetch origin && git merge origin/main`。同時確認沒有其他 session 正在發布，也沒有未合併的發布 PR。
2. 重跑步驟 1，並**對照線上紀錄**。腳本會用本機 `feed/state.json` 覆寫發布 repo 的 `episodes.json` 與 `feed.xml`，**拿舊的 `state.json` 發布，會讓別集的排程消失，甚至讓已公開的集數從 feed 下架**。內建驗證用的是同一份舊紀錄，抓不到這種錯。下面的指令必須沒有輸出（有輸出就是線上有、本機沒有的集數，停下來查）：
   ```bash
   curl -fsS https://podcast.datasciocean.com/zh/episodes.json -o /tmp/live-episodes.json && python3 -c "
   import json
   live, new = (json.load(open(p)) for p in ('/tmp/live-episodes.json', 'feed/zh/episodes.json'))
   print(*sorted({e['slug'] for e in live} - {e['slug'] for e in new}), sep='\n', end='')"
   ```
   也確認新集數標「新」，上架時間跟 Johnny 同意的一致。
3. 同一個指令加 `--confirm`：上傳 Release、把排程寫進發布 repo、更新 `feed/state.json`。到期時由 Actions 自動編進 feed。需要 `.env` 裡的 `PODCAST_OWNER_EMAIL`，缺了會被擋下。**中途失敗時**（例如設定網域那步出錯），feed 可能已推送，但 `state.json` 還沒存；排除原因後立刻重跑同一個指令，已上傳的部分會自動跳過。重跑前確認 dry-run 排出的時間沒變，變了就用 `--pub-date` 指定原本的時間。
4. **立刻 commit `feed/state.json` 並開 PR**，回報 Root 盡快合併；沒合併之前不要發布下一集。

### 步驟 3：寫回執（平台出現該集之後）

拿到公開單集連結後：
```bash
uv run python pipeline/publish_rss.py --episode <slug> --receipt-url <單集連結>
```

- Apple 的單集連結可以用公開 API 查，取對應集數的 `trackViewUrl`（去掉結尾的 `&uo=4`）：
  `curl -s "https://itunes.apple.com/lookup?id=6816790612&entity=podcastEpisode&country=tw&limit=5"`
- 回執寫到 `episodes/<slug>/publish-receipt.json`，欄位由腳本依根目錄 `docs/contracts.md` **契約 1B** 產生，不要手寫。排程時間還沒到，或這集沒有用 `--confirm` 上傳過，腳本會拒絕。
- commit 回執並開 PR。部落格 front matter 由根目錄 `distribute` skill 回補，**本 repo 絕不跨 repo 修改 `johnnyhwu.github.io`**。

### 英文版

`--lang en` 會產生另一份獨立 feed（`en/feed.xml`），Actions 會自動處理 `en/episodes.json`。第一次上架前要另外向平台提交（第二節）。**目前一集只有一個 `publish-receipt.json`**，中英都上架時第二份回執會被擋下或（加 `--force`）蓋掉第一份；遇到時停下回報，由 Root 決定契約怎麼改。

---

## 七、線上變更紀錄

不是發新集、但動到公開 feed 的變更記在這裡，新的放上面。

### 2026-12-30：回補 ep001–ep018 逐字稿與章節檔

Johnny 同意後推送，發布 repo commit `76916a2`（前一版 `fbe35d5`，要還原就從那裡取舊內容）。

- 18 集（含排程中的 ep016–ep018）都補上 `.vtt`、`.txt` 與 JSON 章節檔；feed 內 15 集多了 `podcast:transcript`、`podcast:chapters`、`psc:chapters`，排程中的 3 集到期時由 Actions 帶著標籤編入。`build_feed.py` 與 `README.md` 同步。
- 拿掉新標籤後，整份 `feed.xml` 與前一版相同：guid、`pubDate`、標題、說明、音檔網址與大小都沒有變。
- 逐字稿照音檔如實呈現，所以 ep001–ep009 的文字含有當時口播的「聲音是用 AI 合成的」一句（show notes 沒有）。

### 2026-12-27：上架名、00:00 首章、排程範本

Johnny 同意後推送，發布 repo commit `013492f`（前一版 `9d980d5`，要還原就從那裡取舊內容）。

| 代號 | 改動 |
|---|---|
| POD-P0-5 | 中文節目上架名由 `DataSci Ocean` 改為 `DataSci Ocean｜AI 論文白話拆解`；口播名、`itunes:author` 與音檔不變 |
| POD-P0-2 | ep001–ep017 重產 show notes（ep016、ep017 當時仍在排程中）：首章一律 00:00、時間補零；ep014 的 `utm_campaign` 補上 `ep014-` 前綴。連帶影響：ep001–ep009 舊版結尾的「AI 語音合成」說明不再出現（依第一節的決定） |
| POD-P0-3 | `publish-due.yml` 改為週六台北 08:37–18:37 每 30 分鐘，`build_feed.py` 與 `README.md` 同步 |

guid、`pubDate`、單集標題、音檔網址與大小都沒有變。

**待辦：2027-01-24（4 週後）檢查成效**，結果補記在本節：

1. **iTunes Search 台灣區排名**（節目 ID `6816790612`）。改名前的基準，2026-12-27 量測（`https://itunes.apple.com/search?term=<關鍵字>&country=tw&media=podcast&entity=podcast&limit=200`）：

   | 關鍵字 | 排名 / 結果數 |
   |---|---|
   | DataSci Ocean、datasciocean | 1 / 1 |
   | AI 論文 拆解 | 2 / 3 |
   | AI 論文 | 未出現 / 9 |
   | 論文 | 未出現 / 38 |
   | 論文白話、白話 AI | 未出現 / 3 |
   | AI | 未出現 / 97 |
   | AI Agent | 未出現 / 98 |
   | LLM | 未出現 / 67 |
   | 人工智慧 | 未出現 / 5 |
   | 機器學習 | 未出現 / 2 |

   先用 `https://itunes.apple.com/lookup?id=6816790612&country=tw` 確認 Apple 已換成新名稱，還沒換的話排名不能比較。
2. **上架準點率：** 預定台北 09:00，看發布 repo 裡 `feed: publish due episodes` 的 commit 時間。舊排程的基準：ep014（12-19）14:00、ep015（12-26）15:05。新排程看 ep016（2027-01-02）、ep017（2027-01-09）與之後各集。

---

## 八、每週量測快照（POD-P0-4，2026-12-27 起）

`pipeline/analytics.py` 用唯讀的 `gh api` 抓各集 Release 音檔的下載次數，寫成 `metrics/snapshots/YYYY-MM-DD.json`（台北日期，進版控，不含憑證），供根目錄 `analytics` skill 唯讀彙整。不碰公開 feed，不需要發布同意。

```bash
uv run python pipeline/analytics.py             # 抓今天的快照並印摘要，之後 commit 並走 PR
uv run python pipeline/analytics.py --summary   # 只讀最新快照：各集下載數、近 7 天增量、集均
uv run python pipeline/analytics.py --diff      # 最新 vs 前一份；也可以給一或兩個日期
```

- 從最新的 `origin/main` 執行：是否已公開、標題都取自 `feed/state.json`，舊的紀錄會判錯。
- **每週固定同一天跑。** 近 7 天增量取間隔 5–10 天、最接近 7 天的舊快照，並印出實際間隔；沒有就顯示「—」。
- 同一天重抓要加 `--force`；沒重新給的 CSV 資料會沿用。

### 選填：平台後台 CSV

由 Johnny 從 Spotify for Creators 或 Apple Podcasts Connect 的網頁匯出**每集一列**的 CSV（逐日明細不收），原檔不進版控：

```bash
uv run python pipeline/analytics.py --force --spotify-csv <檔> --apple-csv <檔> --csv-period all
```

`--csv-period` 必填，寫 `all` 或 `2026-12-21..2026-12-27`；兩個檔的期間不同就分兩次匯入。靠單集標題對集數，對不到的列會警告。**⚠️ 表頭別名還沒用真實匯出檔驗證過**（官方說明沒有列出 CSV 表頭）：第一次匯入若報「無法辨識」，把印出的實際表頭補進 `analytics.py` 的 `TITLE_HEADERS`／`METRIC_HEADERS`。

### 快照欄位

| 欄位 | 意義 |
|---|---|
| `totals` | 已公開與排程中分開計；集均與中位數**只算已公開的集數** |
| `imports.<平台>` | CSV 的期間、收到的指標、對到與對不到的筆數；沒匯入就是空的 |
| `episodes[].published_at`、`is_public`、`age_days` | 節目公開時間（`state.json` 的 `pub_date`）與快照當下的狀態 |
| `episodes[].release` | Release 標籤與發布時間、音檔 `asset_id`、檔名、上傳時間、`size_bytes`、`downloads`（累計） |
| `episodes[].spotify`、`.apple` | 該集的平台指標（有匯入才有） |

### 判讀限制

- **下載次數不是聽眾數。** GitHub 只給累計次數，分不出聽眾、平台抓檔、爬蟲與我們自己的測試，也不去重。平台若從自己的快取播放，這裡就看不到。看趨勢可以，收聽數要看平台後台。
- **計數從音檔上傳起算**（`asset_created_at`）。ep001–ep013 是 2026-12-12 遷移時才上傳，之前在 Spotify 舊託管的收聽不在內，不能拿 `age_days` 去除。
- 重傳音檔會讓計數歸零：`asset_id` 變了，增量顯示「—」。

### 基線（2026-12-27）

已公開 15 集共 152 次，集均 10.1、中位數 7。ep001–ep012 每集都是 6–8 次，幾乎相同，比較像平台抓檔的底噪，不像真實收聽；高於底噪的只有 ep013（21）、ep014（33）、ep015（15）。未公開的 ep016、ep017 也已有 1 與 2 次。

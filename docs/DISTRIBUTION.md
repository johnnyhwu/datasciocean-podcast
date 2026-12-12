# 發布與 RSS 規範

> 由 `docs/PLAN.md` 第七章 7.2 與第八章 8.1 移出（2026-12-12，PLAN.md 已退役，原文在 git 歷史）。
> 這份是**發布層的規範**：RSS 欄位、雙語 feed 限制、平台範圍與合規決定。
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
DataSci Ocean            (zh-TW)  <- 中文節目，獨立 feed
DataSci Ocean [English]  (en)     <- 英文節目，獨立 feed、獨立提交
```

兩邊各自上架、各自累積訂閱，聽眾不會互相看到。這是平台限制，沒有繞路方式。節目名、簡介、網址都在 `brand.SHOW` / `brand.DESCRIPTION`，各語言一份。

---

## 三、RSS 欄位

### 節目層級（channel，設定一次）

| 欄位 | 值 | 注意 |
|---|---|---|
| `title` | `DataSci Ocean` | 英文版另一個節目 |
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

---

## 四、自管 RSS 架構：GitHub Releases + GitHub Pages + 週六排程（2026-12-12 拍板）

不用信用卡、不加新金鑰，直接用本機已登入的 `gh` CLI。腳本是 `pipeline/publish_rss.py`，渲染與驗證邏輯在 `pipeline/feed_render.py`（純標準庫）。

| 東西 | 放哪裡 | 網址 |
|---|---|---|
| 音檔 `.m4a` | 公開 repo `johnnyhwu/datasciocean-podcast-feed` 的 **Releases**，每集每語言一個 tag（`ep014-zh`） | `https://github.com/johnnyhwu/datasciocean-podcast-feed/releases/download/ep014-zh/ep014-coding-agents-spend-your-money-zh.m4a` |
| `feed.xml` | 發布 repo 的 `<lang>/feed.xml`，**只含 `pubDate <= 現在` 的集數**，由 **GitHub Pages**（`main` 分支 `/`）提供 | `https://podcast.datasciocean.com/zh/feed.xml` |
| 排程清單 | 發布 repo 的 `<lang>/episodes.json`（全部已上傳的集數，含排程中的）＋ `<lang>/channel.json` | — |
| 排程器 | 發布 repo 的 `.github/workflows/publish-due.yml` ＋ `scripts/build_feed.py`（本 repo `feed_render.py` 的副本） | — |
| 封面 | 發布 repo 根目錄的 `cover-3000.jpg`（來源：本 repo `thumbnail/`） | `https://podcast.datasciocean.com/cover-3000.jpg` |
| 自訂網域 | 發布 repo 根目錄的 `CNAME`（`podcast.datasciocean.com`）＋ Pages custom domain 設定 | — |
| 已發布紀錄 | **本 repo** 的 `feed/state.json`（進版控） | — |

- **自訂網域 `podcast.datasciocean.com`（2026-12-12 定案）：** `--confirm` 時會寫入 `CNAME`，並用 `gh api` 設定 Pages custom domain。**DNS 要在 Cloudflare 加一筆 `CNAME podcast → johnnyhwu.github.io`**，建議設成 DNS only（灰雲），GitHub 才能簽發 HTTPS 憑證；憑證就緒後再開 HTTPS enforce。網域可用 `--base-url` 或 `PODCAST_FEED_BASE_URL` 覆寫，發布 repo 可用 `--feed-repo` 或 `PODCAST_FEED_REPO` 覆寫。
- **⚠️ feed 網址是節目在平台上的身分。** 提交給 Spotify／Apple 之後就不要再改網址。真的要改，需要舊網址回 301 加上 `<itunes:new-feed-url>`，而 GitHub Pages 做不到逐路徑 301。
- **`feed/state.json` 是唯一的發布紀錄：** 每集存 `guid`、`pub_date`（RFC 2822 字串）、**發布時的標題**（之後改 `meta.json` 不會改到已發布的集數）、`release_tag`、`length`、`duration_s`、`uploaded`。遷移來的集數另外存 `spotify_url`、`anchor_duration`、`anchor_length`。
- **新集數的 guid** 是 `uuid5(NAMESPACE_URL, "<base>/<lang>/<slug>")`，dry-run 和正式發布算出來一樣；寫進 state 之後就凍結，之後換網域也不會變。
- **內建驗證**（本 repo 每次跑，Actions 每次也跑）：必填的 RSS／iTunes 標籤、`<language>` 等於 `brand.SHOW`、`enclosure` 是 https 且 length 為正整數、type 是 `audio/x-m4a`、`itunes:duration` 是 `HH:MM:SS`、guid／enclosure／集數不重複、**已到期的 state guid 都原封不動出現在 feed 裡**（遷移保真）、owner email（dry-run 時是警告，`--confirm` 時是錯誤）。`--confirm` 上傳後還會逐一核對每個 Release 資產的檔名與大小，全對才推送 feed。

### 每週六排程

- **排程規則：** 新集數沒帶 `--pub-date` 時，自動排到「最後一集與現在兩者之後的下一個週六台北 09:00」。一次加多集就依序排到之後的週六。`--pub-date 2026-12-26T09:00:00+08:00` 可以指定時間，`--pub-date now` 表示立刻公開。
- **為什麼 feed 只放到期的集數：** Spotify 有時會無視 `<item>` 的未來日期，一看到就直接公開。所以排程中的集數只放在 `episodes.json`，**音檔在 `--confirm` 時就先上傳到 Release**。
- **自動上架：** `publish-due.yml` 每週六 01:00 UTC（台北 09:00）執行，02:30 UTC 再補跑一次以防排程延遲；也可以從 Actions 頁面手動 `workflow_dispatch`。它執行 `scripts/build_feed.py`，feed 有變才 commit、push，並觸發 Pages 重建。沒有新集數時產出逐位元相同（`lastBuildDate` 取最新一集的 pubDate），不會產生空 commit。
- **改了 `feed_render.py` 或 `feed_repo_template/`，要再跑一次 `--confirm`**，發布 repo 裡的副本才會更新。
- **GitHub 會停用 60 天沒有活動的 repo 的排程 workflow。** 如果超過兩個月沒發新集，要到 Actions 頁面重新啟用。

### 設定值

| 名稱 | 用途 | 放哪裡 |
|---|---|---|
| `PODCAST_OWNER_EMAIL` | `<itunes:owner><itunes:email>`，Apple 驗證節目所有權用（會公開在 feed 裡） | `.env`（非機密，但不進版控）或 `--owner-email` |
| `PODCAST_FEED_BASE_URL` | 公開網址，預設 `https://podcast.datasciocean.com` | 環境變數或 `--base-url` |
| `PODCAST_FEED_REPO` | 公開發布 repo | 環境變數或 `--feed-repo` |
| `PODCAST_OUT_DIR` | 成品目錄（worktree 裡要指到主 clone 的 `out/`） | 環境變數或 `--out-dir` |

---

## 五、從 Spotify for Creators 遷移（一次性手冊）

舊 feed：`https://anchor.fm/s/117744fec/podcast/rss`（ep001–ep013）。

1. ✅ **遷移 guid（2026-12-12）：** 執行 `--migrate-from-rss`，唯讀抓舊 feed，依 `itunes:episode` 對到 `epNNN` 目錄，把 guid、pubDate、標題、Spotify 單集連結寫進 `feed/state.json`，並為 ep001–ep013 寫契約 1B 的 `publish-receipt.json`。核對結果：13 集全部對上、編號連續；本機 `.m4a` 的位元組數與舊 feed 的 enclosure length **13 集完全相同**。
2. ✅ **正式上傳（2026-12-12，Johnny 授權）：** 執行 `--all --confirm`，上傳 ep001–ep014 共 14 個 Release。`zh/feed.xml` 公開 ep001–ep013（跟舊 Spotify feed 一致），ep014 排在 2026-12-19 09:00（台北）由 Actions 自動上架。
3. ⬜ **DNS：** 在 Cloudflare 加 `CNAME podcast → johnnyhwu.github.io`（DNS only），等 Pages 憑證就緒後開 HTTPS enforce。
4. ⬜ **用外部驗證器再檢查一次** `https://podcast.datasciocean.com/zh/feed.xml`（例如 Podbase、Cast Feed Validator）。
5. ⬜ **Spotify：** 在 Spotify for Creators 後台用「轉址／Redirect 到新 RSS」功能（以後台實際名稱為準）指向新 feed，讓舊 feed 回 301。guid 沒變，Spotify 不會產生重複集數。
6. ⬜ **Apple Podcasts：** 在 Apple Podcasts Connect 用新 feed 網址新增節目（會寄驗證信到 owner email）。
7. ⬜ **轉址完成後**，ep001–ep013 回執裡的 `podcasters.spotify.com` 連結可能失效。改用 `open.spotify.com` 的單集連結，以 `--episode <slug> --receipt-url <連結> --force` 重寫。

## 六、日常發布（新的一集）

```bash
# 1. dry-run：預覽 feed/zh/feed.xml + episodes.json 並驗證（新集數自動排到下個週六 09:00）
uv run python pipeline/publish_rss.py --episode <slug> --lang zh --out-dir <主 clone>/out
# 2. Johnny 同意後才正式發布：先上傳 Release，把排程寫進發布 repo，更新 state.json
uv run python pipeline/publish_rss.py --episode <slug> --lang zh --out-dir <主 clone>/out --confirm
# 3. 週六 Actions 上架、平台出現該集後，用公開單集連結補寫契約 1B 回執
uv run python pipeline/publish_rss.py --episode <slug> --receipt-url <Spotify/Apple 單集連結>
```

發布後 commit `feed/state.json` 與 `episodes/<slug>/publish-receipt.json`。部落格 front matter 由根目錄 `distribute` skill 回補。`feed/<lang>/` 底下是本地預覽，不進版控；公開版本在發布 repo 裡。

**英文版**：`--lang en` 會產生另一份獨立 feed（`en/feed.xml`）。Actions 會自動處理 `en/episodes.json`。上架前要另外向平台提交，見第二節。

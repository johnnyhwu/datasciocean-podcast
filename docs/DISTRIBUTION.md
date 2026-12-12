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

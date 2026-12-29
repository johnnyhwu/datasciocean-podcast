# DataSci Ocean Podcast — public feed

- 中文節目 RSS:https://podcast.datasciocean.com/zh/feed.xml
- 音檔:本 repo 的 GitHub Releases(每集一個 tag,例 `ep014-zh`)
- 封面:`cover-3000.jpg`
- 逐字稿與章節:`<lang>/transcripts/`、`<lang>/chapters/`(由 feed.xml 引用)

本 repo 由 `datasciocean-podcast` 的 `pipeline/publish_rss.py --confirm` 推送產生,**不要手動編輯**。
`<lang>/episodes.json` 含排程中的集數;`.github/workflows/publish-due.yml` 每週六台北 08:37–18:37 每 30 分鐘
執行 `scripts/build_feed.py`,把 `pubDate` 已到的集數編進 `<lang>/feed.xml`。

"""每週量測快照:各集音檔下載次數(GitHub Releases)+ 選填的 Spotify / Apple 後台 CSV。

對外只有唯讀的 `gh api`(本機已登入的 gh,不加金鑰),產出
`metrics/snapshots/YYYY-MM-DD.json`(台北日期,進版控),供根目錄 analytics 總報唯讀彙整。
欄位定義、判讀限制與每週流程見 docs/DISTRIBUTION.md 第八節。

- 同一天已有快照就拒絕覆寫;加 `--force` 重抓,沒重新給的 CSV 資料沿用舊檔。
- 平均只算已公開的集數:排程中的集數已有 Release,但 feed 還沒放出。
- GitHub 的計數跟著資產走,重傳會歸零。資產 id 變了就不算增量,不輸出假的負數。
- CSV 靠單集標題對到集數,表頭用下方的別名表辨識。認不得標題欄或指標欄就報錯並印出
  實際表頭,不猜。CSV 原檔不進版控。

用法:
    uv run python pipeline/analytics.py                       # 抓今天的快照並印摘要
    uv run python pipeline/analytics.py --spotify-csv <檔> --apple-csv <檔> --csv-period all
    uv run python pipeline/analytics.py --summary             # 只讀最新快照,不連網
    uv run python pipeline/analytics.py --diff                # 最新 vs 前一份
    uv run python pipeline/analytics.py --diff 2026-12-27 2027-01-03
"""
import argparse
import csv
import json
import os
import re
import subprocess
import sys
import unicodedata
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from statistics import mean, median

sys.path.insert(0, str(Path(__file__).parent))
from publish_rss import DEFAULT_REPO, ROOT, SLUG_RE, TZ_TW, load_state

SNAPSHOTS = ROOT / "metrics" / "snapshots"
TAG_RE = re.compile(r"^ep\d{3}-(zh|en)$")
WEEK_DAYS = (5, 10)      # 「近 7 天」可接受的基準快照間隔;實際天數會一起印出來
PLATFORMS = ("spotify", "apple")

TITLE_HEADERS = {"episode", "episode title", "episode name", "title", "name"}
METRIC_HEADERS = {
    "plays": "plays", "total plays": "plays",
    "streams": "streams", "starts": "starts",
    "listeners": "listeners", "unique listeners": "listeners",
    "audience": "audience", "audience size": "audience",
    "engaged listeners": "engaged_listeners",
    "average consumption": "average_consumption_pct",
    "avg consumption": "average_consumption_pct",
}


# --------------------------------------------------------------------------
# 採集
# --------------------------------------------------------------------------

def fetch_releases(repo: str) -> list:
    r = subprocess.run(["gh", "api", "--paginate", "--slurp",
                        f"repos/{repo}/releases?per_page=100"],
                       capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"✗ gh api 失敗:{r.stderr.strip()}")
    return [rel for page in json.loads(r.stdout) for rel in page]


def taipei(iso: str) -> str:
    return datetime.fromisoformat(iso).astimezone(TZ_TW).isoformat(timespec="seconds")


def build_snapshot(releases: list, state: dict, now: datetime, repo: str):
    """回傳 (snapshot, warnings)。集數以線上 Release 為準,標題與公開時間取自 state。"""
    episodes, warnings, seen = [], [], set()
    for rel in releases:
        tag = rel["tag_name"]
        m = TAG_RE.match(tag)
        if rel.get("draft") or not m:
            warnings.append(f"略過 Release {tag}(草稿或不是單集)")
            continue
        lang = m.group(1)
        audio = [a for a in rel["assets"] if a["name"].endswith(f"-{lang}.m4a")]
        if len(audio) != 1:
            warnings.append(f"{tag} 應該有 1 個音檔,實際 {len(audio)} 個,略過")
            continue
        a = audio[0]
        slug = a["name"].removesuffix(f"-{lang}.m4a")
        sm = SLUG_RE.match(slug)
        if not sm:
            warnings.append(f"{tag} 的音檔名不合命名規則:{a['name']},略過")
            continue
        seen.add((lang, slug))
        entry = state.get(lang, {}).get("episodes", {}).get(slug)
        if not entry:
            warnings.append(f"{slug}({lang})不在 feed/state.json,視為未公開;"
                            "先確認本機是最新的 origin/main")
        pub = parsedate_to_datetime(entry["pub_date"]).astimezone(TZ_TW) if entry else None
        public = bool(pub and pub <= now)
        episodes.append({
            "slug": slug,
            "lang": lang,
            "number": int(sm.group(1)),
            "title": entry["title"] if entry else None,
            "published_at": pub.isoformat(timespec="seconds") if pub else None,
            "is_public": public,
            "age_days": round((now - pub).total_seconds() / 86400, 1) if public else None,
            "release": {
                "tag": tag,
                "published_at": taipei(rel["published_at"]),
                "asset_id": a["id"],
                "asset_name": a["name"],
                "asset_created_at": taipei(a["created_at"]),
                "size_bytes": a["size"],
                "downloads": a["download_count"],
            },
        })
    for lang in ("zh", "en"):
        for slug, e in state.get(lang, {}).get("episodes", {}).items():
            if e.get("uploaded") and (lang, slug) not in seen:
                warnings.append(f"{slug}({lang})在 state.json 是已上傳,但線上找不到音檔")
    if not episodes:
        raise SystemExit(f"✗ {repo} 沒有任何單集 Release,不寫快照")
    episodes.sort(key=lambda e: (e["lang"], e["number"]))
    snap = {
        "schema_version": 1,
        "type": "podcast_snapshot",
        "taken_at": now.isoformat(timespec="seconds"),
        "source_repo": repo,
        "totals": totals(episodes),
        "imports": {},
        "episodes": episodes,
    }
    return snap, warnings


def totals(episodes: list) -> dict:
    pub = [e["release"]["downloads"] for e in episodes if e["is_public"]]
    return {
        "public_episodes": len(pub),
        "scheduled_episodes": len(episodes) - len(pub),
        "public_downloads": sum(pub),
        "scheduled_downloads": sum(e["release"]["downloads"] for e in episodes
                                   if not e["is_public"]),
        "mean_downloads_per_public_episode": round(mean(pub), 1) if pub else None,
        "median_downloads_per_public_episode": median(pub) if pub else None,
    }


# --------------------------------------------------------------------------
# 平台後台 CSV(選填)
# --------------------------------------------------------------------------

def norm(s: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s)).casefold()


def number(raw: str):
    t = raw.strip().replace(",", "").removesuffix("%")
    if t in ("", "-", "–", "—"):
        return None
    f = float(t)
    return int(f) if f.is_integer() else f


def import_csv(snap: dict, path: Path, platform: str, period: str) -> list:
    """把 CSV 的指標寫進 snap 各集的 `platform` 區塊,回傳 warnings。"""
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.reader(f) if any(c.strip() for c in r)]
    headers = [h.strip() for h in rows[0]] if rows else []
    keys = [re.sub(r"[\s_]+", " ", h).lower() for h in headers]
    title_cols = [i for i, k in enumerate(keys) if k in TITLE_HEADERS]
    cols = {i: METRIC_HEADERS[k] for i, k in enumerate(keys) if k in METRIC_HEADERS}
    # 比例欄沒有 % 就分不出 0.45 是 45% 還是 0.45%,不收
    for i in [i for i, m in cols.items() if m.endswith("_pct")]:
        vals = [r[i].strip() for r in rows[1:] if i < len(r)]
        if any(number(v) is not None and not v.endswith("%") for v in vals):
            del cols[i]
    if len(title_cols) != 1 or not cols or len(set(cols.values())) != len(cols):
        raise SystemExit(f"✗ {platform} CSV 的標題欄或指標欄無法辨識。實際表頭:{headers}\n"
                         "  要用「每集一列」的匯出;表頭改名的話,補進 analytics.py 的別名表")
    tcol = title_cols[0]
    by_title = {norm(e["title"]): e for e in snap["episodes"] if e["title"]}
    matched, unmatched = {}, []
    for r in rows[1:]:
        r = r + [""] * (len(headers) - len(r))
        ep = by_title.get(norm(r[tcol]))
        if not ep:
            unmatched.append(r[tcol])
            continue
        key = (ep["lang"], ep["slug"])
        if key in matched:
            raise SystemExit(f"✗ {platform} CSV 有重複的集數:{r[tcol]}(可能是逐日明細,"
                             "要用每集一列的匯出)")
        try:
            matched[key] = {m: number(r[i]) for i, m in cols.items()}
        except ValueError as e:
            raise SystemExit(f"✗ {platform} CSV「{r[tcol]}」有不是數字的指標:{e}")
    if not matched:
        raise SystemExit(f"✗ {platform} CSV 沒有任何標題對得上集數,不匯入")
    for ep in snap["episodes"]:
        ep.pop(platform, None)
        if (ep["lang"], ep["slug"]) in matched:
            ep[platform] = matched[(ep["lang"], ep["slug"])]
    snap["imports"][platform] = {
        "period": period,
        "metrics": sorted(cols.values()),
        "matched_episodes": len(matched),
        "unmatched_rows": len(unmatched),
    }
    warnings = [f"{platform} CSV 對不到集數:{t}" for t in unmatched]
    ignored = [h for i, h in enumerate(headers) if i != tcol and i not in cols]
    if ignored:
        warnings.append(f"{platform} CSV 忽略的欄位:{ignored}")
    return warnings


def carry_imports(snap: dict, old: dict):
    """同日 --force 重抓時沿用舊檔的平台資料。"""
    snap["imports"] = dict(old.get("imports", {}))
    prev = index(old)
    for e in snap["episodes"]:
        for p in PLATFORMS:
            if p in prev.get((e["lang"], e["slug"]), {}):
                e[p] = prev[(e["lang"], e["slug"])][p]


# --------------------------------------------------------------------------
# 比較與輸出
# --------------------------------------------------------------------------

def index(snap: dict) -> dict:
    return {(e["lang"], e["slug"]): e for e in snap["episodes"]}


def taken(snap: dict) -> datetime:
    return datetime.fromisoformat(snap["taken_at"])


def days_between(old: dict, new: dict) -> float:
    return (taken(new) - taken(old)).total_seconds() / 86400


def delta(old: dict, new: dict, key):
    """單集下載增量;無法比較(資產重傳、舊快照漏了這集)時回傳 None。"""
    cur, prev = index(new)[key]["release"], index(old).get(key)
    if prev is None:
        created = datetime.fromisoformat(cur["asset_created_at"])
        return cur["downloads"] if created > taken(old) else None
    if prev["release"]["asset_id"] != cur["asset_id"]:
        return None
    return cur["downloads"] - prev["release"]["downloads"]


def week_baseline(snap: dict, others: list):
    """間隔最接近 7 天、且在 WEEK_DAYS 範圍內的較舊快照;沒有就 None。"""
    lo, hi = WEEK_DAYS
    cands = [o for o in others if lo <= days_between(o, snap) <= hi]
    return min(cands, key=lambda o: abs(days_between(o, snap) - 7), default=None)


def signed(d) -> str:
    return "—" if d is None else f"{d:+d}"


def render(snap: dict, base: dict | None, label: str) -> str:
    """各集一列:下載數、相對 base 的增量、公開天數。"""
    t = snap["totals"]
    out = [f"快照 {snap['taken_at']}"]
    if base:
        out.append(f"{label}:相對 {base['taken_at']}(實際間隔 {days_between(base, snap):.1f} 天)")
    else:
        out.append(f"{label}:—(沒有間隔 {WEEK_DAYS[0]}–{WEEK_DAYS[1]} 天的舊快照可比)")
    out += ["", f"{'下載':>4} {'增量':>4} {'公開天數':>6}  集數"]
    deltas = {}
    for e in snap["episodes"]:
        key = (e["lang"], e["slug"])
        deltas[key] = delta(base, snap, key) if base else None
        age = f"{e['age_days']:.1f}" if e["is_public"] else "未公開"
        extra = "".join(f"  {p}={json.dumps(e[p])}" for p in PLATFORMS if p in e)
        out.append(f"{e['release']['downloads']:>6} {signed(deltas[key]):>6} {age:>8}  "
                   f"{e['slug']} ({e['lang']}){extra}")
    out += ["", f"已公開 {t['public_episodes']} 集:共 {t['public_downloads']} 次下載,"
                f"集均 {t['mean_downloads_per_public_episode']},"
                f"中位數 {t['median_downloads_per_public_episode']}"]
    if t["scheduled_episodes"]:
        out.append(f"未公開 {t['scheduled_episodes']} 集:{t['scheduled_downloads']} 次下載"
                   "(feed 還沒放出,不計入集均)")
    if base:
        pub = [deltas[(e["lang"], e["slug"])] for e in snap["episodes"] if e["is_public"]]
        known = [d for d in pub if d is not None]
        out.append(f"已公開集數增量合計 {signed(sum(known) if known else None)}"
                   + (f"(另有 {len(pub) - len(known)} 集無法比較)" if len(known) < len(pub) else ""))
    return "\n".join(out)


def load_all() -> list:
    return [json.loads(p.read_text()) for p in sorted(SNAPSHOTS.glob("????-??-??.json"))]


def load_one(date: str) -> dict:
    p = SNAPSHOTS / f"{date}.json"
    if not p.exists():
        raise SystemExit(f"✗ 沒有這份快照:{date}")
    return json.loads(p.read_text())


def weekly_summary(snaps: list) -> str:
    return render(snaps[-1], week_baseline(snaps[-1], snaps[:-1]), "近 7 天增量")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--summary", action="store_true", help="只讀最新快照印摘要,不連網")
    mode.add_argument("--diff", nargs="*", metavar="日期",
                      help="比較兩份快照:不給日期=最新 vs 前一份;一個=它 vs 最新;兩個=舊 新")
    ap.add_argument("--spotify-csv", type=Path, help="Spotify for Creators 匯出(每集一列)")
    ap.add_argument("--apple-csv", type=Path, help="Apple Podcasts Connect 匯出(每集一列)")
    ap.add_argument("--csv-period", help="CSV 涵蓋的期間:all 或 2026-12-21..2026-12-27")
    ap.add_argument("--force", action="store_true", help="覆寫今天已有的快照")
    ap.add_argument("--feed-repo", default=os.environ.get("PODCAST_FEED_REPO", DEFAULT_REPO))
    a = ap.parse_args()
    csvs = {p: f for p, f in (("spotify", a.spotify_csv), ("apple", a.apple_csv)) if f}

    if a.summary or a.diff is not None:
        if csvs or a.csv_period or a.force:
            ap.error("--summary / --diff 只讀快照,不能搭配 CSV 或 --force")
        snaps = load_all()
        if not snaps:
            raise SystemExit("✗ 還沒有任何快照,先不加參數執行一次")
        if a.summary:
            print(weekly_summary(snaps))
            return
        if len(a.diff) > 2:
            ap.error("--diff 最多兩個日期")
        if not a.diff and len(snaps) < 2:
            raise SystemExit("✗ 只有一份快照,還不能比較")
        old = load_one(a.diff[0]) if a.diff else snaps[-2]
        new = load_one(a.diff[1]) if len(a.diff) == 2 else snaps[-1]
        if days_between(old, new) <= 0:
            raise SystemExit("✗ 舊快照的日期必須早於新快照")
        print(render(new, old, "增量"))
        return

    if csvs and not re.fullmatch(r"all|\d{4}-\d\d-\d\d\.\.\d{4}-\d\d-\d\d", a.csv_period or ""):
        ap.error("匯入 CSV 要用 --csv-period 註明期間:all 或 YYYY-MM-DD..YYYY-MM-DD")
    if a.csv_period and not csvs:
        ap.error("--csv-period 要搭配 --spotify-csv 或 --apple-csv")

    now = datetime.now(TZ_TW)
    dst = SNAPSHOTS / f"{now:%Y-%m-%d}.json"
    if dst.exists() and not a.force:
        raise SystemExit(f"✗ 今天已有快照 {dst.relative_to(ROOT)};要重抓加 --force")
    snap, warnings = build_snapshot(fetch_releases(a.feed_repo), load_state(), now, a.feed_repo)
    if dst.exists():
        carry_imports(snap, json.loads(dst.read_text()))
    for platform, path in csvs.items():
        warnings += import_csv(snap, path, platform, a.csv_period)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(snap, ensure_ascii=False, indent=2) + "\n")
    print(weekly_summary(load_all()))
    for w in warnings:
        print(f"  ⚠ {w}")
    print(f"-> {dst.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

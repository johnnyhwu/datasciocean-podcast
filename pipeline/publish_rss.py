"""自管 RSS 發布:音檔放 GitHub Releases,feed.xml 與封面放 GitHub Pages,每週六排程上架。

架構(2026-12-12 Johnny 拍板,見 docs/DISTRIBUTION.md):
- 公開發布 repo `johnnyhwu/datasciocean-podcast-feed`(--feed-repo / PODCAST_FEED_REPO
  可覆寫),GitHub Pages 自訂網域 `https://podcast.datasciocean.com`
  (--base-url / PODCAST_FEED_BASE_URL 可覆寫)。
- 每集每語言一個 Release tag(`ep014-zh`),資產是 `out/<slug>/<lang>/<slug>-<lang>.m4a`。
- **每週六排程:** 新集數沒指定 `--pub-date` 時,自動排到「最後一集與現在之後的
  下一個週六台北 09:00」。音檔在 --confirm 時就先上傳,但 `<lang>/feed.xml`
  只放 `pubDate <= 現在` 的集數(Spotify 有時會無視未來日期直接公開);
  排程中的集數只寫進發布 repo 的 `<lang>/episodes.json`,由那邊的 GitHub Actions
  (`publish-due.yml`,每週六台北 08:37 起每 30 分鐘)時間到了再編進 feed。
- **逐字稿與章節檔**(`transcript.py`、`shownotes.py` 產在 `out/`)跟 feed.xml 放同一個
  Pages repo:`<lang>/transcripts/`、`<lang>/chapters/`。不放 Release,因為 Release 一律回
  `application/octet-stream` 附件、沒有 CORS 標頭,網頁播放器讀不到;放 Pages 也能和
  feed.xml 同一個 commit 上線,不會連到不存在的檔案。新集數必備;舊集數有檔案才輸出標籤。
- `feed/state.json`(進版控)是「已經上傳/排定了什麼」的唯一紀錄:guid、pubDate、
  發布時的標題、Release tag、音檔大小與長度、`uploaded`。**guid 一經發布永不改。**
- 渲染與驗證在 `feed_render.py`(純標準庫),--confirm 時原封不動複製到發布 repo
  的 `scripts/build_feed.py`,兩邊同一份邏輯。

預設是 dry-run:只在本地 `feed/<lang>/` 產出預覽並驗證。加 `--confirm` 才上傳
Release 並推送發布 repo —— 這是對外公開發布,必須先取得 Johnny 的明確同意。

用法:
    # 一次性遷移工具,2026-12-12 已完成,不要再執行
    uv run python pipeline/publish_rss.py --migrate-from-rss https://anchor.fm/s/117744fec/podcast/rss

    # dry-run 預覽(新集數自動排下個週六)
    uv run python pipeline/publish_rss.py --episode <slug> --out-dir /abs/path/out

    # 正式發布(對外!)
    uv run python pipeline/publish_rss.py --episode <slug> --out-dir <out> --confirm
    uv run python pipeline/publish_rss.py --all --out-dir <out> --confirm

    # 平台出現該集之後,補寫契約 1B 回執
    uv run python pipeline/publish_rss.py --episode <slug> --receipt-url https://open.spotify.com/episode/...
"""
import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import format_datetime, parsedate_to_datetime
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent))
from brand import DESCRIPTION, SHOW              # 節目層級字串只有一份
from shownotes import append_utm, check_chapter_sync, check_chapters, parse_chapters
import transcript                                # 逐字稿檔名與檢查只有一份
import feed_render                               # 渲染與驗證只有一份(兩個 repo 共用)

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "feed" / "state.json"
COVER = ROOT / "thumbnail" / "cover-3000.jpg"
TEMPLATE = Path(__file__).parent / "feed_repo_template"
DEFAULT_REPO = "johnnyhwu/datasciocean-podcast-feed"
DEFAULT_BASE = "https://podcast.datasciocean.com"
AUTHOR = "DataSci Ocean"
CATEGORY = "Technology"
TZ_TW = timezone(timedelta(hours=8))
SLOT_WEEKDAY, SLOT_HOUR = 5, 9                   # 週六 09:00 台北
RECEIPT_LANG = {"zh": "zh-tw", "en": "en"}       # 契約 1B 的 lang 值
SLUG_RE = re.compile(r"^ep(\d{3})-[a-z0-9]+(?:-[a-z0-9]+)*$")
I = feed_render.I


# --------------------------------------------------------------------------
# 狀態檔與集數
# --------------------------------------------------------------------------

def load_state() -> dict:
    if STATE.exists():
        return json.loads(STATE.read_text())
    return {"schema_version": 1}


def save_state(state: dict):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n")


def lang_state(state: dict, lang: str) -> dict:
    return state.setdefault(lang, {}).setdefault("episodes", {})


def episodes_by_number() -> dict:
    out = {}
    for d in sorted((ROOT / "episodes").iterdir()):
        m = SLUG_RE.match(d.name)
        if m and (d / "meta.json").exists():
            out[int(m.group(1))] = d.name
    return out


def meta(slug: str) -> dict:
    return json.loads((ROOT / "episodes" / slug / "meta.json").read_text())


def audio_path(out_dir: Path, slug: str, lang: str) -> Path:
    return out_dir / slug / lang / f"{slug}-{lang}.m4a"


def text_assets(out_dir: Path, slug: str, lang: str) -> dict:
    """逐字稿與章節檔:{發布 repo 內的相對路徑: 本機檔案}。"""
    d = out_dir / slug / lang
    vtt, txt = transcript.paths(d)
    return {f"{lang}/transcripts/{vtt.name}": vtt,
            f"{lang}/transcripts/{txt.name}": txt,
            f"{lang}/chapters/{slug}-{lang}.json": d / "chapters.json"}


def attach_text_assets(e: dict, out_dir: Path, slug: str, lang: str, base: str, md: str,
                       required: bool):
    """檢查逐字稿與章節檔,把網址與章節放進 e["_episode"]。

    新集數(required)與線上已經有的集數(state 的 text_assets)缺檔就擋下:
    後者若默默略過,線上的標籤會消失。其餘舊集數三個檔都沒有就不輸出標籤。
    """
    files = text_assets(out_dir, slug, lang)
    lost = [str(p) for p in files.values() if not p.exists()]
    if len(lost) == len(files) and not required and not e.get("text_assets"):
        return
    if lost:
        raise SystemExit(f"✗ {slug}:缺逐字稿或章節檔,先跑 transcript.py 與 shownotes.py"
                         f"(已發布的集數用 shownotes.py --chapters-only)\n  " + "\n  ".join(lost))
    vtt, txt, js = files.values()
    errs = transcript.check(vtt.read_text(), txt.read_text(), e["duration_s"])
    errs += check_chapter_sync(md, json.loads(js.read_text()), lang)
    if errs:
        raise SystemExit(f"✗ {slug}:逐字稿或章節檔不合格\n  " + "\n  ".join(errs))
    vtt_url, _, js_url = (f"{base}/{rel}" for rel in files)
    e["text_assets"] = True
    e["_files"] = files
    e["_episode"].update(
        transcript_url=vtt_url, chapters_url=js_url,
        chapters=[{"start": t, "title": name} for t, name in parse_chapters(md, lang)])


def check_feed_chapters(xml: bytes, items: list, lang: str) -> list:
    """從渲染好的 RSS 讀回 psc:chapters,和 SHOWNOTES.md、chapters.json 三方核對。"""
    ns = feed_render.NS
    by_guid = {it.findtext("guid"): it for it in ET.fromstring(xml).iter("item")}
    errs = []
    for slug, e in items:
        if "_files" not in e:
            continue
        psc = [(c.get("start"), c.get("title"))
               for c in by_guid[e["guid"]].findall("psc:chapters/psc:chapter", ns)]
        data = json.loads(e["_files"][f"{lang}/chapters/{slug}-{lang}.json"].read_text())
        errs += [f"{slug}:{x}" for x in check_chapter_sync(e["_md"], data, lang, psc)]
    return errs


def release_tag(slug: str, lang: str) -> str:
    return f"{slug.split('-')[0]}-{lang}"          # ep014-coding-... -> ep014-zh


def new_guid(base: str, slug: str, lang: str) -> str:
    """新集數的 guid:由節目網址與 slug 決定的 UUIDv5,dry-run 與正式發布算出來一樣。
    寫進 state.json 之後就凍結,之後換網域也不會跟著變。"""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{base}/{lang}/{slug}"))


def next_slot(after: datetime) -> datetime:
    """`after` 之後(不含)的第一個週六台北 09:00。"""
    t = after.astimezone(TZ_TW)
    d = t.date()
    while True:
        cand = datetime(d.year, d.month, d.day, SLOT_HOUR, tzinfo=TZ_TW)
        if d.weekday() == SLOT_WEEKDAY and cand > t:
            return cand
        d += timedelta(days=1)


def probe_duration(path: Path) -> float:
    """用 macOS 內建 afinfo 量長度(不引入 ffmpeg / ffprobe)。"""
    out = subprocess.run(["afinfo", str(path)], capture_output=True, text=True,
                         check=True).stdout
    m = re.search(r"estimated duration:\s*([\d.]+)", out)
    if not m:
        raise SystemExit(f"✗ afinfo 量不到長度:{path}")
    return float(m.group(1))


def hms(secs: float) -> str:
    s = int(round(secs))
    return f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}"


def hms_to_secs(t: str) -> int:
    parts = [int(x) for x in t.split(":")]
    while len(parts) < 3:
        parts.insert(0, 0)
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


# --------------------------------------------------------------------------
# 遷移:從 Spotify for Creators(Anchor)舊 feed 取 guid / pubDate / 連結
# --------------------------------------------------------------------------

def migrate(rss_url: str, lang: str, force: bool) -> dict:
    """唯讀抓舊 feed,依 itunes:episode 對到 epNNN 目錄,寫 state 與回執。
    只寫本 repo 的檔案,不碰任何對外的東西,所以不需要 --confirm。"""
    r = requests.get(rss_url, timeout=60)
    r.raise_for_status()
    ch = ET.fromstring(r.content).find("channel")
    by_num = episodes_by_number()
    state = load_state()
    eps = lang_state(state, lang)
    rows, problems = [], []
    for it in ch.findall("item"):
        num_txt = it.findtext(I + "episode")
        if not num_txt:
            problems.append(f"舊 feed 有一集沒有 itunes:episode:{it.findtext('title')}")
            continue
        num = int(num_txt)
        slug = by_num.get(num)
        if not slug:
            problems.append(f"舊 feed 第 {num} 集找不到對應的 episodes/ep{num:03d}-*")
            continue
        guid = it.findtext("guid").strip()
        pub = it.findtext("pubDate").strip()
        title = it.findtext("title").strip()
        link = (it.findtext("link") or "").strip()
        dur = it.findtext(I + "duration") or ""
        enc = it.find("enclosure")
        prev = eps.get(slug)
        if prev and prev.get("guid") != guid and not force:
            problems.append(f"{slug} 已有不同的 guid {prev['guid']},不覆寫(要覆寫加 --force)")
            continue
        entry = dict(prev or {})
        entry.update({
            "guid": guid,
            "pub_date": pub,                       # 原樣保留 RFC 2822 字串
            "title": title,                        # 已發布的標題,不跟著 meta.json 改
            "spotify_url": link,
            "release_tag": release_tag(slug, lang),
            "source": "anchor-migration",
            "anchor_duration": dur,
            "anchor_length": int(enc.get("length")) if enc is not None else None,
        })
        eps[slug] = entry
        rows.append((num, slug, guid, pub, link, dur))
        write_receipt(slug, lang, entry, link, force)
    state[lang]["migrated_from"] = {
        "url": rss_url,
        "migrated_at": datetime.now(TZ_TW).isoformat(timespec="seconds"),
        "items": len(rows),
    }
    save_state(state)

    print(f"舊 feed:{rss_url}")
    for num, slug, guid, pub, link, dur in sorted(rows):
        print(f"{num:>3}  {slug:42s} {guid:38s} {pub:31s} {dur}\n     {link}")
    got = {r[0] for r in rows}
    missing = sorted(set(range(1, max(got or {0}) + 1)) - got)
    print(f"\n對到 {len(rows)} 集" + (f";缺 {missing}" if missing else ",編號連續無缺"))
    for p in problems:
        print(f"  ⚠ {p}")
    print(f"-> {STATE.relative_to(ROOT)}")
    return state


def write_receipt(slug: str, lang: str, entry: dict, url: str, force: bool):
    """依根目錄 docs/contracts.md 契約 1B 寫 publish-receipt.json。"""
    dst = ROOT / "episodes" / slug / "publish-receipt.json"
    if dst.exists() and not force:
        print(f"  · {slug} 已有回執,不覆寫")
        return
    m = meta(slug)
    if entry.get("duration_s"):
        mins = round(entry["duration_s"] / 60)
    elif entry.get("anchor_duration"):
        mins = round(hms_to_secs(entry["anchor_duration"]) / 60)
    else:
        raise SystemExit(f"✗ {slug} 不知道長度,寫不了回執")
    receipt = {
        "schema_version": 1,
        "type": "podcast_episode",
        "episode_slug": slug,
        "category": m.get("category", "paper-intro"),
        "article": m["article"],
        "lang": RECEIPT_LANG[lang],
        "title": entry["title"],
        "url": url,
        "duration": f"{mins} min",
        "published_at": parsedate_to_datetime(entry["pub_date"])
                        .astimezone(TZ_TW).isoformat(timespec="seconds"),
    }
    dst.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")


# --------------------------------------------------------------------------
# show notes -> 單集 description(HTML)
# --------------------------------------------------------------------------

URL_RE = re.compile(r"https?://[^\s<>()（）]+")


def shownotes_html(md: str, slug: str, lang: str) -> str:
    """把 shownotes.py 產的 SHOWNOTES.md 轉成平台吃的簡單 HTML。

    只處理 shownotes.py 會產出的形狀:第一行標題(丟掉,item 有 title)、段落、
    `**粗體**` 小標、`- ` 條列、裸網址。datasciocean.com 的連結補 UTM
    (舊集數的 SHOWNOTES 早於 UTM 功能;append_utm 是冪等的)。
    """
    def inline(t: str) -> str:
        t = html.escape(t, quote=False)
        t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)

        def link(m):
            raw = html.unescape(m.group(0))
            u = append_utm(raw, source="podcast", medium="shownotes",
                           campaign=slug, content=f"blog_{lang}")
            return f'<a href="{html.escape(u)}">{html.escape(raw)}</a>'
        return URL_RE.sub(link, t)

    lines = md.splitlines()
    if lines and lines[0].startswith("# "):
        lines = lines[1:]
    out, ul = [], False
    for ln in lines:
        s = ln.strip()
        if s.startswith("- "):
            if not ul:
                out.append("<ul>")
                ul = True
            out.append(f"<li>{inline(s[2:])}</li>")
            continue
        if ul:
            out.append("</ul>")
            ul = False
        if s:
            out.append(f"<p>{inline(s)}</p>")
    if ul:
        out.append("</ul>")
    return "".join(out)


# --------------------------------------------------------------------------
# 組資料
# --------------------------------------------------------------------------

def channel_dict(lang: str, base: str, owner_email: str | None) -> dict:
    show = SHOW[lang]
    return {
        "title": show["feed_title"],        # 上架顯示名,不是口播名 show["name"]
        "link": show["site"],
        "language": show["language"],
        "description": DESCRIPTION[lang],
        "author": AUTHOR,
        "owner_email": owner_email or "",
        "category": CATEGORY,
        "type": "episodic",
        "image": f"{base}/cover-3000.jpg",
        "feed_url": f"{base}/{lang}/feed.xml",
        "generator": "datasciocean-podcast/pipeline/publish_rss.py",
    }


def build_episodes(state, lang, out_dir, base, repo, add, pub_override, now):
    """回傳 [(slug, entry)]:state 裡已有的集數 + 這次要加的新集數。
    新集數沒指定 --pub-date 就依序排到下一個空的週六 09:00。"""
    eps = lang_state(state, lang)
    latest = max([parsedate_to_datetime(e["pub_date"]) for e in eps.values()
                  if e.get("pub_date")] + [now])
    items = []
    for slug in sorted(set(eps) | set(add)):
        e = dict(eps.get(slug) or {})
        m = meta(slug)
        if lang not in m:
            raise SystemExit(f"✗ {slug}/meta.json 沒有 {lang} 區塊")
        if "pub_date" not in e:
            when = pub_override or next_slot(latest)
            latest = max(latest, when)
            e["pub_date"] = format_datetime(when.astimezone(TZ_TW))
        e.setdefault("guid", new_guid(base, slug, lang))
        e.setdefault("title", m[lang]["title"])
        e.setdefault("release_tag", release_tag(slug, lang))
        mp = audio_path(out_dir, slug, lang)
        if mp.exists():
            e["length"] = mp.stat().st_size
            e["duration_s"] = round(probe_duration(mp), 3)
            e["_local"] = str(mp)
        elif not (e.get("length") and e.get("duration_s")):
            raise SystemExit(f"✗ {slug}:找不到本機音檔 {mp},state 也沒有上傳過的大小與長度。"
                             f"\n  用 --out-dir 指到主 clone 的 out/")
        sn = out_dir / slug / lang / "SHOWNOTES.md"
        if not sn.exists():
            raise SystemExit(f"✗ {slug}:找不到 {sn},先跑 shownotes.py")
        md = e["_md"] = sn.read_text()
        if slug not in eps:              # 只擋新集數;已發布的舊集數早於這條規則
            bad = check_chapters(md, lang)
            if bad:
                raise SystemExit(f"✗ {slug}:{sn} 章節不合格,重跑 shownotes.py\n  "
                                 + "\n  ".join(bad))
        e["_episode"] = {
            "slug": slug,
            "guid": e["guid"],
            "title": e["title"],
            "description_html": shownotes_html(md, slug, lang),
            "link": append_utm(SHOW[lang]["post"].format(
                category=m.get("category", "paper-intro"), article=m["article"]),
                source="podcast", medium="shownotes", campaign=slug,
                content=f"blog_{lang}"),
            "pub_date": e["pub_date"],
            "enclosure_url": (f"https://github.com/{repo}/releases/download/"
                              f"{e['release_tag']}/{slug}-{lang}.m4a"),
            "length": e["length"],
            "type": feed_render.MIME,
            "duration": hms(e["duration_s"]),
            "episode": m["number"],
        }
        attach_text_assets(e, out_dir, slug, lang, base, md, required=slug not in eps)
        items.append((slug, e))
    items.sort(key=lambda x: parsedate_to_datetime(x[1]["pub_date"]))
    return items


# --------------------------------------------------------------------------
# 對外發布(只有 --confirm 才會跑到)
# --------------------------------------------------------------------------

def run(cmd, **kw):
    print("  $ " + " ".join(cmd), flush=True)
    return subprocess.run(cmd, check=True, text=True, **kw)


def ensure_release(repo, slug, lang, e) -> str:
    """一集一個 tag。已有同名同大小的資產就跳過,大小不同才覆蓋。回傳狀態字串。"""
    tag, f = e["release_tag"], Path(e["_local"])
    view = subprocess.run(["gh", "release", "view", tag, "-R", repo, "--json", "assets"],
                          capture_output=True, text=True)
    if view.returncode != 0:
        run(["gh", "release", "create", tag, str(f), "-R", repo,
             "--title", f"{tag}: {e['title']}",
             "--notes", f"{SHOW[lang]['name']} — {slug} ({lang})"])
        return "created"
    assets = {a["name"]: a["size"] for a in json.loads(view.stdout)["assets"]}
    if assets.get(f.name) == f.stat().st_size:
        return "exists"
    run(["gh", "release", "upload", tag, str(f), "-R", repo, "--clobber"])
    return "uploaded"


def verify_releases(repo, items) -> list:
    """逐一核對每個 tag 都有同名、同大小的資產。回傳錯誤清單。"""
    errs = []
    for slug, e in items:
        r = subprocess.run(["gh", "release", "view", e["release_tag"], "-R", repo,
                            "--json", "assets"], capture_output=True, text=True)
        if r.returncode != 0:
            errs.append(f"{e['release_tag']} 不存在")
            continue
        want = Path(e["_episode"]["enclosure_url"]).name
        got = {a["name"]: a["size"] for a in json.loads(r.stdout)["assets"]}
        if got.get(want) != e["length"]:
            errs.append(f"{e['release_tag']}/{want} 大小 {got.get(want)} ≠ {e['length']}")
    return errs


def push_feed_repo(repo, lang, base, checkout: Path, channel, episodes, xml, files, message):
    """files:逐字稿與章節檔 {相對路徑: 本機檔案},和 feed.xml 同一個 commit 推送。"""
    if not (checkout / ".git").exists():
        checkout.parent.mkdir(parents=True, exist_ok=True)
        run(["gh", "repo", "clone", repo, str(checkout)])
    run(["git", "-C", str(checkout), "pull", "--ff-only"])
    d = checkout / lang
    d.mkdir(exist_ok=True)
    (d / "channel.json").write_text(json.dumps(channel, ensure_ascii=False, indent=2) + "\n")
    (d / "episodes.json").write_text(json.dumps(episodes, ensure_ascii=False, indent=2) + "\n")
    (d / "feed.xml").write_bytes(xml)
    for rel, src in files.items():
        (checkout / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, checkout / rel)
    shutil.copyfile(COVER, checkout / "cover-3000.jpg")
    (checkout / ".nojekyll").write_text("")
    host = base.split("://", 1)[1].split("/", 1)[0]
    if not host.endswith("github.io"):
        (checkout / "CNAME").write_text(host + "\n")
    (checkout / "scripts").mkdir(exist_ok=True)
    shutil.copyfile(Path(__file__).parent / "feed_render.py", checkout / "scripts" / "build_feed.py")
    wf = checkout / ".github" / "workflows"
    wf.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(TEMPLATE / "publish-due.yml", wf / "publish-due.yml")
    shutil.copyfile(TEMPLATE / "README.md", checkout / "README.md")
    run(["git", "-C", str(checkout), "add", "-A"])
    if subprocess.run(["git", "-C", str(checkout), "diff", "--cached", "--quiet"]).returncode == 0:
        print("  · 發布 repo 沒有變化,不推送")
    else:
        run(["git", "-C", str(checkout), "commit", "-m", message])
        run(["git", "-C", str(checkout), "push", "origin", "HEAD:main"])
    return host


def set_pages_domain(repo, host):
    """設定 Pages 自訂網域。DNS 還沒生效時 HTTPS enforce 會失敗,先略過不擋。"""
    if host.endswith("github.io"):
        return
    run(["gh", "api", "-X", "PUT", f"repos/{repo}/pages", "-f", f"cname={host}"])
    r = subprocess.run(["gh", "api", "-X", "PUT", f"repos/{repo}/pages",
                        "-F", "https_enforced=true"], capture_output=True, text=True)
    print("  · HTTPS enforce " + ("已開啟" if r.returncode == 0
                                   else "暫時無法開啟(DNS/憑證未就緒,之後再開)"))


# --------------------------------------------------------------------------

def load_env_value(key: str) -> str | None:
    """只讀單一個非機密設定;不印、不改 .env。"""
    if os.environ.get(key):
        return os.environ[key]
    env = ROOT / ".env"
    if env.exists():
        for ln in env.read_text().splitlines():
            if ln.startswith(key + "="):
                return ln.split("=", 1)[1].strip() or None
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--lang", default="zh", choices=sorted(SHOW))
    ap.add_argument("--episode", action="append", default=[],
                    help="要加進發布清單的集數 slug(可重複)")
    ap.add_argument("--all", action="store_true",
                    help="所有本機有成品(.m4a + SHOWNOTES.md)的集數")
    ap.add_argument("--out-dir", type=Path,
                    default=Path(os.environ.get("PODCAST_OUT_DIR", ROOT / "out")),
                    help="成品目錄(worktree 裡要指到主 clone 的 out/)")
    ap.add_argument("--base-url", default=os.environ.get("PODCAST_FEED_BASE_URL", DEFAULT_BASE))
    ap.add_argument("--feed-repo", default=os.environ.get("PODCAST_FEED_REPO", DEFAULT_REPO))
    ap.add_argument("--feed-checkout", type=Path, default=None,
                    help="發布 repo 的本機工作目錄(預設 <out-dir>/.feed-repo)")
    ap.add_argument("--owner-email", default=None)
    ap.add_argument("--pub-date", default=None,
                    help="新集數的發布時間:ISO 8601 或 now;預設下一個週六台北 09:00")
    ap.add_argument("--now", default=None, help="把「現在」設成某個 ISO 時間(測試用)")
    ap.add_argument("--migrate-from-rss", metavar="URL")
    ap.add_argument("--receipt-url", metavar="URL",
                    help="平台公開單集連結;配 --episode 寫契約 1B 回執")
    ap.add_argument("--force", action="store_true", help="覆寫既有 guid / 回執")
    ap.add_argument("--confirm", action="store_true",
                    help="真的上傳 Release 並推送發布 repo(對外公開發布)")
    a = ap.parse_args()
    base = a.base_url.rstrip("/")
    out_dir = a.out_dir.resolve()
    now = (datetime.fromisoformat(a.now) if a.now else datetime.now(timezone.utc))

    if a.migrate_from_rss:
        migrate(a.migrate_from_rss, a.lang, a.force)
        if not (a.episode or a.all or a.confirm):
            print("\n(只做遷移;要預覽 feed 再跑一次不帶 --migrate-from-rss)")
            return

    state = load_state()
    known = lang_state(state, a.lang)
    if a.receipt_url:
        if len(a.episode) != 1:
            raise SystemExit("✗ --receipt-url 要配一個 --episode")
        slug = a.episode[0]
        e = known.get(slug)
        if not e or not e.get("uploaded"):
            raise SystemExit(f"✗ {slug} 還沒用 --confirm 上傳過,state 裡沒有紀錄")
        if parsedate_to_datetime(e["pub_date"]) > now:
            raise SystemExit(f"✗ {slug} 排在 {e['pub_date']},還沒公開")
        write_receipt(slug, a.lang, e, a.receipt_url, a.force)
        print(f"-> episodes/{slug}/publish-receipt.json")
        return

    add = list(a.episode)
    if a.all:
        add += [d.name for d in sorted((ROOT / "episodes").iterdir())
                if SLUG_RE.match(d.name)
                and audio_path(out_dir, d.name, a.lang).exists()
                and (out_dir / d.name / a.lang / "SHOWNOTES.md").exists()]
    for s in add:
        if not SLUG_RE.match(s) or not (ROOT / "episodes" / s / "meta.json").exists():
            raise SystemExit(f"✗ 找不到集數 episodes/{s}/meta.json")
    add = list(dict.fromkeys(add))

    pub_override = None
    if a.pub_date:
        pub_override = now if a.pub_date == "now" else datetime.fromisoformat(a.pub_date)
        if pub_override.tzinfo is None:
            raise SystemExit("✗ --pub-date 要帶時區,例:2026-12-19T09:00:00+08:00")

    items = build_episodes(state, a.lang, out_dir, base, a.feed_repo, add, pub_override, now)
    owner_email = a.owner_email or load_env_value("PODCAST_OWNER_EMAIL")
    channel = channel_dict(a.lang, base, owner_email)
    episodes = [e["_episode"] for _, e in items]
    due, later = feed_render.split_due(episodes, now)
    xml = feed_render.render(channel, due)

    preview = ROOT / "feed" / a.lang
    preview.mkdir(parents=True, exist_ok=True)
    (preview / "feed.xml").write_bytes(xml)
    (preview / "episodes.json").write_text(json.dumps(episodes, ensure_ascii=False, indent=2) + "\n")

    # 已經公開(到期)的 state guid 都必須原封不動出現在 feed 裡
    required = [e["guid"] for e in known.values()
                if e.get("pub_date") and parsedate_to_datetime(e["pub_date"]) <= now]
    errs, warns = feed_render.validate(xml, channel["language"], required,
                                       strict_email=a.confirm)
    # 排程中的集數不在 feed.xml 裡,要等 Actions 編入那天才會被驗證;先用全部集數驗一次
    full = feed_render.render(channel, episodes)
    full_errs, _ = feed_render.validate(full, channel["language"], strict_email=a.confirm)
    errs += [x for x in full_errs if x not in errs]
    errs += check_feed_chapters(full, items, a.lang)
    if not COVER.exists():
        errs.append(f"找不到封面 {COVER}")

    print(f"feed:{channel['feed_url']}  (feed 內 {len(due)} 集,排程中 {len(later)} 集)")
    print(f"{'#':>3}  {'slug':42s} {'長度':8s} {'大小':>10s}  pubDate")
    for slug, e in items:
        ep = e["_episode"]
        st = "⏳" if ep in later else "  "
        new = "新" if slug not in known else ("  " if known[slug].get("uploaded") else "遷")
        anchor = known.get(slug, {}).get("anchor_duration")
        diff = (f"  ⚠ 舊 feed 是 {anchor}"
                if anchor and abs(hms_to_secs(anchor) - e["duration_s"]) > 2 else "")
        text = "  逐字稿+章節" if "_files" in e else ""
        print(f"{ep['episode']:>3}{new}{st} {slug:40s} {ep['duration']} {ep['length']:>10,}  "
              f"{ep['pub_date']}{text}{diff}")
    print("  (新 = 這次新增;遷 = 從舊 feed 遷移、尚未上傳;⏳ = 排程中,不在 feed.xml)")
    for w in warns:
        print(f"  ⚠ {w}")
    for x in errs:
        print(f"  ✗ {x}")
    print(f"-> {(preview / 'feed.xml').relative_to(ROOT)}")
    if errs:
        raise SystemExit(f"\n✗ 驗證失敗 {len(errs)} 項,不發布")
    print(f"✓ 結構驗證通過({len(errs)} errors, {len(warns)} warnings)")

    if not a.confirm:
        print("\n(dry-run:沒有上傳任何東西。正式發布要 Johnny 明確同意後加 --confirm)")
        return

    # ---- 以下是對外公開發布 ----
    todo = [(s, e) for s, e in items if not known.get(s, {}).get("uploaded")]
    print(f"\n上傳 {len(todo)} 集到 {a.feed_repo} 的 Releases …")
    result = {}
    for slug, e in todo:
        if "_local" not in e:
            raise SystemExit(f"✗ {slug} 沒有本機音檔可以上傳")
        result[slug] = ensure_release(a.feed_repo, slug, a.lang, e)
    bad = verify_releases(a.feed_repo, [(s, e) for s, e in items if "_local" in e])
    if bad:
        raise SystemExit("✗ Release 核對失敗,不推送 feed:\n  " + "\n  ".join(bad))
    print(f"✓ Release 核對:{len(items)} 個 tag 的資產名稱與大小都正確 "
          f"({', '.join(f'{k}={sum(v == k for v in result.values())}' for k in ('created', 'uploaded', 'exists'))})")

    checkout = a.feed_checkout or (out_dir / ".feed-repo")
    host = push_feed_repo(a.feed_repo, a.lang, base, checkout, channel, episodes, xml,
                          {k: v for _, e in items for k, v in e.get("_files", {}).items()},
                          f"feed({a.lang}): {len(due)} live, {len(later)} scheduled"
                          + (f"; upload {', '.join(s.split('-')[0] for s, _ in todo)}" if todo else ""))
    set_pages_domain(a.feed_repo, host)
    for slug, e in items:
        rec = known.setdefault(slug, {})
        for k in ("guid", "pub_date", "title", "release_tag", "length", "duration_s"):
            rec[k] = e[k]
        if e.get("text_assets"):
            rec["text_assets"] = True
        rec["uploaded"] = True
    save_state(state)
    print(f"✓ 已發布。state 已更新:{STATE.relative_to(ROOT)}(記得 commit)")
    for ep in later:
        print(f"  ⏳ ep{ep['episode']:03d} 排在 {ep['pub_date']},由發布 repo 的 Actions 自動上架")


if __name__ == "__main__":
    main()

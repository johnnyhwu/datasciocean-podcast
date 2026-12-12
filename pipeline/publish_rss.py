"""自管 RSS 發布:音檔放 GitHub Releases,feed.xml 與封面放 GitHub Pages。

架構(2026-12-12 Johnny 拍板,見 docs/DISTRIBUTION.md):
- 公開發布 repo `johnnyhwu/datasciocean-podcast-feed`(可用 --feed-repo /
  PODCAST_FEED_REPO 覆寫)。每集每語言一個 Release tag(`ep014-zh`),
  資產是 `out/<slug>/<lang>/<slug>-<lang>.m4a`。
- repo 根目錄放 `cover-3000.jpg` 與 `<lang>/feed.xml`,由 GitHub Pages 提供。
  `johnnyhwu.github.io` 綁了自訂網域,project pages 會繼承,所以實際網址是
  `https://datasciocean.com/datasciocean-podcast-feed/`(github.io 網址會 301 過去)。
  改自訂網域用 --base-url / PODCAST_FEED_BASE_URL。
- `feed/state.json`(進版控)是「已經發布了什麼」的唯一紀錄:每集的 guid、
  pubDate、發布時的標題、Release tag、音檔大小與長度。**guid 一經發布永不改**,
  否則平台會把同一集當成新的一集。

預設是 dry-run:只產出本地 `feed/<lang>/feed.xml` 並跑結構驗證,不碰網路上的
任何東西。加 `--confirm` 才上傳 Release 並推送 feed(這是對外公開發布,
必須先取得 Johnny 的明確同意)。

用法:
    # 一次性:從 Spotify for Creators 舊 feed 遷移 guid / pubDate,並寫回執
    uv run python pipeline/publish_rss.py --migrate-from-rss https://anchor.fm/s/117744fec/podcast/rss

    # dry-run 預覽(加一集新的)
    uv run python pipeline/publish_rss.py --episode ep014-coding-agents-spend-your-money \\
        --lang zh --out-dir /abs/path/to/datasciocean-podcast/out

    # 正式發布(對外!)
    uv run python pipeline/publish_rss.py --episode <slug> --out-dir <out> --confirm
    uv run python pipeline/publish_rss.py --all --out-dir <out> --confirm

    # 平台抓到新集數之後,補寫契約 1B 回執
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
from shownotes import append_utm                 # UTM 規則只有一份(根目錄契約 6)

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "feed" / "state.json"
COVER = ROOT / "thumbnail" / "cover-3000.jpg"
DEFAULT_REPO = "johnnyhwu/datasciocean-podcast-feed"
DEFAULT_BASE = "https://datasciocean.com/datasciocean-podcast-feed"
AUTHOR = "DataSci Ocean"
CATEGORY = "Technology"
MIME = "audio/x-m4a"
TZ_TW = timezone(timedelta(hours=8))
RECEIPT_LANG = {"zh": "zh-tw", "en": "en"}       # 契約 1B 的 lang 值
SLUG_RE = re.compile(r"^ep(\d{3})-[a-z0-9]+(?:-[a-z0-9]+)*$")

NS = {
    "itunes": "http://www.itunes.com/dtds/podcast-1.0.dtd",
    "atom": "http://www.w3.org/2005/Atom",
    "content": "http://purl.org/rss/1.0/modules/content/",
}
for _p, _u in NS.items():
    ET.register_namespace(_p, _u)
I = "{%s}" % NS["itunes"]
A = "{%s}" % NS["atom"]
C = "{%s}" % NS["content"]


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


def release_tag(slug: str, lang: str) -> str:
    return f"{slug.split('-')[0]}-{lang}"          # ep014-coding-... -> ep014-zh


def new_guid(base: str, slug: str, lang: str) -> str:
    """新集數的 guid:由節目網址與 slug 決定的 UUIDv5,dry-run 與正式發布算出來一樣。
    寫進 state.json 之後就凍結,之後換網域也不會跟著變。"""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{base}/{lang}/{slug}"))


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

    只寫本 repo 的檔案(state.json 與 episodes/<slug>/publish-receipt.json),
    不碰任何對外的東西,所以不需要 --confirm。
    """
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
        rows.append((num, slug, guid, pub, link, dur, title))
        write_receipt(slug, lang, entry, link, force)
    state[lang]["migrated_from"] = {
        "url": rss_url,
        "migrated_at": datetime.now(TZ_TW).isoformat(timespec="seconds"),
        "items": len(rows),
    }
    save_state(state)

    print(f"舊 feed:{rss_url}")
    print(f"{'#':>3}  {'slug':42s} {'guid':38s} {'pubDate':31s} 長度")
    for num, slug, guid, pub, link, dur, title in sorted(rows):
        print(f"{num:>3}  {slug:42s} {guid:38s} {pub:31s} {dur}")
        print(f"     {link}")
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

    只處理 shownotes.py 會產出的那幾種形狀:第一行標題(丟掉,item 有 title)、
    段落、`**粗體**` 小標、`- ` 條列、裸網址。datasciocean.com 的連結補 UTM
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
# 組 feed
# --------------------------------------------------------------------------

def sub(parent, tag, text=None, **attrs):
    e = ET.SubElement(parent, tag, {k: str(v) for k, v in attrs.items()})
    if text is not None:
        e.text = str(text)
    return e


def build_items(state, lang, out_dir, base, repo, add, now):
    """回傳 [(slug, item_dict)]:state 裡已有的集數 + 這次要加的新集數。"""
    eps = lang_state(state, lang)
    items = []
    for slug in sorted(set(eps) | set(add)):
        e = dict(eps.get(slug) or {})
        m = meta(slug)
        if lang not in m:
            raise SystemExit(f"✗ {slug}/meta.json 沒有 {lang} 區塊")
        e.setdefault("guid", new_guid(base, slug, lang))
        e.setdefault("pub_date", format_datetime(now))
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
        if sn.exists():
            e["_description"] = shownotes_html(sn.read_text(), slug, lang)
        elif e.get("description_html"):
            e["_description"] = e["description_html"]
        else:
            raise SystemExit(f"✗ {slug}:找不到 {sn},先跑 shownotes.py")
        e["number"] = m["number"]
        e["url"] = (f"https://github.com/{repo}/releases/download/"
                    f"{e['release_tag']}/{slug}-{lang}.m4a")
        e["link"] = append_utm(SHOW[lang]["post"].format(
            category=m.get("category", "paper-intro"), article=m["article"]),
            source="podcast", medium="shownotes", campaign=slug, content=f"blog_{lang}")
        items.append((slug, e))
    items.sort(key=lambda x: parsedate_to_datetime(x[1]["pub_date"]), reverse=True)
    return items


def build_feed(lang, items, base, owner_email, now) -> bytes:
    show = SHOW[lang]
    feed_url = f"{base}/{lang}/feed.xml"
    cover = f"{base}/cover-3000.jpg"
    rss = ET.Element("rss", {"version": "2.0"})
    ch = sub(rss, "channel")
    sub(ch, "title", show["name"])
    sub(ch, "link", show["site"])
    sub(ch, "language", show["language"])
    sub(ch, "description", DESCRIPTION[lang])
    sub(ch, "copyright", AUTHOR)
    sub(ch, "generator", "datasciocean-podcast/pipeline/publish_rss.py")
    sub(ch, "lastBuildDate", format_datetime(now))
    sub(ch, A + "link", href=feed_url, rel="self", type="application/rss+xml")
    sub(ch, I + "new-feed-url", feed_url)
    sub(ch, I + "author", AUTHOR)
    sub(ch, I + "summary", DESCRIPTION[lang])
    sub(ch, I + "type", "episodic")
    owner = sub(ch, I + "owner")
    sub(owner, I + "name", AUTHOR)
    if owner_email:
        sub(owner, I + "email", owner_email)
    sub(ch, I + "explicit", "false")
    ET.SubElement(ch, I + "category", {"text": CATEGORY})   # text 是屬性不是內文
    sub(ch, I + "image", href=cover)
    img = sub(ch, "image")
    sub(img, "url", cover)
    sub(img, "title", show["name"])
    sub(img, "link", show["site"])
    for slug, e in items:
        it = sub(ch, "item")
        sub(it, "title", e["title"])
        sub(it, "description", e["_description"])
        sub(it, C + "encoded", e["_description"])
        sub(it, "link", e["link"])
        sub(it, "guid", e["guid"], isPermaLink="false")
        sub(it, "pubDate", e["pub_date"])
        sub(it, "enclosure", url=e["url"], length=e["length"], type=MIME)
        sub(it, I + "duration", hms(e["duration_s"]))
        sub(it, I + "episode", e["number"])
        sub(it, I + "episodeType", "full")
        sub(it, I + "explicit", "false")
        sub(it, I + "image", href=cover)
    ET.indent(rss, space="  ")
    return ET.tostring(rss, encoding="utf-8", xml_declaration=True)


# --------------------------------------------------------------------------
# 驗證
# --------------------------------------------------------------------------

def validate_feed(xml: bytes, lang: str, state: dict, strict: bool):
    """內建 RSS 結構驗證。回傳 (errs, warns)。

    strict(--confirm)時,缺 owner email 也算錯 —— Apple 用它驗證節目所有權。
    """
    errs, warns = [], []
    root = ET.fromstring(xml)
    ch = root.find("channel")
    if root.tag != "rss" or root.get("version") != "2.0" or ch is None:
        return ["根節點不是 <rss version=\"2.0\"><channel>"], warns

    def need(el, path, label=None):
        v = el.find(path, NS)
        if v is None or not ((v.text or "").strip() or v.attrib):
            errs.append(f"缺 <{label or path}>")
        return v

    for p in ("title", "link", "description", "language", "itunes:author",
              "itunes:explicit", "itunes:type", "itunes:summary"):
        need(ch, p)
    lang_el = ch.find("language")
    if lang_el is not None and lang_el.text != SHOW[lang]["language"]:
        errs.append(f"<language> 是 {lang_el.text},應為 {SHOW[lang]['language']}")
    img = ch.find("itunes:image", NS)
    if img is None or not (img.get("href") or "").startswith("https://"):
        errs.append("缺 <itunes:image href=\"https://...\">")
    cat = ch.find("itunes:category", NS)
    if cat is None or not cat.get("text"):
        errs.append("缺 <itunes:category text=...>")
    self_link = ch.find("atom:link[@rel='self']", NS)
    if self_link is None or not self_link.get("href", "").startswith("https://"):
        errs.append("缺 <atom:link rel=\"self\" href=\"https://...\">")
    email = ch.findtext("itunes:owner/itunes:email", namespaces=NS)
    if not email:
        (errs if strict else warns).append(
            "缺 <itunes:owner><itunes:email>(Apple 驗證所有權必填;"
            "用 --owner-email 或 .env 的 PODCAST_OWNER_EMAIL 提供)")
    desc = ch.findtext("description") or ""
    if len(desc) > 4000:
        errs.append(f"節目 description {len(desc)} 字元,超過 Apple 4000 上限")

    guids, urls, nums = set(), set(), set()
    items = ch.findall("item")
    if not items:
        errs.append("feed 裡沒有任何 <item>")
    for it in items:
        t = it.findtext("title") or "?"
        tag = f"「{t[:20]}…」"
        for p in ("title", "description", "guid", "pubDate", "itunes:duration",
                  "itunes:episode"):
            if not (it.findtext(p, namespaces=NS) or "").strip():
                errs.append(f"{tag} 缺 <{p}>")
        g = it.findtext("guid")
        if g in guids:
            errs.append(f"{tag} guid 重複:{g}")
        guids.add(g)
        try:
            parsedate_to_datetime(it.findtext("pubDate"))
        except (TypeError, ValueError):
            errs.append(f"{tag} pubDate 不是 RFC 2822:{it.findtext('pubDate')}")
        enc = it.find("enclosure")
        if enc is None:
            errs.append(f"{tag} 缺 <enclosure>")
        else:
            if not enc.get("url", "").startswith("https://"):
                errs.append(f"{tag} enclosure url 不是 https")
            if enc.get("url") in urls:
                errs.append(f"{tag} enclosure url 重複")
            urls.add(enc.get("url"))
            if not (enc.get("length") or "").isdigit() or int(enc.get("length")) <= 0:
                errs.append(f"{tag} enclosure length 不是正整數")
            if enc.get("type") != MIME:
                errs.append(f"{tag} enclosure type 是 {enc.get('type')},應為 {MIME}")
        d = it.findtext("itunes:duration", namespaces=NS) or ""
        if not re.fullmatch(r"\d{2}:\d{2}:\d{2}", d):
            errs.append(f"{tag} itunes:duration 格式應為 HH:MM:SS,讀到 {d!r}")
        n = it.findtext("itunes:episode", namespaces=NS)
        if n in nums:
            errs.append(f"{tag} itunes:episode 重複:{n}")
        nums.add(n)

    # 遷移保真:state 裡每一個 guid 都必須原封不動出現在 feed 裡
    lost = [s for s, e in lang_state(state, lang).items() if e.get("guid") not in guids]
    if lost:
        errs.append(f"state.json 裡有 {len(lost)} 集的 guid 沒出現在 feed:{lost}")
    if not COVER.exists():
        errs.append(f"找不到封面 {COVER}")
    return errs, warns


# --------------------------------------------------------------------------
# 對外發布(只有 --confirm 才會跑到)
# --------------------------------------------------------------------------

def run(cmd, **kw):
    print("  $ " + " ".join(cmd), flush=True)
    return subprocess.run(cmd, check=True, text=True, **kw)


def ensure_release(repo, slug, lang, e):
    """一集一個 tag。已有同名同大小的資產就跳過,大小不同才覆蓋。"""
    tag, f = e["release_tag"], Path(e["_local"])
    view = subprocess.run(["gh", "release", "view", tag, "-R", repo, "--json", "assets"],
                          capture_output=True, text=True)
    if view.returncode != 0:
        run(["gh", "release", "create", tag, str(f), "-R", repo,
             "--title", f"{tag}: {e['title']}",
             "--notes", f"{SHOW[lang]['name']} — {slug} ({lang})"])
        return
    assets = {a["name"]: a["size"] for a in json.loads(view.stdout)["assets"]}
    if assets.get(f.name) == f.stat().st_size:
        print(f"  · {tag} 已有相同的 {f.name},跳過")
        return
    run(["gh", "release", "upload", tag, str(f), "-R", repo, "--clobber"])


def push_feed(repo, lang, xml: bytes, checkout: Path, message: str):
    if not (checkout / ".git").exists():
        checkout.parent.mkdir(parents=True, exist_ok=True)
        run(["gh", "repo", "clone", repo, str(checkout)])
    run(["git", "-C", str(checkout), "pull", "--ff-only"])
    (checkout / lang).mkdir(exist_ok=True)
    (checkout / lang / "feed.xml").write_bytes(xml)
    shutil.copyfile(COVER, checkout / "cover-3000.jpg")
    (checkout / ".nojekyll").write_text("")
    run(["git", "-C", str(checkout), "add", "-A"])
    if subprocess.run(["git", "-C", str(checkout), "diff", "--cached", "--quiet"]).returncode == 0:
        print("  · feed 沒有變化,不推送")
        return
    run(["git", "-C", str(checkout), "commit", "-m", message])
    run(["git", "-C", str(checkout), "push", "origin", "HEAD:main"])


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
                    help="要加進 feed 的集數 slug(可重複)")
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
                    help="新集數的發布時間(ISO 8601,預設現在)")
    ap.add_argument("--migrate-from-rss", metavar="URL")
    ap.add_argument("--receipt-url", metavar="URL",
                    help="平台公開單集連結;配 --episode 寫契約 1B 回執")
    ap.add_argument("--force", action="store_true", help="覆寫既有 guid / 回執")
    ap.add_argument("--confirm", action="store_true",
                    help="真的上傳 Release 並推送 feed(對外公開發布)")
    a = ap.parse_args()
    base = a.base_url.rstrip("/")
    out_dir = a.out_dir.resolve()

    if a.migrate_from_rss:
        migrate(a.migrate_from_rss, a.lang, a.force)
        if not (a.episode or a.all or a.confirm):
            print("\n(只做遷移;要預覽 feed 再跑一次不帶 --migrate-from-rss)")
            return

    state = load_state()
    if a.receipt_url:
        if len(a.episode) != 1:
            raise SystemExit("✗ --receipt-url 要配一個 --episode")
        slug = a.episode[0]
        e = lang_state(state, a.lang).get(slug)
        if not e or not e.get("published"):
            raise SystemExit(f"✗ {slug} 還沒用 --confirm 發布過,state 裡沒有紀錄")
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

    now = (datetime.fromisoformat(a.pub_date) if a.pub_date
           else datetime.now(timezone.utc)).astimezone(timezone.utc)
    items = build_items(state, a.lang, out_dir, base, a.feed_repo, add, now)
    owner_email = a.owner_email or load_env_value("PODCAST_OWNER_EMAIL")
    xml = build_feed(a.lang, items, base, owner_email, now)
    dst = ROOT / "feed" / a.lang / "feed.xml"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(xml)

    errs, warns = validate_feed(xml, a.lang, state, strict=a.confirm)
    known = lang_state(state, a.lang)
    print(f"feed:{base}/{a.lang}/feed.xml  ({len(items)} 集)")
    print(f"{'#':>3}  {'slug':42s} {'長度':8s} {'大小':>10s}  guid")
    for slug, e in items:
        mark = "新" if slug not in known else ("  " if known[slug].get("published") else "遷")
        anchor = known.get(slug, {}).get("anchor_duration")
        diff = ""
        if anchor and abs(hms_to_secs(anchor) - e["duration_s"]) > 2:
            diff = f"  ⚠ 舊 feed 是 {anchor}"
        print(f"{e['number']:>3}{mark} {slug:42s} {hms(e['duration_s'])} "
              f"{e['length']:>10,}  {e['guid']}{diff}")
    print("  (新 = 這次新增;遷 = 從舊 feed 遷移、尚未上傳到 Release)")
    for w in warns:
        print(f"  ⚠ {w}")
    for x in errs:
        print(f"  ✗ {x}")
    print(f"-> {dst.relative_to(ROOT)}")
    if errs:
        raise SystemExit(f"\n✗ 驗證失敗 {len(errs)} 項,不發布")
    print("✓ 結構驗證通過")

    if not a.confirm:
        print("\n(dry-run:沒有上傳任何東西。正式發布要 Johnny 明確同意後加 --confirm)")
        return

    # ---- 以下是對外公開發布 ----
    todo = [(s, e) for s, e in items if not known.get(s, {}).get("published")]
    print(f"\n上傳 {len(todo)} 集到 {a.feed_repo} 的 Releases …")
    for slug, e in todo:
        if "_local" not in e:
            raise SystemExit(f"✗ {slug} 沒有本機音檔可以上傳")
        ensure_release(a.feed_repo, slug, a.lang, e)
    checkout = a.feed_checkout or (out_dir / ".feed-repo")
    push_feed(a.feed_repo, a.lang, xml, checkout,
              f"feed({a.lang}): {', '.join(s for s, _ in todo) or 'rebuild'}")
    for slug, e in items:
        rec = known.setdefault(slug, {})
        for k in ("guid", "pub_date", "title", "release_tag", "length", "duration_s"):
            rec[k] = e[k]
        rec["published"] = True
    save_state(state)
    print(f"✓ 已發布。state 已更新:{STATE.relative_to(ROOT)}(記得 commit)")
    print("  平台抓到新集數後,用 --episode <slug> --receipt-url <公開連結> 補寫回執")


if __name__ == "__main__":
    main()

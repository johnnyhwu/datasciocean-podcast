"""RSS 渲染與驗證 —— 純標準庫,兩邊共用同一份。

- 本 repo 的 `publish_rss.py` import 它來產生與驗證 feed。
- `publish_rss.py --confirm` 會把這支原封不動複製到發布 repo
  `johnnyhwu/datasciocean-podcast-feed` 的 `scripts/build_feed.py`,
  由 GitHub Actions(`.github/workflows/publish-due.yml`,每週六台北 08:37 起每 30 分鐘)
  執行:把 `pubDate <= 現在` 的集數編進 `<lang>/feed.xml`。
  **改這支就要重新 --confirm 推送一次**,發布 repo 的副本才會跟上。

為什麼只放到期的集數:Spotify 有時不理會未來日期的 <item>,一看到就直接公開。
所以未來的集數只存在 `<lang>/episodes.json`(音檔已先上傳到 Release),
時間到了才出現在 feed.xml 裡。

發布 repo 的資料形狀:
    <lang>/channel.json   節目層級欄位(title、language、owner_email、image、feed_url…)
    <lang>/episodes.json  全部已上傳的集數(含排程中的),每筆含 guid、title、
                          description_html、link、pub_date(RFC 2822)、enclosure_url、
                          length、type、duration(HH:MM:SS)、episode;
                          選填 transcript_url、chapters_url、
                          chapters([{start 秒, title}])
    <lang>/transcripts/、<lang>/chapters/   逐字稿與 JSON 章節檔,feed.xml 會連過去
    <lang>/feed.xml       本支的產出

用法(在發布 repo 根目錄):
    python3 scripts/build_feed.py zh [--now 2026-12-19T09:00:00+08:00]
"""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import format_datetime, parsedate_to_datetime
from pathlib import Path

NS = {
    "itunes": "http://www.itunes.com/dtds/podcast-1.0.dtd",
    "atom": "http://www.w3.org/2005/Atom",
    "content": "http://purl.org/rss/1.0/modules/content/",
    "podcast": "https://podcastindex.org/namespace/1.0",
    "psc": "http://podlove.org/simple-chapters",
}
for _p, _u in NS.items():
    ET.register_namespace(_p, _u)
I = "{%s}" % NS["itunes"]
A = "{%s}" % NS["atom"]
C = "{%s}" % NS["content"]
P = "{%s}" % NS["podcast"]
PSC = "{%s}" % NS["psc"]
MIME = "audio/x-m4a"
TRANSCRIPT_MIME = "text/vtt"
CHAPTERS_MIME = "application/json+chapters"


def pub_dt(ep: dict) -> datetime:
    return parsedate_to_datetime(ep["pub_date"])


def split_due(episodes: list, now: datetime):
    """(到期的, 排程中的),各自依 pubDate 新到舊 / 舊到新排序。"""
    due = sorted((e for e in episodes if pub_dt(e) <= now), key=pub_dt, reverse=True)
    later = sorted((e for e in episodes if pub_dt(e) > now), key=pub_dt)
    return due, later


def _sub(parent, tag, text=None, **attrs):
    e = ET.SubElement(parent, tag, {k: str(v) for k, v in attrs.items()})
    if text is not None:
        e.text = str(text)
    return e


def psc_start(secs) -> str:
    """Podlove Simple Chapters 的 start:HH:MM:SS.mmm。"""
    ms = round(secs * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}.{ms % 1000:03d}"


def render(channel: dict, due: list) -> bytes:
    """只收到期的集數。lastBuildDate 用最新一集的 pubDate 而不是現在時間,
    這樣沒有新集數時重跑結果逐位元相同,Actions 不會空 commit。"""
    rss = ET.Element("rss", {"version": "2.0"})
    ch = _sub(rss, "channel")
    _sub(ch, "title", channel["title"])
    _sub(ch, "link", channel["link"])
    _sub(ch, "language", channel["language"])
    _sub(ch, "description", channel["description"])
    _sub(ch, "copyright", channel["author"])
    _sub(ch, "generator", channel.get("generator", "datasciocean-podcast feed_render.py"))
    if due:
        _sub(ch, "lastBuildDate", format_datetime(pub_dt(due[0])))
    _sub(ch, A + "link", href=channel["feed_url"], rel="self", type="application/rss+xml")
    _sub(ch, I + "new-feed-url", channel["feed_url"])
    _sub(ch, I + "author", channel["author"])
    _sub(ch, I + "summary", channel["description"])
    _sub(ch, I + "type", channel.get("type", "episodic"))
    owner = _sub(ch, I + "owner")
    _sub(owner, I + "name", channel["author"])
    if channel.get("owner_email"):
        _sub(owner, I + "email", channel["owner_email"])
    _sub(ch, I + "explicit", "false")
    ET.SubElement(ch, I + "category", {"text": channel["category"]})  # text 是屬性
    _sub(ch, I + "image", href=channel["image"])
    img = _sub(ch, "image")
    _sub(img, "url", channel["image"])
    _sub(img, "title", channel["title"])
    _sub(img, "link", channel["link"])
    for e in due:
        it = _sub(ch, "item")
        _sub(it, "title", e["title"])
        _sub(it, "description", e["description_html"])
        _sub(it, C + "encoded", e["description_html"])
        _sub(it, "link", e["link"])
        _sub(it, "guid", e["guid"], isPermaLink="false")
        _sub(it, "pubDate", e["pub_date"])
        _sub(it, "enclosure", url=e["enclosure_url"], length=e["length"],
             type=e.get("type", MIME))
        _sub(it, I + "duration", e["duration"])
        _sub(it, I + "episode", e["episode"])
        _sub(it, I + "episodeType", "full")
        _sub(it, I + "explicit", "false")
        _sub(it, I + "image", href=channel["image"])
        if e.get("transcript_url"):
            _sub(it, P + "transcript", url=e["transcript_url"], type=TRANSCRIPT_MIME,
                 language=channel["language"])
        if e.get("chapters_url"):
            _sub(it, P + "chapters", url=e["chapters_url"], type=CHAPTERS_MIME)
            psc = _sub(it, PSC + "chapters", version="1.2")
            for c in e["chapters"]:
                _sub(psc, PSC + "chapter", start=psc_start(c["start"]), title=c["title"])
    ET.indent(rss, space="  ")
    return ET.tostring(rss, encoding="utf-8", xml_declaration=True)


def _validate_extras(it, tag: str, language: str) -> list:
    """逐字稿與章節標籤(選填,舊集數可以沒有)。"""
    errs = []
    for t in it.findall("podcast:transcript", NS):
        if not t.get("url", "").startswith("https://"):
            errs.append(f"{tag} podcast:transcript url 不是 https")
        if t.get("type") != TRANSCRIPT_MIME:
            errs.append(f"{tag} podcast:transcript type 是 {t.get('type')},應為 {TRANSCRIPT_MIME}")
        if t.get("language") != language:
            errs.append(f"{tag} podcast:transcript language 是 {t.get('language')},應為 {language}")
    pc, psc = it.find("podcast:chapters", NS), it.find("psc:chapters", NS)
    if (pc is None) != (psc is None):
        errs.append(f"{tag} podcast:chapters 與 psc:chapters 要同時出現")
    if pc is not None:
        if not pc.get("url", "").startswith("https://"):
            errs.append(f"{tag} podcast:chapters url 不是 https")
        if pc.get("type") != CHAPTERS_MIME:
            errs.append(f"{tag} podcast:chapters type 是 {pc.get('type')},應為 {CHAPTERS_MIME}")
    if psc is not None:
        if psc.get("version") != "1.2":
            errs.append(f"{tag} psc:chapters version 應為 1.2")
        chapters = psc.findall("psc:chapter", NS)
        starts = [c.get("start") or "" for c in chapters]
        if not all(re.fullmatch(r"\d{2}:[0-5]\d:[0-5]\d\.\d{3}", s) for s in starts):
            errs.append(f"{tag} psc:chapter start 格式應為 HH:MM:SS.mmm")
        elif not starts or starts[0] != "00:00:00.000":
            errs.append(f"{tag} psc:chapters 第一章必須從 00:00:00.000 開始")
        elif any(b <= a for a, b in zip(starts, starts[1:])):   # 補零後字串順序就是時間順序
            errs.append(f"{tag} psc:chapters 時間沒有嚴格遞增")
        if not all((c.get("title") or "").strip() for c in chapters):
            errs.append(f"{tag} psc:chapter 缺 title")
    return errs


def validate(xml: bytes, language: str, required_guids=(), strict_email=True):
    """內建 RSS 結構驗證。回傳 (errs, warns)。

    required_guids:必須原封不動出現在 feed 裡的 guid(遷移保真)。
    strict_email:缺 itunes:owner email 時算錯(Apple 驗證所有權必填)。
    """
    errs, warns = [], []
    root = ET.fromstring(xml)
    ch = root.find("channel")
    if root.tag != "rss" or root.get("version") != "2.0" or ch is None:
        return ['根節點不是 <rss version="2.0"><channel>'], warns

    for p in ("title", "link", "description", "language", "itunes:author",
              "itunes:explicit", "itunes:type", "itunes:summary"):
        if not (ch.findtext(p, namespaces=NS) or "").strip():
            errs.append(f"缺 <{p}>")
    if ch.findtext("language") != language:
        errs.append(f"<language> 是 {ch.findtext('language')},應為 {language}")
    img = ch.find("itunes:image", NS)
    if img is None or not (img.get("href") or "").startswith("https://"):
        errs.append('缺 <itunes:image href="https://...">')
    cat = ch.find("itunes:category", NS)
    if cat is None or not cat.get("text"):
        errs.append("缺 <itunes:category text=...>")
    self_link = ch.find("atom:link[@rel='self']", NS)
    if self_link is None or not self_link.get("href", "").startswith("https://"):
        errs.append('缺 <atom:link rel="self" href="https://...">')
    email = ch.findtext("itunes:owner/itunes:email", namespaces=NS) or ""
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        (errs if strict_email else warns).append(
            "缺 <itunes:owner><itunes:email>(Apple 驗證所有權必填)")
    if len(ch.findtext("description") or "") > 4000:
        errs.append("節目 description 超過 Apple 4000 字元上限")

    guids, urls, nums = set(), set(), set()
    items = ch.findall("item")
    if not items:
        errs.append("feed 裡沒有任何 <item>")
    for it in items:
        tag = f"「{(it.findtext('title') or '?')[:20]}…」"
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
        errs += _validate_extras(it, tag, language)

    lost = sorted(set(required_guids) - guids)
    if lost:
        errs.append(f"{len(lost)} 個該出現的 guid 不在 feed 裡:{lost}")
    return errs, warns


def build(root: Path, lang: str, now: datetime):
    """讀 <lang>/channel.json + episodes.json,寫 <lang>/feed.xml。回傳 (due, later, errs, warns)。"""
    d = root / lang
    channel = json.loads((d / "channel.json").read_text(encoding="utf-8"))
    episodes = json.loads((d / "episodes.json").read_text(encoding="utf-8"))
    due, later = split_due(episodes, now)
    xml = render(channel, due)
    errs, warns = validate(xml, channel["language"], [e["guid"] for e in due])
    if not errs:
        (d / "feed.xml").write_bytes(xml)
    return due, later, errs, warns


def main():
    ap = argparse.ArgumentParser(description="把到期的集數編進 <lang>/feed.xml")
    ap.add_argument("lang")
    ap.add_argument("--root", type=Path, default=Path("."))
    ap.add_argument("--now", default=None, help="ISO 8601,測試用;預設現在")
    a = ap.parse_args()
    # 舊版 Python 的 fromisoformat 不吃結尾的 Z
    now = (datetime.fromisoformat(a.now.replace("Z", "+00:00")) if a.now
           else datetime.now(timezone.utc))
    due, later, errs, warns = build(a.root, a.lang, now)
    print(f"{a.lang}: feed 內 {len(due)} 集,排程中 {len(later)} 集")
    for e in later:
        print(f"  ⏳ ep{int(e['episode']):03d} {e['pub_date']}  {e['title'][:30]}")
    for w in warns:
        print(f"  ⚠ {w}")
    for x in errs:
        print(f"  ✗ {x}")
    if errs:
        sys.exit(1)
    print(f"✓ {a.lang}/feed.xml 驗證通過")


if __name__ == "__main__":
    main()

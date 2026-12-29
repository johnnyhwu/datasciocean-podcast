"""產生 show notes,並且當發布前的最後一道 gate。

素材全部是現成的:`episodes/<slug>/<lang>.json` 有逐字稿與章節標記,
`meta.json` 有集數層級的標題與重點,音檔長度加上 stitch.py 的停頓規則
就是時間戳記。時間戳記幾乎零成本,但部分平台會直接渲染成可點擊章節。

平台只認「從 00:00 起算」的章節清單,所以第一章一律是 00:00:逐字稿的章節
標記多半從開場四段之後才開始,`build_chapters` 會自動補上開場章。
不通過章節檢查(`check_chapters`)就不產出檔案,舊的 SHOWNOTES.md 也不會被動到。

同時寫 `chapters.json`(Podcasting 2.0 JSON Chapters 1.2.0)。**SHOWNOTES.md 的文字章節
是唯一來源**,chapters.json 與 RSS 的 psc:chapters 都由它解析而來,所以都是整數秒;
`check_chapter_sync` 逐章核對三份完全相同(publish_rss.py 發布前會跑)。

用法:uv run python pipeline/shownotes.py out/<slug>/<lang>
     uv run python pipeline/shownotes.py --check out/<slug>/<lang>   # 只檢查既有檔案,不寫入
     uv run python pipeline/shownotes.py --chapters-only out/<slug>/<lang>
         # 由既有的 SHOWNOTES.md 補產 chapters.json,不動 SHOWNOTES.md(已發布的集數用)
"""
import json
import re
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import soundfile as sf

sys.path.insert(0, str(Path(__file__).parent))
from brand import (FOOTER, SHOW, ship_rate)
from stitch import gap_for          # 停頓規則只有一份,時間戳才對得上音檔


def append_utm(url: str, *, source: str, medium: str, campaign: str, content: str | None = None) -> str:
    """依根目錄 docs/contracts.md 契約 6，為 datasciocean.com 連結冪等附加標準 UTM。"""
    parts = urlsplit(url)
    host = parts.netloc.lower()
    if host not in ("datasciocean.com", "www.datasciocean.com"):
        return url
    existing = dict(parse_qsl(parts.query, keep_blank_values=True))
    if "utm_source" in existing:
        return url
    q = parse_qsl(parts.query, keep_blank_values=True)
    clean_campaign = re.sub(r"[^a-z0-9_-]", "", campaign.lower())[:80]
    q.extend([
        ("utm_source", source[:48]),
        ("utm_medium", medium[:48]),
        ("utm_campaign", clean_campaign),
    ])
    if content:
        q.append(("utm_content", re.sub(r"[^a-z0-9_-]", "", content.lower())[:64]))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(q), parts.fragment))


def timeline(out_dir: Path, rows):
    """每段的起始秒數。

    優先讀 `MIX.json` —— 加了片頭音樂與章節轉場之後,時間軸整個往後推,
    自己重算一定會錯(片頭把所有東西推後約 6.5 秒,每次轉場再推 5.4 秒)。
    那份檔案是 `assemble.py` 混音時寫的,是唯一知道真實位置的來源。
    沒有混音成品時(還在驗證逐字稿的階段)才退回依 stitch.py 的規則重算。
    """
    mix = out_dir / "MIX.json"
    if mix.exists():
        d = json.loads(mix.read_text())
        rate = d.get("rate", 1.0)
        target = ship_rate(out_dir.name, out_dir.parent.name)
        if abs(rate - target) > 1e-9:
            raise SystemExit(
                f"✗ MIX.json 是 {rate}x 的時間軸,交付速度是 {target}x。\n"
                f"  章節時間會差約 {abs(1 - rate / target) * 100:.0f}%。\n"
                f"  重跑:assemble.py {out_dir} --intro … --sting …(不帶 --rate)")
        return d["marks"], d["total_s"]
    t, marks = 0.0, {}
    for r in rows:
        w = out_dir / f"{r['id']}.wav"
        if not w.exists():
            continue
        marks[r["id"]] = t
        info = sf.info(str(w))
        t += info.frames / info.samplerate + gap_for(r)
    return marks, t


# app 列表與搜尋預覽會截斷,所以直接把截斷後的樣子印出來。這比訂字數上限
# 有用:重點不是「幾個字」,是切掉之後還剩什麼。中英的每字元資訊量差三倍,
# 所以門檻分開。
TITLE_CUT = {"zh": 25, "en": 45}
SUMMARY_CUT = {"zh": 70, "en": 150}


def report_copy(m, article, lang):
    """把標題與摘要被截斷後的樣子印出來,並提醒關鍵字與條數。

    這些都是提醒而不是 gate —— 文案好不好是使用者的判斷,腳本只負責
    讓他看到聽眾實際會看到的東西。真正的 gate 只有章節數。
    """
    t = m["title"]
    print(f"  標題 {len(t)} 字元:{t}")
    cut = TITLE_CUT[lang]
    if len(t) > cut:
        print(f"    列表只看得到:{t[:cut]}…")
    # 目錄名用連字號(prompt-repetition),標題照慣例寫成帶空格的名稱,兩種都算有
    if article.lower().replace("-", " ") not in t.lower().replace("-", " "):
        print(f"    ⚠ 標題裡沒有「{article}」—— 那是聽眾搜尋時會打的字,"
              f"而且應該擺在最前面")

    first = re.split(r"(?<=[。！？!?])|(?<=[.!?] )", m["summary"].strip())[0]
    print(f"  摘要第一句 {len(first)} 字元:{first}")
    cut = SUMMARY_CUT[lang]
    if len(m["summary"]) > cut:
        print(f"    預覽只看得到:{m['summary'][:cut]}…")
    for bad in ("這集我們要來聊", "這一集要聊", "今天要來談",
                "In this episode, we", "Today we"):
        if m["summary"].startswith(bad):
            print(f"    ⚠ 摘要用「{bad}…」開場 —— 那句話零資訊,"
                  f"而它正好佔掉預覽的位置")

    n = len(m["bullets"])
    if not 3 <= n <= 5:
        print(f"    ⚠ 重點 {n} 條,建議 3-5 條")


CJK = "\u4e00-\u9fff"
# 中文旁邊的半形標點(中文 show notes 一律全形),以及英文裡誤用的全形標點。
# 時間戳、小數點、網址不在其中:它們旁邊沒有中文。
HALF_NEAR_CJK = re.compile(rf"[{CJK}][,?!:;()]|[,?!:;()][{CJK}]")
FULL_IN_EN = re.compile(r"[，。？！：；（）]")
LEAD_BRACKET = re.compile(r"^(?:【[^】]*】|\[[^\]]*\])\s*")
CLAUSE_END = {"zh": re.compile(r"[？?，,：:；;。]"), "en": re.compile(r"[?:,;.]")}


def report_style(m, chapters, lang):
    """提醒式檢查,不擋產出:標點用對語言、列表截斷前讀得完第一個子句。

    標點:這是會反覆犯的錯,不能靠記得。中文旁邊出現半形 `,?!:;()`、
    或英文裡出現全形標點,都印出位置。
    標題:列表只看得到前 N 字(見 TITLE_CUT,**包含開頭【名稱】**,與
    report_copy 的截斷預覽採同一計數基準)。開頭【名稱】之後的第一個子句
    要在總長度 N 字內收尾,否則列表上看到的是一句沒講完的話。
    """
    items = [("標題", m["title"]), ("摘要", m["summary"])]
    items += [(f"重點{i}", b) for i, b in enumerate(m["bullets"], 1)]
    items += [("章節", c) for c in chapters]
    rx = HALF_NEAR_CJK if lang == "zh" else FULL_IN_EN
    bad = [(name, t[max(0, x.start() - 6):x.end() + 6])
           for name, t in items for x in rx.finditer(t)]
    if bad:
        kind = "中文旁的半形標點" if lang == "zh" else "英文裡的全形標點"
        print(f"    ⚠ {kind} {len(bad)} 處:"
              + "；".join(f"{n}「…{c}…」" for n, c in bad[:3])
              + (" …" if len(bad) > 3 else ""))

    t = m["title"]
    cut = TITLE_CUT[lang]
    m_lead = LEAD_BRACKET.match(t)
    start = m_lead.end() if m_lead else 0
    if start >= cut:
        print(f"    ⚠ 開頭名稱就佔了 {start} 字,已超過列表前 {cut} 字預覽 —— "
              f"列表上幾乎看不到後面的鉤子")
    else:
        hit = CLAUSE_END[lang].search(t, start)
        if not hit:
            print(f"    ⚠ 含開頭名稱在內,標題前 {cut} 字讀不完一個子句(缺子句標點) —— "
                  f"列表上看到的是半句話")
        elif hit.start() >= cut:
            print(f"    ⚠ 含開頭名稱在內,列表前 {cut} 字讀不完第一個子句"
                  f"(第 {hit.start() + 1} 字才收尾) —— 列表上看到的是半句話")


def hhmmss(s: float) -> str:
    """一律補零:MM:SS,滿一小時才用 HH:MM:SS。"""
    s = int(s)
    return f"{s//3600:02d}:{s//60%60:02d}:{s%60:02d}" if s >= 3600 \
        else f"{s//60:02d}:{s%60:02d}"


# --------------------------------------------------------------------------
# 章節
# --------------------------------------------------------------------------

MIN_CHAPTERS, MAX_CHAPTERS = 4, 6    # 含 00:00 開場章;少於下限擋下,多於上限只提醒
MIN_GAP_S = 30                       # Spotify 建議每章至少 30 秒,只提醒
CHAPTER_HEAD = {"zh": "章節", "en": "Chapters"}
CHAPTER_LINE = re.compile(r"- ((?:\d{2}:)?[0-5]\d:[0-5]\d) (\S.*)")
STAMP = re.compile(r"\d{1,2}:\d{2}")
# 開場章標題取到第一個句子收尾為止。逗號不算,不然會切出「你只按一次同意」這種半句話;
# 半形標點後面要是空白或結尾,才不會切在小數點或比例上。
HOOK_END = re.compile(r"[？?！!]|[。：；]|[.:;](?=\s|$)")


def opening_title(title: str) -> str:
    """從當集標題取出開場鉤子:去掉開頭【名稱】,取第一個完整句子。"""
    t = title[LEAD_BRACKET.match(title).end():] if LEAD_BRACKET.match(title) else title
    hit = HOOK_END.search(t)
    if not hit:
        return t.strip()
    end = hit.end() if hit.group() in "？?！!" else hit.start()
    return t[:end].strip()


def build_chapters(rows, marks, title):
    """回傳 [(秒, 標題)],第一章必為 0 秒。

    第一段(hook)自己標了 `chapter` 就用那個標題,並把時間拉到 0
    (片頭音樂算開場的一部分);沒標就用當集標題的鉤子補一章。
    有標記卻找不到時間的段落直接報錯 —— 那代表混音缺段,不能默默少一章。
    """
    tagged = [r for r in rows if r.get("chapter")]
    lost = [r["id"] for r in tagged if r["id"] not in marks]
    if lost:
        raise SystemExit(f"✗ 章節段落沒有時間戳(混音缺段?):{'、'.join(lost)}")
    chapters = [(marks[r["id"]], r["chapter"]) for r in tagged]
    if tagged and tagged[0]["id"] == rows[0]["id"]:
        return [(0.0, chapters[0][1])] + chapters[1:]
    return [(0.0, opening_title(title))] + chapters


def chapter_lines(md: str, lang: str):
    """SHOWNOTES.md 章節區塊的非空行;沒有區塊回傳 None。"""
    lines = md.splitlines()
    head = f"**{CHAPTER_HEAD[lang]}**"
    if head not in lines:
        return None
    body = []
    for ln in lines[lines.index(head) + 1:]:
        if ln.startswith("**"):
            break
        if ln.strip():
            body.append(ln)
    return body


def stamp_secs(stamp: str) -> int:
    t = 0
    for part in stamp.split(":"):
        t = t * 60 + int(part)
    return t


def check_chapters(md: str, lang: str) -> list:
    """檢查 SHOWNOTES.md 的章節區塊,回傳錯誤清單。查的是最後的文字而不是
    中間資料,所以手改過或舊版產生的檔案也擋得到(publish_rss.py 也用這支)。"""
    body = chapter_lines(md, lang)
    if body is None:
        return [f"找不到「**{CHAPTER_HEAD[lang]}**」區塊"]

    errs, secs = [], []
    for ln in body:
        m = CHAPTER_LINE.fullmatch(ln)
        if not m:
            errs.append(f"章節要一行一個,格式「- MM:SS 標題」(補零):{ln!r}")
            continue
        if STAMP.search(m.group(2)):
            errs.append(f"同一行有兩個時間戳,每章要獨立一行:{ln!r}")
        secs.append(stamp_secs(m.group(1)))
    if body and not re.match(r"- (?:00:)?00:00 ", body[0]):
        errs.append(f"第一章必須從 00:00 開始,讀到:{body[0]!r}")
    if len(body) < MIN_CHAPTERS:
        errs.append(f"只有 {len(body)} 章(含 00:00 開場),至少要 {MIN_CHAPTERS} 章;"
                    f"在 beats 的 signpost 段加 \"chapter\" 欄位")
    if any(b <= a for a, b in zip(secs, secs[1:])):
        errs.append("章節時間沒有嚴格遞增")
    return errs


def parse_chapters(md: str, lang: str) -> list:
    """通過 check_chapters 的 SHOWNOTES.md -> [(整數秒, 標題)]。"""
    hits = [CHAPTER_LINE.fullmatch(ln) for ln in chapter_lines(md, lang)]
    return [(stamp_secs(m.group(1)), m.group(2)) for m in hits]


def chapters_json(chapters) -> dict:
    """Podcasting 2.0 JSON Chapters 1.2.0。"""
    return {"version": "1.2.0",
            "chapters": [{"startTime": t, "title": name} for t, name in chapters]}


def check_chapter_sync(md: str, data: dict, lang: str, psc=None) -> list:
    """文字章節、chapters.json、psc:chapters 的時間與標題要完全相同,回傳錯誤清單。

    data 是 chapters.json 的內容;psc 是從 RSS 讀回來的 [(start 字串, 標題)],
    None 代表還沒有 RSS,只核對前兩份。比到毫秒,沒有容許誤差。
    """
    errs = check_chapters(md, lang)
    if errs:
        return errs
    want = [(t * 1000, name) for t, name in parse_chapters(md, lang)]
    if not isinstance(data, dict) or data.get("version") != "1.2.0":
        errs.append('chapters.json 的 version 不是 "1.2.0"')
    got = {}
    try:
        got["chapters.json"] = [(c["startTime"] * 1000, c["title"]) for c in data["chapters"]]
    except (KeyError, TypeError):
        errs.append("chapters.json 缺 chapters,或某一章缺 startTime / title")
    if psc is not None:
        rows = []
        for start, name in psc:
            m = re.fullmatch(r"(\d{2}:[0-5]\d:[0-5]\d)\.(\d{3})", start or "")
            if not m:
                errs.append(f"psc:chapter start 要是 HH:MM:SS.mmm,讀到 {start!r}")
            rows.append((stamp_secs(m.group(1)) * 1000 + int(m.group(2)) if m else None, name))
        got["psc:chapters"] = rows
    for src, rows in got.items():
        if len(rows) != len(want):
            errs.append(f"{src} 有 {len(rows)} 章,SHOWNOTES.md 有 {len(want)} 章")
        for i, (a, b) in enumerate(zip(want, rows), 1):
            if a != b:
                errs.append(f"{src} 第 {i} 章和 SHOWNOTES.md 不同:{b} ≠ {a}(毫秒, 標題)")
    return errs


def write_chapters_json(out_dir: Path, md: str, lang: str) -> Path:
    data = chapters_json(parse_chapters(md, lang))
    dst = out_dir / "chapters.json"
    dst.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    return dst


def report_chapters(chapters):
    """提醒式檢查,不擋產出:章數與間隔。"""
    if len(chapters) > MAX_CHAPTERS:
        print(f"    ⚠ {len(chapters)} 章(含 00:00 開場),"
              f"建議收斂到 {MIN_CHAPTERS}-{MAX_CHAPTERS} 章")
    for (a, _), (b, name) in zip(chapters, chapters[1:]):
        if b - a < MIN_GAP_S:
            print(f"    ⚠ 「{name}」距離前一章只有 {b - a:.0f} 秒,"
                  f"建議至少 {MIN_GAP_S} 秒")


def check_file(path: Path):
    """--check:只讀不寫。"""
    if path.is_dir():
        path = path / "SHOWNOTES.md"
    lang = path.parent.name
    if lang not in SHOW:
        raise SystemExit(f"目錄最後一層要是語言(zh/en),讀到「{lang}」")
    md, js = path.read_text(), path.parent / "chapters.json"
    errs = (check_chapter_sync(md, json.loads(js.read_text()), lang) if js.exists()
            else check_chapters(md, lang))
    if errs:
        raise SystemExit("\n".join(f"✗ {e}" for e in errs))
    print(f"✓ 章節檢查通過:{path}" + ("(與 chapters.json 一致)" if js.exists()
                                  else "(沒有 chapters.json,未核對)"))


def main():
    args = sys.argv[1:]
    check, chapters_only = "--check" in args, "--chapters-only" in args
    args = [a for a in args if a not in ("--check", "--chapters-only")]
    if len(args) != 1 or args[0].startswith("-") or (check and chapters_only):
        raise SystemExit("用法:shownotes.py [--check | --chapters-only] out/<slug>/<lang>")
    out_dir = Path(args[0]).resolve()
    if check:
        return check_file(out_dir)
    lang, slug = out_dir.name, out_dir.parent.name
    if lang not in SHOW:
        raise SystemExit(f"目錄最後一層要是語言(zh/en),讀到「{lang}」")

    if chapters_only:
        md = (out_dir / "SHOWNOTES.md").read_text()
        errs = check_chapters(md, lang)
        if errs:
            raise SystemExit("\n".join(f"✗ {e}" for e in errs))
        print(f"-> {write_chapters_json(out_dir, md, lang)}")
        return

    ep_dir = Path(__file__).parent.parent / "episodes" / slug
    rows = json.loads((ep_dir / f"{lang}.json").read_text())
    meta = json.loads((ep_dir / "meta.json").read_text())
    m, show = meta[lang], SHOW[lang]

    marks, total = timeline(out_dir, rows)
    chapters = build_chapters(rows, marks, m["title"])
    raw_url = show["post"].format(category=meta.get("category", "paper-intro"),
                                  article=meta["article"])
    url = append_utm(raw_url, source="podcast", medium="shownotes",
                     campaign=slug, content=f"blog_{lang}")

    L = [f"# {m['title']}", "", m["summary"], ""]
    L += [f"**{'這集你會知道' if lang == 'zh' else 'In this episode'}**", ""]
    L += [f"- {b}" for b in m["bullets"]] + [""]
    L += [f"**{CHAPTER_HEAD[lang]}**", ""]
    L += [f"- {hhmmss(t)} {name}" for t, name in chapters]
    L += ["", f"**{'原文' if lang == 'zh' else 'Read the original'}**", "",
          f"{FOOTER[lang]}", "", f"{url}", ""]

    # --- gate:章節。先檢查再寫檔 --------------------------------------
    md = "\n".join(L)
    errs = check_chapters(md, lang)
    if errs:
        raise SystemExit("\n".join(f"✗ {e}" for e in errs))
    dst = out_dir / "SHOWNOTES.md"
    dst.write_text(md)
    js = write_chapters_json(out_dir, md, lang)

    print(f"{slug}/{lang}  第 {meta['number']} 集  {hhmmss(total)}  "
          f"{len(chapters)} 章")
    report_copy(m, meta["article"], lang)
    report_style(m, [name for _, name in chapters], lang)
    report_chapters(chapters)
    print(f"  00:00 開場章:{chapters[0][1]}")
    print(f"  ✓ 原文連結 {url}")
    print(f"-> {dst}\n-> {js}")


if __name__ == "__main__":
    main()

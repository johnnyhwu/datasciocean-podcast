"""產生 show notes,並且當發布前的最後一道 gate。

素材全部是現成的:`episodes/<slug>/<lang>.json` 有逐字稿與章節標記,
`meta.json` 有集數層級的標題與重點,音檔長度加上 stitch.py 的停頓規則
就是時間戳記。時間戳記幾乎零成本,但部分平台會直接渲染成可點擊章節。

不通過章節檢查就不產出檔案。

用法:uv run python pipeline/shownotes.py out/<slug>/<lang>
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
    s = int(s)
    return f"{s//3600}:{s//60%60:02d}:{s%60:02d}" if s >= 3600 \
        else f"{s//60}:{s%60:02d}"


def main():
    out_dir = Path(sys.argv[1]).resolve()
    lang, slug = out_dir.name, out_dir.parent.name
    if lang not in SHOW:
        raise SystemExit(f"目錄最後一層要是語言(zh/en),讀到「{lang}」")

    ep_dir = Path(__file__).parent.parent / "episodes" / slug
    rows = json.loads((ep_dir / f"{lang}.json").read_text())
    meta = json.loads((ep_dir / "meta.json").read_text())
    m, show = meta[lang], SHOW[lang]

    # --- gate:章節 -------------------------------------------------
    chapters = [r for r in rows if r.get("chapter")]
    if len(chapters) < 4:
        raise SystemExit(f"✗ 只有 {len(chapters)} 個章節標記,至少要 4 個。"
                         f"在 beats 的 signpost 段加 \"chapter\" 欄位。")

    marks, total = timeline(out_dir, rows)
    raw_url = show["post"].format(category=meta.get("category", "paper-intro"),
                                  article=meta["article"])
    url = append_utm(raw_url, source="podcast", medium="shownotes",
                     campaign=slug, content=f"blog_{lang}")

    L = [f"# {m['title']}", "", m["summary"], ""]
    L += [f"**{'這集你會知道' if lang == 'zh' else 'In this episode'}**", ""]
    L += [f"- {b}" for b in m["bullets"]] + [""]
    L += [f"**{'章節' if lang == 'zh' else 'Chapters'}**", ""]
    for r in chapters:
        if r["id"] in marks:
            L.append(f"- {hhmmss(marks[r['id']])} {r['chapter']}")
    L += ["", f"**{'原文' if lang == 'zh' else 'Read the original'}**", "",
          f"{FOOTER[lang]}", "", f"{url}", ""]

    dst = out_dir / "SHOWNOTES.md"
    dst.write_text("\n".join(L))

    print(f"{slug}/{lang}  第 {meta['number']} 集  {hhmmss(total)}  "
          f"{len(chapters)} 章")
    report_copy(m, meta["article"], lang)
    report_style(m, [r["chapter"] for r in chapters], lang)
    print(f"  ✓ 原文連結 {url}")
    print(f"-> {dst}")


if __name__ == "__main__":
    main()

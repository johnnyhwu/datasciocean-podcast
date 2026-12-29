"""產生逐字稿:WebVTT(.vtt,給 <podcast:transcript>)與純文字(.txt)。

文字來自 `episodes/<slug>/<lang>.json`(最終逐字稿,不改寫),時間來自混音後的
`MIX.json`。**每段的起訖是真實位置**:MIX.json 只記每段的起點,終點用
`assemble.py` 的同一套規則反推(下一段起點減停頓;下一段前面有轉場音樂時,
是轉場起點減 STING_PAD;最後一段是人聲結束處)。
**段內的句子時間是估的**:一段常有二三十秒,整段當一個字幕太長,所以依句子切開,
按字數比例分配該段的時間;誤差不會累積到下一段。

輸出 `out/<slug>/<lang>/<slug>-<lang>.vtt` 與 `.txt`。檢查不過就不寫檔。

用法:uv run python pipeline/transcript.py out/<slug>/<lang>
     uv run python pipeline/transcript.py --check out/<slug>/<lang>   # 只檢查既有檔案,不寫入
"""
import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from assemble import STING_PAD
from brand import SHOW
from shownotes import timeline
from stitch import gap_for

MAX_BYTES = 5_000_000
MIN_CUE = {"zh": 15, "en": 45}       # 短於這個字數的句子併進鄰句,字幕才不會一閃而過
SENTENCE = re.compile(r".+?(?:[。？！…]+[」』）”]*|[.?!]+[\"”')]*(?=\s)|$)\s*", re.S)
STAMP = r"(\d{2,}):([0-5]\d):([0-5]\d)\.(\d{3})"
TIMING = re.compile(rf"{STAMP} --> {STAMP}")


def paths(out_dir: Path) -> tuple[Path, Path]:
    stem = f"{out_dir.parent.name}-{out_dir.name}"
    return out_dir / f"{stem}.vtt", out_dir / f"{stem}.txt"


def clean(text: str) -> str:
    return " ".join(text.split())


def beat_spans(rows, mix) -> list:
    """每段 [(起, 訖)] 秒。缺段或時間倒退直接報錯,不默默少一段。"""
    marks, rate = mix["marks"], mix.get("rate", 1.0)
    lost = [r["id"] for r in rows if r["id"] not in marks]
    if lost:
        raise SystemExit(f"✗ 逐字稿段落沒有時間戳(混音缺段?):{'、'.join(lost)}")
    stings = mix.get("stings") or {}
    sting_at = dict(zip(stings.get("beats", []), stings.get("at", [])))
    spans = []
    for r, nxt in zip(rows, rows[1:] + [None]):
        start = marks[r["id"]]
        if nxt is None:
            end = mix.get("voice_at", 0.0) + mix["voice_s"]
        elif nxt["id"] in sting_at:
            end = sting_at[nxt["id"]] - STING_PAD
        else:
            end = marks[nxt["id"]] - gap_for(r) / rate
        if start < 0 or end <= start:
            raise SystemExit(f"✗ {r['id']} 的時間不合理:{start:.2f} → {end:.2f}")
        spans.append((start, end))
    for r, (_, end), (start, _) in zip(rows[1:], spans, spans[1:]):
        if start < end:
            raise SystemExit(f"✗ {r['id']} 的起點 {start:.2f} 早於前一段結尾 {end:.2f}")
    return spans


def split_text(text: str, lang: str) -> list:
    """依句子切,太短的併進前一句(或下一句)。接起來等於原文。"""
    out, buf = [], ""
    for s in SENTENCE.findall(clean(text)):
        buf += s
        if len(buf) >= MIN_CUE[lang]:
            out.append(buf)
            buf = ""
    if buf:
        if out:
            out[-1] += buf
        else:
            out.append(buf)
    return [s.strip() for s in out]


def build_cues(rows, mix, lang) -> list:
    """[(起毫秒, 訖毫秒, 文字)]。"""
    cues = []
    for r, (start, end) in zip(rows, beat_spans(rows, mix)):
        parts = split_text(r["text"], lang)
        total, done = sum(map(len, parts)), 0
        edges = [round(start * 1000)]
        for p in parts:
            done += len(p)
            edges.append(round((start + (end - start) * done / total) * 1000))
        cues += [(a, b, p) for a, b, p in zip(edges, edges[1:], parts)]
    return cues


def stamp(ms: int) -> str:
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}.{ms % 1000:03d}"


def render_vtt(cues) -> str:
    blocks = ["WEBVTT"]
    blocks += [f"{stamp(a)} --> {stamp(b)}\n{html.escape(t, quote=False)}" for a, b, t in cues]
    return "\n\n".join(blocks) + "\n"


def render_txt(rows) -> str:
    return "\n\n".join(clean(r["text"]) for r in rows) + "\n"


def check(vtt: str, txt: str, total_s: float) -> list:
    """檢查最後的檔案內容(publish_rss.py 也用這支),回傳錯誤清單。"""
    errs = []
    for name, body in (("vtt", vtt), ("txt", txt)):
        size = len(body.encode("utf-8"))
        if size >= MAX_BYTES:
            errs.append(f".{name} 有 {size:,} bytes,要小於 {MAX_BYTES:,}")
    if not txt.strip():
        errs.append(".txt 是空的")
    head, *blocks = vtt.strip().split("\n\n")
    if head != "WEBVTT":
        errs.append(f".vtt 開頭要是 WEBVTT,讀到 {head[:20]!r}")
    if not blocks:
        errs.append(".vtt 沒有任何字幕")
    prev, said = 0, []
    for b in blocks:
        timing, _, text = b.partition("\n")
        m = TIMING.fullmatch(timing)
        if not m:
            errs.append(f"時間格式不對(負值或沒補零?):{timing!r}")
            continue
        v = [int(x) for x in m.groups()]
        a, z = (((h * 60 + mi) * 60 + s) * 1000 + ms for h, mi, s, ms in (v[:4], v[4:]))
        if z <= a:
            errs.append(f"結束沒有晚於開始:{timing}")
        if a < prev:
            errs.append(f"和前一句重疊或倒退:{timing}")
        if not text.strip():
            errs.append(f"字幕沒有文字:{timing}")
        prev = max(prev, z)
        said.append(html.unescape(text))
    if prev > round(total_s * 1000) + 50:          # MIX.json 的時間只到 0.01 秒
        errs.append(f"最後一句結束在 {stamp(prev)},超過音檔長度 {total_s:.2f} 秒")
    if "".join("".join(said).split()) != "".join(txt.split()):
        errs.append(".vtt 與 .txt 的文字不一致")
    return errs


def main():
    args = sys.argv[1:]
    only_check = "--check" in args
    args = [a for a in args if a != "--check"]
    if len(args) != 1 or args[0].startswith("-"):
        raise SystemExit("用法:transcript.py [--check] out/<slug>/<lang>")
    out_dir = Path(args[0]).resolve()
    lang, slug = out_dir.name, out_dir.parent.name
    if lang not in SHOW:
        raise SystemExit(f"目錄最後一層要是語言(zh/en),讀到「{lang}」")
    if not (out_dir / "MIX.json").exists():
        raise SystemExit(f"✗ 找不到 {out_dir / 'MIX.json'},先跑 assemble.py")
    mix = json.loads((out_dir / "MIX.json").read_text())
    vtt_path, txt_path = paths(out_dir)

    if only_check:
        lost = [p.name for p in (vtt_path, txt_path) if not p.exists()]
        if lost:
            raise SystemExit(f"✗ 還沒產生:{'、'.join(lost)}")
        vtt, txt = vtt_path.read_text(), txt_path.read_text()
    else:
        ep = Path(__file__).parent.parent / "episodes" / slug / f"{lang}.json"
        rows = json.loads(ep.read_text())
        timeline(out_dir, rows)                    # 時間軸不是交付速度就在這裡擋下
        vtt, txt = render_vtt(build_cues(rows, mix, lang)), render_txt(rows)

    errs = check(vtt, txt, mix["total_s"])
    if errs:
        raise SystemExit("\n".join(f"✗ {e}" for e in errs))
    if only_check:
        print(f"✓ 逐字稿檢查通過:{vtt_path}")
        return
    vtt_path.write_text(vtt)
    txt_path.write_text(txt)
    print(f"✓ {vtt.count(' --> ')} 句,{len(vtt.encode()):,} bytes")
    print(f"-> {vtt_path}\n-> {txt_path}")


if __name__ == "__main__":
    main()

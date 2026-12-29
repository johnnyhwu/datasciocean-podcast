"""逐字稿 <lang>.json 的結構檢查 —— 在合成之前擋下問題,對應 AGENTS.md 設計原則「fail fast」。

合成一集要一小時以上,所以所有能靠讀稿子發現的問題都必須在這一步攔下來。

語言由稿子自動判斷。中英文的字元密度差約 2.8 倍(英文一個音節平均 3 個字母
以上),所以長度、語速、重複句偵測的門檻都要各有一套,不能共用。

用法:
    uv run python pipeline/validate.py episodes/<slug>/zh.json
"""
import sys, json, re, statistics, collections
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from verify import detect_lang   # 語言判準只有一份,避免兩支腳本各判各的
from brand import ship_rate

ROLES = {"hook", "identity", "promise", "signpost", "context", "mechanism",
         "analogy", "evidence", "turn", "recap", "critique", "opinion",
         "payoff", "outro"}
BODY = {"context", "mechanism", "evidence", "analogy"}

# 本機合成免費,只估時間。SYNTH_RATIO 是「抽一軌含評分」所花時間對音訊長度的倍數,
# 整段乘上 tts.py 的抽軌數。GPU 或記憶體同時被別的工作占用時會慢好幾倍。
SYNTH_RATIO = 0.9
CANDIDATES = 3       # tts.py 的預設值;不 import tts,免得驗證稿子要載入音訊套件

# 各語言的門檻。cpm 是每分鐘字元數,只用來估算集數長度;
# short/stdev 是「節奏夠不夠參差」的下限;overlap 是相鄰段重複句的判定長度。
LANG = {
    "zh": {"cpm": (260, 330), "short": 60,  "stdev": 40,  "overlap": 8},
    "en": {"cpm": (760, 950), "short": 170, "stdev": 110, "overlap": 5},
}


# 聽眾不用解釋就懂的通俗詞(不分大小寫,前綴比對,所以 gpt 涵蓋 GPT-4o)。
# 判準是「一般會用 ChatGPT 的人聽過」,不是「工程師都知道」。拿不準的詞不要
# 放進來,留在清單裡讓寫稿的人判斷;真的拿不準就在交付總結問 Johnny。
# **Johnny 說某個詞可以不用解釋,就直接加進這裡**,不要之後再問同一個詞。
COMMON_TERMS = ("ai", "gpt", "chatgpt", "llm", "gpu", "openai", "google",
                "anthropic", "gemini", "claude", "deepseek", "llama", "qwen",
                "podcast", "ok", "pdf", "datasci", "ocean", "johnny", "show", "notes",
                "bug", "github", "usb")

# 只算「要聽眾記住的數字」:阿拉伯數字、兩字以上的中文數字(四十七、二十五),
# 以及勝敗倍成前面的數字。「一種」「三個」這種口語量詞與序數(第四站)不算。
NUM_RE = re.compile(r"\d[\d,\.]*%?"
                    r"|(?<!第)[零一二兩三四五六七八九十百千]{2,}(?!站)"
                    r"|(?<!第)[一二兩三四五六七八九]+(?=[勝敗倍成])")
MAX_NUMS_PER_BEAT = 3


# --- 單集標題(規則見 reference/SHOWNOTES.md「標題」) ---
# 列表與搜尋結果只看得到前 N 字,**包含開頭【名稱】**。中英每字元資訊量差三倍,門檻分開。
TITLE_CUT = {"zh": 25, "en": 45}
LEAD_BRACKET = re.compile(r"^(?:【[^】]*】|\[[^\]]*\])\s*")
# 標題搜尋化從這一集開始硬檢查;更早的集數標題已上架,不回頭改,也不檢查。
TITLE_RULE_FROM = 19
# 聽眾會主動打進搜尋框的通用詞(不分大小寫,空格可有可無)。單獨一個「AI」不算:
# 本節目幾乎每個標題都有它,算進去這項檢查就永遠會過。
# **缺了合理的通用詞就直接加進這裡**;論文自創的名稱與縮寫不要加。
SEARCH_TERMS = {
    "zh": ("AI 代理", "AI 助理", "AI 助手", "AI 客服", "AI 工具", "AI 模型", "AI 記憶",
           "AI 搜尋", "AI 影片", "AI 寫程式", "寫程式", "生成式 AI", "人工智慧",
           "AI Agent", "Agent", "ChatGPT", "GPT", "Claude", "Gemini", "DeepSeek",
           "OpenAI", "LLM", "語言模型", "推理模型", "開源模型", "提示詞", "Prompt",
           "RAG", "知識庫", "AI 幻覺", "機器學習", "深度學習", "強化學習", "微調",
           "Token", "自動化"),
    "en": ("AI agent", "agent", "AI assistant", "AI coding", "coding", "AI memory",
           "AI model", "AI tool", "ChatGPT", "GPT", "Claude", "Gemini", "DeepSeek",
           "OpenAI", "LLM", "language model", "prompt", "RAG", "hallucination",
           "machine learning", "deep learning", "reinforcement learning",
           "fine-tuning", "token", "automation"),
}
PAIN_RE = {"zh": re.compile(r"為什麼|為何|怎麼|如何"),
           "en": re.compile(r"\b(?:why|how)\b", re.I)}


def search_term_end(title, lang):
    """最早收尾的通用搜尋詞,回傳它結束在第幾字;沒有就回傳 None。"""
    ends = []
    for term in SEARCH_TERMS[lang]:
        # 前後不能接英數,AgentOpt 才不會被當成 Agent;英文允許複數。
        rx = (r"(?<![A-Za-z0-9])" + r"\s*".join(map(re.escape, term.split()))
              + r"s?(?![A-Za-z0-9])")
        hit = re.search(rx, title, re.I)
        if hit:
            ends.append(hit.end())
    return min(ends, default=None)


def check_title(title, lang, number):
    """標題搜尋化檢查,回傳 (errs, warns)。TITLE_RULE_FROM 之前的集數一律略過。"""
    if isinstance(number, int) and number < TITLE_RULE_FROM:
        return [], []
    errs, warns = [], []
    cut = TITLE_CUT[lang]
    lead = LEAD_BRACKET.match(title)
    if not lead:
        errs.append("標題開頭要保留【名稱】(英文版用 [Name])")
    hook = title[lead.end():] if lead else title

    end = search_term_end(title, lang)
    if end is None or end > cut:
        where = "整個標題都沒有" if end is None else f"第 {end} 字才出現完"
        errs.append(f"標題前 {cut} 字(含【名稱】)沒有通用搜尋詞({where}):{title[:cut]}"
                    f" —— 換成聽眾會搜的詞,單獨的「AI」不算;"
                    f"確實通用卻不在清單裡就加進 validate.py 的 SEARCH_TERMS")
    if not PAIN_RE[lang].search(hook):
        want = "為什麼／怎麼" if lang == "zh" else "why / how"
        errs.append(f"標題【名稱】之後要有「{want}」的痛點句")

    if lang == "zh":        # 英文標題全是英文詞,這項沒有意義
        known = {w.lower() for t in SEARCH_TERMS["zh"] for w in re.findall(r"[A-Za-z]+", t)}
        odd = [w for w in re.findall(r"[A-Za-z][A-Za-z0-9\-]*", hook)
               if w.lower() not in known and not w.lower().startswith(COMMON_TERMS)]
        if odd:
            warns.append("標題【名稱】之後有英文詞,是論文名稱或縮寫就改成白話:" + "、".join(odd))
    return errs, warns


def first_terms(items):
    """每個英文術語(連續英文詞視為一個詞組)第一次出現的 beat。回傳 [(term, beat_id)]。"""
    seen, out = set(), []
    for x in items:
        for t in re.findall(r"[A-Za-z][A-Za-z0-9\-]*(?: [A-Za-z][A-Za-z0-9\-]*)*", x["text"]):
            words = t.lower().split()
            if all(w.startswith(COMMON_TERMS) or len(w) < 2 for w in words):
                continue
            k = t.lower()
            if k in seen:
                continue
            seen.add(k)
            out.append((t, x["id"]))
    return out


def norm(s):
    return re.sub(r"[,,。、!!??::;;()()「」『』\s—~]", "", s)


def check(items, lang):
    cfg = LANG[lang]
    errs, warns = [], []
    ids = [x["id"] for x in items]

    dup = [k for k, v in collections.Counter(ids).items() if v > 1]
    if dup:
        errs.append(f"重複的 id:{dup}")

    for x in items:
        if x.get("role") not in ROLES:
            errs.append(f"{x['id']}:未知 role「{x.get('role')}」")
        if not x.get("text", "").strip():
            errs.append(f"{x['id']}:text 是空的")

    # --- 相鄰 beat 的重複句 ---
    # 實測踩過的坑:先寫完內文、事後插入 signpost,結果路標把內文第一句
    # 又講了一遍。聽起來像跳針,而 STT 驗證完全抓不到(兩段各自都正確)。
    # 中文比字元、英文比詞:英文一個詞平均 5 個字母,用字元數當門檻會把
    # "the memory" 這種無意義的碎片也算成重複。
    for a, b in zip(items, items[1:]):
        if lang == "zh":
            tail, head = norm(a["text"])[-40:], norm(b["text"])[:40]
            unit = "字"
        else:
            tail = re.findall(r"[a-z0-9']+", a["text"].lower())[-12:]
            head = re.findall(r"[a-z0-9']+", b["text"].lower())[:12]
            unit = "詞"
        best, seg = 0, None
        for n in range(cfg["overlap"], min(len(tail), len(head)) + 1):
            for i in range(len(tail) - n + 1):
                chunk = tail[i:i + n]
                if (chunk in head if lang == "zh"
                        else any(head[j:j + n] == chunk for j in range(len(head) - n + 1))):
                    if n > best:
                        best, seg = n, chunk
        # 專有名詞跨段重複是正常的(「Mem zero」在相鄰段都出現很合理),
        # 中文另外要求重疊片段本身含有足夠的中文,才算是「整句講了兩遍」。
        if seg is not None and best >= cfg["overlap"]:
            if lang == "zh" and len(re.findall(r"[一-鿿]", seg)) < 4:
                continue
            shown = seg if lang == "zh" else " ".join(seg)
            errs.append(f"{a['id']} 結尾與 {b['id']} 開頭重複「{shown}」({best} {unit})"
                        f" —— 插了路標就要修剪下一段的開頭")

    # --- 連續解說段落 ---
    run, chain = 0, []
    for x in items:
        if x["role"] in BODY:
            run += 1
            chain.append(x["id"])
            if run > 4:
                errs.append(f"連續 {run} 段解說無喘息:{' -> '.join(chain[-run:])}"
                            f" —— 在中間插 signpost 或 recap")
        else:
            run, chain = 0, []

    # 開場四段是固定結構:hook -> identity -> promise -> roadmap。
    # b02 / b03 很容易在改稿時被吃掉,而它們正是「要不要投資 30 分鐘」
    # 這個決定的依據,所以列為硬性錯誤。
    opening = [x.get("role") for x in items[:4]]
    if opening != ["hook", "identity", "promise", "signpost"]:
        errs.append(f"開場四段的 role 應為 hook/identity/promise/signpost,"
                    f"實際是 {'/'.join(str(r) for r in opening)}")

    # 章節標記給 show notes 的時間戳用。標在 signpost 上,聽眾看得懂的說法,
    # 不要用 beat 欄位那種內部描述(「路標 — 第一站」對聽眾沒有意義)。
    ch = [x for x in items if x.get("chapter")]
    # shownotes.py 會自動補 00:00 開場章;第一段自己標了 chapter 就不另外補。
    n_ch = len(ch) + (0 if items and items[0].get("chapter") else 1)
    if not 4 <= n_ch <= 6:
        warns.append(f"show notes 會有 {n_ch} 章(含 00:00 開場),建議 4-6 章,"
                     f"少於 4 章 shownotes.py 會擋下;在主要的 signpost 段增減 \"chapter\" 欄位")

    # --- 術語首次出現(只提醒,不擋) ---
    # 聽眾不能倒帶,英文術語第一次出現時若沒交代就等於丟掉他。這裡只能列出清單,
    # 「有沒有定義」要靠人讀或稿子冷讀(COLD-READ.md);通俗詞已在 COMMON_TERMS 略過。
    # 只有英文稿以外才檢查,英文稿裡全是英文詞,清單沒有意義。
    if lang == "zh":
        terms = first_terms(items)
        if terms:
            warns.append("英文術語首次出現,確認每個都已交代、通俗,或與主線無關就刪:"
                         + "、".join(f"{t}@{b.split('_')[0]}" for t, b in terms))
        # --- 數字密度 ---
        dense = [x["id"] for x in items
                 if x["role"] not in ("hook", "recap")
                 and len(NUM_RE.findall(x["text"])) > MAX_NUMS_PER_BEAT]
        if dense:
            warns.append(f"單段數字超過 {MAX_NUMS_PER_BEAT} 個,聽眾記不住:"
                         + ", ".join(dense) + " —— 只留要記的,其餘改成「大約七成」這類說法")

    c = collections.Counter(x["role"] for x in items)
    L = [len(x["text"]) for x in items]
    if c["recap"] < 2:
        errs.append(f"recap 只有 {c['recap']} 個,至少要 2 個")
    if c["signpost"] < 3:
        errs.append(f"signpost 只有 {c['signpost']} 個,至少要 3 個")
    if sum(1 for l in L if l < cfg["short"]) < 3:
        warns.append(f"短 beat(<{cfg['short']} 字元)少於 3 個,節奏會太平均")
    if len(L) > 1 and statistics.stdev(L) < cfg["stdev"]:
        warns.append(f"beat 長度標準差 {statistics.stdev(L):.0f} < {cfg['stdev']},長度太均勻")

    return errs, warns, c, L, cfg


# 集數目錄命名:`ep<三位數>-<短名>`(短名小寫英數與連字號)。slug 同時是
# out/ 路徑、Release tag、feed 狀態與 UTM utm_campaign 的 key,寫錯會在下游
# 一路錯下去,所以在合成前就擋。三位數必須跟 meta.json 的 `number` 一致。
SLUG_RE = re.compile(r"^ep(\d{3})-[a-z0-9]+(?:-[a-z0-9]+)*$")


def check_slug(ep_dir: Path):
    """回傳 (errs, warns)。meta.json 還沒寫(剛開始寫稿)只提醒不擋。"""
    errs, warns = [], []
    slug = ep_dir.name
    m = SLUG_RE.match(slug)
    if not m:
        errs.append(f"集數目錄「{slug}」不符合 ep<三位數>-<短名> 格式"
                    f"(例:ep015-some-article,短名用小寫英數與連字號)")
        return errs, warns
    meta = ep_dir / "meta.json"
    if not meta.exists():
        warns.append(f"{slug}/meta.json 還沒建立,無法核對集數編號")
        return errs, warns
    number = json.loads(meta.read_text()).get("number")
    if number != int(m.group(1)):
        errs.append(f"目錄編號 ep{m.group(1)} 與 meta.json 的 number={number} 不一致")
    return errs, warns


def check_meta_title(ep_dir: Path, lang):
    """meta.json 或該語言的標題還沒寫只提醒不擋(文案在步驟 5.6 才寫)。"""
    meta = ep_dir / "meta.json"
    if not meta.exists():
        return [], []            # check_slug 已經提醒過
    d = json.loads(meta.read_text())
    title = d.get(lang, {}).get("title")
    if not title:
        return [], [f"meta.json 還沒有 {lang}.title,無法檢查標題"]
    return check_title(title, lang, d.get("number"))


def main():
    p = Path(sys.argv[1])
    items = json.loads(p.read_text())
    lang = sys.argv[2] if len(sys.argv) > 2 else detect_lang(
        [x.get("text", "") for x in items])
    errs, warns, c, L, cfg = check(items, lang)
    s_errs, s_warns = check_slug(p.resolve().parent)
    t_errs, t_warns = check_meta_title(p.resolve().parent, lang)
    errs, warns = s_errs + t_errs + errs, s_warns + t_warns + warns

    tot = sum(L)
    lo, hi = cfg["cpm"]
    rate = ship_rate(lang, p.resolve().parent.name)
    m_lo, m_hi = tot / hi, tot / lo          # TTS 原速的人聲分鐘數
    k = SYNTH_RATIO * CANDIDATES
    print(f"{p.name}[{lang}]:{len(items)} beats,{tot} 字元,"
          f"交付約 {m_lo/rate:.0f}-{m_hi/rate:.0f} 分鐘({rate}x),"
          f"本機合成免費,約需 {m_lo*k:.0f}-{m_hi*k:.0f} 分鐘")
    print(f"長度 平均{statistics.mean(L):.0f} 標準差{statistics.stdev(L):.0f} "
          f"最短{min(L)} 最長{max(L)}")
    print("role:", dict(c))
    for w in warns:
        print(f"  ⚠ {w}")
    for e in errs:
        print(f"  ✗ {e}")
    print("\n通過" if not errs else f"\n{len(errs)} 個問題必須修正")
    sys.exit(1 if errs else 0)


if __name__ == "__main__":
    main()

"""逐段合成,輸出 pipeline/verify.py 吃得下的格式。

本機跑 VoxCPM2(MLX / Metal GPU),用 Johnny 的原音做 Continuation 聲音複製:
把「原音 + 原音逐字稿」當成前文,讓模型接著往下講。免費、不連網、沒有額度。
避雷清單與參數由來見 .agents/skills/podcast/reference/VOXCPM2-TTS.md。

每段抽 --candidates 軌,用 Whisper(字唸對沒)、WavLM(像不像本人)與健康度
(尾音、語速)評分,自動留最好的一軌。生成模型偶爾會整句唸錯,多抽幾軌就能避開。

用法:
    uv run python pipeline/tts.py episodes/<slug>/zh.json out/<slug>/zh \
        [--resume]

重骰單段:刪掉那段的 wav 再加 --resume。`--only` 會把 report.json 覆寫成只剩
指定的段落,只適合輸出到另一個目錄做試聽實驗,不要用在正式的 out/。

spec 的 `style` 不會送進模型:Continuation 模式的語氣由原音與正文決定。
"""
import argparse, difflib, json, re, sys, time
from math import gcd
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

sys.path.insert(0, str(Path(__file__).parent))
# 評分與 verify.py 用同一個 STT、同一套正規化與語速下限,挑軌標準才會等於驗證標準
from verify import STT_MODEL, detect_lang, missing_names, spoken_form

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MODEL = "mlx-community/VoxCPM2-bf16"
SV_MODEL = "microsoft/wavlm-base-plus-sv"
REF_AUDIO = ROOT / "assets" / "voice" / "reference1.wav"   # 不進版控,見 AGENTS.md
# 必須跟 REF_AUDIO 逐字一致:對不上時模型會把差異補唸進正文
REF_TEXT = ("你有沒有遇過這種情況？明明答案就在資料庫裡，搜尋系統卻把它排到第四名。"
            "今天我們來看一個很簡單的方法，叫做 RRF。它不看分數，只看名次：第一名拿最多，"
            "第二名少一點，再把兩份清單加起來。聽起來很普通，對吧？但效果好得出乎意料。")

SR = 24000            # 交付給 stitch.py / assemble.py 的取樣率;模型原生是 48 kHz
STEPS = 15
CFG = 2.0
CFG_LIMIT = 2.5       # 到這個值,長段後半會出現低頻底噪與金屬嗡聲
CANDIDATES = 3

# 挑軌時的正常語速(字元/秒),比 verify.py 的警示區間窄
HEALTH_CPS = {"zh": (4.0, 8.0), "en": (11.0, 20.0)}
# 一段最多生成多久:用遠低於正常的語速估上限,停不下來的壞軌才不會跑滿五分鐘
MIN_CPS = {"zh": 2.5, "en": 7.0}

# 「著」讀 zhù 的詞,其餘一律當助詞(看著、接著、照著…)轉成「着」
_ZHU = re.compile(r"(?<![顯显名原專专編编巨土卓昭論论譯译合拙遺遗所])著"
                  r"(?!名(?![單单])|作(?!者)|稱|称|述|者)")
_CC = None


def preprocess(text: str, lang: str = "zh") -> str:
    """送進模型前的文字:繁轉簡,助詞「著」轉「着」。只影響發音,不影響口音。

    模型偶爾會誤讀繁體字形(壓縮、著)。OpenCC 的 t2s 不處理助詞「著」,要自己補。
    report.json 與 STT 比對一律用原稿,不用這個結果。
    """
    if lang != "zh":
        return text
    global _CC
    if _CC is None:
        from opencc import OpenCC
        _CC = OpenCC("t2s")
    return _ZHU.sub("着", _CC.convert(text))


def resample(x: np.ndarray, src: int, dst: int) -> np.ndarray:
    if src == dst:
        return x.astype(np.float32)
    g = gcd(src, dst)
    return resample_poly(x, dst // g, src // g).astype(np.float32)


def health(x: np.ndarray, sr: int, chars: int, lang: str) -> tuple[float, list[str]]:
    """音檔健康度。回傳 (扣分, 問題)。空音訊或靜音扣 1 分,等於淘汰。"""
    dur = len(x) / sr
    rms = float(np.sqrt(np.mean(x ** 2))) if len(x) else 0.0
    if dur < 0.3 or not np.isfinite(rms) or rms < 1e-4:
        return 1.0, ["空音訊"]
    pen, bad = 0.0, []
    # 最後 50 ms 還很大聲,代表話沒講完就被切掉
    if float(np.sqrt(np.mean(x[-int(0.05 * sr):] ** 2))) > rms * 0.4:
        pen += 0.08
        bad.append("尾音截斷")
    lo, hi = HEALTH_CPS[lang]
    if not lo <= chars / dur <= hi:
        pen += 0.05
        bad.append("語速異常")
    return pen, bad


def score(stt: float, speaker: float, penalty: float) -> float:
    return 0.65 * stt + 0.35 * speaker - penalty


class Synth:
    """VoxCPM2。整集只載入一次。"""

    def __init__(self, model: str, steps: int, cfg: float):
        from mlx_audio.tts.utils import load_model
        self.model, self.steps, self.cfg = load_model(model), steps, cfg
        self.ref_text = preprocess(REF_TEXT)
        m = self.model
        self.patch_s = m.patch_size * m.audio_vae.decode_chunk_size / m.sample_rate

    def __call__(self, text: str, lang: str) -> np.ndarray:
        import mlx.core as mx
        limit = (len(text) / MIN_CPS[lang] + 4) / self.patch_s
        parts = [np.array(r.audio, dtype=np.float32).reshape(-1)
                 for r in self.model.generate(
                     text=preprocess(text, lang), prompt_audio=str(REF_AUDIO),
                     prompt_text=self.ref_text, inference_timesteps=self.steps,
                     cfg_value=self.cfg, max_tokens=int(limit))]
        mx.clear_cache()
        x = resample(np.concatenate(parts), self.model.sample_rate, SR)
        peak = float(np.max(np.abs(x))) if len(x) else 0.0
        return x * (0.99 / peak) if peak > 0.99 else x      # 寫 PCM_16 前避免削波


class Judge:
    """替一軌打分:Whisper 相似度與 WavLM 聲紋相似度。

    torch 只在這裡用到(WavLM 沒有 MLX 版),跑 CPU,不跟合成搶 GPU。
    """

    def __init__(self):
        from mlx_audio.stt.utils import load_model
        from transformers import AutoFeatureExtractor, WavLMForXVector
        self.stt = load_model(STT_MODEL)
        self.fe = AutoFeatureExtractor.from_pretrained(SV_MODEL)
        self.sv = WavLMForXVector.from_pretrained(SV_MODEL, use_safetensors=False).eval()
        ref, sr = sf.read(str(REF_AUDIO), dtype="float32")
        self.ref = self.embed(ref, sr)

    def embed(self, x: np.ndarray, sr: int) -> np.ndarray:
        import torch
        with torch.no_grad():
            f = self.fe(resample(x, sr, 16000), sampling_rate=16000, return_tensors="pt")
            e = self.sv(**f).embeddings[0].numpy()
        return e / (np.linalg.norm(e) + 1e-8)

    def __call__(self, wav: Path, x: np.ndarray, text: str, lang: str):
        """回傳 (STT 相似度, 聲紋相似度, 沒聽到的節目名)。解碼參數與 verify.py 相同。"""
        res = self.stt.generate(str(wav), language=lang, temperature=0.0,
                                condition_on_previous_text=False,
                                hallucination_silence_threshold=2.0)
        got = res.text if hasattr(res, "text") else str(res)
        stt = difflib.SequenceMatcher(None, spoken_form(text, lang), spoken_form(got, lang),
                                      autojunk=False).ratio()
        return stt, float(np.dot(self.embed(x, SR), self.ref)), missing_names(text, got, lang)


def best_take(synth, judge, text: str, lang: str, n: int, tmp: Path) -> dict | None:
    """抽 n 軌留最高分。judge 為 None(只抽一軌)時不評分。全部是空音訊回傳 None。"""
    best = None
    for k in range(1, n + 1):
        t0 = time.time()
        x = synth(text, lang)
        gen = time.time() - t0
        pen, bad = health(x, SR, len(text), lang)
        if pen >= 1:
            print(f"    第 {k} 軌 空音訊", flush=True)
            continue
        take = {"audio": x, "take": k, "score": 1 - pen, "bad": bad}
        if judge:
            sf.write(str(tmp), x, SR, subtype="PCM_16")
            stt, spk, miss = judge(tmp, x, text, lang)
            if miss:        # 節目名念糊時整段相似度幾乎不變,要另外重扣
                pen += 0.1 * len(miss)
                bad.append("沒聽到 " + "/".join(miss))
            take.update(stt=stt, speaker=spk, score=score(stt, spk, pen))
            print(f"    第 {k} 軌 score={take['score']:.3f} stt={stt:.3f} spk={spk:.3f} "
                  f"{len(x)/SR:.1f}s (gen {gen:.0f}s) {','.join(bad)}", flush=True)
        if best is None or take["score"] > best["score"]:
            best = take
    return best


def parse_args(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("spec"); ap.add_argument("out")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--steps", type=int, default=STEPS, help="擴散步數,草稿可用 10")
    ap.add_argument("--cfg", type=float, default=CFG, help=f"必須小於 {CFG_LIMIT}")
    ap.add_argument("--candidates", type=int, default=CANDIDATES,
                    help="每段抽幾軌;1 = 不評分,只適合草稿")
    ap.add_argument("--only", default="", help="逗號分隔的段落 id,只適合試聽實驗")
    ap.add_argument("--resume", action="store_true",
                    help="已存在的 wav 直接沿用,只補缺的")
    a = ap.parse_args(argv)
    if not 0 < a.cfg < CFG_LIMIT:
        ap.error(f"--cfg 必須小於 {CFG_LIMIT}:再高長段會有底噪與金屬嗡聲")
    if a.steps < 1 or a.candidates < 1:
        ap.error("--steps 與 --candidates 至少是 1")
    return a


def main():
    a = parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    items = json.loads(Path(a.spec).read_text())
    lang = detect_lang([x["text"] for x in items])
    if a.only:
        keep = set(a.only.split(","))
        items = [x for x in items if x["id"] in keep]

    # 續跑時沿用舊報告裡的挑軌紀錄(wav 本身看不出聲紋分數)
    report = out / "report.json"
    old = {}
    if a.resume and report.exists():
        old = {r["id"]: r for r in json.loads(report.read_text())}

    todo = [x for x in items if not (a.resume and (out / f"{x['id']}.wav").exists())]
    synth = judge = None
    if todo:
        if not REF_AUDIO.exists():
            raise SystemExit(f"缺參考原音 {REF_AUDIO} —— 從主 clone 軟連結,見 AGENTS.md「開工與收工」")
        synth = Synth(a.model, a.steps, a.cfg)
        judge = Judge() if a.candidates > 1 else None
    print(f"model={a.model}  steps={a.steps} cfg={a.cfg} candidates={a.candidates}  "
          f"{len(items)} 段,要合成 {len(todo)} 段\n", flush=True)

    rows, chars, failed = [], 0, []
    todo_ids = {x["id"] for x in todo}
    for i, it in enumerate(items, 1):
        w = out / f"{it['id']}.wav"
        picked = {k: v for k, v in old.get(it["id"], {}).items()
                  if k in ("selected_take", "speaker_sim")}
        if it["id"] in todo_ids:
            t0 = time.time()
            tmp = out / f".tmp_{it['id']}.wav"
            try:
                best = best_take(synth, judge, it["text"], lang, a.candidates, tmp)
                if best:
                    # 先寫暫存檔再改名:中途被中斷才不會留下半截 wav 讓 --resume 沿用
                    sf.write(str(tmp), best["audio"], SR, subtype="PCM_16")
                    tmp.replace(w)
            except Exception as e:      # 單段失敗記錄後跳過,不中斷整集
                print(f"    {e.__class__.__name__}: {e}", flush=True)
                best = None
            finally:
                tmp.unlink(missing_ok=True)
            if not best:
                print(f"    ✗ {it['id']} 合成失敗,跳過", flush=True)
                failed.append(it["id"])
                continue
            picked = {"selected_take": best["take"]}
            if judge:
                picked["speaker_sim"] = round(best["speaker"], 3)
            chars += len(it["text"])
        info = sf.info(str(w))
        dur = info.frames / info.samplerate
        cps = len(it["text"]) / dur if dur else 0
        if it["id"] in todo_ids:
            note = f" ⚠ {','.join(best['bad'])}" if best["bad"] else ""
            print(f"[{i}/{len(items)}] {it['id']:24s} {dur:5.1f}s {cps:4.1f}字/秒 "
                  f"取第 {best['take']} 軌 ({time.time()-t0:.0f}s){note}", flush=True)
        rows.append({**it, "duration_s": round(dur, 2), "chars_per_sec": round(cps, 2),
                     "model": a.model, "voice": REF_AUDIO.stem, **picked})

    report.write_text(json.dumps(rows, ensure_ascii=False, indent=2))
    if failed:
        print(f"\n⚠ {len(failed)} 段失敗:{', '.join(failed)}")
    print(f"\n約 {chars} 字元 -> {out}")
    print(f"下一步:uv run python pipeline/verify.py {out}")


if __name__ == "__main__":
    main()

"""逐段合成,輸出 pipeline/verify.py 吃得下的格式。

預設直連 Gemini interactions API,用 Johnny 自己的複製聲音
(`voice_671rii51x0an`,2026-11-21 起全專案採用)。複製聲音綁在建立它的
Google 專案上,只能直連,金鑰是 `.env` 的 `GEMINI_API_KEY`。
`--provider openrouter` 是舊路徑(prebuilt voice 如 Zubenelgenubi),留著備用。
語氣一律靠 spec 裡每段自己的 `style` 提示表達。

用法:
    uv run python pipeline/tts.py episodes/<slug>/zh.json out/<slug>/zh \
        [--resume] [--only b00_hook,b01_identity]
"""
import os, sys, re, json, time, argparse, subprocess, tempfile
from pathlib import Path
for _l in (Path(__file__).parent.parent / ".env").read_text().splitlines():
    if "=" in _l and not _l.strip().startswith("#"):
        _k, _v = _l.split("=", 1); os.environ.setdefault(_k.strip(), _v.strip())
import requests, soundfile as sf

URL = "https://openrouter.ai/api/v1/audio/speech"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
DEFAULT_MODEL = "gemini-3.8-flash-tts"
DEFAULT_VOICE = "voice_671rii51x0an"   # Johnny 的複製聲音
SR = 24000   # Gemini TTS 的裸 PCM 就是這個取樣率,stitch.py 直接拼不轉換


MIN_INTERVAL = 6.5      # 秒;10 RPM 上限再留一點餘裕
_last_req = 0.0


class RateLimited(Exception):
    def __init__(self, secs, daily):
        super().__init__(f"429 {'每日' if daily else '每分鐘'}限額,{secs}s 後可重試")
        self.secs, self.daily = secs, daily


def post_gemini(text, style, voice, model, key):
    """直連 Gemini interactions API。複製聲音(voice_… ID)只能走這條:
    聲音綁在建立它的 Google 專案上,OpenRouter 不支援。風格提示放在
    speech_metadata,不接在正文前面。回傳 (ok, 裸 PCM bytes)。
    做法沿用 datasciocean-video 的 lib/tts_gemini.py(2026-11-10 實測)。"""
    import base64, io, wave
    content = {"type": "text", "text": text}
    if style:
        content["annotations"] = [{"type": "speech_metadata", "style": style}]
    body = {"model": model, "input": [{"type": "user_input", "content": [content]}],
            "response_format": {"type": "audio"},
            "generation_config": {"speech_config": [{"voice": voice}]}}
    # Tier 1 限 10 次/分鐘、100 次/天,被拒的請求一樣吃配額。所以先自己控速,
    # 429 則丟 RateLimited 給呼叫端:分鐘限額就等它說的秒數重試同一級,
    # 每日限額就整批停下 —— 絕不能把 429 當成「空音訊」去降級提示
    # (ep012 實測:12 段因此降級成功、語氣尾巴全掉,還燒光當日配額)。
    global _last_req
    wait = _last_req + MIN_INTERVAL - time.time()
    if wait > 0:
        time.sleep(wait)
    _last_req = time.time()
    r = requests.post(GEMINI_URL, headers={"x-goog-api-key": key,
                                           "Content-Type": "application/json"},
                      json=body, timeout=300)
    if r.status_code == 429:
        m = re.search(r"retry in (?:(\d+)h)?(?:(\d+)m)?(\d+)s", r.text)
        secs = (int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60
                + int(m.group(3))) if m else 60
        raise RateLimited(secs, "per day" in r.text)
    if r.status_code != 200:
        print(f"    HTTP {r.status_code}: {r.text[:200]}", flush=True)
        return False, b""
    res = r.json()
    raw = b"".join(base64.b64decode(c["data"]) for st in res.get("steps", [])
                   if st.get("type") == "model_output" for c in st.get("content", [])
                   if c.get("type") == "audio" and c.get("data"))
    if raw[:4] == b"RIFF":
        with wave.open(io.BytesIO(raw)) as w:
            assert w.getframerate() == SR and w.getnchannels() == 1
            raw = w.readframes(w.getnframes())
    return len(raw) > 2000, raw


def to_wav(mp3: bytes, dst: Path):
    """mp3 -> 24k 單聲道 wav。用 macOS 內建 afconvert,不引入 ffmpeg 依賴。"""
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
        f.write(mp3); tmp = f.name
    subprocess.run(["afconvert", "-f", "WAVE", "-d", f"LEI16@{SR}", "-c", "1",
                    tmp, str(dst)], check=True, capture_output=True)
    os.unlink(tmp)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec"); ap.add_argument("out")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--voice", default=DEFAULT_VOICE)
    ap.add_argument("--only", default="")
    ap.add_argument("--resume", action="store_true",
                    help="已存在的 wav 直接沿用,只補缺的")
    ap.add_argument("--pcm", action="store_true",
                    help="模型只支援 pcm 時使用(例如 Gemini TTS)")
    ap.add_argument("--provider", choices=["openrouter", "gemini"], default="gemini",
                    help="gemini = 直連 Gemini(複製聲音必須走這條,金鑰 GEMINI_API_KEY)")
    a = ap.parse_args()

    key = os.environ["GEMINI_API_KEY" if a.provider == "gemini" else "OPENROUTER_API_KEY"]
    if a.provider == "gemini":
        a.pcm = True                             # interactions API 只回 PCM / WAV
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    items = json.loads(Path(a.spec).read_text())
    if a.only:
        keep = set(a.only.split(","))
        items = [x for x in items if x["id"] in keep]

    print(f"model={a.model}  voice={a.voice}  {len(items)} 段\n", flush=True)
    rows, chars, failed = [], 0, []
    quota_out = False
    for i, it in enumerate(items, 1):
        w0 = out / f"{it['id']}.wav"
        if a.resume and w0.exists():
            arr, sr = sf.read(str(w0))
            rows.append({**it, "duration_s": round(len(arr)/sr, 2),
                         "chars_per_sec": round(len(it["text"])/(len(arr)/sr), 2),
                         "model": a.model, "voice": it.get("voice") or a.voice})
            continue
        if quota_out:
            failed.append(it["id"])
            continue
        fmt = "pcm" if a.pcm else "mp3"
        # Gemini 的風格控制是把指示寫進 input 前綴,模型會照做但不會唸出來
        # (實測 s2_style_en:指示沒有出現在轉錄裡)。指示不計入比對文字,
        # 否則相似度會被指示本身拉低。
        # 風格提示相對正文太長時,Gemini 會穩定回 502 空音訊(實測:45 字提示
        # 配 24 字正文必掛,同樣提示配 60 字正文正常)。所以準備一組由長到短的
        # 提示,失敗就降級,最後一級是完全不帶提示 —— 寧可少一點語氣也要有音檔。
        # 降級後的提示必須跟原提示同語言:英文稿掉到中文指示會直接改掉口音,
        # 那比沒有語氣還糟。所以句號、骨幹句、保底指示都跟著提示的語言走。
        st = it.get("style") or ""
        ladder = [st] if st else [""]
        if st:
            zh = bool(re.search(r"[一-鿿]", st))
            eos = "。" if zh else "."
            head = st.split(eos)[0].strip() + eos      # 只留骨幹那句
            floor = "請用台灣口音說。" if zh else "Speak in a neutral American accent."
            ladder += [head, floor, ""]
        ladder = list(dict.fromkeys(ladder))     # 去重且保序
        v = it.get("voice") or a.voice           # spec 可逐筆指定音色
        body = {"model": a.model, "input": it["text"], "response_format": fmt}
        if v:
            body["voice"] = v
        t0 = time.time()
        # Gemini 偶發回傳空音訊(官方文件承認需要重試邏輯),且沒有 seed
        # 可用,所以重試就是重骰 —— 這是正式 pipeline 也必須有的一層。
        ok = False
        try:
            for lvl, stl in enumerate(ladder):
                body["input"] = (stl + "\n\n" + it["text"]) if stl else it["text"]
                for attempt in range(2):
                    try:
                        if a.provider == "gemini":
                            while True:
                                try:
                                    ok, pcm = post_gemini(it["text"], stl, v, a.model, key)
                                    break
                                except RateLimited as e:
                                    if e.daily or e.secs > 600:
                                        raise
                                    print(f"    {e},等待後重試同一級", flush=True)
                                    time.sleep(e.secs + 2)
                            if ok:
                                break
                            time.sleep(2)
                            continue
                        r = requests.post(URL, headers={"Authorization": f"Bearer {key}",
                                                        "Content-Type": "application/json"},
                                          json=body, timeout=300)
                        ok = (r.status_code == 200 and len(r.content) > 2000
                              and not r.headers.get("content-type", "").startswith("application/json"))
                    except requests.exceptions.RequestException as e:
                        # 網路層錯誤(逾時、連線被斷)不算合成失敗,是暫時性的 ——
                        # 30-40 分鐘的整集合成中途斷線機率不低,直接讓例外炸穿
                        # 會中斷整支腳本,跟本檔開頭「單段失敗會記錄後跳過,
                        # 不會中斷整集」的承諾矛盾。當一次失敗重試,不進提示降級。
                        print(f"    網路錯誤,重試中:{e.__class__.__name__}", flush=True)
                        ok = False
                    if ok:
                        break
                    time.sleep(2)
                if ok:
                    if lvl:
                        print(f"    提示降級到第 {lvl} 級({len(stl)} 字)才成功", flush=True)
                    break
        except RateLimited as e:
            # 每日配額用完:之後每段都必失敗,再打只是白燒,整批停下
            print(f"    ✗ {e} —— 停止合成,配額重置後加 --resume 續跑", flush=True)
            quota_out = True
        if not ok:
            print(f"    ✗ {it['id']} 全部降級都失敗,跳過", flush=True)
            failed.append(it["id"])
            continue
        w = out / f"{it['id']}.wav"
        if a.pcm:
            # 裸 PCM 無檔頭:Gemini TTS 為 24kHz / 16-bit / 單聲道
            import numpy as np
            sf.write(str(w), np.frombuffer(pcm if a.provider == "gemini" else r.content,
                                           dtype="<i2"), SR)
        else:
            to_wav(r.content, w)
        arr, sr = sf.read(str(w))
        dur = len(arr) / sr
        cps = len(it["text"]) / dur if dur else 0
        chars += len(it["text"])
        print(f"[{i}/{len(items)}] {it['id']:24s} {dur:5.1f}s {cps:4.1f}字/秒 "
              f"(gen {time.time()-t0:.0f}s)", flush=True)
        rows.append({**it, "duration_s": round(dur, 2),
                     "chars_per_sec": round(cps, 2), "model": a.model,
                     "voice": v})

    (out / "report.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2))
    if failed:
        print(f"\n⚠ {len(failed)} 段失敗:{', '.join(failed)}")
    print(f"\n約 {chars} 字元 -> {out}")
    print(f"下一步:uv run python pipeline/verify.py {out}")


if __name__ == "__main__":
    main()

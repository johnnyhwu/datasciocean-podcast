"""本機 TTS 的前處理、健康度、挑軌與參數。不載入模型、不需要原音檔。"""
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
import tts
import validate


def tone(seconds, tail=0.2, sr=tts.SR):
    """一段 0.3 振幅的音,結尾留 tail 秒靜音。"""
    n = int(seconds * sr)
    x = 0.3 * np.sin(2 * np.pi * 220 * np.arange(n) / sr).astype(np.float32)
    if tail:
        x[-int(tail * sr):] = 0
    return x


class Preprocess(unittest.TestCase):
    def test_simplified(self):
        self.assertEqual(tts.preprocess("壓縮 48.7% 的 token"), "压缩 48.7% 的 token")

    def test_particle_zhe(self):
        for s, want in [("寫著", "写着"), ("接著", "接着"), ("照著做", "照着做"),
                        ("意味著", "意味着"), ("執著", "执着"),
                        ("照著作者說的", "照着作者说的"), ("拿著名單", "拿着名单")]:
            self.assertEqual(tts.preprocess(s), want)

    def test_zhu_is_kept(self):
        for s, want in [("顯著", "显著"), ("著名", "著名"), ("著作", "著作"),
                        ("看著原著", "看着原著")]:
            self.assertEqual(tts.preprocess(s), want)

    def test_english_untouched(self):
        self.assertEqual(tts.preprocess("Rag 壓縮", "en"), "Rag 壓縮")


class Resample(unittest.TestCase):
    def test_48k_to_24k(self):
        x = tts.resample(np.zeros(48000), 48000, 24000)
        self.assertEqual((len(x), x.dtype), (24000, np.float32))


class Health(unittest.TestCase):
    def test_clean(self):
        self.assertEqual(tts.health(tone(10), tts.SR, 55, "zh"), (0.0, []))

    def test_tail_clipped(self):
        self.assertEqual(tts.health(tone(10, tail=0), tts.SR, 55, "zh"), (0.08, ["尾音截斷"]))

    def test_speed_uses_language(self):
        self.assertEqual(tts.health(tone(10), tts.SR, 150, "zh")[1], ["語速異常"])
        self.assertEqual(tts.health(tone(10), tts.SR, 150, "en")[1], [])

    def test_empty_or_silent_is_rejected(self):
        for x in (np.zeros(0, np.float32), np.zeros(tts.SR * 5, np.float32)):
            self.assertEqual(tts.health(x, tts.SR, 20, "zh")[0], 1.0)


class BestTake(unittest.TestCase):
    def pick(self, takes, scores):
        audio, judged = iter(takes), iter(scores)
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            return tts.best_take(lambda *_: next(audio),
                                 (lambda *_: next(judged)) if scores else None,
                                 "字" * 55, "zh", len(takes), Path(d) / "t.wav")

    def test_highest_score_wins(self):
        best = self.pick([tone(10)] * 3, [(0.65, 0.99, []), (0.99, 0.98, []), (0.95, 0.99, [])])
        self.assertEqual(best["take"], 2)

    def test_missing_show_name_loses(self):
        best = self.pick([tone(10)] * 2, [(0.96, 0.99, ["Ocean"]), (0.94, 0.98, [])])
        self.assertEqual(best["take"], 2)

    def test_silent_take_is_skipped(self):
        silent = np.zeros(tts.SR * 5, np.float32)
        self.assertEqual(self.pick([silent, tone(10)], [(0.9, 0.9, [])])["take"], 2)
        self.assertIsNone(self.pick([silent], []))

    def test_single_candidate_needs_no_judge(self):
        self.assertEqual(self.pick([tone(10)], [])["take"], 1)


class Args(unittest.TestCase):
    def test_defaults(self):
        a = tts.parse_args(["s", "o"])
        self.assertEqual((a.model, a.steps, a.cfg, a.candidates, a.resume, a.only),
                         ("mlx-community/VoxCPM2-bf16", 15, 2.0, 3, False, ""))

    def test_bad_values_are_refused(self):
        for bad in (["--cfg", "2.5"], ["--cfg", "0"], ["--steps", "0"], ["--candidates", "0"]):
            with self.subTest(bad), contextlib.redirect_stderr(io.StringIO()), \
                    self.assertRaises(SystemExit):
                tts.parse_args(["s", "o", *bad])

    def test_estimate_matches_default_candidates(self):
        self.assertEqual(validate.CANDIDATES, tts.CANDIDATES)


if __name__ == "__main__":
    unittest.main()

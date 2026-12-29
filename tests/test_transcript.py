"""逐字稿:時間取自 MIX.json、文字不漏、壞檔擋得住。"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
from transcript import MAX_BYTES, beat_spans, build_cues, check, render_txt, render_vtt, split_text

ROWS = [
    {"id": "b00", "role": "hook", "text": "第一句話講得夠長可以自己成一句。第二句話也講得夠長能自己成一句！"},
    {"id": "b01", "role": "signpost", "text": "A<B & C 這一段前後都有轉場音樂。"},
    {"id": "b02", "role": "outro", "text": "最後一段，謝謝收聽我們下次見。"},
]
# b00 停頓 1.2 秒;b02 前面有轉場(20.7 起,前面留 0.7 秒靜音)
MIX = {"voice_at": 6.0, "voice_s": 24.0, "total_s": 35.0, "rate": 1.0,
       "marks": {"b00": 6.0, "b01": 15.2, "b02": 25.0},
       "stings": {"beats": ["b02"], "at": [20.7]}}


def files(rows=ROWS, mix=MIX):
    return render_vtt(build_cues(rows, mix, "zh")), render_txt(rows)


class Spans(unittest.TestCase):
    def test_ends_from_gap_sting_and_voice_end(self):
        for got, want in zip(beat_spans(ROWS, MIX), [(6, 14), (15.2, 20), (25, 30)], strict=True):
            self.assertAlmostEqual(got[0], want[0])
            self.assertAlmostEqual(got[1], want[1])

    def test_gap_shrinks_with_rate(self):
        self.assertAlmostEqual(beat_spans(ROWS, {**MIX, "rate": 1.2})[0][1], 15.2 - 1.2 / 1.2)

    def test_bad_marks_fail(self):
        for marks in ({"b00": 6.0, "b01": 15.2},                 # 缺段
                      {"b00": -1.0, "b01": 15.2, "b02": 25.0},   # 負值
                      {"b00": 16.0, "b01": 15.2, "b02": 25.0},   # 倒退
                      {"b00": 6.0, "b01": 15.2, "b02": 19.0}):   # 和前一段重疊
            with self.subTest(marks), self.assertRaises(SystemExit):
                beat_spans(ROWS, {**MIX, "marks": marks})


class Split(unittest.TestCase):
    def test_nothing_lost(self):
        for lang, text in [("zh", "對。真的嗎？「他說好。」然後 GPT-5.5 就把整件事情做完了。沒了"),
                           ("en", "It rose 3.5 points. Really? Yes. That is the whole story of this paper, more or less.")]:
            parts = split_text(text, lang)
            self.assertEqual("".join("".join(parts).split()), "".join(text.split()))

    def test_short_sentences_merge_and_decimals_stay(self):
        self.assertEqual(split_text("對。真的。這句話的長度超過十五個字才會切開。嗯。", "zh"),
                         ["對。真的。這句話的長度超過十五個字才會切開。嗯。"])
        self.assertEqual(split_text("The score went from 3.5 to 4.5 in the end after all. "
                                    "Then the second sentence runs just as long as that.", "en"),
                         ["The score went from 3.5 to 4.5 in the end after all.",
                          "Then the second sentence runs just as long as that."])


class Check(unittest.TestCase):
    def bad(self, vtt, txt, word, total=35.0):
        errs = check(vtt, txt, total)
        self.assertTrue(any(word in e for e in errs), errs)

    def test_good(self):
        vtt, txt = files()
        self.assertEqual(check(vtt, txt, 35.0), [])
        self.assertTrue(vtt.startswith("WEBVTT\n\n00:00:06.000 --> 00:00:10.000\n第一句"))
        self.assertIn("A&lt;B &amp; C", vtt)
        self.assertIn("A<B & C", txt)

    def test_header_and_empty(self):
        vtt, txt = files()
        self.bad(vtt.replace("WEBVTT", "SRT"), txt, "WEBVTT")
        self.bad("WEBVTT\n", txt, "沒有任何字幕")
        self.bad(vtt, "\n", "空的")

    def test_bad_times(self):
        vtt, txt = files()
        self.bad(vtt.replace("00:00:06.000", "-00:00:06.000"), txt, "負值")
        self.bad(vtt.replace("00:00:06.000", "00:00:11.000"), txt, "晚於開始")
        self.bad(vtt.replace("00:00:15.200", "00:00:13.000"), txt, "重疊")
        self.bad(vtt, txt, "超過音檔長度", total=20.0)

    def test_text_mismatch(self):
        vtt, txt = files()
        self.bad(vtt.replace("謝謝", ""), txt, "不一致")

    def test_too_big(self):
        vtt, txt = files()
        self.bad(vtt, txt + "字" * (MAX_BYTES // 3), "bytes")


if __name__ == "__main__":
    unittest.main()

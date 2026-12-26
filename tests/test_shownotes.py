"""章節規則:首章必為 00:00、補零、每章一行、遞增、至少 4 章。"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
from shownotes import build_chapters, check_chapters, hhmmss, opening_title

GOOD = ["- 00:00 開場", "- 01:27 第一", "- 14:42 第二", "- 01:02:03 第三"]


def md(lines):
    return "\n".join(["# 標題", "", "**章節**", "", *lines, "", "**原文**", "", "https://x"])


class Format(unittest.TestCase):
    def test_zero_padding(self):
        self.assertEqual([hhmmss(s) for s in (0, 87.9, 754, 3723)],
                         ["00:00", "01:27", "12:34", "01:02:03"])

    def test_opening_title(self):
        for title, want in [
            ("【ActiveSaddler】AI 該先練哪幾題？用心排好的課表", "AI 該先練哪幾題？"),
            ("【常駐 AI 代理】你只按一次同意，AI 卻退了兩次款：交代完", "你只按一次同意，AI 卻退了兩次款"),
            ("【外殼稅】帳單差五倍，解題卻差不多", "帳單差五倍，解題卻差不多"),
            ("沒有名稱的 GPT-5.5 標題", "沒有名稱的 GPT-5.5 標題"),
            ("[Mem0] The Graph Lost? Four Operations", "The Graph Lost?"),
        ]:
            self.assertEqual(opening_title(title), want)


class Build(unittest.TestCase):
    rows = [{"id": "b00"}, {"id": "b04", "chapter": "甲"}, {"id": "b09", "chapter": "乙"}]
    marks = {"b00": 6.5, "b04": 87.0, "b09": 300.0}

    def test_opening_is_added(self):
        self.assertEqual(build_chapters(self.rows, self.marks, "【名】鉤子？後半"),
                         [(0.0, "鉤子？"), (87.0, "甲"), (300.0, "乙")])

    def test_tagged_hook_is_snapped_to_zero(self):
        rows = [{"id": "b00", "chapter": "自訂開場"}, *self.rows[1:]]
        self.assertEqual(build_chapters(rows, self.marks, "【名】鉤子？")[:2],
                         [(0.0, "自訂開場"), (87.0, "甲")])

    def test_missing_mark_fails(self):
        with self.assertRaises(SystemExit):
            build_chapters(self.rows, {"b00": 6.5, "b04": 87.0}, "鉤子")


class Check(unittest.TestCase):
    def bad(self, lines, word):
        errs = check_chapters(md(lines), "zh")
        self.assertTrue(any(word in e for e in errs), errs)

    def test_good(self):
        self.assertEqual(check_chapters(md(GOOD), "zh"), [])

    def test_first_not_zero(self):
        self.bad(["- 00:06 開場", *GOOD[1:]], "00:00")

    def test_not_padded(self):
        self.bad([GOOD[0], "- 1:27 第一", *GOOD[2:]], "補零")

    def test_two_on_one_line(self):
        self.bad([GOOD[0], "- 01:27 第一 02:00 又一章", *GOOD[2:]], "獨立一行")

    def test_not_increasing(self):
        self.bad([GOOD[0], GOOD[2], GOOD[1], GOOD[3]], "遞增")

    def test_too_few(self):
        self.bad(GOOD[:3], "至少")

    def test_no_section(self):
        self.assertTrue(check_chapters("# 標題", "zh"))


if __name__ == "__main__":
    unittest.main()

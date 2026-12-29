"""標題搜尋化:保留【名稱】、前 25 字有通用搜尋詞、後半有痛點句;舊集不受影響。"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
from validate import TITLE_RULE_FROM, check_meta_title, check_title

NEW = TITLE_RULE_FROM


class Title(unittest.TestCase):
    def errs(self, title, lang="zh"):
        return check_title(title, lang, NEW)[0]

    def bad(self, title, word, lang="zh"):
        errs = self.errs(title, lang)
        self.assertEqual(len(errs), 1, errs)
        self.assertIn(word, errs[0])

    def test_good(self):
        for title, lang in [
            ("【AgentOpt】AI 代理分工，為什麼讓最強的負責規劃，答對的反而更少？", "zh"),
            ("【外殼稅】AI寫程式怎麼選工具？帳單差五倍", "zh"),
            ("[AgentOpt] Why Do AI Agents Fail as a Team?", "en"),
        ]:
            self.assertEqual(check_title(title, lang, NEW), ([], []), title)

    def test_prefix_required(self):
        self.bad("AI 代理為什麼老犯錯？", "【名稱】")

    def test_bare_ai_is_not_a_search_term(self):
        self.bad("【外殼稅】同一個 AI 為什麼帳單差五倍？", "通用搜尋詞")

    def test_paper_name_is_not_a_search_term(self):
        self.bad("【AgentOpt】幾個 AI 分工，為什麼更差？", "通用搜尋詞")

    def test_cut_boundary(self):
        # 【名】3 字 + 填充 + 「提示詞」3 字:剛好收在第 25 字算過,第 26 字不算
        self.assertEqual(self.errs("【名】" + "字" * 19 + "提示詞為什麼"), [])
        self.bad("【名】" + "字" * 20 + "提示詞為什麼", "第 26 字")

    def test_pain_must_follow_prefix(self):
        self.bad("【為什麼】提示詞寫兩遍，答對更多", "痛點句")

    def test_jargon_only_warns(self):
        errs, warns = check_title("【名稱】AI 代理為什麼輸給 GRPO？ChatGPT 也是", "zh", NEW)
        self.assertEqual(errs, [])
        self.assertEqual(len(warns), 1)
        self.assertTrue(warns[0].endswith(":GRPO"), warns)


class Meta(unittest.TestCase):
    def test_published_episodes_are_exempt(self):
        seen = 0
        for f in sorted((ROOT / "episodes").glob("*/meta.json")):
            meta = json.loads(f.read_text())
            if meta["number"] >= TITLE_RULE_FROM:
                continue
            for lang in {"zh", "en"} & meta.keys():
                seen += 1
                self.assertEqual(check_meta_title(f.parent, lang), ([], []), f)
        self.assertGreaterEqual(seen, 18)

    def test_missing_title_only_warns(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(check_meta_title(Path(d), "zh"), ([], []))
            (Path(d) / "meta.json").write_text(json.dumps({"number": NEW}))
            errs, warns = check_meta_title(Path(d), "zh")
            self.assertEqual((errs, len(warns)), ([], 1))


if __name__ == "__main__":
    unittest.main()

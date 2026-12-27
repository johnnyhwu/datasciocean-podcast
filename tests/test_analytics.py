"""量測快照:公開判定、集均、增量(含資產重傳)、近 7 天基準、CSV 匯入。"""
import copy
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
import analytics as an

NOW = datetime(2026, 12, 27, 10, 0, tzinfo=an.TZ_TW)
SLUGS = ["ep001-aaa", "ep002-bbb", "ep003-ccc"]
STATE = {"zh": {"episodes": {
    "ep001-aaa": {"pub_date": "Sat, 12 Dec 2026 01:00:00 GMT", "title": "【甲】一？", "uploaded": True},
    "ep002-bbb": {"pub_date": "Sat, 26 Dec 2026 09:00:00 +0800", "title": "【乙】二", "uploaded": True},
    "ep003-ccc": {"pub_date": "Sat, 02 Jan 2027 09:00:00 +0800", "title": "【丙】三", "uploaded": True},
}}}


def release(slug, downloads, asset_id=None, created="2026-12-12T13:00:00Z"):
    return {"tag_name": f"{slug[:5]}-zh", "draft": False, "published_at": created,
            "assets": [{"id": asset_id or int(slug[2:5]), "name": f"{slug}-zh.m4a", "size": 100,
                        "created_at": created, "download_count": downloads}]}


def snap(counts=(10, 5, 2), now=NOW, **kw):
    rels = [release(s, c, **kw) for s, c in zip(SLUGS, counts)]
    return an.build_snapshot(rels, STATE, now, "o/r")[0]


class Build(unittest.TestCase):
    def test_scheduled_episode_excluded_from_mean(self):
        s = snap()
        self.assertEqual([e["is_public"] for e in s["episodes"]], [True, True, False])
        self.assertEqual(s["totals"], {
            "public_episodes": 2, "scheduled_episodes": 1, "public_downloads": 15,
            "scheduled_downloads": 2, "mean_downloads_per_public_episode": 7.5,
            "median_downloads_per_public_episode": 7.5})
        self.assertEqual(s["episodes"][0]["age_days"], 15.0)
        self.assertEqual(s["episodes"][0]["release"]["published_at"], "2026-12-12T21:00:00+08:00")

    def test_warnings(self):
        rels = [release(SLUGS[0], 1), {"tag_name": "v1", "assets": []}, release("ep009-zzz", 3)]
        s, warns = an.build_snapshot(rels, STATE, NOW, "o/r")
        text = "\n".join(warns)
        for word in ("v1", "ep009-zzz", "ep002-bbb", "ep003-ccc"):
            self.assertIn(word, text)
        self.assertFalse(s["episodes"][-1]["is_public"])

    def test_no_episode_fails(self):
        with self.assertRaises(SystemExit):
            an.build_snapshot([], STATE, NOW, "o/r")


class Delta(unittest.TestCase):
    old = snap((4, 5, 0), NOW - timedelta(days=7))

    def test_increment(self):
        new = snap()
        self.assertEqual([an.delta(self.old, new, ("zh", s)) for s in SLUGS], [6, 0, 2])
        self.assertIn("+6", an.render(new, self.old, "增量"))

    def test_reuploaded_asset_is_not_comparable(self):
        self.assertIsNone(an.delta(self.old, snap((1, 5, 2), asset_id=99), ("zh", SLUGS[0])))

    def test_episode_missing_from_old(self):
        old = copy.deepcopy(self.old)
        old["episodes"].pop(0)
        key = ("zh", SLUGS[0])
        self.assertIsNone(an.delta(old, snap(), key))                    # 舊快照漏抓
        new = snap(created="2026-12-25T00:00:00Z")
        self.assertEqual(an.delta(old, new, key), 10)                    # 之後才上傳

    def test_week_baseline(self):
        olds = [snap(now=NOW - timedelta(days=d)) for d in (14, 8, 6.5, 1)]
        self.assertIs(an.week_baseline(snap(), olds), olds[2])
        self.assertIsNone(an.week_baseline(snap(), [olds[0], olds[3]]))
        self.assertIn("—", an.render(snap(), None, "近 7 天增量"))


class Csv(unittest.TestCase):
    def load(self, text, s=None):
        s = s or snap()
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.csv"
            p.write_text(text, encoding="utf-8-sig")
            return s, an.import_csv(s, p, "apple", "all")

    def test_import(self):
        s, warns = self.load('Name,Plays,Average Consumption,Secret\n'
                             '"【甲】 一?","1,234",45%,x\n別的節目,3,1%,y\n')
        self.assertEqual(s["episodes"][0]["apple"], {"plays": 1234, "average_consumption_pct": 45})
        self.assertNotIn("apple", s["episodes"][1])
        self.assertEqual(s["imports"]["apple"]["unmatched_rows"], 1)
        self.assertEqual(len(warns), 2)

    def test_ambiguous_ratio_is_ignored(self):
        s, _ = self.load("Name,Plays,Average Consumption\n【甲】一？,3,0.45\n")
        self.assertEqual(s["episodes"][0]["apple"], {"plays": 3})

    def test_rejects(self):
        for text in ("", "Date,Plays\n2026-12-01,3\n", "Name,Foo\n【甲】一？,3\n",
                     "Name,Plays\n別的,3\n", "Name,Plays\n【甲】一？,3\n【甲】一？,4\n",
                     "Name,Plays\n【甲】一？,abc\n"):
            with self.subTest(text), self.assertRaises(SystemExit):
                self.load(text)

    def test_carry_over_on_force(self):
        old, _ = self.load("Name,Plays\n【甲】一？,3\n")
        new = snap()
        an.carry_imports(new, old)
        self.assertEqual(new["episodes"][0]["apple"], {"plays": 3})
        self.assertIn("apple", new["imports"])


if __name__ == "__main__":
    unittest.main()

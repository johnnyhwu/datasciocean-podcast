"""逐字稿與章節標籤:渲染、驗證、三方核對、缺檔規則、和 feed 同一個 commit 推送。"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
import feed_render
import publish_rss
from shownotes import chapters_json, check_chapter_sync, parse_chapters

SLUG, BASE = "ep001-x", "https://example.com"
MD = "\n".join(["# 標題", "", "**章節**", "", "- 00:00 開場？", "- 01:27 A & \"B\"",
                "- 14:42 第二", "- 01:02:03 第三", "", "**原文**", "", "https://x"])
CHAPTERS = [(0, "開場？"), (87, 'A & "B"'), (882, "第二"), (3723, "第三")]
CHANNEL = {"title": "t", "link": BASE, "language": "zh-TW", "description": "d", "author": "a",
           "owner_email": "a@example.com", "category": "Technology", "image": f"{BASE}/c.jpg",
           "feed_url": f"{BASE}/feed.xml"}


def episode(**extra):
    return {"slug": SLUG, "guid": "g1", "title": "第 1 集", "description_html": "<p>x</p>",
            "link": BASE, "pub_date": "Sat, 05 Dec 2020 09:00:00 +0800",
            "enclosure_url": f"{BASE}/1.m4a", "length": 1, "duration": "01:10:00",
            "episode": 1, **extra}


FULL = {"transcript_url": f"{BASE}/a.vtt", "chapters_url": f"{BASE}/a.json",
        "chapters": [{"start": t, "title": n} for t, n in CHAPTERS]}


def psc_of(xml):
    return [(c.get("start"), c.get("title"))
            for c in ET.fromstring(xml).iterfind(".//psc:chapter", feed_render.NS)]


class Feed(unittest.TestCase):
    def test_tags(self):
        xml = feed_render.render(CHANNEL, [episode(**FULL)])
        self.assertEqual(feed_render.validate(xml, "zh-TW"), ([], []))
        text = xml.decode()
        for want in ('xmlns:podcast="https://podcastindex.org/namespace/1.0"',
                     'xmlns:psc="http://podlove.org/simple-chapters"',
                     f'<podcast:transcript url="{BASE}/a.vtt" type="text/vtt" language="zh-TW" />',
                     f'<podcast:chapters url="{BASE}/a.json" type="application/json+chapters" />',
                     '<psc:chapters version="1.2">'):
            self.assertIn(want, text)
        self.assertEqual(psc_of(xml)[-1], ("01:02:03.000", "第三"))

    def test_old_episode_has_no_tags(self):
        xml = feed_render.render(CHANNEL, [episode()])
        self.assertEqual(feed_render.validate(xml, "zh-TW"), ([], []))
        self.assertNotIn(b"podcastindex", xml)
        self.assertNotIn(b"psc", xml)

    def test_validate_rejects(self):
        good = feed_render.render(CHANNEL, [episode(**FULL)]).decode()
        for old, new, word in [
            (f'transcript url="{BASE}', 'transcript url="http://x', "transcript url"),
            ('type="text/vtt"', 'type="text/plain"', "transcript type"),
            ('language="zh-TW"', 'language="en"', "transcript language"),
            (f'chapters url="{BASE}', 'chapters url="http://x', "chapters url"),
            ("json+chapters", "json", "chapters type"),
            ('chapters version="1.2"', 'chapters version="1"', "version"),
            ("00:01:27.000", "1:27", "格式"),
            ("00:00:00.000", "00:00:01.000", "第一章"),
            ("00:14:42.000", "00:01:27.000", "遞增"),
            ('title="第二"', 'title=""', "缺 title"),
            ("podcast:chapters", "podcast:other", "同時出現"),
        ]:
            with self.subTest(word):
                self.assertEqual(good.count(old), 1)
                errs, _ = feed_render.validate(good.replace(old, new).encode(), "zh-TW")
                self.assertTrue(any(word in e for e in errs), errs)


class Sync(unittest.TestCase):
    psc = psc_of(feed_render.render(CHANNEL, [episode(**FULL)]))

    def test_good(self):
        self.assertEqual(parse_chapters(MD, "zh"), CHAPTERS)
        data = json.loads(json.dumps(chapters_json(CHAPTERS)))
        self.assertEqual(data["version"], "1.2.0")
        self.assertEqual(check_chapter_sync(MD, data, "zh", self.psc), [])

    def bad(self, word, data=None, psc=None, md=MD):
        errs = check_chapter_sync(md, data or chapters_json(CHAPTERS), "zh", psc or self.psc)
        self.assertTrue(any(word in e for e in errs), errs)

    def test_json_drift(self):
        self.bad("chapters.json 第 2 章", chapters_json([CHAPTERS[0], (87.001, CHAPTERS[1][1]), *CHAPTERS[2:]]))
        self.bad("chapters.json 第 3 章", chapters_json([*CHAPTERS[:2], (882, "第二 "), CHAPTERS[3]]))
        self.bad("chapters.json 有 3 章", chapters_json(CHAPTERS[:3]))
        self.bad("version", {**chapters_json(CHAPTERS), "version": "1.1.0"})
        self.bad("缺 chapters", {"version": "1.2.0"})

    def test_psc_drift(self):
        self.bad("psc:chapters 第 1 章", psc=[("00:00:00.001", "開場？"), *self.psc[1:]])
        self.bad("psc:chapters 第 4 章", psc=[*self.psc[:3], ("01:02:03.000", "改過")])
        self.bad("psc:chapters 有 3 章", psc=self.psc[:3])
        self.bad("HH:MM:SS.mmm", psc=[("0:00", "開場？"), *self.psc[1:]])

    def test_bad_shownotes(self):
        self.bad("00:00", md=MD.replace("- 00:00 ", "- 00:06 "))


class Publish(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        d = self.tmp / SLUG / "zh"
        d.mkdir(parents=True)
        (d / f"{SLUG}-zh.vtt").write_text("WEBVTT\n\n00:00:01.000 --> 00:00:02.000\n你好\n")
        (d / f"{SLUG}-zh.txt").write_text("你好\n")
        (d / "chapters.json").write_text(json.dumps(chapters_json(CHAPTERS)))
        self.dir = d

    def attach(self, required=True, **state):
        e = {"guid": "g1", "duration_s": 4200.0, "_md": MD, "_episode": episode(), **state}
        publish_rss.attach_text_assets(e, self.tmp, SLUG, "zh", BASE, MD, required)
        return e

    def test_attach_and_three_way_check(self):
        e = self.attach()
        self.assertEqual(e["_episode"]["transcript_url"], f"{BASE}/zh/transcripts/{SLUG}-zh.vtt")
        self.assertEqual(e["_episode"]["chapters_url"], f"{BASE}/zh/chapters/{SLUG}-zh.json")
        xml = feed_render.render(CHANNEL, [e["_episode"]])
        self.assertEqual(publish_rss.check_feed_chapters(xml, [(SLUG, e)], "zh"), [])
        drifted = xml.replace("第二".encode(), "第貳".encode())
        self.assertTrue(publish_rss.check_feed_chapters(drifted, [(SLUG, e)], "zh"))

    def test_bad_files_are_rejected(self):
        (self.dir / "chapters.json").write_text(json.dumps(chapters_json(CHAPTERS[:3])))
        with self.assertRaises(SystemExit):
            self.attach()

    def test_missing_files(self):
        (self.dir / "chapters.json").unlink()
        with self.assertRaises(SystemExit):           # 只缺一個:一律擋
            self.attach(required=False)
        for p in self.dir.iterdir():
            p.unlink()
        self.assertNotIn("_files", self.attach(required=False))   # 舊集數:不輸出標籤
        with self.assertRaises(SystemExit):           # 新集數必備
            self.attach()
        with self.assertRaises(SystemExit):           # 線上已有標籤,不可默默消失
            self.attach(required=False, text_assets=True)

    def test_files_are_pushed_with_feed(self):
        """推送到本機 bare repo,不連網。"""
        origin, work = self.tmp / "origin.git", self.tmp / "work"
        env = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
        with mock.patch.dict(os.environ, env):
            def git(*args):
                return subprocess.run(["git", *map(str, args)], check=True, capture_output=True, text=True).stdout
            git("init", "-q", "--bare", "-b", "main", origin)
            git("clone", "-q", origin, work)
            git("-C", work, "checkout", "-q", "-B", "main")
            git("-C", work, "commit", "-q", "--allow-empty", "-m", "init")
            git("-C", work, "push", "-q", "-u", "origin", "main")
            e = self.attach()
            publish_rss.push_feed_repo("x/x", "zh", BASE, work, CHANNEL, [e["_episode"]],
                                       b"<rss/>", e["_files"], "feed")
            pushed = git("-C", origin, "show", "--name-only", "--format=", "main").split()
        for f in ("zh/feed.xml", f"zh/transcripts/{SLUG}-zh.vtt", f"zh/transcripts/{SLUG}-zh.txt",
                  f"zh/chapters/{SLUG}-zh.json"):
            self.assertIn(f, pushed)


if __name__ == "__main__":
    unittest.main()

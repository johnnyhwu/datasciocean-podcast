"""publish-due.yml 的發布步驟:用本機 bare repo 實跑,確認冪等、推送衝突會重試。"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

PIPE = Path(__file__).resolve().parent.parent / "pipeline"
WORKFLOW = (PIPE / "feed_repo_template" / "publish-due.yml").read_text()


def episode(n, pub_date):
    return {"slug": f"ep{n:03d}-x", "guid": f"g{n}", "title": f"第 {n} 集",
            "description_html": "<p>x</p>", "link": "https://example.com",
            "pub_date": pub_date, "enclosure_url": f"https://example.com/{n}.m4a",
            "length": 1, "duration": "00:10:00", "episode": n}


class PublishDue(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.origin = self.tmp / "origin.git"
        self.work = self.tmp / "work"
        (self.tmp / "bin").mkdir()
        gh = self.tmp / "bin" / "gh"           # 假的 gh,絕不連網
        gh.write_text("#!/bin/sh\nexit 0\n")
        gh.chmod(0o755)
        self.env = {**os.environ, "PATH": f"{self.tmp / 'bin'}:{os.environ['PATH']}",
                    "GITHUB_REPOSITORY": "test/test", "GIT_CONFIG_GLOBAL": os.devnull,
                    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
                    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
        self.git("init", "-q", "--bare", "-b", "main", str(self.origin), cwd=self.tmp)
        self.git("clone", "-q", str(self.origin), str(self.work), cwd=self.tmp)
        self.git("checkout", "-q", "-B", "main")
        (self.work / "scripts").mkdir()
        shutil.copy(PIPE / "feed_render.py", self.work / "scripts" / "build_feed.py")
        (self.work / "zh").mkdir()
        (self.work / "zh" / "channel.json").write_text(json.dumps({
            "title": "t", "link": "https://example.com", "language": "zh-TW",
            "description": "d", "author": "a", "owner_email": "a@example.com",
            "category": "Technology", "image": "https://example.com/c.jpg",
            "feed_url": "https://example.com/feed.xml"}))
        (self.work / "zh" / "episodes.json").write_text(json.dumps([
            episode(1, "Sat, 05 Dec 2020 09:00:00 +0800"),
            episode(2, "Sat, 05 Dec 2099 09:00:00 +0800")]))
        self.git("add", "-A")
        self.git("commit", "-qm", "init")
        self.git("push", "-q", "origin", "main")
        body = WORKFLOW.split("Publish due episodes (idempotent)", 1)[1].split("run: |\n", 1)[1]
        self.script = textwrap.dedent(body)

    def git(self, *args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd or self.work, env=self.env, check=True,
                              capture_output=True, text=True).stdout.strip()

    def publish(self):
        return subprocess.run(["bash", "-e", "-c", self.script], cwd=self.work, env=self.env,
                              capture_output=True, text=True)

    def commits(self):
        return int(self.git("rev-list", "--count", "main", cwd=self.origin))

    def test_publishes_once_then_noop_even_from_stale_checkout(self):
        stale = self.git("rev-parse", "HEAD")
        r = self.publish()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.commits(), 2)
        feed = self.git("show", "main:zh/feed.xml", cwd=self.origin)
        self.assertIn("第 1 集", feed)
        self.assertNotIn("第 2 集", feed)      # 未到期的不可提早公開
        self.git("reset", "-q", "--hard", stale)   # 排隊中的執行拿到舊 commit
        r = self.publish()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.commits(), 2)

    def test_retries_when_push_is_rejected(self):
        hook = self.origin / "hooks" / "pre-receive"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text('#!/bin/sh\n[ -f "$GIT_DIR/seen" ] && exit 0\ntouch "$GIT_DIR/seen"\nexit 1\n')
        hook.chmod(0o755)
        r = self.publish()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("第 1 次", r.stdout)
        self.assertEqual(self.commits(), 2)

    def test_cron_covers_tue_thu_sat_every_30_min(self):
        crons = re.findall(r'cron: "(\S+) (\S+) \* \* (\S+)"', WORKFLOW)
        self.assertEqual({days for _, _, days in crons}, {"2,4,6"})
        slots = set()
        for minute, hour, _ in crons:
            lo, _, hi = hour.partition("-")
            for h in range(int(lo), int(hi or lo) + 1):
                slots |= {h * 60 + int(m) for m in minute.split(",")}
        slots = sorted(slots)
        self.assertEqual((slots[0], slots[-1]), (37, 10 * 60 + 37))
        self.assertEqual({b - a for a, b in zip(slots, slots[1:])}, {30})


if __name__ == "__main__":
    unittest.main()

"""Канал Pro: адрес API из repo, установка под другим именем (dest), same_major."""
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

import updater


class FakeResp:
    status_code = 200

    def json(self):
        return {"tag_name": "v2.0", "assets": []}


class ChannelTests(unittest.TestCase):
    def test_pro_repo_const(self):
        self.assertEqual(updater.PRO_REPO, "KrjukA/MoveManager-Pro-releases")

    def test_api_url_from_repo(self):
        seen = []

        def get(url, **kw):
            seen.append(url)
            return FakeResp()
        updater.fetch_latest(get, "1.0", None, repo=updater.PRO_REPO)
        updater.fetch_latest(get, "1.0", None)
        self.assertEqual(seen[0], "https://api.github.com/repos/KrjukA/MoveManager-Pro-releases/releases/latest")
        self.assertEqual(seen[1], updater.API_URL)

    def test_same_major(self):
        self.assertTrue(updater.same_major("2.4", "2.0"))
        self.assertFalse(updater.same_major("3.0", "2.9"))


class MacScriptDest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.t = t
        fb = t / "bin"
        fb.mkdir()
        self.log = t / "calls.log"
        for name in ("xattr", "open"):
            f = fb / name
            f.write_text(f'#!/bin/sh\necho "{name} $@" >> "{self.log}"\n')
            f.chmod(0o755)
        self.env = dict(os.environ, PATH=f"{fb}:{os.environ['PATH']}")
        self.apps = t / "Applications"
        self.apps.mkdir()
        self.old = self.apps / "KRJUK Move Manager.app"
        (self.old / "Contents").mkdir(parents=True)
        (self.old / "Contents" / "v").write_text("old")
        self.new = t / "unpack" / "KRJUK Move Manager Pro.app"
        (self.new / "Contents").mkdir(parents=True)
        (self.new / "Contents" / "v").write_text("pro")
        self.dest = self.apps / "KRJUK Move Manager Pro.app"
        p = subprocess.Popen(["true"])
        p.wait()
        self.pid = p.pid

    def tearDown(self):
        self.tmp.cleanup()

    def run_script(self, script):
        f = self.t / "s.sh"
        f.write_text(script)
        subprocess.run(["/bin/sh", str(f)], env=self.env, timeout=20, check=True)
        return self.log.read_text() if self.log.exists() else ""

    def test_installs_under_new_name(self):
        calls = self.run_script(updater.mac_script(self.old, self.new, self.pid, dest=self.dest))
        self.assertTrue((self.dest / "Contents" / "v").exists())
        self.assertFalse(self.old.exists())
        self.assertFalse(Path(str(self.old) + ".old-update").exists())
        self.assertIn(f"open {self.dest}", calls)

    def test_failed_move_restores_old(self):
        missing = self.t / "nope" / "X.app"
        calls = self.run_script(updater.mac_script(self.old, missing, self.pid, dest=self.dest))
        self.assertTrue((self.old / "Contents" / "v").exists())
        self.assertFalse(self.dest.exists())
        self.assertIn(f"open {self.old}", calls)
        self.assertNotIn(f"open {self.dest}", calls)


class WinScriptDest(unittest.TestCase):
    def test_dest_and_old_aside(self):
        s = updater.win_script(r"C:\A\KRJUK Move Manager.exe", r"C:\t\KRJUK Move Manager Pro.exe", 7,
                               dest=r"C:\A\KRJUK Move Manager Pro.exe")
        self.assertIn(r'start "" "C:\A\KRJUK Move Manager Pro.exe"', s)
        self.assertIn(r'move /y "C:\A\KRJUK Move Manager.exe" "C:\A\KRJUK Move Manager.exe.old-update"', s)
        self.assertIn(r'move /y "C:\t\KRJUK Move Manager Pro.exe" "C:\A\KRJUK Move Manager Pro.exe"', s)

    def test_unsafe_dest(self):
        with self.assertRaises(ValueError):
            updater.win_script(r"C:\a.exe", r"C:\b.exe", 1, dest=r"C:\a%b.exe")


if __name__ == "__main__":
    unittest.main()

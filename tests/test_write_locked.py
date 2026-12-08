"""Сборка 69 (отчёт друга 01.12, Windows + папка проектов в Dropbox):
Dropbox (антивирус, индексатор) держит только что записанный meta.json — замена временного файла падает
«[WinError 5] Acceso denegado», и перенос проекта на компьютер обрывался внутренней ошибкой."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import app


class LockedReplace(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.target = self.tmp / "meta.json"
        self.target.write_text("{}")
        self.real = Path.replace
        self.sleep = mock.patch.object(app.time, "sleep")
        self.sleep.start()

    def tearDown(self):
        self.sleep.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def flaky(self, fails):
        n = {"left": fails}
        real = self.real

        def rep(src, dst):
            if n["left"]:
                n["left"] -= 1
                raise PermissionError(5, "Acceso denegado")
            return real(src, dst)
        return mock.patch.object(Path, "replace", rep)

    def test_retries_while_file_is_briefly_locked(self):
        with self.flaky(3):
            app.write_json(self.target, {"a": 1})
        self.assertEqual(json.loads(self.target.read_text()), {"a": 1})
        self.assertEqual(list(self.tmp.glob("*.tmp")), [])

    def test_writes_in_place_when_rename_stays_locked(self):
        with self.flaky(1000):
            app.write_json(self.target, {"b": 2})
        self.assertEqual(json.loads(self.target.read_text()), {"b": 2})
        self.assertEqual(list(self.tmp.glob("*.tmp")), [])

    def test_failed_export_note_does_not_break_pull(self):
        d = self.tmp / "Set 5"
        d.mkdir()
        stage = lambda *a, **k: None
        with mock.patch.object(app.MOVE, "render", side_effect=app.AppError("Move reported that the export failed")), \
                mock.patch.object(app, "write_json", side_effect=PermissionError(5, "Acceso denegado")):
            msg = app.render_into("x", d, stage)
        self.assertEqual(msg, "Move reported that the export failed")


if __name__ == "__main__":
    unittest.main()

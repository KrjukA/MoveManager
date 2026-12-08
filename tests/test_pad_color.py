"""Сборка 70 (Alex 08.12): цвет проекта (пэда) из палитры Ableton — для систематизации.
На Move — атрибут папки сета user.song-color (как user.song-index), на компьютере — поле color в meta.json."""
import json
from unittest import mock

import app
from tests.test_routes_midi import RouteBase

OID = "11111111-2222-3333-4444-555555555555"


class PadColor(RouteBase):
    def patch(self, path, body):
        return self.req("PATCH", path, json.dumps(body).encode())

    def test_library_color_saved_and_listed(self):
        st, _, _ = self.patch("/api/library/Demo", {"color": 5})
        self.assertEqual(st, 200)
        self.assertEqual(json.loads((self.tmp / "lib" / "Demo" / "meta.json").read_text())["color"], 5)
        item = app.lib_item(self.tmp / "lib" / "Demo")
        self.assertEqual(item["color"], 5)

    def test_library_color_cleared(self):
        self.patch("/api/library/Demo", {"color": 5})
        self.patch("/api/library/Demo", {"color": None})
        self.assertNotIn("color", json.loads((self.tmp / "lib" / "Demo" / "meta.json").read_text()))

    def test_bad_color_refused(self):
        st, _, _ = self.patch("/api/library/Demo", {"color": 99})
        self.assertEqual(st, 400)
        st, _, _ = self.patch(f"/api/move/sets/{OID}", {"color": "1; rm -rf /"})
        self.assertEqual(st, 400)

    def test_move_color_written_as_xattr(self):
        with mock.patch.object(app, "ssh_run", return_value=b"") as run:
            st, _, _ = self.patch(f"/api/move/sets/{OID}", {"color": 7})
        self.assertEqual(st, 200)
        cmd = run.call_args[0][0]
        self.assertIn(f"setfattr -n user.song-color -v 7 ", cmd)
        self.assertIn(OID, cmd)
        self.assertIn("refreshCache", cmd)

    def test_move_color_needs_pad_control(self):
        app.ssh_enabled = lambda: False
        with mock.patch.object(app, "ssh_run") as run:
            st, _, _ = self.patch(f"/api/move/sets/{OID}", {"color": 7})
        self.assertEqual(st, 400)
        run.assert_not_called()

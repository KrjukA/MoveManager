"""Просроченный вход: после нового кода на Move уходит только новая кука, иначе код просят бесконечно (21.12.2026)."""
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

import app

NAME = "Ableton-Challenge-Response-Token"


class FakeMove(BaseHTTPRequestHandler):
    """Как Move: берёт первую куку с этим именем; верный код выдаёт новую."""
    def log_message(self, *a):
        pass

    def reply(self, code, cookie=None):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.send_response(code)
        if cookie:
            self.send_header("Set-Cookie", f"{NAME}={cookie}; Path=/")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        first = (self.headers.get("Cookie") or "").split(";")[0].strip()
        self.reply(200 if first == f"{NAME}={self.server.valid}" else 401)

    def do_POST(self):
        self.reply(200, self.server.valid if self.path.endswith("challenge-response") else None)


class Relogin(unittest.TestCase):
    def setUp(self):
        self.srv = HTTPServer(("127.0.0.1", 0), FakeMove)
        self.srv.valid = "new"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.cfg = {"move_url": f"http://127.0.0.1:{self.srv.server_port}", "cookies": {NAME: "expired"}, "move_ip": None}
        for p in (mock.patch.dict(app.CFG, self.cfg), mock.patch.dict(app.MOVE_ALT, {"url": None}), mock.patch.object(app, "save_config")):
            p.start()
            self.addCleanup(p.stop)

    def login(self, move):
        with self.assertRaises(app.AuthRequired):
            move.req("GET", "/api/v1/data/Sets")
        move.start_challenge()
        self.assertTrue(move.answer_challenge("123456")["ok"])
        self.assertEqual(move.req("GET", "/api/v1/data/Sets").status_code, 200)
        self.assertEqual(app.CFG["cookies"], {NAME: self.srv.valid})

    def test_new_code_replaces_expired_login(self):
        move = app.Move()
        self.login(move)
        self.srv.valid = "newer"                 # и когда вход истёк ещё раз без перезапуска программы
        self.login(move)

    def test_first_login_ever(self):
        app.CFG["cookies"] = {}
        self.login(app.Move())


if __name__ == "__main__":
    unittest.main()

"""Сборка 72: бесплатная версия узнаёт о выходе Pro из канала Pro-релизов и один раз показывает короткое окно."""
import re
import unittest
from pathlib import Path
from unittest import mock

import app
import updater
from tests.test_i18n import CYR, translate

HTML = (Path(app.STATIC_DIR) / "index.html").read_text(encoding="utf-8")


def get(data, code=200):
    return mock.Mock(return_value=mock.Mock(status_code=code, json=mock.Mock(return_value=data)))


class News(unittest.TestCase):
    def setUp(self):
        app.PRO_NEWS.update(at=0.0, data=None)

    def tearDown(self):
        app.PRO_NEWS.update(at=0.0, data=None)

    def test_version_from_pro_channel_once_then_cached(self):
        g = get({"tag_name": "v2.0.0", "assets": []})
        self.assertEqual(app.pro_news(get=g)["version"], "2.0.0")
        app.pro_news(get=g)
        self.assertEqual(g.call_count, 1)
        self.assertIn("MoveManager-Pro-releases", g.call_args[0][0])
        self.assertNotIn("@", str(g.call_args))                       # в запросе ничего личного

    def test_offline_or_no_release_is_quiet(self):
        g = mock.Mock(side_effect=app.requests.exceptions.ConnectionError("no net"))
        self.assertIsNone(app.pro_news(get=g)["version"])
        self.assertIsNone(app.pro_news(get=get({}, 404))["version"])
        self.assertIsNone(app.pro_news(get=get({"tag_name": "nightly"}))["version"])

    def test_tests_never_ask_github(self):
        with mock.patch.object(app.requests, "get", side_effect=AssertionError("network")):
            self.assertIsNone(app.pro_news()["version"])

    def test_channel_is_the_public_releases_repo(self):
        self.assertEqual(updater.PRO_API, "https://api.github.com/repos/KrjukA/MoveManager-Pro-releases/releases/latest")


class Window(unittest.TestCase):
    def test_header_button_hidden_until_known(self):
        self.assertIn('id="proBtn" class="hb" hidden', HTML)
        self.assertRegex(HTML, r"header button#proBtn\[hidden\]\{display:none")

    def test_compact_window_with_link_to_site(self):
        box = re.search(r'<div class="modal" id="proNews">.*?</div></div>', HTML, re.S).group(0)
        self.assertIn('href="https://krjuka.github.io/MoveManager/#pro"', box)
        self.assertLessEqual(box.count("<li>"), 5)

    def test_shown_once_per_pro_version(self):
        self.assertIn('localStorage.getItem("mm-pro-news")', HTML)
        self.assertIn('localStorage.setItem("mm-pro-news"', HTML)

    def test_translated(self):
        s = ["More on the website →", "Everything from this app, plus:", "What's new in KRJUK Move Manager Pro",
             "Sample editor: trim, fades, filters; slice a break into a Drum Rack kit",
             "Drum Racks from Ableton Live onto Move",
             "Key change moves recorded notes: by scale degrees or by a plain shift",
             "Drift preset generator",
             "Pro is a separate app with a paid key. This app stays free."]
        for x, r in zip(s, translate(s)):
            self.assertRegex(r, CYR, x)
        self.assertRegex(translate(["KRJUK Move Manager Pro 2.0.0 is out"])[0], CYR)


if __name__ == "__main__":
    unittest.main()

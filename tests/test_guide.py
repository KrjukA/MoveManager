"""Обучение в программе: файлы справки по HTTP, запись «что уже видел», уроки и новинки. Одинаковый файл в бесплатной и Pro."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest import mock

import app
from tests import help_check as hc
from tests.test_i18n import translate
from tests.test_routes_midi import RouteBase

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "static" / "index.html").read_text("utf-8")
PRO = bool(re.search(r'^EDITION = "pro"', (ROOT / "app.py").read_text("utf-8"), re.M))
ED, OTHER = ("pro", "free") if PRO else ("free", "pro")
COMMON, OWN = (json.loads((ROOT / "static" / f"help-{n}.json").read_text("utf-8")) for n in ("common", ED))


class Server(RouteBase):
    def setUp(self):
        super().setUp()
        keep = {k: app.CFG.get(k) for k in ("guide", "cookies", "library_chosen")}
        self.addCleanup(lambda: [app.CFG.pop(k, None) if v is None else app.CFG.__setitem__(k, v) for k, v in keep.items()])
        for k in keep:
            app.CFG.pop(k, None)
        p = mock.patch.object(app, "save_config")
        p.start()
        self.addCleanup(p.stop)

    def js(self, method, path, obj=None):
        st, _, b = self.req(method, path, json.dumps(obj).encode() if obj is not None else None)
        return st, json.loads(b) if b else None

    def test_help_files_are_served_and_nothing_else(self):
        self.assertTrue(self.js("GET", "/static/help-common.json")[1]["lessons"])
        self.assertTrue(self.js("GET", f"/static/help-{ED}.json")[1]["news"])
        for p in (f"/static/help-{OTHER}.json", "/static/config.json", "/static/help-..%2f..%2fconfig.json", "/static/help-.json"):
            self.assertEqual(self.req("GET", p)[0], 404, p)

    def test_new_person_sees_first_steps(self):
        d = self.js("GET", "/api/guide")[1]
        self.assertEqual((d["edition"], d["first"], d["seen"], d["version"]), (ED, True, {}, app.VERSION))

    def test_someone_who_already_used_the_app_does_not(self):
        app.CFG["cookies"] = {"a": "b"}
        d = self.js("GET", "/api/guide")[1]
        self.assertFalse(d["first"])
        self.assertNotIn("cookies", json.dumps(d))
        app.CFG["cookies"] = {}
        app.CFG["library_chosen"] = True
        self.assertFalse(self.js("GET", "/api/guide")[1]["first"])

    def test_state_is_kept_per_edition(self):
        app.CFG["guide"] = {OTHER: {"version": "1.0.0", "lessons": ["clips"]}}
        self.assertEqual(self.js("GET", "/api/guide")[1]["seen"], {})
        self.js("POST", "/api/guide", {"version": "9.8.7"})
        self.js("POST", "/api/guide", {"lessons": ["clips"], "dots": ["help"]})
        self.assertEqual(self.js("GET", "/api/guide")[1]["seen"], {"version": "9.8.7", "lessons": ["clips"], "dots": ["help"]})
        self.assertEqual(app.CFG["guide"][OTHER], {"version": "1.0.0", "lessons": ["clips"]})

    def test_garbage_is_not_stored(self):
        self.js("POST", "/api/guide", {"version": "<b>", "lessons": ["ok", 5, "Bad One", "x" * 99], "dots": "help", "cookies": 1})
        self.assertEqual(app.CFG["guide"][ED], {"lessons": ["ok"]})


class Content(unittest.TestCase):
    def test_lessons_and_news(self):
        topics, lessons = COMMON["topics"] + OWN["topics"], COMMON["lessons"] + OWN["lessons"]
        self.assertEqual(hc.guide_problems(lessons, OWN["news"], topics, HTML), [])

    def test_lesson_list(self):
        self.assertEqual([x["id"] for x in COMMON["lessons"]], ["first-steps", "clips", "drumgen", "key"])
        self.assertEqual(len(COMMON["lessons"][0]["steps"]), 6)
        self.assertEqual([x["id"] for x in OWN["lessons"]],
                         ["presetgen", "sample-editor", "slice", "live-kits", "midi-editor", "key-shift"] if PRO else ["sample-edit-simple"])

    def test_common_lessons_do_not_advertise_pro(self):
        self.assertNotRegex(json.dumps(COMMON["lessons"], ensure_ascii=False), r"\bPro\b")
        if not PRO:
            self.assertNotRegex(json.dumps(OWN, ensure_ascii=False), r"\bPro\b")

    def test_checker_finds_missing_element(self):
        self.assertEqual(hc.selector_missing("#a .b[data-x=c]", '<i id="a" class="q b" data-x="c">'), [])
        self.assertEqual(hc.selector_missing("#a .b[data-x=c]", '<i id="z">'), ["[data-x=c]", "#a", ".b"])

    def test_button_and_script_are_on_the_page(self):
        self.assertIn('id="helpBtn"', HTML)
        self.assertLess(HTML.index('src="/static/i18n.js"'), HTML.index('src="/static/help.js"'))

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_button_hint_is_translated(self):
        self.assertEqual(translate(["Help and lessons"]), ["Справка и уроки"])


@unittest.skipUnless(shutil.which("node"), "node not installed")
class Logic(unittest.TestCase):
    def run_js(self, expr):
        code = (ROOT / "static" / "help.js").read_text("utf-8") + f"\nprocess.stdout.write(JSON.stringify({expr}));"
        r = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr[-400:])
        return json.loads(r.stdout)

    NEWS = '[{id:"a",version:"1.9.0"},{id:"b",version:"1.10.0"},{id:"c",version:"1.8.0"},{id:"d",version:"2.0.0"},{id:"e",version:"1.7.0"},{id:"f",version:"1.6.0"}]'

    def ids(self, cur, known):
        return self.run_js(f"Guide.pickNews({self.NEWS}, {json.dumps(cur)}, {json.dumps(known)}).map(n => n.id)")

    def test_news_after_update(self):
        self.assertEqual(self.ids("1.10.0", "1.9.0"), ["b"])
        self.assertEqual(self.ids("1.10.0", "1.7.0"), ["b", "a", "c"])        # пропущенные версии вместе, новые выше
        self.assertEqual(self.ids("1.10.1", "1.10.0"), [])                    # только исправления — окна нет
        self.assertEqual(self.ids("1.10.0", "1.10.0"), [])

    def test_news_for_someone_from_an_old_version(self):
        self.assertEqual(self.ids("2.0.0", None), ["d", "b", "a", "c"])
        self.assertEqual(len(self.run_js('Guide.pickNews([...Array(9)].map((_, i) => ({id:i, version:"1."+i+".0"})), "2.0.0", "0.1.0")')), 6)

    def test_running_from_source_counts_as_the_coming_version(self):
        self.assertEqual(self.run_js(f'[Guide.currentOf("1.8.0", false, {self.NEWS}), Guide.currentOf("1.8.0", true, {self.NEWS})]'), ["2.0.0", "1.8.0"])

    def test_search_in_both_languages_title_first(self):
        topics = json.dumps(COMMON["topics"])
        for q, want in (("камелот", "key-camelot"), ("Camelot", "key-camelot"), ("история", "history")):
            self.assertEqual(self.run_js(f"Guide.search({topics}, {json.dumps(q)}).map(t => t.id)")[0], want)
        self.assertEqual(self.run_js(f'Guide.search({topics}, "zzzz")'), [])


if __name__ == "__main__":
    unittest.main()

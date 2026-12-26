"""Тексты справки: формат и совпадение с интерфейсом. Одинаковый файл в бесплатной и Pro."""
import json
import re
import unittest
from pathlib import Path

from tests import help_check as hc

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "static" / "index.html").read_text("utf-8")
PRO = bool(re.search(r'^EDITION = "pro"', (ROOT / "app.py").read_text("utf-8"), re.M))
FILES = ["help-common.json", "help-pro.json" if PRO else "help-free.json"]

COMMON = """install connect projects-grid projects-transfer projects-all projects-copy projects-groups projects-color
key-edit key-camelot listen-demo listen-monitor tracks clips-edit clips-midi clips-loops drumgen samples-exchange
samples-organize presets-exchange history schwung app-help app-language-theme app-update app-report safety trouble""".split()
OWN_FREE = ["sample-edit-simple"]
OWN_PRO = """pro-key presetgen presetgen-experiment presetgen-sources sample-editor slice clip-sample live-kits
midi-editor midi-drop key-shift""".split()

T = {"en": "Text", "ru": "Текст"}
GOOD = {"id": "swing", "section": "drumgen", "since": "1.0.0", "title": T, "what": T, "steps": [T], "notes": [T],
        "params": [{"label": T, "what": T, "values": T, "control": "genSwing", "min": 50, "max": 75}]}
PAGE = '<input type="range" id="genSwing" min="50" max="75" value="${g.swing}">'


class Checker(unittest.TestCase):
    def one(self, change, n=1):
        t = json.loads(json.dumps(GOOD))
        change(t)
        got = hc.problems([t], PAGE)
        self.assertEqual(len(got), n, got)
        return got[0]

    def test_good_topic(self):
        self.assertEqual(hc.problems([GOOD], PAGE), [])

    def test_missing_and_empty_text(self):
        self.assertIn("swing", self.one(lambda t: t["what"].pop("ru")))
        self.assertIn("swing", self.one(lambda t: t["steps"][0].update(en=" ")))
        self.assertIn("no since", self.one(lambda t: t.pop("since")))

    def test_ids_and_section(self):
        self.assertIn("section", self.one(lambda t: t.update(section="other")))
        self.assertIn("bad id", self.one(lambda t: t.update(id="Bad Id")))
        self.assertEqual(hc.problems([GOOD, GOOD], PAGE), ["swing: duplicate id"])

    def test_controls_match_page(self):
        self.assertIn("nope", self.one(lambda t: t["params"][0].update(control="nope")))
        self.assertIn("max is 75", self.one(lambda t: t["params"][0].update(max=80)))

    def test_control_made_in_script(self):
        t = json.loads(json.dumps(GOOD))
        t["params"][0] = {"label": T, "what": T, "control": "pgFx"}
        self.assertEqual(hc.problems([t], '${slider("pgFx","Clean")}'), [])

    def test_html_in_text(self):
        self.assertIn("HTML", self.one(lambda t: t["title"].update(en="<b>x</b>")))


class RealFiles(unittest.TestCase):
    def test_files_are_valid(self):
        topics = [t for f in FILES for t in hc.load(ROOT / "static" / f)]
        self.assertEqual(hc.problems(topics, HTML), [])

    def test_topics(self):
        common = [t["id"] for t in hc.load(ROOT / "static" / FILES[0])]
        own = [t["id"] for t in hc.load(ROOT / "static" / FILES[1])]
        self.assertEqual(sorted(common), sorted(COMMON))
        self.assertEqual(sorted(own), sorted(OWN_PRO if PRO else OWN_FREE))

    def ranges(self, tid):
        t = next(t for f in FILES for t in hc.load(ROOT / "static" / f) if t["id"] == tid)
        return {p["control"]: (p.get("min"), p.get("max")) for p in t["params"] if "control" in p}

    def test_drum_generator_ranges(self):
        r = self.ranges("drumgen")
        self.assertLessEqual({"genMut": (0, 100), "genSwing": (50, 75), "genDeja": (0, 100), "genGhost": (0, 100),
                              "genEuclid": (0, 100)}.items(), r.items())
        self.assertLessEqual({"genBars", "genHalf"}, set(r))

    @unittest.skipUnless(PRO, "Pro only")
    def test_pro_ranges(self):
        self.assertEqual(self.ranges("midi-editor")["peBars"], (1, 64))
        self.assertEqual(self.ranges("sample-editor")["seBpm"], (40, 300))
        self.assertLessEqual({"seHp", "seLp"}, set(self.ranges("sample-editor")))
        self.assertEqual(self.ranges("slice")["seSens"], (5, 99))
        self.assertEqual(self.ranges("presetgen")["pgCount"], (1, 50))

    def test_editions_are_apart(self):
        self.assertFalse((ROOT / "static" / ("help-free.json" if PRO else "help-pro.json")).exists())


if __name__ == "__main__":
    unittest.main()

"""Сборка 74: «All to computer →» (pullPlan и pullAll гоняются через Node) и строки списка без сжатия."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from tests.test_i18n import CYR, translate

HTML = (Path(__file__).resolve().parent.parent / "static" / "index.html").read_text(encoding="utf-8")


def fn_source(name):
    return re.search(r"^(?:async )?function " + name + r"\(.*?^}", HTML, re.M | re.S).group(0)


HARNESS = """
const sc = JSON.parse(require("fs").readFileSync(0, "utf8")), calls = [], asks = [], groups = [];
const S = {move:{state:"ok", sets:sc.sets}, lib:{items:sc.lib, chosen:true, missing:""}, jobs:{}, audioFormat:"wav", bulk:null, mvMulti:sc.ids || []};
const box = {checked: !!sc.audio}, $ = () => box, window = {}; let last = "";
const status = m => { last = m; }, fail = () => {}, render = () => {}, loadLib = async () => { if(sc.diskGone && calls.length) S.lib.missing = "gone"; };
const chooseLibFirst = async () => false, api = async () => ({});
const ask = async (m, o) => { asks.push(m); return asks.length === 1 ? sc.answer : true; };
const pullJob = async (id, audio, group, mode) => {
  calls.push([id, audio, mode]); groups.push(group ?? null);
  if(sc.stopAfter === calls.length) S.bulk.stop = true;
  const e = (sc.errors || {})[id]; if(e === "auth") throw Object.assign(new Error("auth"), {auth:true}); if(e) throw new Error(e);
  return {audioError: (sc.audioErrors || {})[id]};
};
%s
pullAll(sc.ids, sc.group).then(() => console.log(JSON.stringify({calls, asks, last, groups, left:S.mvMulti, bulk:S.bulk})));
"""
SETS = [{"id": "c", "name": "C", "slot": 2}, {"id": "a", "name": "A", "slot": 0}, {"id": "b", "name": "B", "slot": 1}]


@unittest.skipUnless(shutil.which("node"), "node not installed")
class PullAll(unittest.TestCase):
    def go(self, **sc):
        sc = {"sets": SETS, "lib": [], "answer": True, **sc}
        r = subprocess.run(["node", "-e", HARNESS % "\n".join(map(fn_source, ("pullPlan", "pullAll")))],
                           input=json.dumps(sc), capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_all_in_pad_order_without_audio(self):
        r = self.go()
        self.assertEqual(r["calls"], [["a", False, None], ["b", False, None], ["c", False, None]])
        self.assertEqual(r["last"], "Copied to the computer: 3 of 3")
        self.assertIsNone(r["bulk"])

    def test_audio_checkbox(self):
        self.assertTrue(all(c[1] for c in self.go(audio=True)["calls"]))

    def test_cancel_copies_nothing(self):
        self.assertEqual(self.go(answer=False)["calls"], [])
        self.assertEqual(self.go(answer=None, lib=[{"id": "A", "name": "A", "sourceId": "a"}])["calls"], [])

    def test_only_new_or_update_all(self):
        lib = [{"id": "A", "name": "A", "sourceId": "a"}]
        self.assertEqual([c[0] for c in self.go(lib=lib)["calls"]], ["b", "c"])
        self.assertEqual([[c[0], c[2]] for c in self.go(lib=lib, answer=False)["calls"]],
                         [["a", "replace"], ["b", None], ["c", None]])

    def test_everything_already_there(self):
        lib = [{"id": x["name"], "name": x["name"], "sourceId": x["id"]} for x in SETS]
        self.assertEqual({c[2] for c in self.go(lib=lib)["calls"]}, {"replace"})
        self.assertEqual(self.go(lib=lib, answer=False)["calls"], [])

    def test_same_name_other_project_is_copied_not_replaced(self):
        r = self.go(lib=[{"id": "A", "name": "A", "sourceId": "other"}])
        self.assertEqual(r["calls"][0], ["a", False, None])

    def test_one_error_does_not_stop_the_rest(self):
        r = self.go(errors={"a": "Boom"}, audioErrors={"b": "No export"})
        self.assertEqual(len(r["calls"]), 3)
        self.assertIn("Copied to the computer: 2 of 3", r["asks"][-1])
        self.assertIn("“A” — Boom", r["asks"][-1])
        self.assertIn("“B” — No export", r["asks"][-1])

    def test_lost_connection_code_or_disk_stops(self):
        gone = "Move is unreachable. Check that it is on and on the same network."
        self.assertEqual(len(self.go(errors={"a": gone})["calls"]), 1)
        self.assertEqual(len(self.go(errors={"a": "auth"})["calls"]), 1)
        self.assertEqual(len(self.go(diskGone=True)["calls"]), 1)

    def test_stop_keeps_what_is_copied(self):
        r = self.go(stopAfter=2)
        self.assertEqual(len(r["calls"]), 2)
        self.assertEqual(r["last"], "Stopped. Copied to the computer: 2 of 3")

    def test_only_selected(self):
        r = self.go(ids=["c", "a"], group="Live")
        self.assertEqual([c[0] for c in r["calls"]], ["a", "c"])
        self.assertEqual(r["groups"], ["Live", "Live"])
        self.assertIn("Copy the selected projects", r["asks"][0])
        self.assertEqual(r["left"], [])                                   # всё перенесено — выделение снято
        self.assertEqual(self.go(ids=["c", "a"], errors={"a": "Boom"})["left"], ["c", "a"])
        self.assertEqual(self.go(ids=["gone"])["asks"], [])

    def test_selected_already_there(self):
        r = self.go(ids=["a"], lib=[{"id": "A", "name": "A", "sourceId": "a"}])
        self.assertIn("The selected projects are already on the computer", r["asks"][0])
        self.assertEqual(r["calls"], [["a", False, "replace"]])

    def test_russian(self):
        got = translate([
            "Copy all projects to the computer?\n\nProjects on Move: 24. Nothing on Move changes.",
            "Copy projects to the computer?\n\nAlready on the computer: 7 of 24. “Update all” replaces them with the copies from Move; the replaced versions are saved to History.",
            "All projects are already on the computer\n\nReplace them with the copies from Move? The replaced versions are saved to History.",
            "Only new (17)", "Update all", "with audio (slow: Move exports projects one by one)",
            "Copying to the computer: 7 of 24 · My Song", "Copied to the computer: 3 of 3", "Stopped. Copied to the computer: 2 of 3",
            "Not copied:\n“A” — x", "Saved without audio:\n“B” — y", "To computer → (3)",
            "Copy all projects from Move to the computer. To copy only some, Cmd-click them first (Ctrl on Windows)",
            "Copy the selected projects to the computer?\n\nProjects selected: 3. Nothing on Move changes.",
            "The selected projects are already on the computer\n\nReplace them with the copies from Move? The replaced versions are saved to History.",
            "Projects are copied one by one in pad order. Cmd-click (Ctrl on Windows) to add or remove projects.",
            "Cmd-click (Ctrl on Windows) projects to choose several.", "To delete from Move, select one project"])
        self.assertEqual([g for g in got if not CYR.search(g) or re.search(r"\b(the|Copied|Copying|copies)\b", g)], [])
        self.assertIn("My Song", got[6])


class ListRows(unittest.TestCase):
    def test_rows_do_not_shrink(self):
        # без групп строки лежат прямо в сетке с заданной высотой и сжимались вместо прокрутки
        self.assertRegex(HTML, r"#libGrid\{[^}]*grid-auto-rows:max-content")


if __name__ == "__main__":
    unittest.main()

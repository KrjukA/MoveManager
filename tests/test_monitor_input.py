"""Сборка 76: «Default input» — вход, выбранный в системе, а не любимый микрофон Chrome (openInput гоняется через Node)."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "static" / "index.html").read_text(encoding="utf-8")

HARNESS = """
const sc = JSON.parse(require("fs").readFileSync(0, "utf8")), asked = [];
Object.defineProperty(globalThis, "navigator", {value: {mediaDevices: {getUserMedia: async ({audio}) => {
  const id = audio.deviceId ? audio.deviceId.exact : null; asked.push(id);
  if(sc.denied) throw Object.assign(new Error("denied"), {name:"NotAllowedError"});
  if(id && !sc.has.includes(id)) throw Object.assign(new Error("gone"), {name:"OverconstrainedError"});
  return id || "any";
}}}, configurable: true});
%s
openInput(sc.dev).then(got => console.log(JSON.stringify({got, asked})), e => console.log(JSON.stringify({error:e.name, asked})));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class OpenInput(unittest.TestCase):
    def go(self, dev, has=("default", "mic"), denied=False):
        src = re.search(r"^async function openInput\(.*?^}", HTML, re.M | re.S)
        self.assertIsNotNone(src, "openInput not found")
        r = subprocess.run(["node", "-e", HARNESS % src.group(0)], capture_output=True, text=True, timeout=20,
                           input=json.dumps({"dev": dev, "has": list(has), "denied": denied}))
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_default_asks_for_the_system_input(self):
        self.assertEqual(self.go(""), {"got": "default", "asked": ["default"]})

    def test_chosen_input_is_used(self):
        self.assertEqual(self.go("mic")["got"], "mic")

    def test_unplugged_input_falls_back_to_the_system_one(self):
        self.assertEqual(self.go("gone")["asked"], ["gone", "default"])

    def test_browser_without_default_id_still_works(self):
        self.assertEqual(self.go("", has=()), {"got": "any", "asked": ["default", None]})

    def test_denied_access_is_not_asked_again(self):
        self.assertEqual(self.go("", denied=True), {"error": "NotAllowedError", "asked": ["default"]})

    def test_monitor_and_recording_both_use_it(self):
        self.assertEqual(HTML.count("await openInput(dev)"), 2)


if __name__ == "__main__":
    unittest.main()

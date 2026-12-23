"""Сборка 75: простой редактор сэмплов — обрезка, громкость, WAV, заголовки (через Node) и сохранение копии."""
import io
import json
import re
import shutil
import struct
import subprocess
import unittest
import wave
from html import unescape
from pathlib import Path
from urllib.parse import quote

import app
from tests.test_i18n import translate
from tests.test_routes_midi import RouteBase

HTML = (Path(__file__).resolve().parent.parent / "static" / "index.html").read_text("utf-8")


def fn_source(name):
    return re.search(r"^function " + name + r"\(.*?(?:^}|}$)", HTML, re.M | re.S).group(0) if name in ("edPeak", "edScale") \
        else re.search(r"^function " + name + r"\(.*?^}", HTML, re.M | re.S).group(0)


def wav(frames=100, rate=44100):
    f = io.BytesIO()
    with wave.open(f, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes(struct.pack(f"<{frames}h", *([1000] * frames)))
    return f.getvalue()


@unittest.skipUnless(shutil.which("node"), "node not installed")
class Sound(unittest.TestCase):
    def js(self, body):
        src = "\n".join(fn_source(f) for f in ("edHeader", "edAiff", "edTrim", "edPeak", "edScale", "edWav")) + "\n" + body
        r = subprocess.run(["node", "-e", src], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_trim_smooths_only_cut_edges(self):
        out = self.js("""const c = new Float32Array(1000).fill(1), t = (a, b) => { const o = edTrim([c], a, b, 10000)[0]; return [o.length, o[0], o[60], o[o.length-1]]; };
            console.log(JSON.stringify([t(100, 900), t(0, 900), t(100, 1000), t(500, 501), c[100]]))""")
        self.assertEqual(out, [[800, 0, 1, 0], [900, 1, 1, 0], [900, 0, 1, 1], [1, 1, None, 1], 1])

    def test_wav_round_trip(self):
        for bits in (16, 24):
            got = self.js(f"""const b = edWav([new Float32Array([0, 1, -1, 0.5, 2]), new Float32Array([0, 0, 0, 0, -0.25])], 48000, {bits});
                console.log(JSON.stringify([edHeader(b), Buffer.from(b).toString("hex")]))""")
            self.assertEqual(got[0], {"type": "wav", "channels": 2, "rate": 48000, "bits": bits})
            with wave.open(io.BytesIO(bytes.fromhex(got[1]))) as w:
                self.assertEqual((w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()), (2, bits // 8, 48000, 5))
                raw, b = w.readframes(5), bits // 8
            left = [int.from_bytes(raw[i * 2 * b:i * 2 * b + b], "little", signed=True) / (2 ** (bits - 1) - 1) for i in range(5)]
            for x, y in zip(left, (0, 1, -1, 0.5, 1)):
                self.assertAlmostEqual(x, y, places=4)

    def test_aiff(self):
        for bits, vals in ((16, (0, 16384, -32768)), (24, (0, 4194304, -8388608))):
            data = b"".join(v.to_bytes(bits // 8, "big", signed=True) for v in vals)
            comm = struct.pack(">hIh", 1, 3, bits) + struct.pack(">HQ", 16383 + 15, 44100 << 48)
            body = b"AIFF" + b"COMM" + struct.pack(">I", 18) + comm + b"SSND" + struct.pack(">I", 8 + len(data)) + bytes(8) + data
            hexd = (b"FORM" + struct.pack(">I", len(body)) + body).hex()
            h, ch = self.js(f"""const u = Uint8Array.from(Buffer.from("{hexd}", "hex")), h = edHeader(u.buffer); console.log(JSON.stringify([h, edAiff(u.buffer, h).map(c => [...c])]))""")
            self.assertEqual((h["rate"], h["bits"], ch), (44100, bits, [[0, 0.5, -1]]))

    def test_peak(self):
        self.assertEqual(self.js("console.log(JSON.stringify(edPeak(edScale([new Float32Array([0.25, -0.5])], 2))))"), 1)

    def test_translated(self):
        block = re.search(r'<section id="ed".*?</section>', HTML, re.S).group(0)
        texts = {unescape(x) for x in re.findall(r'(?:title|aria-label)="([^"]+)"', block) + re.findall(r">([A-Za-z][^<]+)<", block)}
        same = [t for t, r in zip(sorted(texts), translate(sorted(texts))) if t == r]
        self.assertEqual(same, [])


class Save(RouteBase):
    def setUp(self):
        super().setUp()
        self._own = {k: getattr(app, k) for k in ("_roots", "lib_tree", "userlib_upload")}
        app._roots = lambda: [str(self.tmp)]
        app.lib_tree = lambda mode: {"folders": [], "files": [{"rel": "Samples/A/Kick (edit).wav"}, {"rel": "Samples/B/x.wav"}]}
        self.up = []
        app.userlib_upload = lambda mode, folder, name, data: self.up.append((mode, folder, name)) or f"{folder}/{name}"
        self.pc = self.tmp / "звук"
        self.pc.mkdir()

    def tearDown(self):
        for k, v in self._own.items():
            setattr(app, k, v)
        super().tearDown()

    def save(self, side, folder, name, data=None):
        st, _, b = self.req("POST", f"/api/fs/sample-copy?side={side}&dir={quote(str(folder))}&name={quote(name)}", wav() if data is None else data)
        return st, json.loads(b)

    def test_computer(self):
        (self.pc / "Kick.aif").write_bytes(b"orig")
        for want in ("Kick (edit).wav", "Kick (edit 2).wav"):
            st, d = self.save("pc", self.pc, "Kick.aif")
            self.assertEqual((st, Path(d["path"]).name), (200, want))
        self.assertEqual(self.save("pc", self.pc, "Kick (edit 2).wav")[1]["path"].rsplit("/", 1)[1], "Kick (edit 3).wav")
        self.assertEqual(sorted(x.name for x in self.pc.iterdir()), ["Kick (edit 2).wav", "Kick (edit 3).wav", "Kick (edit).wav", "Kick.aif"])
        self.assertEqual((self.pc / "Kick.aif").read_bytes(), b"orig")
        self.assertEqual((self.pc / "Kick (edit).wav").read_bytes(), wav())

    def test_move(self):
        self.assertEqual(self.save("move", "Samples/A", "Kick.wav"), (200, {"path": "Samples/A/Kick (edit 2).wav"}))
        self.assertEqual(self.up, [("samples", "Samples/A", "Kick (edit 2).wav")])
        app.ssh_enabled = lambda: False
        self.assertEqual(self.save("move", "Samples/A", "Kick.wav")[0], 400)

    def test_refused(self):
        self.assertEqual(self.save("pc", self.pc, "a.wav", b"junk")[0], 400)
        self.assertEqual(self.save("pc", "/etc", "a.wav")[0], 400)
        self.assertEqual(self.save("pc", self.pc, "../a.wav")[0], 400)
        self.assertEqual(self.save("move", "Samples/../..", "a.wav")[0], 400)
        self.assertEqual((list(self.pc.iterdir()), self.up), ([], []))


if __name__ == "__main__":
    unittest.main()

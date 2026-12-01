"""Pro: маршруты /api/pro и установка Pro-приложения. Сеть не трогаем: license и get подменены."""
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import app
import license
import updater
from tests.test_routes_midi import RouteBase


def pro_release(names=("windows",)):
    tag = "v1.8"
    return {"tag_name": tag, "html_url": "https://example.invalid/r", "body": "",
            "assets": [{"name": f"KRJUK-Move-Manager-Pro-1.8-{n}.zip", "size": 0,
                        "browser_download_url": f"https://example.invalid/{n}.zip"} for n in names]}


class Routes(RouteBase):
    def post(self, path, body=None):
        return self.req("POST", path, json.dumps(body or {}).encode())

    def test_info_not_for_sale_while_constants_empty(self):
        with mock.patch.object(license, "ORG_ID", ""), mock.patch.object(license, "BENEFIT_ID", ""), \
                mock.patch.object(license, "BUY_URL", ""):
            st, _, b = self.req("GET", "/api/pro")
        d = json.loads(b)
        self.assertEqual(st, 200)
        self.assertEqual((d["edition"], d["forSale"], d["buyUrl"]), ("free", False, ""))
        self.assertEqual((d["licensed"], d["keyTail"]), (False, None))

    def test_info_for_sale(self):
        with mock.patch.object(license, "ORG_ID", "o"), mock.patch.object(license, "BENEFIT_ID", "b"), \
                mock.patch.object(license, "BUY_URL", "https://buy.invalid"), \
                mock.patch.object(license, "GRACE_DAYS", 9):
            d = json.loads(self.req("GET", "/api/pro")[2])
        self.assertTrue(d["forSale"])
        self.assertEqual(d["graceDays"], 9)
        self.assertIs(d["needsCheck"], False)
        self.assertEqual(d["buyUrl"], "https://buy.invalid")

    def test_info_passes_needs_check(self):
        st = {"licensed": False, "revoked": False, "needsCheck": True, "keyTail": "…abcd", "checkedAt": 1}
        with mock.patch.object(license, "status", return_value=st):
            d = json.loads(self.req("GET", "/api/pro")[2])
        self.assertTrue(d["needsCheck"])
        self.assertEqual(d["graceDays"], license.GRACE_DAYS)

    def test_pro_same_key_after_grace_validates_before_activating(self):
        with mock.patch.object(app, "EDITION", "pro"), mock.patch.object(license, "stored_key", return_value="K1"), \
                mock.patch.object(license, "status", return_value={"licensed": False}), \
                mock.patch.object(license, "validate", return_value="valid"), \
                mock.patch.object(license, "activate", side_effect=AssertionError("no new activation")):
            st, _, b = self.post("/api/pro/activate", {"key": "K1"})
        self.assertEqual((st, json.loads(b)), (200, {"ok": True}))

    def test_pro_recheck_only_in_pro_and_throttled(self):
        with mock.patch.object(license, "stored_key", return_value="K"), \
                mock.patch.object(license, "validate", return_value="valid") as v:
            self.assertFalse(app.pro_recheck(sync=True, now=1e9))          # free — не спрашиваем
            with mock.patch.object(app, "EDITION", "pro"):
                app._RECHECK.update(at=0.0, busy=False)
                self.assertTrue(app.pro_recheck(sync=True, now=1e9))
                self.assertFalse(app.pro_recheck(sync=True, now=1e9 + 60))  # чаще раза в час — нет
                self.assertTrue(app.pro_recheck(sync=True, now=1e9 + 3700))
        self.assertEqual(v.call_count, 2)

    def test_activate_error_is_400_with_text(self):
        with mock.patch.object(license, "activate", side_effect=license.LicenseError("Pro is not on sale yet.")):
            st, _, b = self.post("/api/pro/activate", {"key": "x"})
        self.assertEqual(st, 400)
        self.assertEqual(json.loads(b)["message"], "Pro is not on sale yet.")

    def test_activate_in_free_edition_starts_install_job(self):
        started = []
        with mock.patch.object(license, "activate", return_value={"keyTail": "…abcd"}) as act, \
                mock.patch.object(app, "start_job", side_effect=lambda t, f: started.append((t, f)) or {"id": "j1"}):
            st, _, b = self.post("/api/pro/activate", {"key": "KEY-abcd"})
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(b), {"job": "j1"})
        self.assertEqual(started, [("pro", app.job_install_pro)])
        self.assertEqual(act.call_args[0][0], "KEY-abcd")
        self.assertEqual(act.call_args[0][1], app.DATA_DIR)

    def test_retry_with_same_stored_key_does_not_reactivate(self):
        started = []
        with mock.patch.object(license, "status", return_value={"licensed": True, "revoked": False, "needsCheck": False, "keyTail": "…abcd"}), \
                mock.patch.object(license, "stored_key", return_value="KEY-abcd"), \
                mock.patch.object(license, "activate", side_effect=AssertionError("no second activation")), \
                mock.patch.object(app, "start_job", side_effect=lambda t, f: started.append(t) or {"id": "j2"}):
            st, _, b = self.post("/api/pro/activate", {"key": " KEY-abcd "})
            self.assertEqual((st, json.loads(b)), (200, {"job": "j2"}))
        self.assertEqual(started, ["pro"])
        with mock.patch.object(license, "status", return_value={"licensed": True, "revoked": False, "needsCheck": False, "keyTail": "…abcd"}), \
                mock.patch.object(license, "stored_key", return_value="KEY-abcd"), \
                mock.patch.object(license, "activate", return_value={}) as act, \
                mock.patch.object(app, "start_job", return_value={"id": "j3"}):
            self.post("/api/pro/activate", {"key": "OTHER"})
        act.assert_called_once()

    def test_update_install_refused_while_pro_job_runs(self):
        with mock.patch.object(app, "running_jobs", return_value=["pro"]), \
                mock.patch.object(app, "start_job", side_effect=AssertionError("no job")):
            st, _, b = self.post("/api/update/install")
        self.assertEqual(st, 400)
        self.assertEqual(json.loads(b)["message"], "Another update is already running")

    def test_activate_in_pro_edition_just_activates(self):
        with mock.patch.object(app, "EDITION", "pro"), mock.patch.object(license, "activate", return_value={}), \
                mock.patch.object(app, "start_job", side_effect=AssertionError("no job")):
            st, _, b = self.post("/api/pro/activate", {"key": "k"})
        self.assertEqual((st, json.loads(b)), (200, {"ok": True}))

    def test_deactivate(self):
        with mock.patch.object(license, "deactivate") as d:
            st, _, b = self.post("/api/pro/deactivate")
        self.assertEqual((st, json.loads(b)), (200, {"ok": True}))
        d.assert_called_once()
        with mock.patch.object(license, "deactivate", side_effect=license.LicenseError("No connection to the license server. Check your internet and try again.")):
            self.assertEqual(self.post("/api/pro/deactivate")[0], 400)


class InstallPro(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self._cache = app.CACHE_DIR
        app.CACHE_DIR = self.t / "cache"
        zp = self.t / "u.zip"
        with zipfile.ZipFile(zp, "w") as z:
            z.writestr("KRJUK Move Manager Pro.exe", b"MZ pro")
        self.data = zp.read_bytes()

    def tearDown(self):
        app.CACHE_DIR = self._cache
        import shutil
        shutil.rmtree(self.t, ignore_errors=True)

    def get(self, rel=None):
        rel = rel or pro_release()
        def get(url, **kw):
            if "api.github.com" in url:
                self.api_url = url
                return mock.Mock(status_code=200, json=mock.Mock(return_value=rel))
            return mock.Mock(status_code=200, headers={"content-length": str(len(self.data))},
                             iter_content=lambda n: iter([self.data]))
        return get

    def run_job(self, exe, get=None, target_patch=None):
        with mock.patch.object(app.sys, "platform", "win32"), mock.patch.object(app, "FROZEN", True), \
                mock.patch.object(app.sys, "executable", str(exe)), \
                mock.patch.object(updater, "launch_script") as launch, mock.patch.object(app, "_exit_soon") as ex, \
                mock.patch.object(app, "save_config"):
            res = app.job_install_pro(lambda *a, **k: None, get=get or self.get())
        return res, launch, ex

    def test_dest_is_old_parent_plus_archive_name(self):
        exe = self.t / "Apps/KRJUK Move Manager.exe"; exe.parent.mkdir(); exe.write_bytes(b"MZ old")
        res, launch, ex = self.run_job(exe)
        self.assertTrue(res["installed"])
        self.assertIn(f"/{updater.PRO_REPO}/", self.api_url)
        text = Path(launch.call_args[0][0]).read_text()
        self.assertIn(str(exe.parent / "KRJUK Move Manager Pro.exe"), text)
        ex.assert_called_once()

    def test_install_pro_cannot_replace_goes_to_downloads(self):
        home = self.t / "home"; home.mkdir()
        with mock.patch.object(app.Path, "home", return_value=home), mock.patch.object(app, "reveal") as rev, \
                mock.patch.object(updater, "install_target", return_value=None):
            res, launch, ex = self.run_job(self.t / "src/app.py")
        self.assertFalse(res["installed"])
        self.assertTrue((home / "Downloads/KRJUK Move Manager Pro.exe").exists())
        launch.assert_not_called(); ex.assert_not_called(); rev.assert_called_once()

    def test_no_release_for_this_computer(self):
        exe = self.t / "Apps/M.exe"; exe.parent.mkdir(); exe.write_bytes(b"x")
        with self.assertRaises(app.AppError):
            self.run_job(exe, get=self.get(pro_release(names=("mac-intel",))))


if __name__ == "__main__":
    unittest.main()

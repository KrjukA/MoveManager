"""Лицензия Pro (Polar): без сети, магазин подменён фальшивым post."""
import json
import socket
import tempfile
import time
import unittest
from pathlib import Path

from unittest import mock

import requests

import license as lic


class Resp:
    def __init__(self, code=200, data=None):
        self.status_code = code
        self._data = data if data is not None else {}

    def json(self):
        return self._data


class FakePost:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, url, json=None, timeout=None):
        self.calls.append((url, json, timeout))
        r = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(r, Exception):
            raise r
        return r


def granted(benefit="B1", status="granted", act="ACT1"):
    return Resp(200, {"id": act, "license_key": {"benefit_id": benefit, "status": status}})


def validated(status="granted"):
    return Resp(200, {"status": status, "benefit_id": "B1"})


class LicenseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self._old = (lic.ORG_ID, lic.BENEFIT_ID, lic.BUY_URL)
        lic.ORG_ID, lic.BENEFIT_ID, lic.BUY_URL = "ORG1", "B1", "https://buy.invalid"

    def tearDown(self):
        lic.ORG_ID, lic.BENEFIT_ID, lic.BUY_URL = self._old
        self.tmp.cleanup()

    def stored(self):
        return json.loads((self.dir / "license.json").read_text("utf-8"))

    def put(self, status="granted", checked=None):
        (self.dir / "license.json").write_text(json.dumps(
            {"key": "KEY-ABCD", "activationId": "ACT1", "benefitId": "B1",
             "status": status, "checkedAt": int(time.time()) if checked is None else checked}), "utf-8")

    def test_activate_saves_license(self):
        post = FakePost(granted())
        with mock.patch.object(socket, "gethostname", return_value="My-Mac.local"):
            out = lic.activate("  KEY-ABCD ", self.dir, post)
        self.assertEqual(out, {"keyTail": "…ABCD"})
        url, body, _ = post.calls[0]
        self.assertTrue(url.endswith("/v1/customer-portal/license-keys/activate"))
        self.assertEqual(body, {"key": "KEY-ABCD", "organization_id": "ORG1", "label": "My-Mac"})
        s = self.stored()
        self.assertEqual((s["key"], s["activationId"], s["benefitId"], s["status"]),
                         ("KEY-ABCD", "ACT1", "B1", "granted"))
        self.assertIn("checkedAt", s)
        self.assertEqual([p.name for p in self.dir.glob("*.tmp")], [])

    def test_activate_offline_saves_nothing(self):
        for exc in (requests.ConnectionError(), requests.Timeout()):
            with self.assertRaises(lic.LicenseError) as c:
                lic.activate("K", self.dir, FakePost(exc))
            self.assertIn("connection", str(c.exception).lower())
        self.assertFalse((self.dir / "license.json").exists())

    def test_wrong_key_message(self):
        with self.assertRaises(lic.LicenseError) as c:
            lic.activate("K", self.dir, FakePost(Resp(404)))
        self.assertIn("not valid", str(c.exception))
        self.assertFalse((self.dir / "license.json").exists())

    def test_limit_reached_message(self):
        with self.assertRaises(lic.LicenseError) as c:
            lic.activate("K", self.dir, FakePost(Resp(403)))
        self.assertIn("already used on 2 computers", str(c.exception))
        self.assertIn("release a computer in your Polar account", str(c.exception))
        self.assertFalse((self.dir / "license.json").exists())

    def test_foreign_benefit_refused(self):
        with self.assertRaises(lic.LicenseError):
            lic.activate("K", self.dir, FakePost(granted(benefit="OTHER")))
        self.assertFalse((self.dir / "license.json").exists())

    def _refused_releases_slot(self, reply, msg):
        post = FakePost(reply, Resp(200))
        with self.assertRaises(lic.LicenseError) as c:
            lic.activate("K", self.dir, post)
        self.assertIn(msg, str(c.exception))
        url, body, _ = post.calls[-1]
        self.assertTrue(url.endswith("/deactivate"))
        self.assertEqual((body["key"], body["organization_id"], body["activation_id"]),
                         ("K", "ORG1", "ACT9"))
        self.assertFalse((self.dir / "license.json").exists())

    def test_foreign_benefit_releases_slot(self):
        self._refused_releases_slot(granted(benefit="OTHER", act="ACT9"), "another product")

    def test_not_granted_releases_slot(self):
        self._refused_releases_slot(granted(status="revoked", act="ACT9"), "no longer active")

    def test_release_error_is_ignored(self):
        post = FakePost(granted(benefit="OTHER"), requests.ConnectionError())
        with self.assertRaises(lic.LicenseError) as c:
            lic.activate("K", self.dir, post)
        self.assertIn("another product", str(c.exception))

    def test_not_on_sale(self):
        lic.ORG_ID = ""
        post = FakePost(granted())
        with self.assertRaises(lic.LicenseError) as c:
            lic.activate("K", self.dir, post)
        self.assertIn("not on sale", str(c.exception))
        self.assertEqual(post.calls, [])
        lic.ORG_ID, lic.BENEFIT_ID = "ORG1", ""
        with self.assertRaises(lic.LicenseError):
            lic.activate("K", self.dir, post)

    def test_validate_granted(self):
        self.put(checked=1000)
        post = FakePost(validated())
        self.assertEqual(lic.validate(self.dir, post), "valid")
        _, body, _ = post.calls[0]
        self.assertEqual(body, {"key": "KEY-ABCD", "organization_id": "ORG1",
                                "activation_id": "ACT1", "benefit_id": "B1"})
        self.assertGreater(self.stored()["checkedAt"], 1000)

    def test_validate_revoked(self):
        for st in ("revoked", "disabled"):
            self.put()
            self.assertEqual(lic.validate(self.dir, FakePost(validated(st))), "revoked")
            self.assertEqual(self.stored()["status"], "revoked")
            self.assertEqual(lic.status(self.dir)["revoked"], True)
            self.assertEqual(lic.status(self.dir)["licensed"], False)

    def test_validate_foreign_benefit_revoked(self):
        self.put()
        r = Resp(200, {"status": "granted", "benefit_id": "OTHER"})
        self.assertEqual(lic.validate(self.dir, FakePost(r)), "revoked")
        self.assertEqual(self.stored()["status"], "revoked")

    def test_validate_server_errors_keep_status(self):
        for code in (400, 500):
            self.put(checked=1)
            self.assertEqual(lic.validate(self.dir, FakePost(Resp(code))), "offline")
            self.assertEqual(self.stored()["status"], "granted")
            self.assertEqual(self.stored()["checkedAt"], 1)

    def test_activate_server_error_or_garbage(self):
        class Bad(Resp):
            def json(self):
                raise ValueError("not json")
        for r in (Resp(500), Bad(200)):
            with self.assertRaises(lic.LicenseError):
                lic.activate("K", self.dir, FakePost(r))
            self.assertFalse((self.dir / "license.json").exists())

    def test_validate_404_is_revoked(self):
        self.put()
        self.assertEqual(lic.validate(self.dir, FakePost(Resp(404))), "revoked")
        self.assertEqual(self.stored()["status"], "revoked")

    def test_validate_offline_keeps_status(self):
        self.put(checked=1)
        self.assertEqual(lic.validate(self.dir, FakePost(requests.ConnectionError())), "offline")
        self.assertEqual(self.stored()["status"], "granted")
        self.assertEqual(self.stored()["checkedAt"], 1)

    def test_validate_none(self):
        post = FakePost(validated())
        self.assertEqual(lic.validate(self.dir, post), "none")
        self.assertEqual(post.calls, [])

    def test_status(self):
        self.assertEqual(lic.status(self.dir),
                         {"licensed": False, "revoked": False, "needsCheck": False,
                          "keyTail": None, "checkedAt": None})
        self.put(checked=5000)
        self.assertEqual(lic.status(self.dir, now=5000),
                         {"licensed": True, "revoked": False, "needsCheck": False,
                          "keyTail": "…ABCD", "checkedAt": 5000})
        self.put("revoked", checked=5000)
        st = lic.status(self.dir, now=5000)
        self.assertEqual((st["licensed"], st["revoked"], st["needsCheck"]), (False, True, False))

    def test_grace_period_boundaries(self):
        day = 86400
        self.put(checked=1_000_000)
        edge = 1_000_000 + lic.GRACE_DAYS * day
        self.assertTrue(lic.status(self.dir, now=edge)["licensed"])
        st = lic.status(self.dir, now=edge + 1)
        self.assertEqual((st["licensed"], st["needsCheck"], st["revoked"]), (False, True, False))

    def test_future_checked_at_is_not_fresh(self):
        self.put(checked=1_000_000 + 2 * 86400)
        self.assertTrue(lic.status(self.dir, now=1_000_000)["needsCheck"])
        self.put(checked=1_000_000 + 3600)                      # небольшой перевод часов — терпим
        self.assertTrue(lic.status(self.dir, now=1_000_000)["licensed"])

    def test_validate_after_grace_restores_license(self):
        self.put(checked=int(time.time()) - (lic.GRACE_DAYS + 1) * 86400)
        self.assertTrue(lic.status(self.dir)["needsCheck"])
        self.assertEqual(lic.validate(self.dir, FakePost(validated())), "valid")
        st = lic.status(self.dir)
        self.assertEqual((st["licensed"], st["needsCheck"]), (True, False))

    def test_offline_validate_does_not_extend_grace(self):
        old = int(time.time()) - (lic.GRACE_DAYS + 1) * 86400
        self.put(checked=old)
        self.assertEqual(lic.validate(self.dir, FakePost(requests.ConnectionError())), "offline")
        self.assertEqual(self.stored()["checkedAt"], old)
        self.assertTrue(lic.status(self.dir)["needsCheck"])

    def test_label_is_computer_name(self):
        for host, want in (("Alex-MBP.local", "Alex-MBP"), ("Desk", "Desk"), ("x" * 150, "x" * 100)):
            with mock.patch.object(socket, "gethostname", return_value=host):
                self.assertEqual(lic._label(self.dir), want)

    def test_label_falls_back_to_machine_id(self):
        for host in ("", ".local"):
            with mock.patch.object(socket, "gethostname", return_value=host):
                self.assertEqual(lic._label(self.dir), lic.machine_id(self.dir))

    def test_deactivate_removes_file(self):
        self.put()
        post = FakePost(Resp(204))
        lic.deactivate(self.dir, post)
        url, body, _ = post.calls[0]
        self.assertTrue(url.endswith("/license-keys/deactivate"))
        self.assertEqual(body, {"key": "KEY-ABCD", "organization_id": "ORG1",
                                "activation_id": "ACT1"})
        self.assertFalse((self.dir / "license.json").exists())

    def test_deactivate_offline_keeps_file(self):
        self.put()
        with self.assertRaises(lic.LicenseError):
            lic.deactivate(self.dir, FakePost(requests.ConnectionError()))
        self.assertTrue((self.dir / "license.json").exists())

    def test_validate_without_benefit_id_is_offline_and_untouched(self):
        self.put()
        lic.BENEFIT_ID = ""
        before = (self.dir / "license.json").read_text("utf-8")
        post = FakePost(validated("revoked"))
        self.assertEqual(lic.validate(self.dir, post), "offline")
        self.assertEqual(post.calls, [])
        self.assertEqual((self.dir / "license.json").read_text("utf-8"), before)

    def test_validate_does_not_overwrite_newer_activation(self):
        self.put()

        def post(url, json=None, timeout=None):
            # пока идёт запрос, человек активировал ключ заново
            (self.dir / "license.json").write_text(__import__("json").dumps(
                {"key": "KEY-ABCD", "activationId": "ACT2", "benefitId": "B1",
                 "status": "granted", "checkedAt": 5}), "utf-8")
            return Resp(404)
        self.assertEqual(lic.validate(self.dir, post), "revoked")
        st = self.stored()
        self.assertEqual((st["activationId"], st["status"], st["checkedAt"]), ("ACT2", "granted", 5))

    def test_stored_key(self):
        self.assertIsNone(lic.stored_key(self.dir))
        self.put()
        self.assertEqual(lic.stored_key(self.dir), "KEY-ABCD")

    def test_machine_id_stable(self):
        a = lic.machine_id(self.dir)
        self.assertEqual(a, lic.machine_id(self.dir))
        self.assertEqual(a, (self.dir / "machine-id").read_text("utf-8").strip())


if __name__ == "__main__":
    unittest.main()

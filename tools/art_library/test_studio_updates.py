"""Release fixtures only. Never install an external binary or contact an account."""
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import updates


def release(version="2.0.0", content=b"MZ-test-only"):
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,"w") as package:
        package.writestr(updates.LAUNCHER,content)
        package.writestr("../ignore.txt",b"never extract")
    data=stream.getvalue()
    item=updates.Release(version,len(data),"sha256:"+hashlib.sha256(data).hexdigest())
    asset=dict(name=updates.ASSET,state="uploaded",digest=item.digest,size=item.size,browser_download_url=item.url)
    return dict(tag_name="v"+version,draft=False,prerelease=False,assets=[asset]),data


class UpdateTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.exe=self.root/"Open Studio.exe"
        self.exe.write_bytes(b"old")
        self.profile=self.root/"settings"
        self.app=updates.Updater(self.exe,self.profile)
        fetch=patch("updates.fetch")
        self.fetch=fetch.start()
        self.addCleanup(fetch.stop)

    def test_only_newer_stable_release(self):
        for version in ["0.99.99",updates.VERSION,"2.0.0-beta"]:
            self.fetch.return_value=json.dumps(release(version)[0])
            self.assertIsNone(updates.latest())
        for flag in ("draft","prerelease"):
            self.fetch.return_value=json.dumps(dict(release()[0],**{flag:True}))
            self.assertIsNone(updates.latest())
        self.fetch.return_value=json.dumps(release("1.10.0")[0])
        self.assertEqual(updates.latest().version,"1.10.0")

    def test_skip_applies_to_one_release_and_manual_check_still_works(self):
        self.fetch.return_value=json.dumps(release()[0])
        self.assertEqual(self.app.request("startup","")["version"],"2.0.0")
        self.app.request("keep","2.0.0")
        reopened=updates.Updater(self.exe,self.profile)
        self.assertFalse(reopened.request("startup",""))
        self.assertTrue(reopened.request("check",""))
        self.fetch.return_value=json.dumps(release("2.0.1")[0])
        self.assertTrue(updates.Updater(self.exe,self.profile).request("startup",""))
        self.app.request("disable","")
        self.fetch.reset_mock()
        self.assertFalse(reopened.request("startup",""))
        self.fetch.assert_not_called()
        self.assertTrue(reopened.request("check",""))
        self.app.request("enable","")
        self.assertFalse(reopened.disabled.exists())

    def test_reject_changed_offer_bad_metadata_and_corrupt_bytes(self):
        meta,data=release()
        for change in (dict(browser_download_url="https://example.invalid/app.zip"),
                       dict(size=updates.LIMIT+1),dict(digest=None)):
            self.fetch.return_value=json.dumps(dict(meta,assets=[dict(meta["assets"][0],**change)]))
            with self.assertRaises(ValueError):
                self.app.request("check","")
        self.fetch.side_effect=[json.dumps(meta),b"?" + data[1:]]
        self.app.request("check","")
        with self.assertRaisesRegex(ValueError,"changed"):
            self.app.request("install","2.0.1")
        with patch("updates.launch") as launch, self.assertRaisesRegex(ValueError,"verification"):
            self.app.request("install","2.0.0")
        launch.assert_not_called()
        self.assertEqual(self.exe.read_bytes(),b"old")

    def test_launcher_probe_and_restart_rollback(self):
        meta,data=release()
        self.fetch.side_effect=[json.dumps(meta),data,data]
        self.app.request("check","")
        with patch("updates.launch") as launch:
            launch.return_value.wait.return_value=1
            with self.assertRaisesRegex(ValueError,"could not start"):
                self.app.request("install","2.0.0")
            self.assertEqual(self.exe.read_bytes(),b"old")
            launch.return_value.wait.return_value=0
            self.app.request("install","2.0.0")
            self.assertEqual(self.exe.read_bytes(),b"MZ-test-only")
            self.assertEqual(self.app.previous.read_bytes(),b"old")
            self.assertFalse((self.root/"ignore.txt").exists())
            launch.return_value.poll.return_value=1
            updates.restart(self.exe,self.app.previous,[],0,"unused","2.0.0")
            self.assertEqual(self.exe.read_bytes(),b"old")

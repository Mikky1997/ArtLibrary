"""Release fixtures only. Never install an external binary or contact an account."""
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import updates
import transfers


def release(version="2.0.0", content=b"MZ-test-only"):
    data=content
    item=updates.Release(version,len(data),"sha256:"+hashlib.sha256(data).hexdigest())
    asset=dict(name=updates.ASSET_NAME,state="uploaded",digest=item.digest,size=item.size,browser_download_url=item.url)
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
        self.real_fetch=updates.fetch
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

    def test_stable_launcher_ignores_legacy_copy_and_requires_exact_tag(self):
        meta,_=release()
        main,=meta["assets"]
        url="https://github.com/Mikky1997/ArtLibrary/releases/download/v2.0.0/ArtLibrary.exe"
        self.assertEqual((main["name"],main["browser_download_url"]),("ArtLibrary.exe",url))
        legacy=dict(main,name="ArtLibrary-2.0.0.exe",browser_download_url=url.replace(".exe","-2.0.0.exe"))
        self.fetch.return_value=json.dumps(dict(meta,assets=[legacy,main]))
        self.assertEqual(updates.latest().url,url)
        for assets in ([legacy],[main,main],[dict(main,browser_download_url=url.replace("v2.0.0","v1.0.0"))]):
            self.fetch.return_value=json.dumps(dict(meta,assets=assets))
            with self.assertRaisesRegex(ValueError,"verifiable"):
                updates.latest()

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
        for change in (dict(browser_download_url="https://example.invalid/app.exe"),
                       dict(size=updates.LIMIT+1),dict(digest=None)):
            self.fetch.return_value=json.dumps(dict(meta,assets=[dict(meta["assets"][0],**change)]))
            with self.assertRaises(ValueError):
                self.app.request("check","")
        self.fetch.side_effect=[json.dumps(meta),b"?" + data[1:]]
        self.app.request("check","")
        with self.assertRaisesRegex(ValueError,"changed"):
            self.app.request("install","2.0.1")
        with patch("updates.launch") as launch, self.assertRaisesRegex(ValueError,"verification"):
            self.app.request("download","2.0.0")
        launch.assert_not_called()
        self.assertEqual(self.exe.read_bytes(),b"old")

    def test_launcher_probe_and_restart_rollback(self):
        meta,data=release()
        self.fetch.side_effect=[json.dumps(meta),data,data]
        self.app.request("check","")
        with self.assertRaisesRegex(ValueError,"Download and verify"):
            self.app.request("install","2.0.0")
        self.app.request("download","2.0.0")
        self.assertEqual(self.exe.read_bytes(),b"old")
        with patch("updates.launch") as launch:
            launch.return_value.wait.return_value=1
            with self.assertRaisesRegex(ValueError,"could not start"):
                self.app.request("install","2.0.0")
            self.assertEqual(self.exe.read_bytes(),b"old")
            launch.return_value.wait.return_value=0
            self.app.request("install","2.0.0")
            self.assertEqual(self.exe.read_bytes(),b"MZ-test-only")
            self.assertEqual(self.app.previous.read_bytes(),b"old")
            self.assertEqual(self.exe.read_bytes(),b"MZ-test-only")
            launch.return_value.poll.return_value=1
            updates.restart(self.exe,self.app.previous,[],0,"unused","2.0.0")
            self.assertEqual(self.exe.read_bytes(),b"old")

    def test_stream_reports_bytes_stops_on_cancel_and_bounds_size(self):
        payload=b"a"*(updates.CHUNK+321)
        jobs=transfers.Transfers()
        with jobs.track("a"*36):
            self.assertEqual(updates.read_body(io.BytesIO(payload),len(payload),float("inf")),payload)
            self.assertEqual(jobs.status("a"*36,True)["received"],len(payload))
            with self.assertRaisesRegex(ValueError,"cancelled"):
                updates.read_body(io.BytesIO(payload),len(payload),float("inf"))
        with self.assertRaisesRegex(ValueError,"size"):
            updates.read_body(io.BytesIO(payload),len(payload)-1,float("inf"))

    def test_trickle_times_out_then_retry_and_changed_release_discards_bytes(self):
        meta,data=release()
        self.fetch.side_effect=[json.dumps(meta),TimeoutError(),data,json.dumps(release("2.1.0")[0])]
        self.app.request("check","")
        with patch("updates.time.monotonic",side_effect=[1,2,3,6]):
            with self.assertRaises(TimeoutError):
                updates.read_body(io.BytesIO(b"a"*(updates.CHUNK+1)),updates.CHUNK+1,5)
        with self.assertRaisesRegex(ValueError,"timed out"):
            self.app.request("download","2.0.0")
        self.assertTrue(self.app.request("download","2.0.0")["ready"])
        self.assertFalse(self.app.request("check","")["ready"])
        with self.assertRaisesRegex(ValueError,"changed"):
            self.app.request("install","2.0.0")
        self.assertIsNone(self.app.prepared)
        self.assertEqual(self.exe.read_bytes(),b"old")

    def test_range_resume_retries_without_mixing_or_duplicating_bytes(self):
        meta,data=release()
        self.fetch.return_value=json.dumps(meta)
        self.app.request("check","")
        self.fetch.side_effect=self.real_fetch
        def response(status, *chunks, header=None):
            r=MagicMock(status=status)
            r.__enter__.return_value=r
            r.getheader.return_value=header
            r.read1.side_effect=chunks
            return r
        prefix=data[:3]
        resume=f"bytes 3-{len(data)-1}/{len(data)}"
        with patch("updates.http.client.HTTPSConnection") as https:
            conn=https.return_value
            conn.getresponse.side_effect=[
                response(200,prefix,TimeoutError()), TimeoutError(),TimeoutError(),
                response(206,data[3:],b"",header=resume)]
            with self.assertRaisesRegex(ValueError,"Retry to resume"):
                self.app.request("download","2.0.0")
            self.assertEqual(self.app.partial,prefix)
            self.assertIsNone(self.app.prepared)
            self.app.request("download","2.0.0")
            self.assertEqual(self.app.prepared,data)
            self.assertEqual(self.exe.read_bytes(),b"old")
            requests=conn.request.call_args_list
            self.assertEqual(len(requests),4)
            for call in requests[1:]:
                self.assertEqual(call.kwargs["headers"]["Range"],"bytes=3-")
            conn.getresponse.side_effect=[response(206,data,b"",header="bytes 0-7/8")]
            with self.assertRaisesRegex(ValueError,"range"):
                self.real_fetch(self.app.offer.url,len(data),1,bytearray(prefix))
            # A server that ignored Range returned the whole file.
            conn.getresponse.side_effect=[response(200,data,b"")]
            self.assertEqual(self.real_fetch(self.app.offer.url,len(data),1,bytearray(prefix)),data)

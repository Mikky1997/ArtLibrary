"""No real desktop, browser launches or user profile needed for launcher tests."""
from http.client import HTTPConnection
from pathlib import Path
import socket
import tempfile
import threading
import time
import unittest
from unittest.mock import call, patch

from lifetime import Pages, browser_slot, tray_command
import server


class LifetimeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.profile = self.root/"settings"

    def service(self):
        app = server.LocalServer(self.root, 0, profile=self.profile)
        app.pages = Pages()
        self.addCleanup(app.server_close)
        return app

    def test_last_tab_grace_reload_and_crash(self):
        tabs = Pages()
        a, b = "a"*32, "b"*32
        tabs.report(a, 1, "open", 0)
        tabs.report(b, 1, "open", 1)
        tabs.report(a, 2, "closed", 2)
        self.assertFalse(tabs.expired(20))
        tabs.report(b, 3, "closed", 20)
        tabs.report(b, 2, "busy", 21)
        self.assertFalse(tabs.busy())
        self.assertFalse(tabs.expired(34.99))
        self.assertTrue(tabs.expired(35))
        tabs.report(b, 4, "open", 35)
        self.assertFalse(tabs.expired(36))
        self.assertFalse(tabs.expired(185))
        self.assertTrue(tabs.expired(200))

    def test_tray_reopens_current_server_and_quits_even_when_busy(self):
        app = self.service()
        with patch("webbrowser.open") as launch:
            tray_command(app, "open")
            tray_command(app, "updates")
            self.assertEqual(launch.call_args_list, [call(app.url+"/"),call(app.url+"/#updates")])
        app.installing = True
        self.assertEqual(tray_command(app, "quit"), "updating")
        self.assertFalse(app.stopping)
        app.installing = False
        app.posts = app.requests = 1
        app.pages.report("a"*32, 1, "busy", time.monotonic())
        thread = threading.Thread(target=app.run,args=(1800,),daemon=True)
        thread.start()
        self.assertIsNone(tray_command(app, "quit"))
        thread.join(2)
        self.assertFalse(thread.is_alive())
        self.assertTrue(app.stopping)

    def test_close_requires_token_and_waits_for_active_requests(self):
        app = self.service()
        thread = threading.Thread(target=app.run,args=(60,),daemon=True)
        thread.start()
        self.addCleanup(thread.join,2)
        self.addCleanup(setattr, app, "stopping", True)
        conn = HTTPConnection(app.address,timeout=3)
        self.addCleanup(conn.close)
        path = "/api/page?state=closed&seq=2&name="+"a"*32
        conn.request("POST",path,headers={"Origin":app.url})
        self.assertEqual(conn.getresponse().status,403)
        self.assertIsNone(app.pages.deadline)
        with app.activity:
            app.requests += 1
        conn.request("POST",path,headers={"Origin":app.url,"X-Local-Token":app.token})
        self.assertEqual(conn.getresponse().status,200)
        self.assertIsNotNone(app.pages.deadline)
        with app.activity:
            app.pages.deadline = time.monotonic()
        thread.join(.7)
        self.assertTrue(thread.is_alive())
        with app.activity:
            app.requests -= 1
        thread.join(2)
        self.assertFalse(thread.is_alive())

    def test_update_download_allows_tray_open_and_quit(self):
        app=self.service()
        exe=self.root/"old.exe"
        exe.write_bytes(b"unchanged")
        app.updater=server.updates.Updater(exe,self.profile)
        app.updater.offer=server.updates.Release("2.0.0",3,"unused")
        started,finish=threading.Event(),threading.Event()
        def waiting(*args):
            started.set()
            finish.wait(5)
            raise TimeoutError()
        worker=threading.Thread(target=app.run,args=(1800,),daemon=True)
        worker.start()
        conn=HTTPConnection(app.address,timeout=5)
        self.addCleanup(conn.close)
        with patch("updates.download",side_effect=waiting),patch("webbrowser.open") as launch:
            try:
                conn.request("POST","/api/update?action=download&name=2.0.0",
                             headers={"Origin":app.url,"X-Local-Token":app.token})
                self.assertTrue(started.wait(2))
                self.assertFalse(app.installing)
                self.assertIsNone(tray_command(app,"open"))
                launch.assert_called_once_with(app.url+"/")
                self.assertIsNone(tray_command(app,"quit"))
                worker.join(2)
                self.assertFalse(worker.is_alive())
            finally:
                finish.set()
                app.stopping=True
            self.assertEqual(conn.getresponse().status,400)
        self.assertEqual(exe.read_bytes(),b"unchanged")

    def test_duplicate_launch_after_fallback_port_becomes_free(self):
        other = self.service()
        port = other.server_port
        worker = threading.Thread(target=other.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(other.shutdown)
        profile = self.root/"another-profile"
        args = ["server.py","--root",str(self.root),"--profile",str(profile),
                "--port",str(port),"--idle-seconds","4"]
        launched = threading.Event()
        with patch("sys.argv",args), patch("webbrowser.open",side_effect=lambda url: launched.set()) as launch:
            first = threading.Thread(target=server.main,daemon=True)
            first.start()
            try:
                self.assertTrue(launched.wait(3))
                url = launch.call_args.args[0]
                self.assertNotEqual(url, other.url+"/")
                other.shutdown()
                other.server_close()
                server.main()
                self.assertEqual(launch.call_args_list,[call(url),call(url)])
                self.assertEqual(len(list(profile.glob("*.lock"))),1)
            finally:
                first.join(6)
        self.assertFalse(first.is_alive())
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",port))

    def test_port_survives_relaunch_and_can_be_replaced(self):
        path = self.profile/"browser.lock"
        with browser_slot(path, None) as (publish, previous):
            self.assertIsNone(previous)
            publish(51234)
        with browser_slot(path, None) as (publish, previous):
            self.assertEqual(previous, 51234)
            publish(8767)
        with browser_slot(path, None) as (_, previous):
            self.assertEqual(previous, 8767)

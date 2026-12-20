"""Run the standalone EXE from a plain folder and a disposable project without touching the desktop."""
import json
import os
from contextlib import contextmanager
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from urllib.request import urlopen

from playwright.sync_api import sync_playwright,expect

from test_gallery import ROOT,EDGE,OUT
from test_team_browser import animated
from updates import VERSION, ASSET_NAME
from lifetime import Pages, tray_command
from server import LocalServer

APP=Path("Art Library")/ASSET_NAME


def copy_launcher(temp):
    (temp/APP.parent).mkdir()
    shutil.copyfile(os.environ.get("STUDIO_TEST_EXE",ROOT/".art-cache/gallery/release"/APP.name),temp/APP)


@contextmanager
def browser_service(root, profile, port):
    with LocalServer(root,port,profile=profile) as app:
        app.pages=Pages()
        worker=threading.Thread(target=app.run,args=(1800,),daemon=True)
        worker.start()
        try:
            yield app
        finally:
            tray_command(app,"quit")
            worker.join(2)
            assert not worker.is_alive()


def reconnect(temp,browser):
    profile=temp/"settings"
    profile.mkdir()
    art=temp/"art"
    art.mkdir()
    tabs={"tabs":{"local":{"path":str(art),"alias":"My art"}},"lastLocal":"local"}
    (profile/"tabs.json").write_text(json.dumps(tabs))
    page=browser.new_page(viewport={"width":960,"height":600})
    page.set_default_timeout(10000)
    stopped=page.locator("#stoppedDialog")
    try:
        with browser_service(temp,profile,0) as app:
            port=app.server_port
            page.goto(app.url)
            expect(page.locator(".libraryTab")).to_have_text("My art")
            page.locator("#connections").click()
            expect(page.locator("#actionDialog")).to_be_visible()
        expect(stopped).to_be_visible(timeout=10000)
        page.keyboard.press("Escape")
        expect(stopped).to_be_visible()
        page.screenshot(path=OUT/"stopped.png")
        with browser_service(temp,temp/"different",port) as other:
            with page.expect_response("**/api/session",timeout=6500):
                page.wait_for_timeout(100)
            expect(stopped).to_be_visible()
            assert not other.pages.sessions
        with browser_service(temp,profile,port) as reopened:
            page.wait_for_event("load",timeout=10000)
            expect(stopped).to_be_hidden()
            expect(page.locator(".libraryTab")).to_have_text("My art")
            page.locator("#connections").click()
            expect(page.locator("#actionDialog")).to_be_visible()
            assert reopened.pages.sessions
        print("Passed tray quit, stopped screen, profile isolation and automatic reconnection.")
    finally:
        page.close()


def standalone(temp, browser):
    release=ROOT/".art-cache/gallery/release"
    exe=temp/ASSET_NAME
    shutil.copyfile(os.environ.get("STUDIO_TEST_EXE",release/exe.name), exe)
    with socket.socket() as s:
        s.bind(("127.0.0.1",0))
        port=s.getsockname()[1]
    url=f"http://127.0.0.1:{port}"
    # Exercise the browser service after replacement without any visible UI.
    proc=subprocess.Popen([exe,"--root",temp,"--profile",temp/"settings","--no-open","--resume-browser","--no-tray",
                           "--no-updates","--port",str(port),"--idle-seconds","1800"],
                          creationflags=subprocess.CREATE_NO_WINDOW)
    context=browser.new_context()
    try:
        for _ in range(100):
            try:
                with urlopen(url+"/api/version",timeout=1) as response:
                    assert json.load(response)["version"]==VERSION
                break
            except OSError:
                time.sleep(.15)
        a,b=context.new_page(),context.new_page()
        for page in (a,b):
            page.goto(url)
            expect(page.locator("#welcome")).to_be_visible()
        a.close()
        time.sleep(16)
        assert proc.poll() is None
        b.reload()
        expect(b.locator("#welcome")).to_be_visible()
        b.close()
        start=time.monotonic()
        assert proc.wait(timeout=25)==0
        elapsed=time.monotonic()-start
        assert 14 <= elapsed < 25, elapsed
        exe.rename(temp/"unlocked.exe")
        print(f"Passed standalone EXE, two tabs, reload, last-tab shutdown in {elapsed:.1f}s and unlocked launcher.")
    finally:
        context.close()
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=8)


def tray_menu():
    host=ROOT/".art-cache/gallery/desktop/ArtLibraryWindow.exe"
    commands="labels\nopen\nupdates\nquit\n"
    result=subprocess.run([host,"--check-tray",VERSION],input=commands,text=True,capture_output=True,
                          creationflags=subprocess.CREATE_NO_WINDOW,timeout=10,check=True)
    assert result.stdout==f"Art Library|Art Library {VERSION}\nopen\nupdates\nquit\n", result
    print("Passed tray tooltip, full menu version, commands and exit on parent pipe close.")


def run(temp,game,browser):
    copy_launcher(temp)
    if game:
        (temp/"project.godot").write_text("config_version=5")
        (temp/"assets").mkdir()
    with socket.socket() as s:
        s.bind(("127.0.0.1",0))
        port=s.getsockname()[1]
    url=f"http://127.0.0.1:{port}"
    proc=subprocess.Popen([temp/APP,"--root",str(temp if game else temp/APP.parent),"--profile",str(temp/"settings"),"--no-open","--no-updates","--port",str(port),"--idle-seconds","5"],
                          creationflags=subprocess.CREATE_NO_WINDOW)
    page=browser.new_page(viewport={"width":1280,"height":720})
    page.set_default_timeout(14000)
    try:
        for _ in range(100):
            try:
                with urlopen(url+"/api/library",timeout=2) as response:
                    initial=json.load(response)
                break
            except OSError:
                time.sleep(.12)
        assert initial['cacheMB']==256
        page.goto(url)
        expect(page.locator("#runningVersion")).to_have_text("v"+VERSION)
        expect(page.locator("#runningVersion")).to_be_visible()
        button=lambda name:page.get_by_role("button",name=name,exact=True)
        if not game:
            assert initial["empty"]
            expect(page.locator("#welcome")).to_be_visible()
            button("Open local folder").click()
            page.screenshot(path=OUT/"first-run.png")
            (temp/"assets").mkdir()
            page.get_by_label("Local folder",exact=True).fill(str(temp))
            button("Open folder").click()
            expect(page.locator("#actionDialog")).to_be_hidden()
            assert not list((temp/"assets").iterdir())
        page.locator(".libraryTab.local[aria-pressed=true]").wait_for()
        folder=temp/"assets/Pets"
        folder.mkdir()
        button("Pets").click()
        path=folder/"Scout.glb"
        path.write_bytes(animated(parts=True))
        expect(page.locator(".tile")).to_have_count(1,timeout=12000)
        page.click("#toggleParts")
        expect(page.locator(".partTile")).to_have_count(37)
        page.fill("#partSearch","Hair 6")
        page.get_by_role("button",name="Hair 6",exact=True).click()
        expect(page.locator("#currentPart")).to_have_text("Hair 6")
        page.click("#wholeModel")
        page.click("#toggleParts")
        page.locator(".compareMark").click()
        page.locator("#compareOpen").click()
        comparison=page.locator("#comparison")
        expect(comparison.locator(".clipStrip")).to_be_visible()
        comparison.get_by_role("button",name="Solid",exact=True).click()
        comparison.get_by_role("button",name="Wireframe",exact=True).click()
        expect(comparison.get_by_role("button",name="Open in Blender")).to_be_visible()
        page.keyboard.press("Escape")
        expect(page.locator(".picked")).to_have_count(1)
        page.locator(".picked").click()
        if game:
            expect(page.locator("#details")).to_contain_text("No references",timeout=12000)
            scene=temp/"room.tscn"
            scene.write_text('[gd_scene format=3]\n[ext_resource path="res://assets/Pets/Scout.glb" id="a"]')
            expect(page.locator("#details")).to_contain_text("In Game · 1",timeout=12000)
            expect(button("Manage file")).to_have_count(0)
            page.locator("#details .use").click()
            expect(page.locator("#actionDialog")).to_contain_text("room.tscn")
            button("Rebuild").click()
            expect(page.locator("#details")).to_contain_text("In Game · 1",timeout=12000)
            scene.unlink()
            expect(page.locator("#details")).to_contain_text("No references",timeout=12000)
            assert path.is_file() and (temp/".art-cache/usage.sqlite").is_file()
        else:
            assert not (temp/".art-cache/usage.sqlite").exists()
            expect(page.locator("#scan")).to_be_hidden()
        button("Manage file").click()
        button("Move to Trash").click()
        expect(page.locator(".tile")).to_have_count(0)
        assert not path.exists()
        button("Undo").click()
        expect(page.locator("#undoBar")).to_be_hidden()
        expect(page.locator(".tile")).to_have_count(1)
        assert path.is_file()
        print("Passed EXE launch and folder changes", "with Godot and automatic lock, rebuild and unlock" if game else "offline with first-run setup")
    except Exception:
        page.screenshot(path=OUT/"release-failure.png")
        raise
    finally:
        page.close()
        proc.wait(timeout=18)


if __name__=="__main__":
    OUT.mkdir(exist_ok=True,parents=True)
    tray_menu()
    with sync_playwright() as runner:
        browser=runner.chromium.launch(executable_path=str(EDGE),headless=True,
                                       args=["--enable-unsafe-swiftshader","--disable-extensions"])
        with tempfile.TemporaryDirectory() as t:
            reconnect(Path(t),browser)
        with tempfile.TemporaryDirectory() as t:
            standalone(Path(t),browser)
        for game in (False,True):
            with tempfile.TemporaryDirectory() as t:
                run(Path(t),game,browser)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            temp=Path(t)
            copy_launcher(temp)
            with socket.socket() as sock:
                sock.bind(("127.0.0.1",0))
                port=sock.getsockname()[1]
            from test_catalog import image
            (temp/"Assets").mkdir()
            (temp/"Assets/Scout.png").write_bytes(image())
            (temp/"demo/assets").mkdir(parents=True)
            (temp/"demo/assets/Moving.glb").write_bytes(animated())
            game_root=ROOT if (ROOT/"project.godot").exists() else temp/"demo"
            for kind in ("empty","image","desktop"):
                output=OUT/(kind+".png")
                before=output.stat().st_mtime_ns if output.exists() else 0
                root={"empty":temp/APP.parent,"image":temp,"desktop":game_root}[kind]
                subprocess.run([temp/APP,"--root",root,"--port",str(port),"--profile",temp/"profile"/kind,
                                "--capture",output],timeout=60,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
                assert output.stat().st_mtime_ns>before
                with socket.socket() as sock:
                    sock.settimeout(.4)
                    assert sock.connect_ex(("127.0.0.1",port))!=0
            print("Passed offscreen desktop launch and shutdown with no project, an image and a 3D model.")
        browser.close()

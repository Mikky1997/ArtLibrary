"""Exercise an in-place Windows update with a disposable older launcher and a local EXE."""
import argparse
import hashlib
import json
from pathlib import Path
import socket
import subprocess
import tempfile
import time
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright
from test_gallery import ROOT, EDGE, OUT
from updates import VERSION, ASSET_NAME


# This entry point is compiled only in a temporary folder. Neither the test launcher
# nor its simulated release service goes into the production EXE.
FIXTURE = """
import io, sys, time
from pathlib import Path
import server, updates, transfers
updates.VERSION="0.0.1"
def fixture(url, limit, timeout, partial=None):
    base=Path(sys.executable).parent
    if (base/"offline").exists():
        raise OSError("Offline")
    if url==updates.LATEST:
        return (base/"release.json").read_bytes()
    if (base/"corrupt").exists():
        return b"broken"
    if (base/"timeout").exists():
        raise TimeoutError("timed out")
    class Stream(io.BytesIO):
        def read1(self,n):
            until=time.monotonic()+20
            while self.tell()>=limit//4 and (base/"pause").exists():
                transfers.advance()
                if time.monotonic()>until:
                    raise TimeoutError("test deadline")
                time.sleep(.05)
            return super().read1(n)
    return updates.read_body(Stream((base/"release.exe").read_bytes()),limit,time.monotonic()+30)
updates.fetch=fixture
sys.exit(server.main())
"""


def exercise(temp, package):
    cache=ROOT/".art-cache/gallery"
    source=ROOT/"tools/art_library"
    entry=temp/"fixture.py"
    entry.write_text(FIXTURE)
    subprocess.run([cache/"venv/Scripts/python.exe","-m","PyInstaller","--windowed","--onefile",
                    "--name",Path(ASSET_NAME).stem,"--paths",source,"--log-level","WARN",
                    "--add-data",str(source/"dist")+";dist","--add-data",str(source/"web")+";web",
                    "--distpath",temp,entry],cwd=temp,check=True)
    exe=temp/ASSET_NAME
    original=exe.read_bytes()
    data=package.read_bytes()
    (temp/"release.exe").write_bytes(data)
    from updates import Release
    item=Release(VERSION,len(data),"sha256:"+hashlib.sha256(data).hexdigest())
    asset=dict(name=ASSET_NAME,state="uploaded",digest=item.digest,size=item.size,browser_download_url=item.url)
    legacy_name=f"ArtLibrary-{VERSION}.exe"
    legacy=dict(asset,name=legacy_name,browser_download_url=item.url.removesuffix(ASSET_NAME)+legacy_name)
    (temp/"release.json").write_text(json.dumps(dict(tag_name="v"+VERSION,draft=False,prerelease=False,assets=[legacy,asset])))
    profile=temp/"settings"
    profile.mkdir()
    art=temp/"My Art"
    art.mkdir()
    tabs=dict(tabs={"local":{"path":str(art),"alias":"My characters"}},lastLocal="local")
    (profile/"tabs.json").write_text(json.dumps(tabs))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    url=f"http://127.0.0.1:{port}"
    (temp/"offline").touch()
    process=subprocess.Popen([exe,"--no-open","--resume-browser","--no-tray","--profile",profile,"--port",str(port),"--idle-seconds","8"],
                             cwd=temp,creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        for _ in range(120):
            try:
                with urlopen(url+"/api/version",timeout=1) as response:
                    assert json.load(response)["version"]=="0.0.1"
                break
            except OSError:
                time.sleep(.15)
        with sync_playwright() as runner:
            browser=runner.chromium.launch(executable_path=str(EDGE),headless=True)
            page=browser.new_page()
            page.set_default_timeout(10000)
            page.goto(url)
            dialog=page.locator("#updateDialog")
            manual=page.locator("#appVersion")
            running=page.locator("#runningVersion")
            expect(running).to_have_text("v0.0.1")
            expect(running).to_be_visible()
            expect(page.locator(".libraryTab")).to_have_text("My characters")
            expect(manual).to_be_enabled()
            expect(dialog).to_be_hidden()
            page.goto(url+"/#updates")
            page.reload()
            expect(dialog).to_contain_text("Could not check")
            page.locator("#keepVersion").click()
            (temp/"offline").unlink()
            page.reload()
            expect(dialog).to_contain_text(VERSION)
            OUT.mkdir(exist_ok=True,parents=True)
            page.screenshot(path=OUT/"update-prompt.png")
            page.get_by_role("button",name="Keep this version").click()
            expect(dialog).to_be_hidden()
            page.reload()
            expect(manual).to_be_enabled()
            expect(dialog).to_be_hidden()
            manual.click()
            expect(dialog).to_contain_text(VERSION)
            # The genuine replacement must start offline too.
            page.locator("#autoUpdate").uncheck()
            expect(page.locator("#installUpdate")).to_be_enabled()
            assert (profile/"startup-updates-off").exists()
            (temp/"corrupt").touch()
            page.get_by_role("button",name="Update now").click()
            expect(dialog).to_contain_text("failed verification")
            assert exe.read_bytes()==original
            (temp/"corrupt").unlink()
            (temp/"timeout").touch()
            page.get_by_role("button",name="Retry").click()
            expect(dialog).to_contain_text("download timed out")
            assert exe.read_bytes()==original
            (temp/"timeout").unlink()
            (temp/"pause").touch()
            page.get_by_role("button",name="Retry").click()
            progress=dialog.locator("progress")
            expect(progress).to_be_visible()
            page.wait_for_function("()=>document.querySelector('#updateDownload progress')?.value>0")
            page.screenshot(path=OUT/"update-download.png")
            page.keyboard.press("Escape")
            expect(dialog).to_be_hidden()
            expect(page.locator("#updateBadge")).to_contain_text("%")
            expect(running).to_be_hidden()
            page.locator("#search").fill("still browsing")
            manual.click()
            page.get_by_role("button",name="Cancel download").click()
            expect(dialog).to_contain_text("Download cancelled")
            expect(running).to_be_visible()
            assert exe.read_bytes()==original
            assert not list(temp.glob(".art-library-update-*"))
            page.get_by_role("button",name="Retry").click()
            page.wait_for_function("()=>document.querySelector('#updateDownload progress')?.value>0")
            page.get_by_role("button",name="Keep browsing").click()
            expect(dialog).to_be_hidden()
            (temp/"pause").unlink()
            expect(page.locator("#updateBadge")).to_have_text("Update ready")
            expect(page.locator("#search")).to_have_value("still browsing")
            assert exe.read_bytes()==original
            manual.click()
            page.get_by_role("button",name="Install update").click()
            expect(manual).to_have_attribute("title","Art Library "+VERSION+" · Check for updates",timeout=70000)
            expect(running).to_have_text("v"+VERSION)
            expect(running).to_be_visible()
            expect(page.locator(".libraryTab")).to_have_text("My characters")
            expect(dialog).to_be_hidden()
            browser.close()
        assert exe.read_bytes()==data
        subprocess.run([exe,"--verify-update",VERSION],cwd=temp,check=True,
                       creationflags=subprocess.CREATE_NO_WINDOW,timeout=45)
        assert next(temp.glob(".art-library-update-*/*.previous")).read_bytes()==original
        assert json.loads((profile/"tabs.json").read_text())==tabs
        assert not list(art.iterdir())
        print("Passed offline startup, prompt, skip, manual check, opt-out, corruption, timeout, progress, cancel, background download, retry, executable replacement, restart and saved tabs.")
    finally:
        process.wait(timeout=35)
        for _ in range(100):
            with socket.socket() as sock:
                sock.settimeout(.2)
                if sock.connect_ex(("127.0.0.1",port))!=0:
                    break
            time.sleep(.15)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("exe",type=Path)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        exercise(Path(temp),parser.parse_args().exe.resolve())

"""Windows browser check. All mutable files and the launcher live in an isolated checkout."""
from __future__ import annotations

import hashlib
import os
import json
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time
import zipfile
import struct
from urllib.request import urlopen

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[2]
EDGE = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
OUT = ROOT / ".art-cache/gallery/check"
from updates import VERSION, asset_name
APP = Path(".art-cache/gallery/release")/asset_name(VERSION)


def prepare(temp):
    (temp / APP).parent.mkdir(parents=True)
    shutil.copy2(os.environ.get('STUDIO_TEST_EXE',ROOT / APP), temp / APP)
    for directory in ("Characters", "Enemies", "Environments", "Visual Effects", "source/art_direction"):
        shutil.copytree(ROOT/"assets"/directory, temp/"assets"/directory)
    for name in ("Weapons","Props"):
        (temp/"assets"/name).mkdir()
    assert not (temp / "scripts").exists()
    assert not (temp / "data").exists()
    assert not (temp / "tools").exists()


def launch(temp):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    process = subprocess.Popen([temp / APP, "--root", temp, "--profile", temp/"profile", "--no-open", "--no-updates", "--port", str(port), "--idle-seconds", "10"],
                               cwd=temp, creationflags=subprocess.CREATE_NO_WINDOW)
    for _ in range(120):
        if process.poll() is not None:
            raise RuntimeError("The launcher exited before responding")
        try:
            with urlopen(url + "/api/library", timeout=3) as response:
                initial = json.load(response)
                models={i["name"]:i for i in initial["items"] if i["format"]=="GLB"}
                assert {"socket","filled","Waterfall Grove","Briar Widow","Dew Spitter","Thorn Guard","Rose Hunter"} <= models.keys()
                assert len(models["Briar Widow"]["refs"]) >= 4
                assert models["Briar Widow"]["textures"] == 3
                assert all(not i["missing"] for i in models.values())
                return process, url
        except OSError:
            time.sleep(.15)
    raise RuntimeError("The launcher did not respond")


def run(page, url, temp):
    page.set_default_timeout(9500)
    errors = []
    page.on("pageerror",lambda error:errors.append(str(error)))
    page.on("console",lambda m:errors.append(m.text[:160]) if m.type=="error" else None)
    page.on("request",lambda r:errors.append(r.url) if r.url.startswith("http") and not r.url.startswith(url+"/") else None)
    page.goto(url)
    button = lambda name: page.get_by_role("button",name=name,exact=True)
    tiles = page.locator(".tile")
    expect(tiles.locator("strong")).to_have_text(["socket","filled"])
    page.wait_for_function("() => document.querySelectorAll('.holder img[src]').length >= 2")
    expect(page.locator("#placeholder")).to_be_hidden()
    expect(page.locator("#model")).to_be_visible()
    expect(page.locator("#publish")).to_be_hidden()
    for el in ("#connections","#import","#expand"):
        box=page.locator(el).bounding_box()
        assert box["x"]+box["width"]<=page.viewport_size["width"]-4,el
    page.screenshot(path=OUT/"gallery.png")
    box = page.locator("#model").bounding_box()
    x, y = box["x"]+box["width"]/2, box["y"]+box["height"]/2
    page.mouse.move(x,y)
    before = page.locator("#model").screenshot()
    page.mouse.down()
    page.mouse.move(x+65,y+32,steps=5)
    page.mouse.up()
    assert page.locator("#model").screenshot()!=before
    button("Reset view").click()
    tiles.nth(1).click()
    expect(page.locator("#placeholder")).to_be_hidden()
    expect(page.locator("#details")).to_contain_text("5 textures")
    for ref in ["01-Front","02-Facing-Left","03-Back","04-Facing-Right"]:
        button("View "+ref).click()
        expect(page.locator("#full")).to_be_visible()
        page.wait_for_function("() => document.querySelector('#art').naturalWidth>0")
        button("Zoom in").click()
        expect(button("Fit to view")).to_have_text("130%")
        page.keyboard.press("Escape")
        expect(page.locator("#model")).to_be_visible()
        expect(page.locator(".tile[aria-pressed=true] strong")).to_have_text("filled")
        expect(page.locator("#placeholder")).to_be_hidden()
    button("Enemies").click()
    for name in ("Briar Widow","Rose Hunter","Dew Spitter","Thorn Guard"):
        expect(tiles.get_by_text(name,exact=True)).to_be_visible()
    button("Environments").click()
    expect(tiles.get_by_text("Waterfall Grove",exact=True)).to_be_visible()
    button("Visual Effects").click()
    for name in ("Knife Fan","Dusk Bolt"):
        tiles.get_by_text(name,exact=True).click()
        page.wait_for_function("() => document.querySelector('video')?.readyState >= 1")
        page.locator("video").evaluate("v=>v.play()")
        page.wait_for_function("() => document.querySelector('video')?.currentTime > .1")
    button("Characters").click()
    tiles.nth(0).focus()
    page.keyboard.press("Space")
    expect(page.locator("#expandedHeading strong")).to_have_text("socket")
    page.keyboard.press("Escape")
    button("source").click()
    button("art_direction").click()
    expect(tiles.get_by_text("Widow Front",exact=True)).to_have_count(1)
    page.wait_for_function("() => Array.from(document.querySelectorAll('.holder img')).slice(0,6).every(i=>i.naturalWidth)")
    page.screenshot(path=OUT/"concepts.png")
    tiles.nth(21).click()
    old = page.locator(".tile[aria-pressed=true]").get_attribute("data-id")
    position = page.locator("#results").evaluate("el=>el.scrollTop")
    assert position>0
    button("Collapse art_direction").click()
    assert page.locator("#results").evaluate("el=>el.scrollTop")==position
    assert page.locator(".tile[aria-pressed=true]").get_attribute("data-id")==old
    button("Expand preview").click()
    page.keyboard.press("Escape")
    assert page.locator("#results").evaluate("el=>el.scrollTop")==position
    page.locator("#search").fill("filled.glb")
    expect(tiles).to_have_count(1)
    button("List view").click()
    expect(page.locator("#gallery")).to_have_class("list")
    button("Grid view").click()
    button("Add library").click()
    button("Add GitHub repository").click()
    button("Cancel").click()
    expect(tiles).to_have_count(1)
    button("New folder").click()
    page.locator("#folderParent").select_option("")
    page.locator("#folderName").fill("Pets")
    button("Create folder").click()
    expect(page.locator("#crumbs")).to_contain_text("Pets")
    download = temp / "Downloads"
    download.mkdir()
    source = temp/"assets/Characters/Approved/elf/filled/filled.glb"
    model = download/"Sample.glb"
    sheet = download/"Sheet.png"
    shutil.copy2(source,model)
    shutil.copy2(temp/"assets/source/art_direction/elf-assassin/Skinny-Clean-v3/01-Front.png",sheet)
    hashes = lambda: [hashlib.sha256(p.read_bytes()).digest() for p in [source,model,sheet]]
    original = hashes()
    for path, category, target in [(model, "Pets", "Pets"),
                                   (sheet, "Props","Props")]:
        if path==sheet:
            button(category).click()
        # Use a real File object and the browser's DataTransfer path without OS input.
        page.locator("#files").set_input_files(path)
        page.evaluate("""() => {
          const dataTransfer=new DataTransfer();
          dataTransfer.items.add(document.querySelector('#files').files[0]);
          document.querySelector('#gallery').dispatchEvent(new DragEvent('drop',{bubbles:true,dataTransfer}));
        }""")
        expect(page.locator("#importDialog")).to_be_visible()
        page.locator("#confirmImport").click()
        expect(page.locator("#importDialog")).to_be_hidden()
        expect(tiles).to_have_count(1)
        expect(page.locator("#crumbs")).to_contain_text(category)
        dest = temp/"assets"/target/path.name
        assert dest.read_bytes()==path.read_bytes()
        assert not (dest.parent/".gdignore").exists()
        assert hashes()==original
    (temp/"assets/Familiars").mkdir()
    expect(button("Familiars")).to_be_visible(timeout=9000)
    assert not any((temp/"assets/Familiars").iterdir())
    page.set_viewport_size({"width":1920,"height":1080})
    page.locator('button[data-category="Characters"]').click()
    page.wait_for_function("() => document.querySelectorAll('.holder img[src]').length>=2")
    expect(page.locator("#placeholder")).to_be_hidden()
    page.screenshot(path=OUT/"gallery-wide.png")
    assert not errors, errors
    check_edits(page,temp)
    print("Passed both sizes, model orbit, linked art, zoom, scroll, keyboard, search, cancelled repository setup and real imports.")


def check_edits(page,temp):
    source = Path(os.environ.get("STUDIO_TEST_TRIPO", ""))
    if not source.is_file():
        print("No Tripo fixture in this checkout. Skipping FBX conversion.")
        return
    folder=temp/"Downloads/Tripo"
    with zipfile.ZipFile(source) as archive:
        for name in archive.namelist():
            item=archive.getinfo(name)
            if item.is_dir():
                continue
            path=(folder/name).resolve()
            assert path.is_relative_to(folder)
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(archive.read(item))
    hashes=lambda: {p:hashlib.sha256(p.read_bytes()).digest() for p in folder.rglob("*") if p.is_file()}
    before=hashes()
    page.set_default_timeout(30000)
    page.set_viewport_size({"width":1280,"height":720})
    for mode,category,n in (("cancel","Weapons",0),("color","Pets",1),("none","Props",0)):
        page.locator("#import").click()
        page.locator("#target").select_option(category)
        page.locator("#directory").set_input_files(folder)
        page.wait_for_function("()=>document.querySelector('#editStatus').textContent.includes('4 textures')")
        if mode=="cancel":
            page.keyboard.press("Escape")
            assert not list((temp/"assets/Weapons").rglob("*.glb"))
            continue
        page.locator('[data-mode="'+mode+'"]').click()
        expect(page.locator("#confirmImport")).to_have_text("Import edited GLB",timeout=30000)
        page.screenshot(path=OUT/("edit-"+mode+".png"))
        page.locator("#confirmImport").click()
        page.locator("#importDialog").wait_for(state="hidden")
        destination=temp/"assets"/category
        raw=(destination/"Tripo.glb").read_bytes()
        length=struct.unpack_from("<I",raw,12)[0]
        assert len(json.loads(raw[20:20+length]).get("images",[]))==n
        assert not list(destination.rglob("*.jpg")) and not list(destination.rglob("*.fbx"))
        assert hashes()==before
    print("Passed cancelled import and 4 → 1 → 0 Tripo map checks. Source hashes unchanged.")


def main():
    if not (ROOT/"assets/Characters/Approved/elf").is_dir():
        print("Optional game-specific integration test requires the game checkout. Run test_release.py here.")
        return
    OUT.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as playwright:
        temp = Path(tmp)
        prepare(temp)
        proc, url = launch(temp)
        try:
            browser = playwright.chromium.launch(executable_path=str(EDGE), headless=True,
                args=["--enable-unsafe-swiftshader","--disable-extensions"])
            page = browser.new_page(viewport={"width":1280,"height":720})
            try:
                run(page,url,temp)
            except Exception:
                page.screenshot(path=OUT/"failure.png")
                raise
            finally:
                browser.close()
        finally:
            proc.wait(timeout=25)


if __name__ == "__main__":
    main()

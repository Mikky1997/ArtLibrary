"""Exercise repository tabs without credentials, a network, or changes to real projects."""
import io
import json
from pathlib import Path
import struct
import tempfile
import threading
import wave

from playwright.sync_api import sync_playwright, expect

from server import LocalServer
from test_gallery import ROOT, OUT, EDGE
from test_catalog import image
from test_sharing import Fixture, URLS, create_checkout

def animated(parts=False):
    """One small GLB containing a moving triangle and one embedded animation."""
    data=struct.pack("<17f",-.5,-.5,0,.5,-.5,0,0,.5,0,0,1,0,0,0,.2,0,0)
    doc=dict(asset={"version":"2.0"},scene=0,scenes=[dict(nodes=[0])],nodes=[dict(mesh=0)],
             meshes=[dict(primitives=[dict(attributes=dict(POSITION=0))])],
             animations=[dict(name="Drift",samplers=[dict(input=1,output=2)],
                              channels=[dict(sampler=0,target=dict(node=0,path="translation"))])],
             buffers=[dict(byteLength=len(data))],
             bufferViews=[dict(buffer=0,byteOffset=o,byteLength=l) for o,l in [(0,36),(36,8),(44,24)]],
             accessors=[dict(bufferView=i,componentType=5126,type=t,count=c,min=lo,max=hi)
                        for i,(t,c,lo,hi) in enumerate([("VEC3",3,[-.5,-.5,0],[.5,.5,0]),
                            ("SCALAR",2,[0],[1]),("VEC3",2,[0,0,0],[.2,0,0])])])
    if parts:
        doc["nodes"]=[dict(mesh=0,name=f"Style_hair{i+1}") for i in range(37)]
        doc["scenes"][0]["nodes"]=list(range(37))
    header=json.dumps(doc).encode()
    header+=b" "*(-len(header)%4)
    return struct.pack("<4sIII4s",b"glTF",2,28+len(header)+len(data),len(header),b"JSON")+header+struct.pack("<I4s",len(data),b"BIN\0")+data


def exercise(page,server,api,temp):
    page.set_default_timeout(14000)
    errors=[]
    page.on("pageerror",lambda err:errors.append(str(err)))
    page.on("request",lambda r:errors.append(r.url) if r.url.startswith("http") and not r.url.startswith(server.url) else None)
    page.goto(server.url)
    button=lambda name:page.get_by_role("button",name=name,exact=True)
    modal=page.locator("#actionDialog")
    def add(n):
        button("Add library").click()
        button("Add GitHub repository").click()
        page.get_by_label("GitHub repository",exact=True).fill(URLS[n])
        button("Continue").click()
        if n in (0,1):
            expect(page.get_by_label("Folder in this repository")).to_have_value("assets" if n==0 else "Assets")
        button("Open repository").click()
        expect(modal).to_be_hidden()
        expect(page.locator("#source")).to_contain_text(URLS[n].split("github.com/")[1])
    def layout(w,h):
        page.set_viewport_size({"width":w,"height":h})
        page.wait_for_timeout(300)
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"),w
        for name in ("Add library","All libraries"):
            box=button(name).bounding_box()
            assert 0<=box["x"] and box["x"]+box["width"]<=w,(name,w,box)
        page.screenshot(path=OUT/f"tabs-{w}.png")
    expect(button("local · Local")).to_be_visible()
    assert not api.calls
    add(0)
    expect(page.locator("#details")).to_be_empty()
    expect(page.locator("#import")).to_be_hidden()
    expect(button("New folder")).to_be_hidden()
    expect(page.locator(".tile img")).to_have_count(1)
    page.wait_for_function("document.querySelector('.tile img').naturalWidth>0")
    assert api.reads==["assets/Moving.thumb.png"],api.reads
    page.screenshot(path=OUT/"repo-gallery.png")
    page.locator(".tile",has_text="socket").first.click()
    picker=page.locator("#toggleParts")
    expect(picker).to_be_visible()
    picker.click()
    expect(page.locator(".partTile")).to_have_count(37)
    for i in range(1,8):
        button(f"Hair {i}").click()
        expect(page.locator("#currentPart")).to_have_text(f"Hair {i}")
    page.screenshot(path=OUT/"repo-part.png")
    assert not list(server.root.rglob("*.glb"))
    assert not list(server.root.rglob("*.jpg"))
    assert len(api.reads)==4,api.reads
    page.locator(".tile",has_text="Moving").first.click()
    button("Play").click()
    page.wait_for_function("()=>Number(document.querySelector('#transport input').value)>0")
    button("Pause").click()
    page.locator(".tile",has_text="Chime").first.click()
    page.wait_for_function("()=>document.querySelector('#player audio')?.duration>0")
    page.locator(".tile",has_text="socket").first.click()
    expect(picker).to_be_visible()
    assert len(api.reads)==6,api.reads
    expect(button("Manage file")).to_have_count(0)
    picker.click()
    button("Hair 4").click()
    expect(page.locator("#copyModel")).to_have_text("Copy whole model")
    page.locator("#copyModel").click()
    modal.get_by_label("Folder",exact=True).select_option("Pets")
    page.get_by_label("New subfolder").fill("Study")
    page.screenshot(path=OUT/"repo-copy.png")
    button("Copy").click()
    expect(modal).to_be_hidden()
    expect(button("local · Local")).to_have_attribute("aria-pressed","true")
    expect(page.locator(".tile[aria-pressed=true] strong")).to_have_text("socket")
    expect(page.locator("#toggleParts")).to_be_visible()
    dest=server.root/"assets/Pets/Study"
    assert len(list(dest.rglob("*.jpg")))==5
    assert (dest/"socket/socket.glb").is_file()
    assert api.files[URLS[0]]["assets/elf/socket/socket.glb"]==(dest/"socket/socket.glb").read_bytes()
    create_checkout(temp/"work")
    add(1)
    expect(page.locator("#import")).to_be_hidden()
    button("Link checkout").click()
    page.get_by_label("Local checkout").fill(str(temp/"work"))
    modal.get_by_role("button",name="Link checkout").click()
    expect(page.locator("#import")).to_be_visible()
    expect(page.locator("#source")).to_contain_text("Local")
    expect(page.locator("#source")).to_contain_text(str(temp/"work/Assets"))
    button("New folder").click()
    page.locator("#folderName").fill("Tools")
    button("Create folder").click()
    expect(page.locator("#crumbs")).to_contain_text("Tools")
    assert (temp/"work/Assets/Tools").is_dir() and not (server.root/"assets/Tools").exists()
    for i in range(2,8):
        add(i)
    for w,h in ((1280,720),(900,720),(390,844)):
        layout(w,h)
    button("All libraries").click()
    expect(modal.locator(".repoMenu button")).to_have_count(9)
    modal.locator("button",has_text="Bego/Game").click()
    expect(page.locator("#activeRepo")).to_contain_text("Bego/Game")
    expect(page.locator(".tile[aria-pressed=true] strong")).to_have_text("socket")
    expect(page.locator("#toggleParts")).to_be_visible()
    page.screenshot(path=OUT/"repo-narrow.png")
    page.set_viewport_size({"width":1280,"height":720})
    page.locator("#connections").click()
    button("Close tab").click()
    expect(button("local · Local")).to_have_attribute("aria-pressed","true")
    api.offline=True
    page.locator(".libraryTab.github").first.click()
    expect(modal).to_contain_text("Access lost")
    button("Cancel").click()
    expect(page.locator(".tile[aria-pressed=true] strong")).to_have_text("socket")
    assert (dest/"socket/socket.glb").is_file()
    api.calls.clear()
    page.reload()
    expect(button("local · Local")).to_have_attribute("aria-pressed","true")
    assert not api.calls,api.calls
    assert not errors,errors
    print("Passed offline startup, 8 repositories, on-demand model, parts, animation, audio, copy, linked checkout, overflow and loss of access.")


def local_tabs(browser, temp):
    api=Fixture()
    api.files[URLS[0]]["assets/Pets/Pony.glb"]=animated()
    root=temp/"blank"
    root.mkdir()
    one=temp/"MyARPG"
    two=temp/"Art"
    (one/"Assets/Pets").mkdir(parents=True)
    (two/"Weapons").mkdir(parents=True)
    (one/"Assets/Pets/Fox.glb").write_bytes(animated())
    (one/"Assets/Pets/paint.png").write_bytes(image())
    (one/"Assets/Pets/Fox.glb.studio.json").write_text(json.dumps({
        "textures":[{"file":"paint.png","role":"Base color"}]}))
    page=browser.new_page(viewport=dict(width=1280,height=720))
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.set_default_timeout(9000)
    button=lambda name:page.get_by_role("button",name=name,exact=True)
    modal=page.locator("#actionDialog")
    with LocalServer(root,0,profile=temp/"mixed",api=api) as server:
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            page.goto(server.url)
            expect(page.locator("#welcome")).to_be_visible()
            page.screenshot(path=OUT/"welcome.png")
            button("Add GitHub repository").click()
            page.get_by_label("GitHub repository",exact=True).fill(URLS[0])
            button("Continue").click()
            button("Open repository").click()
            expect(page.locator(".tile")).to_have_count(1)
            assert not api.reads
            page.reload()
            expect(button("Game · Read only")).to_be_visible()
            button("Game · Read only").click()
            expect(page.locator(".tile")).to_have_count(1)
            for path in (one,two,one):
                button("Add library").click()
                if path==one:page.screenshot(path=OUT/"add-library.png")
                button("Open local folder").click()
                page.get_by_label("Local folder",exact=True).fill(str(path))
                button("Open folder").click()
                expect(button(path.name+" · Local")).to_have_attribute("aria-pressed","true")
            expect(page.locator(".libraryTab")).to_have_count(3)
            expect(page.locator(".tile")).to_have_count(1)
            # Dragging a rendered thumbnail onto a folder must leave Import closed.
            folder=button("Pets")
            dialog=page.locator("#importDialog")
            thumbnail=page.locator(".tile img")
            page.wait_for_function("()=>document.querySelector('.tile img')?.naturalWidth>0")
            expect(thumbnail).to_have_js_property("draggable",False)
            thumbnail.drag_to(folder)
            expect(dialog).to_be_hidden()
            folder.drop({"data":{"text/uri-list":server.url}})
            expect(dialog).to_be_hidden()
            source=temp/"New.glb"
            source.write_bytes(animated())
            folder.drop({"files":source})
            expect(dialog).to_be_visible()
            expect(page.locator("#fileList")).to_have_text(source.name)
            expect(page.locator("#target")).to_have_value("Pets")
            dialog.get_by_role("button",name="Cancel").click()
            page.locator("#search").fill("fox")
            button("Library settings").click()
            page.get_by_label("Tab name").fill("Heroes")
            button("Move tab left").click()
            button("Save").click()
            expect(page.locator(".libraryTab").first).to_have_text("Heroes")
            expect(page.locator("#search")).to_have_value("fox")
            button("Copy to library").click()
            modal.get_by_label("Folder",exact=True).select_option("Weapons")
            expect(modal).to_contain_text(str(two/"Weapons"))
            page.screenshot(path=OUT/"local-copy.png")
            button("Copy").click()
            expect(button("Art · Local")).to_have_attribute("aria-pressed","true")
            expect(page.locator(".tile[aria-pressed=true]")).to_contain_text("Fox")
            assert server.libraries.startup().catalog.assets==two
            assert (two/"Weapons/paint.png").read_bytes()==image()
            assert (one/"Assets/Pets/Fox.glb").is_file()
            expect(page.locator("#search")).to_have_value("")
            page.screenshot(path=OUT/"mixed-tabs.png")
            button("Manage file").click()
            button("Move to Trash").click()
            expect(button("Undo")).to_be_visible()
            button("Heroes · Local").click()
            expect(page.locator("#search")).to_have_value("fox")
            expect(button("Undo")).to_have_count(0)
            button("Art · Local").click()
            button("Undo").click()
            expect(page.locator(".tile")).to_have_count(1)
            button("Heroes · Local").click()
            expect(page.locator("#search")).to_have_value("fox")
            button("Art · Local").drag_to(button("Game · Read only"))
            expect(page.locator(".libraryTab").nth(1)).to_have_text("Art")
            assert not page.locator("#importDialog").is_visible()
            api.calls.clear()
            page.reload()
            expect(button("Heroes · Local")).to_have_attribute("aria-pressed","true")
            expect(page.locator(".libraryTab").nth(1)).to_have_text("Art")
            assert not api.calls
            for label in ("Heroes · Local","Art · Local"):
                expect(button(label)).to_have_attribute("aria-pressed","true")
                button("Library settings").click()
                button("Close tab").click()
                expect(button(label)).to_have_count(0)
            assert (two/"Weapons/Fox.glb").is_file() and (one/"Assets/Pets/Fox.glb").is_file()
            expect(page.locator("#welcome")).to_be_visible()
            button("Game · Read only").click()
            page.locator(".tile").click()
            button("Copy to library").click()
            button("Add local folder").click()
            page.get_by_label("Local folder",exact=True).fill(str(two))
            button("Open folder").click()
            modal.get_by_label("Folder",exact=True).select_option("Weapons")
            button("Copy").click()
            expect(button("Art · Local")).to_have_attribute("aria-pressed","true")
            assert (two/"Weapons/Pony.glb").is_file()
            download=temp/"Download"
            download.mkdir()
            (download/"Bird.glb").write_bytes(animated())
            (download/"Bird.glb.studio.json").write_text(json.dumps({
                "turn":45,"textures":[{"file":"feathers.png","role":"Base color"}]}))
            (download/"feathers.png").write_bytes(image())
            (download/"unrelated.json").write_text("{}")
            page.locator("#import").click()
            page.locator("#target").select_option("Weapons")
            page.locator("#directory").set_input_files(download)
            expect(page.locator("#fileList")).to_contain_text("3 files")
            expect(page.locator("#settingsNote")).to_be_visible()
            expect(page.locator("#editStatus")).to_contain_text("Bird.glb")
            page.locator("#confirmImport").click()
            expect(dialog).to_be_hidden()
            expect(page.locator(".tile[aria-pressed=true]")).to_contain_text("Bird")
            expect(page.locator("#details")).to_contain_text("Texture files")
            copied=two/"Weapons/Download"
            assert (copied/"Bird.glb.studio.json").read_bytes()==(download/"Bird.glb.studio.json").read_bytes()
            assert not (copied/"unrelated.json").exists()
            assert not errors,errors
            print("Passed GitHub-first setup, two local folders, duplicate detection, copy with texture, rename, drag, reorder, reload and safe close.")
        except Exception:
            page.screenshot(path=OUT/"mixed-failure.png")
            raise
        finally:
            page.close()
            server.shutdown()


def load_socket(files,base):
    for name in ["socket.glb","socket.glb.studio.json"]+[m["file"] for m in json.loads((base/"socket.glb.studio.json").read_text())["textures"]]:
        path=(base/name).resolve()
        files["assets/elf/"+path.relative_to(base.parent).as_posix()]=path.read_bytes()


def main():
    OUT.mkdir(exist_ok=True,parents=True)
    api=Fixture()
    base=ROOT/"assets/Characters/Approved/elf/socket"
    files=api.files[URLS[0]]
    files.update({"assets/Moving.glb":animated(),"assets/Moving.thumb.png":image()})
    if not base.exists():
        # The app repository has no game assets. Exercise the same file layout using a small fixture.
        from PIL import Image
        out=io.BytesIO()
        Image.new("RGB",(8,8),"#104499").save(out,"JPEG")
        maps=["paint.jpg","normal.jpg","rough.jpg","metal.jpg","../skinny/paint.jpg"]
        files["assets/elf/socket/socket.glb"]=animated(parts=True)
        files["assets/elf/socket/socket.glb.studio.json"]=json.dumps({"textures":[
            dict(file=name,role="Base color" if i==0 else "Image") for i,name in enumerate(maps)]}).encode()
        for name in maps:
            files["assets/elf/"+("skinny/paint.jpg" if name.startswith("../") else "socket/"+name)]=out.getvalue()
    else:
        load_socket(files,base)
    sound=io.BytesIO()
    with wave.open(sound,"wb") as f:
        f.setnchannels(1)
        f.setframerate(16000)
        f.setsampwidth(2)
        f.writeframes(b"\0"*32000)
    files["assets/Chime.wav"]=sound.getvalue()
    for url in URLS[1:]:
        api.files[url]["Assets/Example.png"]=image()
    with tempfile.TemporaryDirectory() as t, sync_playwright() as runner:
        temp=Path(t)
        root=temp/"local"
        (root/"assets/Pets").mkdir(parents=True)
        with LocalServer(root,0,profile=temp/"profile",api=api) as server:
            threading.Thread(target=server.serve_forever,daemon=True).start()
            browser=runner.chromium.launch(executable_path=str(EDGE),headless=True,args=["--enable-unsafe-swiftshader"])
            page=browser.new_page(viewport=dict(width=1280,height=720))
            try:
                local_tabs(browser,temp)
                exercise(page,server,api,temp)
            except Exception:
                page.screenshot(path=OUT/"repo-failure.png")
                raise
            finally:
                browser.close()
                server.shutdown()


if __name__=="__main__":
    main()

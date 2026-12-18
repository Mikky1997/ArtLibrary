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
        button("Add repository").click()
        page.get_by_label("GitHub repository").fill(URLS[n])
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
        for name in ("My Library","Add repository","More repositories"):
            box=button(name).bounding_box()
            assert 0<=box["x"] and box["x"]+box["width"]<=w,(name,w,box)
        page.screenshot(path=OUT/f"tabs-{w}.png")
    expect(button("My Library")).to_be_visible()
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
    picker=page.locator("#modelTools select")
    expect(picker).to_be_visible()
    assert picker.locator("optgroup option").count()==37
    for i in range(1,8):
        picker.select_option(label=f"Hair {i}")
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
    picker.select_option(label="Hair 4")
    page.locator("#copyModel").click()
    modal.get_by_label("Folder",exact=True).select_option("Pets")
    page.get_by_label("New subfolder").fill("Study")
    page.screenshot(path=OUT/"repo-copy.png")
    button("Copy").click()
    expect(modal).to_be_hidden()
    expect(button("My Library")).to_have_attribute("aria-pressed","true")
    expect(page.locator(".tile[aria-pressed=true] strong")).to_have_text("socket")
    expect(page.locator("#modelTools select")).to_be_visible()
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
    button("More repositories").click()
    expect(modal.locator(".repoMenu button")).to_have_count(8)
    modal.locator("button",has_text="Bego/Game").click()
    expect(page.locator("#activeRepo")).to_contain_text("Bego/Game")
    expect(page.locator(".tile[aria-pressed=true] strong")).to_have_text("socket")
    expect(page.locator("#modelTools select")).to_be_visible()
    page.screenshot(path=OUT/"repo-narrow.png")
    page.set_viewport_size({"width":1280,"height":720})
    page.locator("#connections").click()
    button("Remove tab").click()
    expect(button("My Library")).to_have_attribute("aria-pressed","true")
    api.offline=True
    page.locator(".repoTab").first.click()
    expect(modal).to_contain_text("Access lost")
    button("Cancel").click()
    expect(page.locator(".tile[aria-pressed=true] strong")).to_have_text("socket")
    assert (dest/"socket/socket.glb").is_file()
    api.calls.clear()
    page.reload()
    expect(button("My Library")).to_have_attribute("aria-pressed","true")
    assert not api.calls,api.calls
    assert not errors,errors
    print("Passed offline startup, 8 repositories, on-demand model, parts, animation, audio, copy, linked checkout, overflow and loss of access.")


def load_socket(files,base):
    for name in ["socket.glb","socket.glb.studio.json"]+[m["file"] for m in json.loads((base/"socket.glb.studio.json").read_text())["textures"]]:
        path=(base/name).resolve()
        files["assets/elf/"+path.relative_to(base.parent).as_posix()]=path.read_bytes()


def main():
    OUT.mkdir(exist_ok=True,parents=True)
    api=Fixture()
    base=ROOT/"assets/Studio/Mikky/Characters/Approved/elf/socket"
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
                exercise(page,server,api,temp)
            except Exception:
                page.screenshot(path=OUT/"repo-failure.png")
                raise
            finally:
                browser.close()
                server.shutdown()


if __name__=="__main__":
    main()

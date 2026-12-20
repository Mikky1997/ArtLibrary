"""Isolated end-to-end viewer and comparison tests with generated GLBs."""
import json
import math
from pathlib import Path
import struct
import tempfile
import threading
from unittest.mock import patch

from playwright.sync_api import sync_playwright, expect

from server import LocalServer
from test_gallery import EDGE, OUT
from test_sharing import Fixture, URLS
from test_team_browser import animated, image


def vessel(scale, duration, color, steps=48):
    """A curved mesh at a known scale, with animation on two of the three variants."""
    data = bytearray()
    indices = []
    rings = steps // 2
    for j in range(rings+1):
        t = j/rings
        for i in range(steps):
            a = i*2*math.pi/steps
            r = (.21+.18*math.sin(2*math.pi*t-.3)+.135*t+.075*math.cos(t*math.pi*2.7))
            r *= 1+.06*math.sin(8*a+3*t)
            data.extend(struct.pack("<3f",r*math.cos(a), t-.5, r*math.sin(a)))
            if j:
                k = (j-1)*steps+i
                n = (j-1)*steps+(i+1)%steps
                indices.extend([k,k+steps,n,n,k+steps,n+steps])
    offset = len(data)
    data.extend(struct.pack("<"+"I"*len(indices), *indices))
    end = len(data)
    data.extend(struct.pack("<8f",0,duration,0,0,0,.1,0,0))
    doc = dict(asset={"version":"2.0"},scene=0,scenes=[{"nodes":[0]}],
               nodes=[dict(mesh=0, name="Ceramic", scale=[scale]*3)],
               meshes=[dict(primitives=[dict(attributes=dict(POSITION=0),indices=1,material=0)])],
               materials=[dict(doubleSided=True,pbrMetallicRoughness=dict(
                   baseColorFactor=[*color,1],metallicFactor=.2,roughnessFactor=.55))],
               buffers=[dict(byteLength=len(data))],
               bufferViews=[dict(buffer=0,byteOffset=o,byteLength=l)
                            for o,l in [(0,offset),(offset,end-offset),(end,8),(end+8,24)]],
               accessors=[dict(bufferView=0,componentType=5126,type="VEC3",count=offset//12,
                               min=[-.5]*3,max=[.5]*3),
                          dict(bufferView=1,componentType=5125,type="SCALAR",count=len(indices)),
                          dict(bufferView=2,componentType=5126,type="SCALAR",count=2,min=[0],max=[duration]),
                          dict(bufferView=3,componentType=5126,type="VEC3",count=2)])
    if duration:
        doc["animations"]=[dict(name="Sway",samplers=[dict(input=2,output=3)],
                                  channels=[dict(sampler=0,target=dict(node=0,path="translation"))])]
    head=json.dumps(doc).encode()
    head+=b" "*(-len(head)%4)
    return (struct.pack("<4sIII4s",b"glTF",2,28+len(head)+len(data),len(head),b"JSON")+head+
            struct.pack("<I4s",len(data),b"BIN\0")+data)


def setup(path, steps=48):
    path.mkdir(parents=True)
    for name,scale,duration,color in [
            ("Amber",1,1,[.89,.29,.08]),("Celadon",1.65,2,[.06,.5,.42]),("Indigo",1.25,0,[.24,.26,.8])]:
        (path/(name+".glb")).write_bytes(vessel(scale,duration,color,steps))


def check(page,server,api):
    errors=[]
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.on("console",lambda m: errors.append(m.text) if "Shader Error" in m.text else None)
    page.set_default_timeout(12000)
    page.goto(server.url)
    dialog=page.locator("#comparison")
    button=lambda text:dialog.get_by_role("button",name=text,exact=True)
    pick=lambda text:page.locator('.compareMark[aria-label="Compare '+text+'"]')
    preview=page.locator(".viewer .displayBar")
    expect(preview).to_be_visible()
    for shade in ("Flat","Smooth","Original"):
        preview.locator("select").select_option(shade)
    preview.get_by_label("Solid").click()
    preview.get_by_label("Wireframe").click()
    page.locator("#expand").click()
    expect(page.locator("#full .displayBar")).to_be_visible()
    page.keyboard.press("Escape")
    for name in ("Amber","Celadon","Indigo"):
        pick(name).click()
    expect(pick("Other")).to_be_disabled()
    expect(dialog).to_be_hidden()
    page.locator("#search").fill("Indigo")
    expect(page.locator(".picked")).to_have_count(3)
    page.locator("#search").fill("")
    page.screenshot(path=OUT/"viewer-controls.png")
    page.locator("#compareOpen").click()
    expect(dialog.locator(".clipStrip")).to_have_count(2)
    expect(dialog.locator('.download span')).to_have_count(0)
    assert not dialog.locator(".missingMap").count(),dialog.inner_text()
    button("Unlink").click()
    pane=dialog.locator(".comparePane").nth(1)
    box=pane.bounding_box()
    page.mouse.move(box['x']+100,box['y']+150)
    page.mouse.down()
    page.mouse.move(box['x']+150,box['y']+180,steps=5)
    page.mouse.up()
    button("Link").click()
    page.mouse.wheel(0,-70)
    button("Reset view").click()
    scope=dialog.get_by_label("Apply display settings to")
    scope.select_option("1")
    button("Solid").click()
    button("Wireframe").click()
    dialog.get_by_label("Shading").select_option("Smooth")
    scope.select_option("all")
    expect(button("Wireframe")).to_have_attribute("aria-pressed","mixed")
    button("Sync progress").click()
    button("Play all").click()
    page.wait_for_timeout(350)
    button("Pause all").click()
    page.wait_for_timeout(160)
    values=dialog.locator(".clipStrip input").evaluate_all("a=>a.map(e=>+e.value)")
    assert values[0]>0 and values[0]==values[1],values
    dialog.locator(".clipStrip button").first.click()
    expect(button("Sync progress")).to_have_attribute("aria-pressed","false")
    dialog.locator(".clipStrip button").first.click()
    button("Fit each").click()
    page.screenshot(path=OUT/"comparison-linked.png")
    button("Shared scene").click()
    expect(button("Relative size")).to_have_attribute("aria-pressed","true")
    page.wait_for_timeout(300)
    page.screenshot(path=OUT/"comparison-shared.png")
    button("Fit each").click()
    button("Linked views").click()
    expect(button("Fit each")).to_have_attribute("aria-pressed","true")
    button("Open in Blender").click()
    blend=page.locator("#blenderDialog")
    blend.get_by_label("Models to open").select_option("all")
    with patch("blender_bridge.executable",side_effect=ValueError("Blender was not found. Locate blender.exe and try again.")):
        blend.get_by_role("button",name="Open in Blender").click()
        expect(blend.get_by_role("button",name="Locate Blender…")).to_be_visible()
    with patch("blender_bridge.executable",return_value="blender.exe"),patch("blender_bridge.launch",
            side_effect=ValueError("Blender import failed. Amber.glb — Invalid mesh")):
        blend.get_by_role("button",name="Open in Blender").click()
        expect(blend.get_by_role("alert")).to_have_text("Blender import failed. Amber.glb — Invalid mesh")
        expect(blend.get_by_role("button",name="Locate Blender…")).to_be_hidden()
    with patch("blender_bridge.launch") as launch,patch("blender_bridge.executable",return_value="blender.exe"):
        blend.get_by_role("button",name="Open in Blender").click()
        expect(blend).to_be_hidden()
        assert len(launch.call_args.args[2])==3
    page.keyboard.press("Escape")
    expect(page.locator(".picked")).to_have_count(3)
    page.locator('.libraryTab').filter(has_text="Game").click()
    expect(page.locator(".picked")).to_have_count(0)
    for name in ("Remote","Missing","Broken"):
        pick(name).click()
    assert not api.reads,api.reads
    api.fail="assets/Broken.glb"
    page.locator("#compareOpen").click()
    expect(button("Retry")).to_be_visible()
    expect(dialog.locator(".clipStrip")).to_have_count(2)
    expect(dialog.locator(".missingMap").filter(has_text="gone.png")).to_be_visible()
    assert "assets/paint.png" in api.reads
    api.fail=""
    button("Retry").click()
    expect(dialog.locator(".clipStrip")).to_have_count(3)
    page.keyboard.press("Escape")
    pick("Broken").click()
    page.locator('.libraryTab').filter(has_text="local").click()
    expect(page.locator(".picked")).to_have_count(3)
    page.locator('.libraryTab').filter(has_text="Game").click()
    expect(page.locator(".picked")).to_have_count(2)
    reads=len(api.reads)
    page.locator("#compareOpen").click()
    expect(dialog.locator(".clipStrip")).to_have_count(2)
    assert len(api.reads)==reads
    page.keyboard.press("Escape")
    pick("Missing").click()
    page.locator("#compareOpen").click()
    expect(dialog.locator(".clipStrip")).to_have_count(1)
    button("Open in Blender").click()
    expect(blend.get_by_label("GitHub files")).to_have_value("temporary")
    with patch("blender_bridge.launch") as launch,patch("blender_bridge.executable",return_value="blender.exe"):
        blend.get_by_role("button",name="Open in Blender").click()
        expect(blend).to_be_hidden()
        assert not Path(launch.call_args.args[2][0]["file"]).exists()
        button("Open in Blender").click()
        blend.get_by_label("GitHub files").select_option("download")
        blend.get_by_label("New subfolder").fill("Kept")
        expect(blend.locator("output")).to_contain_text("Kept")
        blend.get_by_role("button",name="Download and open").click()
        expect(blend).to_be_hidden()
        kept=Path(launch.call_args.args[2][0]["file"])
        assert kept.is_file() and "Kept" in kept.parts
    page.keyboard.press("Escape")
    assert not errors,errors


def run():
    OUT.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory() as temp,sync_playwright() as pw:
        root=Path(temp)/"local"
        setup(root/"assets")
        (root/"assets/Other.glb").write_bytes(animated())
        api=Fixture()
        for name in ("Remote","Missing","Broken"):
            api.files[URLS[0]]["assets/"+name+".glb"]=animated()
        api.files[URLS[0]]["assets/paint.png"]=image()
        for name,texture in [("Remote","paint.png"),("Missing","gone.png")]:
            api.files[URLS[0]]["assets/"+name+".glb.studio.json"]=json.dumps({
                "textures":[{"file":texture,"role":"Base color"}]}).encode()
        with LocalServer(root,0,profile=Path(temp)/"profile",api=api) as server:
            server.libraries.open_repo({"url":URLS[0],"folder":"assets"})
            threading.Thread(target=server.serve_forever,daemon=True).start()
            browser=pw.chromium.launch(executable_path=str(EDGE),headless=True,
                                       args=["--enable-unsafe-swiftshader"])
            page=browser.new_page(viewport={"width":1366,"height":820})
            try:
                check(page,server,api)
                print("Passed viewer, camera, animation, selections, remote retry, caching and Blender handoff.")
            except Exception:
                page.screenshot(path=OUT/"comparison-failure.png")
                print(page.locator("#comparison").inner_text() if page.locator("#comparison[open]").count() else "")
                raise
            finally:
                browser.close()
                server.shutdown()


if __name__=="__main__":
    run()

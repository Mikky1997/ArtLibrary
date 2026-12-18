"""Exercise the real viewer with a large nested asset and optional game models."""
import json
import shutil
import struct
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from server import LocalServer
from test_gallery import EDGE, OUT, ROOT
from test_team_browser import animated


def assembly():
    """360 objects under 12 subassemblies. Each first object uses two materials."""
    glb=animated()
    length=struct.unpack_from("<I",glb,12)[0]
    doc=json.loads(glb[20:20+length])
    tail=glb[20+length:]
    doc.pop("animations")
    doc["materials"]=[{},dict(pbrMetallicRoughness=dict(baseColorFactor=[1,0,0,1]))]
    doc["meshes"].append(dict(primitives=[dict(attributes=dict(POSITION=0),material=i) for i in range(2)]))
    nodes=doc["nodes"]=[dict(name="Chassis",children=[1,2]),dict(name="Front",children=[]),
                        dict(name="Rear",children=[])]
    for i in range(12):
        start=len(nodes)
        nodes[1+i//6]["children"].append(start)
        nodes.append(dict(name=f"Panel_{i+1}",children=list(range(start+1,start+31))))
        for j in range(30):
            obj=dict(mesh=int(j==0),translation=[j%6*1.5,j//6*1.5+i*8,0])
            if j!=1:
                obj["name"]="Rim" if j==0 else "Bolt"
            nodes.append(obj)
    header=json.dumps(doc).encode()
    header+=b" "*(-len(header)%4)
    return struct.pack("<4sIII4s",b"glTF",2,20+len(header)+len(tail),len(header),b"JSON")+header+tail


def visible_pixels(page):
    page.wait_for_function("""() => [...document.querySelectorAll('.partTile img')]
        .every(i=>i.complete && i.naturalWidth)""")
    return page.locator(".partTile img").evaluate_all("""images=>images.map(img=>{
        const dst=document.createElement('canvas'),ctx=dst.getContext('2d');
        ctx.drawImage(img,0,0);
        return ctx.getImageData(0,0,144,144).data.filter((v,i)=>i%4===3 && v>0).length
    })""")


def check(page,server,has_game):
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.set_default_timeout(14000)
    page.goto(server.url)
    def open_model(name,total):
        page.locator(".tile",has_text=name).first.click()
        expect(page.locator("#toggleParts")).to_have_text(f"Parts · {total}")
        page.click("#toggleParts")
        expect(page.locator(".partTile")).to_have_count(total)
    page.click("nav .root button")
    open_model("assembly",360)
    page.wait_for_function("()=>document.querySelectorAll('.partTile img[src]').length>=4")
    assert page.locator(".partTile img[src]").count()<40
    page.click("#partGroups")
    expect(page.locator(".partTile")).to_have_count(14)
    page.get_by_role("button",name="Panel 3",exact=True).click()
    expect(page.locator("#currentPart")).to_have_text("Panel 3")
    expect(page.locator(".partTile")).to_have_count(30)
    page.locator(".partTile").first.click()
    expect(page.locator("#currentPart")).to_have_text("Panel 3 / Rim · 3")
    page.keyboard.press("ArrowRight")
    expect(page.locator("#partPosition")).to_have_text("2 / 30")
    page.fill("#partSearch","Rear")
    expect(page.locator(".partTile")).to_have_count(180)
    page.fill("#partSearch","absent")
    expect(page.locator("#partGrid")).to_contain_text("No matching")
    page.click("#wholeModel")
    page.locator(".partTile").last.click()
    expect(page.locator("#partPosition")).to_have_text("360 / 360")
    page.wait_for_function("()=>document.querySelector('.partTile:last-child img').naturalWidth>0")
    assert page.locator(".partTile img[src]").count()<40
    page.click("#expand")
    page.wait_for_function("()=>document.querySelector('#partGrid').scrollTop>0")
    page.keyboard.press("ArrowRight")
    expect(page.locator("#partPosition")).to_have_text("1 / 360")
    page.keyboard.press("Escape")
    page.click("#toggleParts")
    page.click("#wholeModel")
    page.click("#toggleParts")
    expect(page.locator(".partTile")).to_have_count(360)
    page.locator(".tile",has_text="single").first.click()
    expect(page.locator("#modelTools")).to_be_hidden()
    page.get_by_role("button",name="Play",exact=True).click()
    if has_game:
        page.click('nav [data-category="Characters"]')
        for name,total in [("filled",36),("socket",37)]:
            open_model(name,total)
            page.click("#baseModel")
            expect(page.locator("#baseModel")).to_have_attribute("aria-pressed","true")
            page.click("#wholeModel")
            page.click("#expand")
            page.wait_for_function("()=>document.querySelectorAll('.partTile img[src]').length>=12")
            page.wait_for_timeout(500)
            page.screenshot(path=OUT/f"{name}-parts.png")
            page.fill("#partSearch","hair")
            expect(page.locator(".partTile")).to_have_count(7)
            pixels=visible_pixels(page)
            assert min(pixels)>300,pixels
            page.locator(".partTile").nth(5).click()
            expect(page.locator("#currentPart")).to_have_text("Hair 6")
            page.screenshot(path=OUT/f"{name}-hair.png")
            page.keyboard.press("Escape")
            expect(page.locator("#partSearch")).to_have_value("hair")
            expect(page.locator("#currentPart")).to_have_text("Hair 6")
            page.keyboard.press("ArrowLeft")
            expect(page.locator("#currentPart")).to_have_text("Hair 5")
            page.set_viewport_size(dict(width=390,height=844))
            page.click("#expand")
            assert page.evaluate("document.querySelector('#full').scrollWidth<=innerWidth")
            page.screenshot(path=OUT/f"{name}-narrow.png")
            page.keyboard.press("Escape")
            page.set_viewport_size(dict(width=1440,height=860))
    assert not errors,errors
    print("Passed 360 objects, multi-material nodes, nested groups, duplicate names, lazy loading, keyboard and single model.")
    if has_game:
        print("Passed Socket, Filled, base model, seven rendered hairstyles each, filters, fullscreen and narrow layout.")


def main():
    OUT.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory() as t, sync_playwright() as runner:
        temp=Path(t)
        root=temp/"Library"
        assets=root/"assets"
        assets.mkdir(parents=True)
        source=ROOT/"assets/Studio/Mikky/Characters/Approved/elf"
        if source.exists():
            shutil.copytree(source,assets/"Characters",ignore=shutil.ignore_patterns("*.import"))
        (assets/"assembly.glb").write_bytes(assembly())
        (assets/"single.glb").write_bytes(animated())
        with LocalServer(root,0,profile=temp/"profile") as server:
            threading.Thread(target=server.serve_forever,daemon=True).start()
            browser=runner.chromium.launch(executable_path=str(EDGE),headless=True,args=["--enable-unsafe-swiftshader"])
            page=browser.new_page(viewport=dict(width=1440,height=860))
            try:
                check(page,server,source.exists())
            except Exception:
                page.screenshot(path=OUT/"parts-failure.png")
                raise
            finally:
                browser.close()
                server.shutdown()


if __name__=="__main__":
    main()

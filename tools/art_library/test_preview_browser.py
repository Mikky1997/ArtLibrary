from test_team_browser import *
import shutil,subprocess,hashlib,time
import previews,transfers
from test_sharing import git

class LibraryGit(Fixture):
    def __init__(self):
        super().__init__()
        self.delay=False
    def tree(self,*args,**kwargs):
        result=super().tree(*args,**kwargs)
        for e in result["tree"]:
            if e["type"]=="blob":
                data=self.files[URLS[0]][e["sha"]]
                e["name"]=e["sha"]
                e["sha"]=hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()
        return result
    def blob(self,url,entry):
        self.reads.append(entry["name"])
        if self.delay and entry["name"].endswith(".glb"):
            for _ in range(60):
                transfers.advance(65536)
                time.sleep(.075)
        return self.files[url][entry["name"]]

def check(temp, runner, api):
    root=temp/"MyARPG"
    assets=root/"assets"
    roster=assets/"Characters"
    source=ROOT/"assets/Studio/Mikky/Characters/Approved/elf"
    if source.is_dir():
        shutil.copytree(source,roster,ignore=shutil.ignore_patterns('*.import'))
    else:
        for name in ['socket','filled']:
            folder=roster/name
            folder.mkdir(parents=True)
            (folder/(name+'.glb')).write_bytes(animated(parts=True))
    (assets/"Reference.png").write_bytes(image())
    (assets/"Private.png").write_bytes(image())
    (root/".gitignore").write_text("Private.png\n")
    git(root,"init","-b","main")
    directory=assets/previews.FOLDER
    with LocalServer(root,0,profile=temp/"profile",api=api) as server:
        threading.Thread(target=server.serve_forever,daemon=True).start()
        browser=runner.chromium.launch(executable_path=str(EDGE),headless=True,args=['--enable-unsafe-swiftshader'])
        page=browser.new_page(viewport=dict(width=1430,height=830))
        page.set_default_timeout(9500)
        button=lambda name:page.get_by_role('button',name=name,exact=True)
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('console',lambda m:print(m.text[:133]) if m.type=='warning' and 'thumbnail' in m.text.lower() else None)
        try:
            page.goto(server.url)
            button("Library settings").click()
            cache=page.get_by_label("Preview cache")
            expect(cache).to_have_value("256")
            assert not directory.exists()
            page.get_by_label("Share thumbnails").check()
            cache.select_option("1024")
            page.screenshot(path=OUT/'preview-settings.png')
            button("Save").click()
            for _ in range(130):
                if len(list(directory.glob('*.webp')))==3:break
                page.wait_for_timeout(100)
            assert len(list(directory.glob('*.webp')))==3,list(directory.rglob("*"))
            assert previews.key("Private.png") not in (directory/'index.json').read_text()
            page.reload()
            button("Library settings").click()
            expect(cache).to_have_value("1024")
            expect(page.get_by_label("Share thumbnails")).to_be_checked()
            button('Cancel').click()
            for name in git(root,"ls-files","-oz","--exclude-standard").decode().split('\0'):
                if name:api.files[URLS[0]][name]=(root/name).read_bytes()
            page.set_viewport_size(dict(width=390,height=844))
            button("Library settings").click()
            assert page.locator('#actionDialog').evaluate("e=>e.scrollWidth<=e.clientWidth")
            page.screenshot(path=OUT/'preview-compact.png')
            button("Cancel").click()
            page.set_viewport_size(dict(width=1430,height=830))
            button("Add library").click()
            button("Add GitHub repository").click()
            page.get_by_label("GitHub repository",exact=True).fill(URLS[0])
            button("Continue").click()
            button("Open repository").click()
            expect(page.locator('#source')).to_contain_text('Read only')
            page.wait_for_function("()=>document.querySelectorAll('.tile img').length===3 && [...document.querySelectorAll('.tile img')].every(i=>i.naturalWidth>0)")
            assert api.reads and all('/.artlibrary/previews/' in f for f in api.reads),api.reads
            print("Before click",api.reads)
            page.screenshot(path=OUT/'shared-grid.png')
            api.delay=True
            page.locator('.tile',has_text="socket").first.click()
            page.wait_for_function("()=>document.querySelector('#previewDownload progress').value>0")
            page.screenshot(path=OUT/'download-progress.png')
            button("Cancel download").click()
            button('Retry').wait_for()
            api.delay=False
            button('Retry').click()
            expect(page.locator("#modelTools select")).to_be_visible(timeout=13000)
            page.wait_for_timeout(280)
            page.screenshot(path=OUT/'shared-socket.png')
            assert sum(n.endswith(".webp") for n in api.reads)==3,api.reads
            button("Library settings").click()
            expect(button("Clear cache")).to_be_enabled()
            button("Clear cache").click()
            expect(button("Clear cache")).to_be_disabled()
            cache.select_option('512')
            button("Save").click()
            button("Copy to library").click()
            page.get_by_label('New subfolder').fill("New copy")
            api.delay=True
            button('Copy').click()
            button('Cancel download').click()
            expect(page.locator('#actionDialog .error')).to_contain_text('cancelled')
            assert not list(assets.rglob('New copy'))
            api.delay=False
            button('Copy').click()
            expect(page.locator('#actionDialog')).to_be_hidden()
            assert list(assets.rglob('New copy'))
            assert not errors,errors
            print('PASS · sharing, ignored files, cache limits, lazy remote thumbnails, progress, cancelled and retried model and copy.')
        except Exception:
            page.screenshot(path=OUT/'preview-error.png')
            print(page.locator('body').inner_text()[-470:],errors)
            raise
        finally:
            browser.close()
            server.shutdown()

if __name__=="__main__":
    OUT.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory() as t, sync_playwright() as runner:
        check(Path(t),runner,LibraryGit())

"""GitHub fixtures are completely offline. Only disposable local checkouts are changed."""
from hashlib import sha1
from http.client import HTTPConnection
import json
from pathlib import Path
import subprocess
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch

from changes import Locked
from github import GitHub, address
from libraries import Libraries, ReadOnly
from server import LocalServer, existing_browser_server, main
from sharing import copy_local
from test_catalog import image, model
from test_workflow import package

URLS = ["https://github.com/"+name for name in ["Bego/Game","Mikky/Game","Ari/Artwork",
        "Ada/Another-long-project","Team/Backgrounds","Team/Effects","Team/People","Team/Animals"]]


class Fixture:
    """The same API as github.GitHub. No methods for publication or local cloning."""
    def __init__(self):
        self.files={url:{} for url in URLS}
        self.write={URLS[1]}
        self.offline=False
        self.calls=[]
        self.reads=[]
        self.truncated=False
        self.fail=""

    def repository(self,url):
        self.calls.append(url)
        if self.offline:
            raise Locked("Access lost")
        return dict(id=URLS.index(url)+1,permissions=dict(pull=True,push=url in self.write),default_branch="main")

    def root_tree(self,url,branch):
        assert branch=="main"
        return "/"

    def tree(self,url,sha,recursive=False):
        if recursive and self.truncated:
            return dict(tree=[],truncated=True)
        prefix=sha[1:]
        entries={}
        for name,data in self.files[url].items():
            if not name.startswith(prefix):
                continue
            rel=name[len(prefix):]
            parts=rel.split("/")
            for i in range(1,len(parts)):
                sub="/".join(parts[:i])
                entries[sub]=dict(type="tree",path=sub,sha=sha+sub+"/")
                if not recursive:
                    break
            else:
                entries[rel]=dict(type="blob",path=rel,sha=name,size=len(data),mode="100644")
        return {"tree":list(entries.values())}

    def blob(self,url,entry):
        name=entry["sha"]
        self.reads.append(name)
        if name==self.fail:
            raise Locked("Interrupted download")
        return self.files[url][name]


def git(path,*args):
    return subprocess.check_output(["git","-c","user.name=Test","-c","user.email=art@example.invalid",
                                    "-c","core.hooksPath=NUL",*args],cwd=path,stderr=subprocess.PIPE)


def create_checkout(path):
    (path/"Assets").mkdir(parents=True)
    (path/"Assets/Dagger.glb").write_bytes(model())
    git(path,"init","-b","main")
    git(path,"remote","add","origin",URLS[1]+".git")
    git(path,"add","Assets")
    git(path,"commit","-m","Fixture")


class RepositoryTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        (self.root/"assets/Pets").mkdir(parents=True)
        self.api=Fixture()
        self.files=self.api.files[URLS[0]]
        self.files.update({"assets/Pets/Fox.glb":model(),"notes.txt":b"ignored",
                           "Game/art/Paint.png":image()})
        self.api.files[URLS[1]]["Assets/Dagger.glb"]=model()
        self.server=LocalServer(self.root,0,profile=self.root/"profile",api=self.api)
        self.hub=self.server.libraries
        self.addCleanup(self.server.server_close)
        self.local=self.hub.view("local")

    def open(self,n=0,**settings):
        key=self.hub.open_repo(dict(url=URLS[n],**settings))["tab"]
        return self.hub.view(key)

    def test_roots_restored_offline_and_stale_scope(self):
        self.assertFalse(self.api.calls)
        self.assertEqual(self.hub.options(dict(url=URLS[0]))["suggested"],"assets")
        self.assertEqual(self.hub.options(dict(url=URLS[1]))["suggested"],"Assets")
        self.api.truncated=True
        first=self.open()
        self.assertEqual(first.snapshot()["items"][0]["path"],"Pets/Fox.glb")
        self.assertEqual(len(self.open(folder="").snapshot()["items"]),2)
        self.assertEqual(self.open(folder="Game/art").snapshot()["items"][0]["path"],"Paint.png")
        self.assertEqual([tab["kind"] for tab in self.hub.tabs()],["local","github"])
        with self.assertRaises(Locked):
            self.hub.view(first.key,first.scope)
        self.assertFalse(self.api.reads)
        self.api.calls.clear()
        self.api.offline=True
        restored=Libraries(self.root,self.root/"profile",self.api)
        self.addCleanup(restored.close)
        self.assertFalse(self.api.calls)
        self.assertEqual(restored.tabs()[1]["folder"],"Game/art")
        with self.assertRaisesRegex(Locked,"Access lost"):
            restored.open_repo(dict(tab=first.key))
        restored.remove(dict(tab=first.key))
        restored.view("local").catalog.import_file("Pets","Local.png",image())
        self.assertTrue((self.root/"assets/Pets/Local.png").exists())

    def test_offline_startup_skips_disconnected_cached_tab(self):
        drive=self.root/"Removable"
        drive.mkdir()
        key=self.hub.local(drive)["tab"]
        drive.rename(self.root/"Disconnected")
        self.assertIs(self.hub.startup(),self.local)
        self.assertIn(key,self.hub.records)
        (self.root/"Disconnected").rename(drive)
        self.assertEqual(self.hub.startup().key,key)
        self.assertFalse(self.api.calls)

    def test_read_only_server_enforcement(self):
        Thread(target=self.server.serve_forever,daemon=True).start()
        self.addCleanup(self.server.shutdown)
        tab=self.open()
        other=self.open(1)
        def request(path,body,view=tab):
            conn=HTTPConnection(*self.server.server_address,timeout=8)
            try:
                conn.request("POST",f"/api/{path}?tab={view.key}&scope={view.scope}&name=Bad.png",
                             body if isinstance(body,bytes) else json.dumps(body),
                             {"Origin":self.server.url,"X-Local-Token":self.server.token})
                res=conn.getresponse()
                res.read()
                return res.status
            finally:
                conn.close()
        row=tab.snapshot()["items"][0]
        for op in ("delete","approve","unapprove","move","rename","undo"):
            self.assertEqual(request("change",dict(row,action=op)),403)
        for op in ("import","package","folder","inspect"):
            self.assertEqual(request(op,image()),403)
        for target in (tab,other):
            self.assertEqual(request("copy",dict(row,destination=target.key,destinationScope=target.scope)),403)
        with self.assertRaises(ReadOnly):
            self.open(checkout=str(self.root))
        self.assertFalse(self.api.reads)
        self.assertEqual(request("copy",dict(row,destination="local",destinationScope=self.local.scope,folder="Pets")),201)
        self.assertEqual((self.root/"assets/Pets/Fox.glb").read_bytes(),model())
        self.assertEqual(self.files["assets/Pets/Fox.glb"],model())

    def test_fbx_and_linked_glb_dependency_copy(self):
        fbx=b'FBXHeaderExtension: FBXVersion: 7400 Geometry Vertices "cat.fbm/paint.png"'
        self.files.update({"assets/Pets/cat.fbx":fbx,"assets/Pets/cat.fbm/paint.png":image(),
                           "assets/Pets/Fox.glb.studio.json":json.dumps({"textures":[
                               {"file":"../Textures/fur.png","role":"Base color"}]}).encode(),
                           "assets/Textures/fur.png":image()})
        remote=self.open().remote
        self.assertFalse(self.api.reads)
        rows={r["name"]:r for r in remote.snapshot()["items"]}
        for name in ("cat","Fox"):
            row=rows[name]
            remote.media(row["id"],row["version"])
            with self.assertRaises(Locked):
                remote.media(row["id"],"stale")
            remote.copy(dict(row,folder="Pets",subfolder=name),self.local.catalog)
            with self.assertRaises(FileExistsError):
                remote.copy(dict(row,folder="Pets",subfolder=name),self.local.catalog)
        self.files.clear()
        self.assertEqual((self.root/"assets/Pets/cat/cat.fbm/paint.png").read_bytes(),image())
        self.assertEqual((self.root/"assets/Pets/Fox/Textures/fur.png").read_bytes(),image())
        self.assertEqual([r["textures"] for r in self.local.snapshot(True)["items"]],[1,1])

    def test_broken_and_escaping_packages(self):
        self.files.update({"assets/Pets/Fox.glb.studio.json":b'{"textures":[{"file":"../../bad.png","role":"Test"}]}',
                           "assets/Pets/cat.fbx":b'FBXHeaderExtension: FBXVersion: 7400 Geometry Vertices "cat.fbm/paint.png"',
                           "assets/Pets/Private/paint.png":image()})
        remote=self.open().remote
        for row in remote.snapshot()["items"]:
            if row["format"] in {"FBX","GLB"}:
                with self.assertRaises(Locked):
                    remote.copy(dict(row,folder="Pets"),self.local.catalog)
            with self.assertRaises(ValueError):
                remote.copy(dict(row,folder="Pets",subfolder="../escape"),self.local.catalog)
        self.assertFalse(list((self.root/"assets/Pets").iterdir()))

    def test_windows_case_for_remote_settings_and_companion_folders(self):
        side="assets/Pets/FOX.GLB.STUDIO.JSON"
        self.files[side]=json.dumps(dict(textures=[dict(file="paint.png",role="Base color")])).encode()
        self.files["assets/Pets/Paint.png"]=image()
        self.files["assets/Pets/Cat.fbx"]=b"FBXHeaderExtension: FBXVersion: 7400 Geometry Vertices"
        self.files["assets/Pets/CAT.FBM/Paint.png"]=image()
        remote=self.open().remote
        rows={r["name"]:r for r in remote.snapshot()["items"]}
        for name in ("Fox","Cat"):
            remote.copy(dict(rows[name],folder="Pets",subfolder=name),self.local.catalog)
        self.assertEqual((self.root/"assets/Pets/Fox/Paint.png").read_bytes(),image())
        self.assertEqual((self.root/"assets/Pets/Cat/CAT.FBM/Paint.png").read_bytes(),image())
        self.files["assets/Pets/Fox.glb.studio.json"]=b"{}"
        remote=self.open(folder="").remote
        fox=next(r for r in remote.snapshot()["items"] if r["name"]=="Fox")
        with self.assertRaisesRegex(Locked,"conflict"):
            remote.copy(dict(fox,folder="Pets",subfolder="Bad"),self.local.catalog)
        self.assertFalse((self.root/"assets/Pets/Bad").exists())

    def test_recording_and_reusable_effect(self):
        files=[("Preview.mp4",b"0000ftypisom"),("Fire.tscn",b'[gd_scene]\n[ext_resource path="Textures/test.png"]'),
               ("Fire.gdshader",b"shader_type spatial;"),("Textures/test.png",image())]
        prefix="assets/Visual Effects/Fireball/"
        self.files.update({prefix+n:d for n,d in files})
        remote=self.open().remote
        lib=self.local.catalog
        lib.new_category("Visual Effects")
        row=next(r for r in remote.snapshot()["items"] if r.get("effect"))
        self.assertEqual(len(row["sources"]),3)
        self.api.fail=prefix+"Textures/test.png"
        with self.assertRaisesRegex(Locked,"Interrupted"):
            remote.copy(dict(row,folder="Visual Effects"),lib)
        self.assertFalse(list(lib.assets.rglob("Preview.mp4")))
        self.api.fail=""
        remote.copy(dict(row,folder="Visual Effects"),lib)
        dest=lib.assets/"Visual Effects/Fireball"
        for name,data in files:
            self.assertEqual((dest/name).read_bytes(),data)
        (dest/"Textures/test.png").unlink()
        item,=lib.snapshot(True)["items"]
        self.assertTrue(item["missing"])
        with self.assertRaises(ValueError):
            lib.import_folder("Visual Effects","Bad",package([files[0],("fx.tscn",b"[gd_scene] script = 3")]))

    def test_checkout_branch_during_edit_and_revocation(self):
        checkout=self.root/"work"
        create_checkout(checkout)
        git(checkout,"branch","experiment")
        with self.assertRaises(Locked):
            self.open(1,folder="Assets",checkout=str(self.root))
        with self.assertRaisesRegex(Locked,"different"):
            self.api.write.add(URLS[0])
            self.open(0,folder="assets",checkout=str(checkout))
        tab=self.open(1,folder="Assets",checkout=str(checkout))
        row,=tab.snapshot()["items"]
        self.hub.view(tab.key,tab.scope,edit=True)
        scan=tab.changes.check
        def switch_after_scan():
            value=scan()
            git(checkout,"switch","experiment")
            return value
        with patch.object(tab.changes,"check",switch_after_scan), self.assertRaisesRegex(Locked,"checkout changed"):
            tab.changes.apply(dict(row,action="delete"))
        self.assertEqual((checkout/"Assets/Dagger.glb").read_bytes(),model())
        tab=self.open(1)
        self.assertEqual(tab.branch,"experiment")
        edit=self.hub.view(tab.key,tab.scope,edit=True)
        edit.catalog.import_file("","Art.png",image())
        self.assertTrue((checkout/"Assets/Art.png").is_file())
        self.assertFalse((self.root/"assets/Art.png").exists())
        self.api.write.clear()
        with self.assertRaises(ReadOnly):
            self.hub.view(tab.key,tab.scope,edit=True)
        self.assertTrue(self.open(1).remote)
        self.assertEqual(git(checkout,"rev-list","--count","HEAD").strip(),b"1")

    def test_saved_tabs_legacy_migration_reorder_and_close(self):
        legacy = self.hub.profile.parent/"libraries.json"
        legacy.parent.mkdir(parents=True,exist_ok=True)
        legacy.write_text(json.dumps({"local":str(self.root/"assets"),
                                      "repos":{"1":{"url":URLS[0],"folder":"assets","checkout":""}}}))
        api = Fixture()
        api.offline = True
        hub = Libraries(self.root,legacy.parent,api)
        self.addCleanup(hub.close)
        self.assertFalse(hub.views)
        first = hub.startup()
        self.assertEqual(first.catalog.assets,self.root/"assets")
        other = self.root/"Project B/Art"
        other.mkdir(parents=True)
        key = hub.local(other)["tab"]
        self.assertEqual(key,hub.local(other)["tab"])
        order = [key,"1",first.key]
        hub.arrange(dict(tab=key,name="Custom art",order=order))
        with self.assertRaises(Locked):
            hub.arrange(dict(tab=key,order=[key,key,first.key]))
        restored = Libraries(self.root,legacy.parent,api)
        self.addCleanup(restored.close)
        self.assertEqual(restored.startup().key,key)
        self.assertEqual([t["tab"] for t in restored.tabs()],order)
        self.assertEqual(restored.tabs()[0]["name"],"Custom art")
        self.assertFalse(api.calls)
        for k in order:
            restored.remove({"tab":k})
        blank = Libraries(self.root,legacy.parent,api)
        self.addCleanup(blank.close)
        self.assertIsNone(blank.startup())
        self.assertFalse(blank.tabs())
        self.assertTrue(legacy.is_file() and other.is_dir() and (self.root/"assets").is_dir())

    def test_same_name_reorder_and_stale_destination_during_copy(self):
        src=self.root/"assets/Pets"
        (src/"wolf.glb").write_bytes(model())
        (src/"wolf.glb.studio.json").write_text(json.dumps(dict(textures=[dict(file="fur.png",role="Base color")])))
        (src/"fur.png").write_bytes(image())
        (src/"wolf.glb.import").write_text("project-specific")
        row,=self.local.snapshot()["items"]
        one,two=(self.root/n/"Art" for n in ["One","Two"])
        for p in (one,two):
            p.mkdir(parents=True)
        a,b=(self.hub.local(p)["tab"] for p in [one,two])
        primary=self.hub.view(a)
        def reorder():
            self.hub.arrange({"tab":a,"order":[b,"local",a],"name":"New tab name"})
        copy_local(self.local.catalog,dict(row,folder=""),primary.catalog,reorder)
        self.assertEqual((one/"fur.png").read_bytes(),image())
        self.assertFalse((one/"wolf.glb.import").exists())
        self.assertEqual(primary.snapshot(True)["items"][0]["textures"],1)
        self.assertTrue((src/"wolf.glb").is_file())
        with self.assertRaises(FileExistsError):
            copy_local(self.local.catalog,dict(row,folder=""),primary.catalog,reorder)
        previous=self.hub.view(b)
        def reopen():
            self.hub.remove(dict(tab=b))
            self.hub.local(two)
        with self.assertRaisesRegex(Locked,"changed"):
            copy_local(self.local.catalog,dict(row,folder=""),previous.catalog,reopen)
        self.assertFalse(list(two.iterdir()))
        with self.assertRaises(Locked):
            self.hub.view(b,previous.scope,edit=True)
        (src/"fur.png").unlink()
        with self.assertRaises(Locked):
            copy_local(self.local.catalog,dict(row,folder=""),primary.catalog,reorder)

    def test_local_fbx_effect_and_game_records(self):
        projects=[]
        for name in ("A","B"):
            root=self.root/name
            (root/"assets/Visual Effects").mkdir(parents=True)
            (root/"project.godot").write_text("config_version=5")
            projects.append(self.hub.view(self.hub.local(root/"assets")["tab"]))
        origin,target=projects
        a,b=origin.catalog.assets,target.catalog.assets
        (a/"Cat.fbx").write_bytes(b'FBXHeaderExtension: FBXVersion: 7400 Geometry Vertices "Cat.fbm/eyes.png"')
        (a/"Cat.fbm").mkdir()
        (a/"Cat.fbm/eyes.png").write_bytes(image())
        (a.parent/"only_a.tscn").write_text('[gd_scene format=3]\\n[ext_resource path="res://assets/Cat.fbx" id="a"]')
        fire=a/"Visual Effects/Fire"
        fire.mkdir()
        (fire/"Preview.mp4").write_bytes(b"0000ftypisom")
        (fire/"Fire.tscn").write_bytes(b'[gd_scene]\\n[ext_resource path="res://assets/Visual Effects/Fire/Smoke.png"]')
        (fire/"Smoke.png").write_bytes(image())
        for row in origin.catalog.snapshot(True)["items"]:
            effect=row.get("effect")
            copy_local(origin.catalog,dict(row,folder="Visual Effects" if effect else "",
                                           subfolder="Approved" if effect else ""),target.catalog,lambda:None)
        self.assertEqual((b/"Cat.fbm/eyes.png").read_bytes(),image())
        self.assertIn("res://assets/Visual Effects/Approved/Fire/Smoke.png",
                      (b/"Visual Effects/Approved/Fire/Fire.tscn").read_text())
        self.assertNotEqual(origin.changes.index.path,target.changes.index.path)
        for project,used in ((origin,True),(target,False)):
            report=project.changes.check()
            uid=next(r["id"] for r in project.catalog.rows.values() if r["format"]=="FBX")
            self.assertEqual(bool(report["uses"].get(uid)),used)

    def test_web_launch_reuses_only_this_installation(self):
        Thread(target=self.server.serve_forever,daemon=True).start()
        self.addCleanup(self.server.shutdown)
        port=self.server.server_port
        self.assertIsNone(existing_browser_server(self.root/"other",port))
        with patch("server.webbrowser.open") as launch, patch("sys.argv",[
                "server.py","--root",str(self.root),"--profile",str(self.root/"profile"),"--port",str(port)]):
            main()
            launch.assert_called_once_with(self.server.url+"/")
        with patch("server.webbrowser.open") as launch, patch("sys.argv",[
                "server.py","--root",str(self.root),"--profile",str(self.root/"browser"),
                "--port","0","--idle-seconds","1"]):
            main()
            self.assertTrue(launch.call_args.args[0].startswith("http://127.0.0.1:"))

    def test_transport_contract(self):
        data=image()
        sha=sha1(f"blob {len(data)}\0".encode()+data).hexdigest()
        with patch("github.credential",return_value=b"stub"),patch("github.http.client.HTTPSConnection") as connection:
            client=GitHub()
            response=connection.return_value.getresponse.return_value
            response.status=200
            response.read.side_effect=[json.dumps(dict(full_name="Bego/Game",permissions=dict(pull=True))).encode(),
                json.dumps({"object":{"sha":sha}}).encode(),json.dumps({"tree":{"sha":sha}}).encode(),
                data,b"wrong"]
            client.repository(URLS[0])
            self.assertEqual(client.root_tree(URLS[0],"main"),sha)
            self.assertEqual(client.blob(URLS[0],dict(size=len(data),sha=sha)),data)
            with self.assertRaisesRegex(Locked,"revision"):
                client.blob(URLS[0],dict(size=len(data),sha=sha))
            self.assertTrue(all(c.args[0]=="GET" and "stub" not in c.args[1]
                                 for c in connection.return_value.request.call_args_list))
        for bad in ("file:///tmp","-arg","https://name:secret@github.com/a/b","https://example.org/a/b"):
            with self.assertRaises(ValueError):
                address(bad)
        self.assertEqual(address(URLS[0]+".git"),URLS[0])


if __name__=="__main__":
    unittest.main()

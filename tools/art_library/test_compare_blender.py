"""Validate selections and batch publication. All files and accounts are disposable."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import uuid

import blender_bridge as bridge
from changes import Locked
from libraries import Libraries
from test_catalog import image, model
from test_sharing import Fixture, URLS


class BlenderTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.assets = self.root/"assets"
        self.assets.mkdir()
        self.api = Fixture()
        self.files = self.api.files[URLS[0]]
        self.hub = Libraries(self.root, self.root/"settings", self.api)
        self.addCleanup(self.hub.close)
        self.local = self.hub.startup()
        self.files.update({"assets/"+name+"/Creature.glb": model() for name in ("A","B")})
        self.files["assets/A/Creature.glb.studio.json"] = json.dumps({
            "textures":[{"file":"../skin/paint.png","role":"Base color"}]}).encode()
        self.files["assets/skin/paint.png"] = image()
        self.files["assets/B/paint.png"] = image()
        self.files["assets/B/Creature.glb.studio.json"] = json.dumps({
            "textures":[{"file":"paint.png","role":"Base color"}]}).encode()
        exe = patch.object(bridge,"executable",return_value="unused")
        self.addCleanup(exe.stop)
        exe.start()
        launch = patch.object(bridge,"launch")
        self.addCleanup(launch.stop)
        self.launch = launch.start()

    def connect(self):
        tab = self.hub.open_repo({"url":URLS[0],"folder":"assets"})["tab"]
        self.view = self.hub.view(tab)
        rows = [r for r in self.view.snapshot()["items"] if r["format"]=="GLB"]
        self.req = dict(models=rows,mode="temporary",destination=self.local.key,
                        destinationScope=self.local.scope,folder="")

    def run_request(self):
        return bridge.open_models(self.hub,self.view.key,self.view.scope,self.req)

    def test_separate_packed_inputs(self):
        self.connect()
        def verify(_, job, models):
            paths = [Path(m["maps"][0]["file"]) for m in models]
            self.assertNotEqual(paths[0], paths[1])
            self.assertTrue(all(p.is_relative_to(job) and p.read_bytes()==image() for p in paths))
        self.launch.side_effect=verify
        self.assertEqual(self.run_request()["opened"],2)
        self.assertFalse(self.launch.call_args.args[1].exists())
        self.assertEqual(list(self.assets.iterdir()),[])

    def test_permanent_group_collision(self):
        self.connect()
        self.req["mode"]="download"
        existing=self.assets/"02 Creature/paint.png"
        existing.parent.mkdir()
        existing.write_bytes(b"mine")
        with self.assertRaises(FileExistsError):
            self.run_request()
        self.assertFalse((self.assets/"01 Creature").exists())
        self.assertEqual(existing.read_bytes(),b"mine")
        self.launch.assert_not_called()
        self.req["subfolder"]="new"
        self.assertEqual(self.run_request()["opened"],2)
        models=self.launch.call_args.args[2]
        self.assertEqual(len(list((self.assets/"new").rglob("*.glb"))),2)
        for m in models:
            self.assertTrue(Path(m["file"]).is_file() and Path(m["maps"][0]["file"]).is_file())
        self.assertEqual(existing.read_bytes(),b"mine")

    def test_unsafe_selection_and_scope(self):
        self.connect()
        first,second=self.req["models"]
        for bad in [[],[first]*4,[first,first],[dict(first,version="old")],
                    [dict(second,path="../test.glb")],[dict(first,id="bogus")]]:
            self.req["models"]=bad
            with self.assertRaises((KeyError,ValueError)):
                self.run_request()
        self.req.update(mode="download",models=[first],destinationScope="expired")
        with self.assertRaises(Locked):
            self.run_request()
        self.launch.assert_not_called()
        self.assertEqual(list(self.assets.iterdir()),[])

    def test_missing_dependency_and_invalid_path(self):
        del self.files["assets/skin/paint.png"]
        self.connect()
        with self.assertRaises(Locked):
            self.run_request()
        self.req.update(mode="download",models=self.req["models"][1:],subfolder="../escape")
        with self.assertRaises(ValueError):
            self.run_request()
        self.launch.assert_not_called()

    def test_changed_local_model(self):
        path=self.assets/"old.glb"
        path.write_bytes(model())
        self.view=self.local
        self.req=dict(mode="local",models=self.view.snapshot(True)["items"])
        path.write_bytes(b"changed")
        with self.assertRaises(Locked):
            self.run_request()
        self.launch.assert_not_called()

    def test_cancelled_before_download(self):
        self.connect()
        with patch.object(bridge.transfers,"advance",side_effect=ValueError("Download cancelled.")):
            with self.assertRaisesRegex(ValueError,"cancelled"):
                self.run_request()
        self.launch.assert_not_called()
        self.assertFalse(list(self.assets.iterdir()))

    def test_no_blender(self):
        self.connect()
        bridge.executable.side_effect=Locked("Blender was not found.")
        with self.assertRaisesRegex(Locked,"Blender was not found"):
            self.run_request()
        self.launch.assert_not_called()


def windowed_rig(exe, root, rig):
    """Exercise Blender's actual window context on a private, never activated desktop."""
    import win32con
    import win32event
    import win32process
    import win32service

    name = "ArtLibraryTest"+uuid.uuid4().hex
    desktop = win32service.CreateDesktop(name, 0, win32con.GENERIC_ALL, None)
    startup = win32process.STARTUPINFO()
    startup.lpDesktop = name
    env = dict(os.environ, BLENDER_USER_CONFIG=str(root/"config"), BLENDER_USER_SCRIPTS=str(root/"scripts"))
    manifest = root/"models.json"
    manifest.write_text(json.dumps([dict(file=str(rig), name="Rig", maps=[])]), encoding="utf-8")
    script = Path(__file__).resolve().with_name("blender_import.py")
    check = """import bpy
assert bpy.context.window and not bpy.app.background
rig, = [o for o in bpy.data.objects if o.type == 'ARMATURE']
mesh, = [o for o in bpy.data.objects if o.type == 'MESH']
assert len(rig.data.bones) == 1 and mesh.find_armature() == rig
assert len(mesh.data.loop_triangles) == 12
bpy.app.timers.register(lambda: bpy.ops.wm.quit_blender() and None, first_interval=0.25)
"""
    args = [exe, "--factory-startup", "--disable-autoexec", "--python-exit-code", "3",
            "--python", script, "--python-expr", check, "--", manifest]
    process, thread, _, _ = win32process.CreateProcess(str(exe), subprocess.list2cmdline(args), None, None,
        False, subprocess.CREATE_NO_WINDOW, env, str(exe.parent), startup)
    try:
        if win32event.WaitForSingleObject(process, 60000) != win32con.WAIT_OBJECT_0:
            win32process.TerminateProcess(process, 1)
            win32event.WaitForSingleObject(process, 5000)
            raise TimeoutError("Windowed Blender test did not exit.")
        result = json.loads((root/"result.json").read_text(encoding="utf-8"))
        assert result.get("ok") and win32process.GetExitCodeProcess(process) == 0, result
        print("Passed windowed Blender rig import on isolated desktop.")
    finally:
        thread.Close()
        process.Close()
        del desktop


def headless_blender(windowed=False):
    """Optional real Blender run. Run this script directly with Playwright and Pillow."""
    from test_team_browser import animated
    exe=bridge.executable(Path(__file__).resolve().parent)
    with tempfile.TemporaryDirectory() as t:
        root=Path(t)
        def blender(*args):
            result=subprocess.run([exe,"--background","--factory-startup","--disable-autoexec",
                                   "--python-exit-code","3",*args],cwd=root,
                                  stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                                  creationflags=subprocess.CREATE_NO_WINDOW,timeout=90)
            if result.returncode:
                raise AssertionError(result.stdout.decode(errors="replace"))
        fbx=root/"model.fbx"
        rig=root/"rig.glb"
        paint=root/"paint.png"
        paint.write_bytes(image())
        blender("--python-expr",f"""import bpy
mat=bpy.data.materials.new("Paint")
mat.use_nodes=True
cube=bpy.data.objects["Cube"]
cube.data.materials.clear()
cube.data.materials.append(mat)
node=mat.node_tree.nodes.new("ShaderNodeTexImage")
node.image=bpy.data.images.load({str(paint)!r})
shader=next(n for n in mat.node_tree.nodes if n.type=="BSDF_PRINCIPLED")
mat.node_tree.links.new(node.outputs[0],shader.inputs["Base Color"])
bpy.ops.export_scene.fbx(filepath={str(fbx)!r},object_types={{'MESH'}},path_mode='RELATIVE')
cube.data.materials.clear()
bpy.ops.object.armature_add()
armature=bpy.context.object
cube.parent=armature
cube.modifiers.new("Rig","ARMATURE").object=armature
cube.vertex_groups.new(name=armature.data.bones[0].name).add(list(range(8)),1.0,"REPLACE")
armature.keyframe_insert("location",frame=1)
armature.location.x=0.25
armature.keyframe_insert("location",frame=12)
bpy.ops.export_scene.gltf(filepath={str(rig)!r},export_format="GLB")
""")
        if windowed:
            windowed_rig(exe,root,rig)
        api=Fixture()
        files=api.files[URLS[0]]
        files["assets/paint.png"]=paint.read_bytes()
        paint.unlink()
        files["assets/model.fbx"]=fbx.read_bytes()
        for i in ("A","B"):
            base="assets/"+i+"/"
            files[base+"model.glb"]=rig.read_bytes() if i=="A" else animated()
            files[base+"paint.png"]=image()
            files[base+"detail.png"]=image()
            files[base+"model.glb.studio.json"]=json.dumps({
                "textures":[{"file":"paint.png","role":"Base color"},{"file":"detail.png","role":"Custom mask"}]}).encode()
        hub=Libraries(root,root/"settings",api)
        try:
            tab=hub.open_repo({"url":URLS[0],"folder":"assets"})["tab"]
            view=hub.view(tab)
            rows=[r for r in view.snapshot()["items"] if r["format"] in ("GLB","FBX")]
            saved=root/"Saved.blend"
            popen=subprocess.Popen
            imports=[]
            def background(args,**kwargs):
                if args[0]!=str(exe):
                    return popen(args,**kwargs)
                assert "--disable-autoexec" in args and "--factory-startup" in args
                split=args.index("--")
                save=f"import bpy; bpy.ops.wm.save_as_mainfile(filepath={str(saved)!r})"
                proc=popen([args[0],"--background",*args[1:split],"--python-expr",save,*args[split:]],**kwargs)
                imports.append((proc,Path(args[-1]).parent))
                return proc
            with patch.object(subprocess,"Popen",side_effect=background):
                bridge.open_models(hub,tab,view.scope,dict(models=rows,mode="temporary"))
            (process,job),=imports
            assert process.wait(timeout=90)==0 and not job.exists()
            blender(str(saved),"--python-expr",
                    "import bpy; assert len([o for o in bpy.data.objects if o.type=='MESH'])==3; "
                    "rig,=[o for o in bpy.data.objects if o.type=='ARMATURE']; "
                    "assert len(rig.data.bones)==1 and any(o.find_armature()==rig for o in bpy.data.objects if o.type=='MESH'); "
                    "assert len(bpy.data.collections)>=3; assert len(bpy.data.actions)>=2; "
                    "images=[i for i in bpy.data.images if i.source=='FILE']; "
                    "assert len(images)>=5 and all(i.packed_file and i.size[0]>0 for i in images),list(images); "
                    "assert len([i for i in images if i.name.startswith('detail.png') and i.use_fake_user])==2")
            print("Passed headless Blender import and offline reopen after cleanup, 3 collections, GLB clips and FBX.")
        finally:
            hub.close()


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--windowed",action="store_true",help="Also test an isolated Windows desktop with pywin32.")
    headless_blender(parser.parse_args().windowed)

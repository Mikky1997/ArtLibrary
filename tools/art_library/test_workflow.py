"""Exercise a complete local approval, use, replacement and recovery cycle on disk."""
import json
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest

from test_catalog import Catalog, model, image
from changes import Changes, Locked


def package(files):
    head = json.dumps([{"path":name, "size":len(data)} for name,data in files]).encode()
    return struct.pack("<I",len(head))+head+b"".join(data for _,data in files)


class Workflow(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root/"project.godot").touch()
        self.draft = "Pets/Not Approved"
        (self.root/"assets"/self.draft).mkdir(parents=True)
        self.lib = Catalog(self.root)
        self.changes = Changes(self.lib)
        self.folder = self.lib.assets/"Pets/Approved"
        self.fox = self.lib.import_file(self.draft,"Fox.glb",model())
        self.apply(self.fox,"approve")

    def apply(self, uid, action, **extras):
        self.lib.refresh(True)
        return self.changes.apply(dict(self.lib.rows[uid],action=action,**extras))

    def scene(self, name, path):
        (self.root/name).write_text('[gd_scene format=3]\n[ext_resource path="res://'+path+'" id="a"]\n'
                                    '[node name="Pet"]\nmodel=ExtResource("a")\n')

    def test_scene_chain_stale_scan_and_undo(self):
        other = self.lib.import_file(self.draft,"Bear.glb",model())
        self.apply(other,"approve")
        self.assertFalse(self.changes.check()["uses"])
        paths = [self.lib.rows[u]["path"] for u in (self.fox,other)]
        for name in ("a.tscn","b.tscn"):
            self.scene(name,"assets/"+paths[0])
        for action in ("delete","unapprove","rename","move"):
            with self.assertRaisesRegex(Locked,"In use"):
                self.apply(self.fox,action)
        report = self.changes.check()
        self.assertEqual(len(report["uses"][self.fox]),2)
        self.assertIn("Pet",report["uses"][self.fox][0]["via"][0])
        self.scene("a.tscn","assets/"+paths[1])
        self.assertEqual(len(self.changes.check()["uses"][self.fox]),1)
        with self.assertRaises(Locked):
            self.apply(self.fox,"delete")
        self.scene("b.tscn","assets/"+paths[1])
        report = self.changes.check()
        self.assertNotIn(self.fox,report["uses"])
        self.assertEqual(len(report["uses"][other]),2)
        self.assertTrue(all((self.root/"assets"/p).exists() for p in paths))
        result = self.apply(self.fox,"delete")
        self.assertFalse((self.folder/"Fox.glb").exists())
        self.changes.apply(dict(result,action="undo"))
        self.assertEqual((self.folder/"Fox.glb").read_bytes(),model())

    def test_companion_images_stay_grouped_across_rescans(self):
        (self.folder/"Fox.glb.studio.json").write_text(json.dumps({
            "textures":[{"file":"paint.png","role":"Base color"}]}))
        (self.folder/"paint.png").write_bytes(image())
        for _ in range(4):
            row, = self.lib.snapshot(True)["items"]
            self.assertEqual((row["textures"],len(row["maps"])),(1,1))
        (self.folder/"paint.png").unlink()
        row, = self.lib.snapshot(True)["items"]
        self.assertEqual(row["missing"],["paint.png"])

    def test_folder_import_retains_settings_and_rejects_incomplete_sets(self):
        name="Models/Dog.glb"
        settings=json.dumps(dict(turn=90,textures=[dict(file="../Maps/paint.png",role="Base color")])).encode()
        files=[(name,model()),(name+".studio.json",settings),("Maps/paint.png",image())]
        for bad in (files[:2],files[1:],[(name,model()),(name+".studio.json",b"{")],
                    [(name,model()),(name+".studio.json",settings.replace(b"../",b"../../")),files[2]]):
            with self.assertRaises(ValueError):
                self.lib.import_folder(self.draft,"Download",package(bad))
            self.assertFalse((self.lib.assets/self.draft/"Download").exists())
        uid=self.lib.import_folder(self.draft,"Download",package(files))
        self.lib.refresh(True)
        row=self.lib.rows[uid]
        self.assertEqual((row["turn"],row["textures"],row["missing"]),(90,1,[]))
        side=self.lib.assets/self.draft/"Download"/(name+".studio.json")
        self.assertEqual(side.read_bytes(),settings)
        side.write_bytes(settings.replace(b"90",b"45"))
        with self.assertRaisesRegex(Locked,"changed"):
            self.changes.apply(dict(row,action="delete"))
        self.assertNotEqual(self.lib.rows[uid]["version"],row["version"])

    def test_existing_settings_cannot_attach_to_an_unrelated_model(self):
        side=self.folder/"Fox.glb.studio.json"
        side.write_text('{"turn":90}')
        incoming=self.lib.import_file(self.draft,"Fox.glb",model())
        conflict=self.apply(incoming,"approve")["conflict"]
        self.assertTrue(conflict["companions"])
        with self.assertRaisesRegex(Locked,"settings"):
            self.apply(incoming,"approve",previous=conflict["version"],choice="replace")
        self.apply(incoming,"approve",previous=conflict["version"],choice="both")
        self.assertTrue((self.folder/"Fox 2.glb").is_file())
        self.assertEqual(side.read_text(),'{"turn":90}')
        (self.folder/"Other.glb.studio.json").write_text("{}")
        with self.assertRaisesRegex(Locked,"settings"):
            self.apply(incoming,"rename",name="Other")
        with self.assertRaisesRegex(FileExistsError,"settings"):
            self.lib.import_file("Pets/Approved","Other.glb",model())
        self.assertFalse((self.folder/"Other.glb").exists())

    def test_keep_both_preserves_package_names_and_separates_textures(self):
        for folder in (self.folder,self.lib.assets/self.draft):
            (folder/"Fox.glb").write_bytes(model())
            (folder/"Fox.glb.studio.json").write_text(json.dumps({
                "textures":[dict(file="coat.png",role="Base color")]}))
            (folder/"coat.png").write_bytes(image())
        incoming=self.lib.asset_id(self.lib.assets/self.draft/"Fox.glb",True)
        conflict=self.apply(incoming,"approve")["conflict"]
        (self.folder/"Fox 2").mkdir()
        self.apply(incoming,"approve",previous=conflict["version"],choice="both")
        rows=self.lib.snapshot(True)["items"]
        self.assertEqual({r["path"] for r in rows},{"Pets/Approved/Fox.glb","Pets/Approved/Fox 3/Fox.glb"})
        self.assertEqual(len({r["maps"][0]["id"] for r in rows}),2)
        self.assertTrue(all(not r["missing"] for r in rows))

    def test_partial_metadata_must_not_orphan_a_shared_map(self):
        for name in ("Cat","Dog"):
            (self.folder/(name+".glb")).write_bytes(model())
            (self.folder/(name+".glb.studio.json")).write_text(json.dumps({
                "textures":[{"file":"paint.png","role":"Base color"}]}))
        paint = self.folder/"paint.png"
        paint.write_bytes(image())
        cat = self.lib.asset_id(self.folder/"Cat.glb",True)
        with self.assertRaisesRegex(Locked,"shared"):
            self.apply(cat,"delete")
        (self.folder/"Dog.glb.studio.json").write_text("{")
        with self.assertRaisesRegex(Locked,"incomplete"):
            self.apply(cat,"delete")
        self.assertEqual(paint.read_bytes(),image())

    def test_missing_and_dynamic(self):
        script = self.root/"pets.gd"
        self.scene("a.tscn","pets.gd")
        script.write_text('const F = "res://assets/Pets/Approved/"\n'
                          'const CHOICES := ["Fox",""]\nvar x = load(F+CHOICES[i]+".glb")\n')
        with self.assertRaisesRegex(Locked,"In use"):
            self.apply(self.fox,"delete")
        self.assertFalse(self.changes.check()["missing"])
        (self.folder/"Fox.glb").rename(self.folder/"Y.glb")
        self.assertEqual(len(self.changes.check()["missing"]),1)
        script.write_text("var x = load(runtime_name)\n")
        with self.assertRaisesRegex(Locked,"incomplete"):
            self.apply(self.fox,"delete")

    def test_reopen_restore_uid_and_rebuild(self):
        from usage import scan
        bear=self.lib.import_file("Pets/Approved","Bar.glb",model())
        self.scene("level.tscn","shared.tres")
        shared=self.root/"shared.tres"
        shared.write_text('[gd_resource]\n[ext_resource path="res://assets/Pets/Approved/Fox.glb"]')
        self.assertIn(self.fox,self.changes.check()["uses"])
        original=shared.stat()
        shared.write_text(shared.read_text().replace("Fox","Bar"))
        os.utime(shared,ns=(original.st_atime_ns,original.st_mtime_ns))
        self.changes=Changes(self.lib)
        with self.assertRaisesRegex(Locked,"In use"):
            self.apply(bear,"delete")
        self.assertEqual(self.changes.index.parsed,["shared.tres"])
        self.assertEqual(self.changes.report["uses"],scan(self.lib)["uses"])
        # A shared scene can acquire another reference solely by UID.
        side=self.folder/"Fox.glb.import"
        side.write_text('uid="uid://bear"')
        shared.write_text('[gd_resource]\n[ext_resource path="res://assets/Pets/Approved/Bar.glb" uid="uid://bear"]')
        self.assertEqual(set(self.changes.check()["uses"]),{bear,self.fox})
        side.unlink()
        self.changes.index.path.write_bytes(b"damaged index")
        self.assertEqual(set(self.changes.check()["uses"]),{bear})
        (self.root/"project.godot").unlink()
        self.changes=Changes(Catalog(self.root))
        with self.assertRaisesRegex(Locked,"incomplete"):
            self.apply(self.fox,"delete")

    def test_shared_texture_survives_a_narrow_library_and_case_variants(self):
        for name in ("Cat","Dog"):
            folder = self.folder/name
            folder.mkdir()
            (folder/(name+".glb")).write_bytes(model())
            ref = "paint.png" if name=="Cat" else ("../Cat/PAINT.PNG" if os.name=="nt" else "../Cat/paint.png")
            (folder/(name+".glb.studio.json")).write_text(json.dumps(
                {"textures":[{"file":ref,"role":"Base color"}]}))
        paint=self.folder/"Cat/paint.png"
        paint.write_bytes(image())
        for lib in (self.lib, Catalog(self.root,self.folder/"Cat")):
            cat=next(r for r in lib.snapshot(True)["items"] if r["name"]=="Cat")
            with self.assertRaisesRegex(Locked,"shared"):
                Changes(lib).apply(dict(cat,action="delete"))
            self.assertEqual(paint.read_bytes(),image())

    def test_windows_path_capitalization(self):
        self.scene("level.tscn","assets/Pets/Approved/FOX.glb")
        with self.assertRaisesRegex(Locked,"In use"):
            self.apply(self.fox,"delete")

    def test_offline_folder_and_undo(self):
        from server import LocalServer,installation
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root=Path(temp.name)
        folder=root/"My Drawings"
        folder.mkdir()
        with LocalServer(root,0,profile=root/"profile") as server:
            self.assertFalse(server.libraries.views)
            server.libraries.local(folder)
            lib=server.libraries.view("local").catalog
            package_files=[("Tripo.fbx",b'FBXHeaderExtension: FBXVersion: 7400 Geometry Vertices "Tripo.fbm/paint.png"'),
                           ("Tripo.fbm/paint.png",image())]
            lib.new_category("Pets")
            lib.import_folder("Pets","Cat",package(package_files))
        self.assertNotEqual(installation(root),installation(self.root))
        with LocalServer(root,0,profile=root/"profile") as server:
            reopened=server.libraries.view("local")
            one,=reopened.catalog.snapshot()["items"]
            self.assertEqual(one["textures"],1)
            result=reopened.changes.apply(dict(one,action="delete"))
            reopened.changes.apply(dict(action="undo",undo=result["undo"]))
            self.assertEqual(len(reopened.catalog.snapshot()["items"]),1)
            self.assertFalse(reopened.changes.index.path.exists())

    def test_revision_and_approval(self):
        second = self.lib.import_file(self.draft,"Fox.glb",model())
        conflict = self.apply(second,"approve")["conflict"]
        self.assertTrue((self.folder.parent/"Not Approved/Fox.glb").exists())
        self.apply(second,"approve",previous=conflict["version"],choice="both")
        self.assertTrue((self.folder/"Fox 2.glb").exists())
        third = self.lib.import_file(self.draft,"Fox.glb",model())
        conflict = self.apply(third,"approve")["conflict"]
        self.scene("a.tscn","assets/Pets/Approved/Fox.glb")
        with self.assertRaises(Locked):
            self.apply(third,"approve",previous=conflict["version"],choice="replace")
        (self.root/"a.tscn").unlink()
        self.apply(third,"approve",previous=conflict["version"],choice="replace")
        self.lib.refresh(True)
        self.assertNotIn(self.fox,self.lib.rows)
        stale = dict(self.lib.rows[third],action="delete")
        (self.folder/"Fox.glb").write_bytes(b"changed")
        with self.assertRaisesRegex(Locked,"changed"):
            self.changes.apply(stale)

    def test_sibling_links_and_folder_escape(self):
        side = self.folder/"Fox.glb.studio.json"
        side.write_text("{}")
        self.apply(self.fox,"rename",name="Wolf")
        self.assertTrue((self.folder/"Wolf.glb.studio.json").exists())
        for data in (package([("../bad.png",image())]),package([("x.png",image()),("X.PNG",image())])):
            with self.assertRaises(ValueError):
                self.lib.import_folder(self.draft,"bad",data)
        self.assertFalse((self.folder.parent/"bad.png").exists())
        fbx = b'FBXHeaderExtension: FBXVersion: 7400 Geometry Vertices "model.fbm/paint.png"'
        source = package([("model.fbx",fbx),("model.fbm/paint.png",image())])
        uid = self.lib.import_folder(self.draft,"Bird",source)
        with self.assertRaisesRegex(Locked,"fbm"):
            self.apply(uid,"rename",name="Sparrow")
        self.assertTrue((self.lib.assets/self.draft/"Bird/model.fbx").is_file())
        self.apply(uid,"approve")
        self.lib.refresh(True)
        self.assertEqual(self.lib.rows[uid]["textures"],1)
        texture = self.folder/"Bird/model.fbm/paint.png"
        self.assertTrue(texture.exists())
        token = self.apply(uid,"delete")
        self.assertFalse(texture.exists())
        self.changes.apply(dict(token,action="undo"))
        self.assertEqual(texture.read_bytes(),image())


if __name__=="__main__":
    unittest.main()

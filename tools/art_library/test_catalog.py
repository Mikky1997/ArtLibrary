"""Small local fixtures only. No edits to the owner's files or live servers."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import io
import json
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.parse import urlencode

from PIL import Image
from server import LocalServer
from catalog import Catalog


def image():
    buffer = io.BytesIO()
    Image.new("RGB", (25, 20), "#6179b2").save(buffer, "PNG")
    return buffer.getvalue()


def model():
    data = json.dumps({"asset": {"version": "2.0"}, "meshes": [
        {"primitives": [{"attributes": {"POSITION": 0}}]}], "accessors": [{"count": 3}]}).encode()
    data += b" " * (-len(data) % 4)
    return struct.pack("<4sIII4s", b"glTF", 2, len(data)+20, len(data), b"JSON") + data


class GalleryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root/"assets").mkdir()
        self.library = Catalog(self.root)

    def put(self, path, data):
        path = self.root / "assets" / path
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(data)
        return path

    def test_custom_directory_approval_and_single_card(self):
        folder = self.library.assets / "Pets"
        folder.mkdir()
        self.assertIn("Pets", self.library.snapshot(True)["folders"])
        self.assertFalse(any(folder.iterdir()))
        source = self.put("Pets/Not Approved/Fox.glb", model())
        first, = self.library.snapshot(True)["items"]
        self.assertEqual((first["status"],first["triangles"]), ("Not Approved",1))
        destination = folder / "Approved/Woods/Fox.glb"
        destination.parent.mkdir(parents=True)
        source.rename(destination)
        second, = self.library.snapshot(True)["items"]
        self.assertEqual((second["status"],second["tags"]), ("Approved",("Pets","Approved","Woods")))
        destination.unlink()
        self.assertEqual(self.library.snapshot(True)["items"], [])

    def test_windows_case_and_peer_isolation(self):
        self.put("Samples/One/characters/approved/Fox.PNG", image())
        self.put("source/art_direction/bego/Not Approved/peer.png", image())
        self.put("Samples/Two/Characters/Approved/secret.png", image())
        view = Catalog(self.root,self.root/"assets/Samples/One").snapshot(True)
        row, = view["items"]
        self.assertEqual((row["name"],row["category"],row["status"]), ("Fox","characters/approved","Approved"))
        self.assertEqual(sum(f.casefold()=="characters" for f in view["folders"]), 1)

    def test_existing_links_and_privacy(self):
        self.put("characters/practice/legacy.glb", model())
        self.put("source/nevermore/outside.glb", model())
        for sub in ["Not Approved/Original", "Approved/house"]:
            rel = "Characters/" + sub + "/head-steward.glb"
            self.put(rel, model())
            self.put(rel+".studio.json",json.dumps({"references":["steward-views/"+v+".png"
                for v in ("front","left","right","back")]}).encode())
        for side in ("front","left","right","back"):
            self.put("source/art_direction/steward-views/"+side+".png", image())
        ledger = self.put("source/art_library/library.json", b'{"pins":["private feedback"]}')
        self.put("source/art_direction/prompt.txt", b"private feedback")
        before = self.library.snapshot()
        self.assertNotIn("private feedback", json.dumps(before))
        stewards = [r for r in before["items"] if r["name"]=="head-steward"]
        self.assertEqual([len(r["refs"]) for r in stewards], [4,4])
        self.assertEqual(stewards[0]["refs"], stewards[1]["refs"])
        self.library.import_file("source/art_direction", "front.png", image())
        after = self.library.snapshot()
        self.assertEqual([r for r in after["items"] if r["name"]=="head-steward"], stewards)
        self.assertEqual(ledger.read_bytes(), b'{"pins":["private feedback"]}')

    def test_reject_broken_files_and_unsafe_names(self):
        for name, data in [("bad.png",image()[:45]), ("empty.glb", b"garbage"),
                           ("wrong.jpg",image()), ("../fox.png",image()), ("aux.png",image()),
                           ("x.png:stream",image()), (".gdignore",image()), ("file.html",image())]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.library.import_file("", name, data)
        for category in ("..","C:/Downloads","Bego/../Characters","CON","hidden.",""):
            with self.subTest(category=category), self.assertRaises(ValueError):
                self.library.new_category(category)
        self.assertEqual(self.library.snapshot(True)["items"], [])

    def test_no_overwriting_earlier_imports(self):
        path = self.put("fox.png", b"previous")
        with self.assertRaises(FileExistsError):
            self.library.import_file("","fox.png",image())
        self.assertEqual(path.read_bytes(),b"previous")
        self.assertEqual(list(path.parent.glob("*.png")), [path])

    def test_texture_matching_stays_in_the_correct_model_folder(self):
        doc=json.loads(model()[20:])
        doc["images"]=[dict(name="Skin")]
        body=json.dumps(doc).encode()
        body+=b" "*(-len(body)%4)
        glb=struct.pack("<4sIII4s",b"glTF",2,len(body)+20,len(body),b"JSON")+body
        for folder in ("One","Two"):
            self.put(folder+"/Pet.glb",glb)
            self.put(folder+"/Pet_Skin.png",image())
            self.put(folder+"/Dog.fbx",b'FBXHeaderExtension: FBXVersion: 7400 Geometry Vertices "Dog.fbm/fur.png"')
            self.put(folder+"/Dog.fbm/Fur.png",image())
            self.put(folder+"/fur.png",image())
        items=self.library.snapshot(True)["items"]
        self.assertEqual(len(items),6)
        for row in items:
            if row["format"]=="GLB":
                self.assertTrue(row["maps"][0]["extracted"])
                self.assertEqual(row["maps"][0]["path"],row["category"]+"/Pet_Skin.png")
            elif row["format"]=="FBX":
                self.assertEqual(row["maps"][0]["path"],row["category"]+"/Dog.fbm/Fur.png")
            else:
                self.assertEqual(row["name"],"fur")

    def test_reject_external_link(self):
        external = self.root / "Downloads"
        external.mkdir()
        link = self.library.assets / "Pets"
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(external), str(link))
        else:
            link.symlink_to(external,target_is_directory=True)
        self.assertNotIn("Pets", self.library.snapshot(True)["folders"])
        with self.assertRaises(ValueError):
            self.library.import_file("Pets","fox.png",image())
        self.assertFalse(list(external.iterdir()))

    def test_local_http_and_duplicate_import(self):
        server = LocalServer(self.root, 0, profile=self.root/"profile")
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        Thread(target=server.serve_forever, daemon=True).start()

        def request(path, body=None, headers=None):
            conn = HTTPConnection(*server.server_address, timeout=4)
            try:
                conn.request("GET" if body is None else "POST", path, body, headers or {})
                response = conn.getresponse()
                return response.status, response.read()
            finally:
                conn.close()

        _, data = request("/api/library")
        snapshot = json.loads(data)
        self.assertEqual(snapshot["tab"],"local")
        path = "/api/import?" + urlencode(dict(scope=snapshot["scope"], category="", name="sheet.png"))
        headers = {"Origin": server.url, "X-Local-Token": snapshot["token"]}
        self.assertEqual(request(path,image())[0],403)
        self.assertEqual(request(path,image(),{**headers,"Origin":"https://example.org"})[0],403)
        self.assertEqual(request("/api/library",headers={"Host":"example.org"})[0],403)
        self.assertEqual(request("/api/team")[0],404)
        self.assertEqual(request("/editor.html")[0],404)
        self.assertEqual(request("/media/../../library.json")[0],400)
        with ThreadPoolExecutor(2) as pool:
            codes = list(pool.map(lambda _:request(path,image(),headers)[0], range(2)))
        self.assertEqual(sorted(codes),[201,409])
        row, = json.loads(request("/api/library")[1])["items"]
        self.assertEqual(row["path"],"sheet.png")
        self.assertEqual(request("/media/local/"+snapshot["scope"]+"/"+row["id"])[1],image())
        self.assertEqual(request("/thumb/local/"+snapshot["scope"]+"/"+row["id"])[0],200)


if __name__ == "__main__":
    unittest.main()

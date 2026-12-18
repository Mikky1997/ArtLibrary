"""Disposable shared thumbnail and transfer tests. No GitHub credentials required."""
import hashlib
import io
import json
from pathlib import Path
import tempfile
import struct
import unittest
from PIL import Image

import previews
from libraries import Libraries, ReadOnly
from test_catalog import image, model
from test_sharing import Fixture, URLS, git
from transfers import Transfers, advance


class SharedPreviews(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.base=self.root/"assets"
        self.base.mkdir()
        self.out=self.base/previews.FOLDER
        self.api=Fixture()
        self.hub=Libraries(self.root,self.root/"profile",self.api)
        self.addCleanup(self.hub.close)
        self.view=self.hub.view("local")
        self.lib=self.view.catalog
        self.writer=self.view.publisher
        buffer=io.BytesIO()
        Image.new('RGB',(64,64),'#007acc').save(buffer,'WEBP')
        self.webp=buffer.getvalue()

    def enable(self):
        self.hub.arrange(dict(tab="local",sharedPreviews=True,cacheMB=512))
        return self.hub.preview_view("local")[1]

    def publish(self):
        check=self.enable()
        self.lib.refresh(True)
        plan=self.writer.plan(self.lib,check)
        for job in plan["pending"]:
            self.writer.publish(self.lib,check,job["output"],self.webp)
        return plan

    def test_opt_in_stale_source_and_disable(self):
        source=self.base/"Art.png"
        source.write_bytes(image())
        self.view.snapshot()
        with self.assertRaises(ReadOnly):
            self.hub.preview_view('local')
        self.assertFalse(self.out.exists())
        with self.assertRaises(ValueError):
            self.hub.arrange(dict(tab='local',cacheMB=123))
        check=self.enable()
        restored=Libraries(self.root,self.root/'profile')
        self.addCleanup(restored.close)
        self.assertEqual(restored.cache_mb,512)
        self.assertTrue(restored.tabs()[0]['sharedPreviews'])
        job=self.writer.plan(self.lib,check)["pending"][0]
        source.write_bytes(image()+b'updated')
        with self.assertRaises(ValueError):
            self.writer.publish(self.lib,check,job["output"],self.webp)
        self.hub.arrange(dict(tab='local',sharedPreviews=False))
        with self.assertRaises(ReadOnly):
            self.writer.plan(self.lib,check)
        self.assertFalse(list(self.out.glob("*.webp")))

    def test_ignored_sources_settings_and_cleanup(self):
        git(self.root,'init','-b','main')
        (self.root/'.gitignore').write_text('private.png\n')
        paths=['private.png','paint.png']
        for sub,name in zip(['A','B'],paths):
            (self.base/sub).mkdir()
            (self.base/sub/'Fox.glb').write_bytes(model())
            (self.base/sub/'Fox.glb.studio.json').write_text(json.dumps(
                {"textures":[dict(file=name,role='Base color')]}))
            (self.base/sub/name).write_bytes(image())
        (self.base/'private.png').write_bytes(image())
        plan=self.publish()
        self.assertEqual([j['row']['path'] for j in plan['pending']],['B/Fox.glb'])
        self.assertEqual(self.publish()['pending'],[])
        self.assertTrue((self.base/'.artlibrary/.gdignore').is_file())
        old=next(self.out.glob('*.webp'))
        (self.base/'B/paint.png').write_bytes(image()+b'changed')
        self.assertEqual(len(self.publish()['pending']),1)
        self.assertFalse(old.exists())
        side=self.base/'B/Fox.glb.studio.json'
        side.write_text(json.dumps(dict(json.loads(side.read_text()),turn=90)))
        self.assertEqual(len(self.publish()['pending']),1)
        (self.root/'.gitignore').write_text('')
        self.assertEqual(self.publish()["total"],3)
        self.assertEqual(len(list(self.out.glob('*.webp'))),3)
        self.assertNotIn('.artlibrary',self.lib.folders)
        keep=self.out/'custom.webp'
        keep.write_bytes(self.webp)
        (self.base/'private.png').unlink()
        self.assertEqual(self.publish()['total'],2)
        self.assertTrue(keep.exists())
        self.assertEqual(len(list(self.out.glob('v1-*.webp'))),2)

    def test_embedded_texture_grouping(self):
        doc=json.loads(model()[20:])
        doc['images']=[dict(name="Color",bufferView=0,mimeType="image/png")]
        meta=json.dumps(doc).encode()
        meta+=b' '*(-len(meta)%4)
        (self.base/'Fox.glb').write_bytes(struct.pack('<4sIII4s',b'glTF',2,len(meta)+20,len(meta),b'JSON')+meta)
        (self.base/'Fox_Color.png').write_bytes(image())
        self.assertEqual(self.publish()['total'],1)
        inputs=previews.parse((self.base/previews.INDEX).read_bytes())[previews.key('Fox.glb')]
        self.assertIn(previews.key("Fox_Color.png"),inputs)
        git(self.root,"init","-b","main")
        (self.root/'.gitignore').write_text('Fox_Color.png')
        self.assertEqual(self.publish()['total'],1)
        inputs=previews.parse((self.base/previews.INDEX).read_bytes())[previews.key('Fox.glb')]
        self.assertNotIn(previews.key("Fox_Color.png"),inputs)

    def test_remote_hidden_files_and_truncated_tree(self):
        source=self.base/'Fox.png'
        source.write_bytes(image())
        self.publish()
        files=self.api.files[URLS[0]]
        for f in self.base.rglob('*'):
            if f.is_file():
                files['assets/'+f.relative_to(self.base).as_posix()]=f.read_bytes()
        files['assets/.artlibrary/unrelated.png']=image()
        # Use the actual blob digest for the source in this fake tree.
        original=self.api.tree
        def tree(*args,**kwargs):
            batch=original(*args,**kwargs)
            for item in batch['tree']:
                if item['path']=='Fox.png':
                    data=files['assets/Fox.png']
                    item['sha']=hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()
            return batch
        self.api.tree=tree
        self.api.truncated=True
        key=self.hub.open_repo(dict(url=URLS[0]))['tab']
        view=self.hub.view(key)
        row,=view.snapshot()['items']
        self.assertTrue(row['thumb'])
        self.assertEqual(self.api.reads,['assets/'+previews.INDEX])
        self.assertEqual(view.remote.media(row["id"],row["version"],True),(self.webp,'WEBP'))
        with self.assertRaises(ReadOnly):
            self.hub.arrange(dict(tab=key,sharedPreviews=True))
        files['assets/Fox.png']+=b'changed'
        self.hub.replace(key)  # Fixture always returns the same synthetic root. Force a fresh listing.
        self.hub.open_repo(dict(tab=key))
        self.assertFalse(self.hub.view(key).snapshot()['items'][0]['thumb'])
        files['assets/'+previews.INDEX]=b'corrupt'
        self.hub.replace(key)  # Fixture always returns the same synthetic root. Force a fresh listing.
        self.hub.open_repo(dict(tab=key))
        self.assertFalse(self.hub.view(key).snapshot()['items'][0]['thumb'])

    def test_cancel_before_copy_and_cleanup(self):
        tracker=Transfers()
        uid='a'*36
        with tracker.track(uid):
            advance(145)
            self.assertEqual(tracker.status(uid,False)['received'],145)
            tracker.status(uid,True)
            with self.assertRaisesRegex(ValueError,'cancelled'):
                advance(finish=True)
        self.assertEqual(tracker.status(uid,False),{})
        with tracker.track(uid):
            advance(finish=True)
            self.assertFalse(tracker.status(uid,True)['cancelled'])


if __name__=='__main__':
    unittest.main()

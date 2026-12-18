"""Run directly for the synthetic 10k gallery and 500-scene reference benchmark."""
import statistics
import tempfile
import threading
import time
from pathlib import Path
from test_catalog import image, Catalog
from usage import scan
from changes import Changes
clock=time.perf_counter
base=Path(tempfile.gettempdir()).resolve()
with tempfile.TemporaryDirectory(prefix="art-library-scan-sample-",dir=base) as tmp:
    root=Path(tmp).resolve()
    assert root.parent==base and root.name.startswith('art-library-scan-sample-')
    (root/'project.godot').write_text('config_version=5\n')
    (root/"assets").mkdir()
    lib=Catalog(root)
    scenes=root/'scenes'
    scenes.mkdir()
    png=image()
    def filename(i):
        return f'assets/Studio/Mikky/UI/Approved/Sheet{i//100:03d}/icon{i:05d}.png'
    def scene(i,extra=False):
        keys=list(range(i*20,i*20+20))
        if i:keys.append(0)
        if extra:keys.append(1)
        body=['[gd_scene format=3]','']
        for k in keys:body.append(f'[ext_resource type="Texture2D" path="res://{filename(k)}" id="i_{k}"]')
        body.append('[node name="Room" type="Node2D"]')
        for k in keys:body.extend([f'[node name="Icon{k}" type="Sprite2D" parent="."]', f'texture = ExtResource("i_{k}")'])
        (scenes/f'Room{i:03d}.tscn').write_text('\n'.join(body)+'\n',encoding='utf8')
    st=clock()
    for i in range(10000):
        dest=root/filename(i)
        if i%100==0:dest.parent.mkdir(parents=True)
        dest.write_bytes(png)
        Path(str(dest)+'.import').write_text(f'[remap]\nimporter="texture"\ntype="CompressedTexture2D"\nuid="uid://f{i:06d}"\n\n[deps]\nsource_file="res://{filename(i)}"\n',encoding='utf8')
    for i in range(500):scene(i)
    print('Created 10000 tiny PNGs, 10000 stub import sidecars, 500 simple scenes in',round(clock()-st,2),'s',flush=True)
    st=clock()
    start=lib.snapshot(True)
    print("First gallery load (not counted in scans)",len(start["items"]),round(clock()-st,3),'s',flush=True)
    assert len(start["items"])==10000
    del start
    game=Changes(lib)
    shared=root/'shared.tres'
    def modify(index):
        shared.write_text('[gd_resource format=3]\n[ext_resource path="res://'+filename(index)+'" id="a"]\n')
    modify(2)
    for i in [17,29]:
        with (scenes/f'Room{i:03d}.tscn').open('a') as f: f.write('[ext_resource path="res://shared.tres" id="shared"]\n')
    def timed(fn):
        st=clock();r=fn();print(round(clock()-st,3),'seconds',flush=True);return r
    t=threading.Thread(target=lambda:timed(lambda:game.index.check(lib)))
    t.start()
    requests=[]
    while t.is_alive():
        st=clock()
        with lib.lock: rev=lib.revision
        requests.append((clock()-st)*1000)
        time.sleep(.025)
    print('Gallery lock median/max ms',statistics.median(requests),max(requests))
    print('Parsed',len(game.index.parsed),game.index.report['issues'][:4],flush=True)
    uid=lib.asset_id(root/filename(1),True)
    assert len(game.index.report['uses'][lib.asset_id(root/filename(0),True)])==500
    assert len(game.index.report['uses'][uid])==1
    timed(lambda:game.index.check(lib))
    print('restart, shared reference edited')
    game=Changes(lib)
    modify(1)
    report=timed(lambda:game.index.check(lib))
    assert game.index.parsed==['shared.tres'],game.index.parsed[:6]
    assert len(report['uses'][uid])==3
    print('Parsed',game.index.parsed,'uses',len(report['uses'][uid]))
    scene(93,True)
    game=Changes(lib)
    st=clock()
    try:game.apply(dict(lib.rows[uid],action='delete'))
    except ValueError as e:
        assert 'In use' in str(e),e
        print('Immediate delete blocked',round(clock()-st,3),game.index.parsed,flush=True)
    else:raise AssertionError()
    assert len(game.report['uses'][uid])==4 and len(game.index.parsed)==1
    fresh=timed(lambda:scan(lib))
    assert all(game.report[k]==fresh[k] for k in ('scenes','uses','issues','missing'))
    game.index.request(True)
    result=timed(lambda:game.index.check(lib))
    assert result['uses']==fresh['uses'] and len(game.index.parsed)>10000
    print('Rebuild and fresh agree',flush=True)

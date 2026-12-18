"""Share only rendered, opt-in previews. The index contains hashes, never local paths."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import threading

from PIL import Image

from catalog import inside, IMAGE_TYPES

FOLDER = ".artlibrary/previews/"
INDEX = FOLDER+"index.json"
INDEX_LIMIT = 8 * 1024**2
LIMIT = 512 * 1024
TYPES = {s[1:].upper() for s in IMAGE_TYPES} | {"GLB", "FBX"}
NAME = re.compile(r"v1-[0-9a-f]{64}\.webp")


def key(path):
    return hashlib.sha256(path.encode()).hexdigest()


def filename(inputs):
    return "v1-"+key(json.dumps(inputs, sort_keys=True, separators=(",", ":")))+".webp"


def parse(data):
    obj = json.loads(data)
    if not isinstance(obj,dict) or obj.get("artLibrary") != 1 or not isinstance(obj.get("items"),dict):
        raise ValueError("Unrecognized thumbnail index. Check .artlibrary/previews.")
    return obj["items"]


def github_previews(api, url, files, generated):
    """Only accept pictures for the exact source and map blobs in this tree."""
    index = generated.get(INDEX)
    if not index or index["size"] > INDEX_LIMIT:
        return {},set()
    try:
        rows = parse(api.blob(url,index))
    except (ValueError, OSError, RecursionError):
        return {},set()
    by_key = {key(n):n for n in files}
    thumbs, maps = {}, set()
    for uid, inputs in rows.items():
        name = by_key.get(uid)
        if not name or not isinstance(inputs,dict) or uid not in inputs:
            continue
        # Git can normalize line endings on text files during commit.
        if any(k not in by_key or files[by_key[k]]["sha"] not in (digest if isinstance(digest,list) else [digest])
               for k,digest in inputs.items()):
            continue
        if name+".studio.json" in files and key(name+".studio.json") not in inputs:
            continue
        path = FOLDER+filename(inputs)
        if path in generated and generated[path]["size"] <= LIMIT:
            thumbs[name] = path
            if name.lower().endswith((".glb",".fbx")):
                maps.update(by_key[k] for k in inputs if k!=uid and Path(by_key[k]).suffix.lower() in IMAGE_TYPES)
    return thumbs,maps


def eligible(base):
    # Respect the project's ignore rules, including ignored maps outside a model's folder.
    if not any((p/".git").exists() for p in (base,*base.parents)):
        return None
    try:
        proc = subprocess.run(["git","ls-files","-z","--cached","--others","--exclude-standard","--","."],
                              cwd=base, capture_output=True, check=True, timeout=30,
                              creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        return {n.decode("utf-8") for n in proc.stdout.split(b"\0") if n}
    except (OSError,subprocess.SubprocessError,UnicodeError) as exc:
        raise ValueError("Shared thumbnails paused. Git could not check ignored files.") from exc


def atomic(path, data):
    temp = path.with_name("."+secrets.token_hex(12)+".tmp")
    try:
        with temp.open("xb") as f:
            f.write(data)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def stamp(path):
    s = path.stat()
    return s.st_size,s.st_mtime_ns,s.st_ino


class Publisher:
    """One queue per opted-in local view. Never use paths supplied by the browser."""
    def __init__(self):
        self.lock = threading.Lock()
        self.hashes = {}
        self.jobs = {}

    def digest(self, path, state):
        cached = self.hashes.get(path)
        if cached and cached[0]==state:
            return cached[1]
        h = hashlib.sha1(f"blob {state[0]}\0".encode())
        with path.open("rb") as f:
            while block := f.read(1024*1024):
                h.update(block)
        if stamp(path)!=state:
            raise ValueError("A preview source changed. Retrying shortly.")
        digest = h.hexdigest()
        if path.suffix.lower() in (".svg",".json") and state[0]<=4*1024**2:
            text = path.read_bytes().replace(b"\r\n",b"\n")
            lf = hashlib.sha1(f"blob {len(text)}\0".encode()+text).hexdigest()
            if lf!=digest:
                digest = [digest,lf]
        self.hashes[path] = state,digest
        return digest

    def plan(self, lib, check):
        with self.lock:
            check()
            base = lib.assets
            allowed = eligible(base)
            with lib.lock:
                lib.refresh()
                rows = list(lib.sorted_rows)
                revision = lib.revision
            items,jobs,used = {},{},set()
            for row in rows:
                if row["format"] not in TYPES or row.get("missing") or row.get("error"):
                    continue
                name = row["path"]
                # Track Godot-extracted copies so the remote grid can group them
                # with the GLB. An ignored copy isn't needed to render the model.
                paths = [name]+[m["path"] for m in row.get("maps",[]) if m.get("path")
                               and (not m.get("extracted") or allowed is None or m["path"] in allowed)]
                if row["format"] in ("GLB","FBX") and (base/(name+".studio.json")).exists():
                    paths.append(name+".studio.json")
                if allowed is not None and not all(p in allowed for p in paths):
                    continue
                states = {inside(base,base/p):stamp(base/p) for p in paths}
                inputs = {key(p):self.digest(base/p,states[base/p]) for p in paths}
                used.update(states)
                items[key(name)] = inputs
                output = filename(inputs)
                if not inside(base,base/FOLDER/output).is_file():
                    jobs[output] = (row,states)
            self.hashes = {p:self.hashes[p] for p in used}
            encoded = json.dumps(dict(artLibrary=1,items=items),sort_keys=True,separators=(",",":")).encode()
            if len(encoded)>INDEX_LIMIT:
                raise ValueError("Choose a smaller folder for shared thumbnails.")
            with lib.lock:
                check()
                if lib.revision!=revision:
                    raise ValueError("Library changed while preparing thumbnails. Retrying shortly.")
                index = inside(base,base/INDEX)
                new_folder = not index.parent.parent.exists()
                index.parent.mkdir(parents=True, exist_ok=True)
                if new_folder and os.name=="nt":
                    import ctypes
                    ctypes.windll.kernel32.SetFileAttributesW(str(index.parent.parent), 2)
                marker = inside(base,base/".artlibrary/.gdignore")
                if not marker.exists():
                    marker.touch(exist_ok=False)
                previous = set()
                if index.exists():
                    if index.stat().st_size>INDEX_LIMIT:
                        raise ValueError("Check the existing thumbnail index.")
                    old = index.read_bytes()
                    previous = {filename(i) for i in parse(old).values() if isinstance(i,dict)}
                else:
                    old = None
                if old!=encoded:
                    atomic(index,encoded)
                for obsolete in previous-{filename(i) for i in items.values()}:
                    inside(base,index.parent/obsolete).unlink(missing_ok=True)
                self.jobs = jobs
                return dict(total=len(items),pending=[dict(row=row,output=k) for k,(row,_) in jobs.items()])

    def publish(self,lib,check,output,data):
        with self.lock:
            check()
            if not NAME.fullmatch(output) or output not in self.jobs:
                raise ValueError("Thumbnail job expired.")
            row,states = self.jobs[output]
            with Image.open(io.BytesIO(data),formats=["WEBP"]) as img:
                if img.width>480 or img.height>480 or img.is_animated:
                    raise ValueError("Invalid thumbnail dimensions.")
                img.load()
            with lib.lock:
                check()
                if any(stamp(inside(lib.assets,p))!=s for p,s in states.items()):
                    raise ValueError("The original changed while rendering.")
                path = inside(lib.assets,lib.assets/FOLDER/output)
                if not path.exists():
                    atomic(path,data)
                del self.jobs[output]

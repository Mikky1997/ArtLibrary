"""Browse a selected GitHub directory at one immutable tree. No checkout or writes to GitHub."""
import io
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import tempfile
import threading

from bundles import parse_settings, purpose
from catalog import (IMAGE_TYPES, MAX_BYTES, MEDIA, SOUNDS, VIDEOS, describe,
                     folder_path, inside, inspect_file, valid_name, visible_folder)
from changes import Locked, move_set
from github import LIMIT
from media_types import unique_id
import effects
import previews


def directories(api, url, tree):
    if not tree:
        return {}
    data = api.tree(url, tree)
    if data.get("truncated"):
        raise Locked("This folder is too large to list reliably.")
    return {e["path"]: e["sha"] for e in data["tree"]
            if e["type"] == "tree" and visible_folder(PurePosixPath(e["path"]))}


def descend(api, url, tree, folder):
    for part in folder_path(folder).parts:
        tree = directories(api, url, tree).get(part)
        if not tree:
            raise Locked("The selected folder is missing on this branch. Choose another folder.")
    return tree


def entries(api, url, tree):
    """A truncated recursive result must be replaced, never treated as a complete listing."""
    if not tree:
        return
    data = api.tree(url, tree, recursive=True)
    if not data.get("truncated"):
        yield from data["tree"]
        return
    pending = [("", tree)]
    while pending:
        prefix, sha = pending.pop()
        data = api.tree(url, sha)
        if data.get("truncated"):
            raise Locked("Choose a smaller folder.")
        for e in data["tree"]:
            name = prefix + e["path"]
            if e["type"] == "tree" and (visible_folder(PurePosixPath(name)) or name in (".artlibrary", ".artlibrary/previews")):
                pending.append((name + "/", e["sha"]))
            yield {**e, "path": name}


class Remote:
    def __init__(self, api, url, repo, root, folder):
        self.api, self.url, self.repo = api, url, repo
        self.folder = folder
        self.root = root
        tree = descend(api, url, root, folder)
        self.version = tree or "empty"
        self.lock = threading.RLock()
        self.files, self.paths, self.items, self.thumbs = {}, {}, {}, {}
        self.folders = {""}
        self.skipped = 0
        generated = {}
        for e in entries(api, url, tree):
            name = e["path"]
            if (name.startswith(previews.FOLDER) and e["type"]=="blob" and e["mode"]=="100644"
                    and (name==previews.INDEX or previews.NAME.fullmatch(name[len(previews.FOLDER):]))):
                generated[name] = e
                continue
            if not visible_folder(PurePosixPath(name)):
                continue
            try:
                folder_path(name)
            except ValueError:
                self.skipped += 1
                continue
            if e["type"] == "tree":
                self.folders.add(name)
            elif e["type"] == "blob" and e["mode"] in ("100644", "100755"):
                self.files[name] = e
        self.bycase = {}
        for name in self.files:
            key = name.casefold()
            self.bycase[key] = name if key not in self.bycase else None
        self.thumbs, hidden = previews.github_previews(api,url,self.files,generated)
        self._list(hidden)
        # Only the verified thumbnails are addressable, never the index or hidden files.
        self.files.update({p:generated[p] for p in self.thumbs.values() if p in generated})

    def _uid(self, name):
        return "peer-" + unique_id(f"{self.repo}/{self.folder}/{name}")

    def _list(self, hidden):
        models = (".glb",".fbx")
        for name in self.files:
            path = PurePosixPath(name)
            if path.suffix.lower() not in MEDIA:
                continue
            for thumb in (name+".thumb.webp", str(path.with_suffix(".thumb.webp")),
                          str(path.with_suffix(".thumb.png"))):
                if thumb in self.files and self.files[thumb]["size"] <= 512*1024:
                    self.thumbs[name] = thumb
                    hidden.add(thumb)
                    break
        self.effects = {}
        for name in self.files:
            path = PurePosixPath(name)
            if path.name.lower() not in effects.PREVIEWS or effects.CATEGORY not in path.parts:
                continue
            if path.parent.name in (effects.CATEGORY, "Approved", "Not Approved"):
                continue
            group = [n for n in self.files if n.startswith(str(path.parent)+"/")
                     and PurePosixPath(n).suffix.lower() in effects.DEPENDENCIES and n not in hidden]
            if any(PurePosixPath(n).suffix.lower() in effects.SOURCES for n in group):
                self.effects[name] = group
                hidden.update(group)
            else:
                self.effects[name] = []
        for name, entry in self.files.items():
            path = PurePosixPath(name)
            ext = path.suffix.lower()
            if ext not in MEDIA or name in hidden:
                continue
            if any(p.lower().endswith(".fbm") for p in path.parts[:-1]) and ext in IMAGE_TYPES:
                continue
            uid = self._uid(name)
            self.paths[uid] = name
            row = dict(id=uid, version=self.version, name=path.stem, path=name,
                       format=ext[1:].upper(), size=entry["size"], remote=True, refs=[],
                       thumb=name in self.thumbs, **describe(path))
            if ext in SOUNDS | VIDEOS:
                row["playback"] = "audio" if ext in SOUNDS else "video"
            if name in self.effects:
                row.update(effect=True, name=path.parent.name,
                           sources=[posixpath.relpath(n,str(path.parent)) for n in self.effects[name]])
            if ext in models:
                row["maps"] = []
            if not 0 < entry["size"] <= LIMIT:
                row["error"] = "Open this file locally. GitHub previews require 1 byte to 100 MiB."
            self.items[uid] = row

    def snapshot(self):
        with self.lock:
            used = {m["id"] for r in self.items.values() for m in r.get("maps",[]) if "id" in m}
            rows = [r.copy() for k,r in self.items.items() if k not in used]
            rows.sort(key=lambda r: (r["format"] not in ("GLB","FBX"), r["path"].casefold()))
            return dict(items=rows, folders=sorted(self.folders,key=str.casefold),
                        revision=self.version, prefix=self.folder+"/" if self.folder else "",
                        project=False, label=self.folder.split("/")[-1] or "Repository root",
                        warning="Skipped unsupported Windows paths." if self.skipped else "")

    def _load(self, name, verify=False):
        entry = self.files[name]
        data = self.api.blob(self.url, entry)
        ext = PurePosixPath(name).suffix.lower()
        info = inspect_file(io.BytesIO(data),ext,len(data),verify=verify) if ext in MEDIA else {}
        return data, info

    def _model(self, name, info):
        path = PurePosixPath(name)
        side_key = (name + ".studio.json").casefold()
        side = self.bycase.get(side_key)
        if side is None and side_key in self.bycase:
            raise Locked("Model settings filenames conflict on Windows.")
        missing, bindings = [], []
        settings = {}
        if side:
            if self.files[side]["size"] > 65536:
                raise Locked("Model settings too large.")
            settings = parse_settings(self.api.blob(self.url,self.files[side]))
        if path.suffix.lower() == ".fbx":
            companion = str(path.with_suffix(".fbm")).casefold()
            has_companion = any(folder.casefold()==companion for folder in self.folders)
            names = info.pop("imageNames",[])
            required = info.pop("companionNames",[])
            if not names:
                names = [posixpath.basename(n) for n in self.files if posixpath.dirname(n).casefold()==companion
                         and PurePosixPath(n).suffix.lower() in IMAGE_TYPES]
            for image in names:
                hit = self.bycase.get((companion+"/"+image).casefold())
                if not hit and not has_companion and image.casefold() not in required:
                    hit = self.bycase.get(str(path.parent/image).casefold())
                if not hit:
                    missing.append(image)
                else:
                    bindings.append((hit, image, purpose(image)))
        else:
            for mapping in settings.get("textures",[]):
                rel = mapping["file"]
                if not isinstance(rel,str) or rel.startswith("/") or ":" in rel or "\\" in rel:
                    raise Locked("Invalid texture path.")
                dep = posixpath.normpath(posixpath.join(str(path.parent),rel))
                hit = self.bycase.get(dep.casefold())
                if not hit or PurePosixPath(hit).suffix.lower() not in IMAGE_TYPES-{".svg"}:
                    missing.append(rel)
                else:
                    bindings.append((hit,rel,str(mapping["role"])))
        maps = info.setdefault("maps",[])
        for dep, label, role in bindings:
            uid = self._uid(dep)
            self.paths[uid] = dep
            maps.append(dict(id=uid, version=self.version, format=PurePosixPath(dep).suffix[1:].upper(),
                             name=label, role=role, path=dep, size=self.files[dep]["size"]))
        info.update(textures=len(maps), missing=missing)
        if isinstance(settings.get("turn"),int):
            info["turn"] = settings["turn"]
        if isinstance(settings.get("tints"),dict):
            info["tints"] = {k:v for k,v in settings["tints"].items()
                             if isinstance(v,str) and re.fullmatch("#[0-9a-fA-F]{6}",v)}
        if isinstance(settings.get("finish"),str):
            info["finish"] = settings["finish"]
        if settings.get("main") is True:
            info["primary"] = True
        refs = settings.get("references",[])
        if isinstance(refs,list):
            info["refs"] = [self._uid("source/art_direction/"+ref) for ref in refs
                            if isinstance(ref,str) and self._uid("source/art_direction/"+ref) in self.items]

    def check(self, uid, version):
        if version != self.version or uid not in self.paths:
            raise Locked("Refresh the repository to view this version.")
        return self.paths[uid]

    def media(self, uid, version, small=False):
        name = self.check(uid,version)
        if small:
            name = self.thumbs[name]
        if small:
            data = self.api.blob(self.url,self.files[name])
            return data, PurePosixPath(name).suffix[1:].upper()
        data,info = self._load(name)
        if uid in self.items:
            if name.lower().endswith((".glb",".fbx")):
                self._model(name,info)
            with self.lock:
                self.items[uid].update(info, inspected=True)
        return data, PurePosixPath(name).suffix[1:].upper()

    def copy(self, req, lib, check_source=lambda: None):
        """Download only a selected file and verified dependencies into a new location."""
        uid = req["id"]
        name = self.check(uid,req["version"])
        row = self.items[uid]
        path = PurePosixPath(name)
        data,info = self._load(name,verify=True)
        if row["format"] in ("GLB","FBX"):
            self._model(name,info)
        if info.get("missing"):
            raise Locked("Some textures are missing. Check the source model first.")
        maps = [m for m in info.get("maps",[]) if "id" in m]
        linked = {m["path"] for m in maps}
        linked.update(self.effects.get(name,[]))
        if len(linked)>499 or len(data)+sum(self.files[n]["size"] for n in linked)>MAX_BYTES:
            raise Locked("Choose a smaller package. Copies support up to 500 files and 256 MiB.")
        return install(req,lib,row,path,data,info,maps,linked,self.folder,
                       lambda dep:self._load(dep,verify=True)[0],check_source)


def copy_local(source, req, lib, check_source):
    """Take a consistent copy of the selected artwork. Release the source lock before
    entering the destination lock, including for simultaneous A-to-B and B-to-A copies."""
    with source.lock:
        source.refresh(True)
        row = source.rows.get(req["id"])
        if (not row or row["version"] != req["version"] or row["path"] != req["path"]):
            raise Locked("This asset changed. Refresh the source before copying.")
        if row.get("error") or row.get("missing"):
            raise Locked("Check the source files before copying.")
        path = PurePosixPath(row["path"])
        maps = [m for m in row.get("maps",[]) if "id" in m and not m.get("extracted")]
        linked = {m["path"] for m in maps}
        linked.update((path.parent / n).as_posix() for n in row.get("sources", []))
        if len(linked)>499:
            raise Locked("A package can contain at most 500 files.")
        payload = {}
        remaining = MAX_BYTES
        for name in [row["path"],*sorted(linked)]:
            file = inside(source.assets,source.assets/folder_path(name))
            before = file.stat()
            if before.st_size > remaining:
                raise Locked("Choose a smaller package. Copies support up to 256 MiB.")
            data = file.read_bytes()
            after = file.stat()
            if (before.st_mtime_ns != after.st_mtime_ns or len(data)!=before.st_size):
                raise Locked("A source file changed. Try copying again.")
            remaining -= len(data)
            if file.suffix.lower() in MEDIA:
                inspect_file(io.BytesIO(data),file.suffix.lower(),len(data),verify=True)
            payload[name] = data
        source.refresh(True)
        if source.rows.get(row["id"]) != row:
            raise Locked("The source asset changed. Refresh and try again.")
    return install(req,lib,row,path,payload[row["path"]],row,maps,linked,
                   source.prefix.rstrip("/"),payload.__getitem__,check_source)


def install(req, lib, row, path, data, info, maps, linked, prefix, read, check_source):
    """Both disk and GitHub copies use the same destination checks and staging."""
    base = path.parent
    while any(not PurePosixPath(n).is_relative_to(base) for n in linked):
        if base == base.parent:
            raise Locked("Invalid dependency path.")
        base = base.parent
    target = req["folder"]
    with lib.lock:
        lib.refresh(True)
        dest = lib.target(target)
    if req.get("subfolder"):
        dest = inside(lib.assets, dest / valid_name(req["subfolder"]))
    if row.get("effect"):
        dest = inside(lib.assets, dest / valid_name(path.parent.name))
    main = dest / path.relative_to(base)
    payload = {path.relative_to(base).as_posix():data}
    for dep in sorted(linked):
        part = read(dep)
        if PurePosixPath(dep).suffix.lower() in effects.SOURCES:
            old = "res://" + posixpath.join(prefix,str(base)) + "/"
            new = "res://" + dest.relative_to(lib.root).as_posix() + "/"
            part = part.replace(old.encode(),new.encode())
        payload[PurePosixPath(dep).relative_to(base).as_posix()] = part
    if row.get("effect"):
        effects.validate_effect(payload, "res://"+dest.relative_to(lib.root).as_posix())
    if row["format"] in ("GLB","FBX"):
        settings = {k:info[k] for k in ("turn","tints","finish") if k in info}
        if maps and row["format"] == "GLB":
            settings["textures"] = [dict(file=m["name"],role=m["role"]) for m in maps]
        if settings:
            payload[path.relative_to(base).as_posix()+".studio.json"] = json.dumps(settings).encode()
    if len({n.casefold() for n in payload}) != len(payload):
        raise Locked("Some package filenames conflict on Windows.")
    with lib.lock:
        lib.target(target)
        inside(lib.assets,dest)
        if Path(str(main)+".studio.json").exists():
            raise FileExistsError("Model settings exist here. Choose a different destination.")
        with tempfile.TemporaryDirectory(dir=lib.target(target),prefix=".incoming-") as tmp:
            pairs = []
            for key, content in payload.items():
                rel = folder_path(key)
                stage = Path(tmp) / rel
                stage.parent.mkdir(exist_ok=True,parents=True)
                stage.write_bytes(content)
                pairs.append((stage, inside(lib.assets,dest/rel)))
            check_source()
            lib.before_write()
            move_set(lib.root,pairs)
        lib.last_scan = -1
        return dict(id=lib.asset_id(main,True), category="/".join(main.parent.relative_to(lib.assets).parts),
                    path=main.relative_to(lib.assets).as_posix())

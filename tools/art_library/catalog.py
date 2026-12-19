"""A library is a directory on disk. Discovery never creates categories or statuses."""
from __future__ import annotations

import hashlib
import effects
import io
import json
import ntpath
import os
import struct
import tempfile
import threading
import time
from pathlib import Path
from xml.etree import ElementTree

from PIL import Image, ImageOps

from media_types import IMAGE_TYPES as RASTERS, unique_id
from bundles import fbx_info, link_glb, link_maps, model_settings, publish, unpack, validate_settings

SKIP_DIRS = {"node_modules", "__pycache__"}
STATUSES = ("Approved", "Not Approved")

MAX_BYTES = 256 * 1024**2
IMAGE_TYPES = RASTERS | {".svg"}
SOUNDS = {".wav",".ogg",".mp3",".flac",".m4a"}
VIDEOS = {".mp4",".webm"}
MEDIA = IMAGE_TYPES | {".glb", ".fbx"} | SOUNDS | VIDEOS


def valid_name(name):
    if (not isinstance(name, str) or not name or len(name) > 150 or name.startswith(".")
            or name.strip(" .") != name or ntpath.isreserved(name)
            or any(c in '<>:"/\\|?*' or ord(c) < 32 for c in name)):
        raise ValueError("Choose a plain Windows file or folder name.")
    return name


def inside(base: Path, path: Path) -> Path:
    """Refuse absolute escapes, including Windows junctions, at the point of use."""
    if not path.resolve().is_relative_to(base):
        raise ValueError("That location is outside the library.")
    for ancestor in (path, *path.parents):
        if ancestor == base:
            break
        if ancestor.is_symlink() or ancestor.is_junction():
            raise ValueError("Linked folders are excluded from the library.")
    return path


def folder_path(value):
    if value == "":
        return Path()
    if not isinstance(value, str):
        raise ValueError("Choose a folder.")
    return Path(*(valid_name(part) for part in value.split("/")))


def visible_folder(path):
    return not (any(p.startswith(".") or p.casefold() in SKIP_DIRS for p in path.parts)
                or path.parts[:2] == ("source", "art_library"))


def describe(path):
    """All paths are relative to the selected folder. The root has the empty key."""
    parents = path.parts[:-1]
    status = next((s for part in reversed(parents) for s in STATUSES
                   if part.casefold() == s.casefold()), None)
    return dict(category="/".join(parents), status=status, tags=parents)


def folders_under(base):
    for parent, dirs, names in base.walk():
        dirs[:] = sorted([d for d in dirs if visible_folder((parent/d).relative_to(base))
                          and not (parent/d).is_junction() and not (parent/d).is_symlink()], key=str.casefold)
        yield parent, names


def project_root(path):
    for parent in (path, *path.parents):
        if (parent / "project.godot").is_file() or (parent / ".art-cache/gallery/godot-linked").is_file():
            return parent
    return path


def glb_info(stream, size):
    magic, version, total, length, kind = struct.unpack("<4sIII4s", stream.read(20))
    if (magic != b"glTF" or version != 2 or total != size or kind != b"JSON"
            or length > min(size - 20, 32 * 1024**2)):
        raise ValueError("This GLB is incomplete or unreadable.")
    doc = json.loads(stream.read(length))
    if not isinstance(doc.get("meshes"), list) or not doc["meshes"]:
        raise ValueError("No meshes found in this GLB.")
    # A dropped GLB must stand on its own. Don't let a model fetch arbitrary paths or URLs.
    for part in doc.get("buffers", []) + doc.get("images", []):
        if "uri" in part and not part["uri"].startswith("data:"):
            raise ValueError("This GLB uses external files. Export it with embedded textures and buffers.")
    triangles = 0
    for mesh in doc["meshes"]:
        for prim in mesh["primitives"]:
            count = doc["accessors"][prim["indices"] if "indices" in prim else prim["attributes"]["POSITION"]]["count"]
            mode = prim.get("mode", 4)
            triangles += count // 3 if mode == 4 else max(0, count - 2) if mode in (5, 6) else 0
    slots = {}
    for material in doc.get("materials", []):
        for role, ref in {**material.get("pbrMetallicRoughness", {}), **material}.items():
            if role.endswith("Texture") and isinstance(ref,dict) and "index" in ref:
                index = doc["textures"][ref["index"]].get("source")
                label = {"metallicRoughnessTexture": "Metallic + roughness",
                         "baseColorTexture": "Base color"}.get(role, role.removesuffix("Texture").capitalize())
                slots.setdefault(index,set()).add(label)
    embedded = [dict(name=part.get("name") or f"Image {i+1}",
                     role=" + ".join(sorted(slots.get(i, {"Embedded"}))))
                for i,part in enumerate(doc.get("images", []))]
    return dict(textures=len(embedded), maps=embedded, materials=len(doc.get("materials", [])),
                triangles=triangles, clips=len(doc.get("animations", [])))


def inspect_file(source, ext, size, *, verify=False):
    try:
        if ext==".svg":
            if size>4*1024*1024:
                raise ValueError("Use a smaller static SVG.")
            text=source.read().decode("utf-8-sig")
            if "<!DOCTYPE" in text or "<!ENTITY" in text:
                raise ValueError("Only static vector artwork is accepted.")
            root=ElementTree.fromstring(text)
            if root.tag!="{http://www.w3.org/2000/svg}svg":
                raise ValueError("Missing SVG root.")
            for obj in root.iter():
                if obj.tag.split("}")[-1] not in ("svg","path","g","rect","line","circle","ellipse","polyline","polygon","title","desc"):
                    raise ValueError("Only static vector shapes can be previewed.")
                for key,value in obj.attrib.items():
                    if key.lower().startswith("on") or key.endswith("href") or key=="style" or "url(" in value.lower():
                        raise ValueError("Linked or scripted SVG images cannot be previewed.")
            return dict(width=root.get("width","Auto"),height=root.get("height","Auto"))
        if ext in SOUNDS | VIDEOS:
            head=source.read(12)
            signatures={".mp4":head[4:8]==b"ftyp",".m4a":head[4:8]==b"ftyp",".webm":head.startswith(b"\x1aE\xdf\xa3"),
                        ".wav":head.startswith(b"RIFF") and head[8:]==b"WAVE",".ogg":head.startswith(b"OggS"),
                        ".flac":head.startswith(b"fLaC"),".mp3":head.startswith(b"ID3") or
                        (len(head)>1 and head[0]==255 and head[1]&224==224)}
            if not signatures[ext]:
                raise ValueError("File type and media header do not match.")
            return dict(playback="audio" if ext in SOUNDS else "video")
        if ext == ".glb":
            return glb_info(source, size)
        if ext == ".fbx":
            return fbx_info(source)
        with Image.open(source, formats=["JPEG", "PNG", "WEBP"]) as image:
            if image.format != {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}[ext]:
                raise ValueError("Image type does not match the file extension.")
            if verify:
                image.load()
            return dict(width=image.width, height=image.height)
    except (KeyError, AttributeError, TypeError, IndexError, struct.error, json.JSONDecodeError, ElementTree.ParseError,
            UnicodeError, RecursionError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError("Could not read this file. Check the format and try again.") from exc


class Catalog:
    def __init__(self, root, assets=None):
        self.root = Path(root).resolve()
        self.assets = inside(self.root, Path(assets).absolute() if assets else self.root / "assets")
        if not self.assets.is_dir():
            raise ValueError("The library folder is unavailable. Choose another folder.")
        self.prefix = self.assets.relative_to(self.root).as_posix()
        self.prefix = "" if self.prefix == "." else self.prefix + "/"
        self.art = self.assets / "source" / "art_direction"
        self.link = inside(self.root, self.root / ".art-cache/gallery/godot-linked")
        self.observe_project()
        self.lock = threading.RLock()
        self.before_write = lambda: None
        self.paths, self.rows, self.meta = {}, {}, {}
        self.last_scan = -1
        self.revision = ""
        self.folders = []
        self.watch = None
        self.warning = ""

    def observe_project(self):
        if (self.root/"project.godot").is_file() and not self.link.exists():
            inside(self.root,self.link).parent.mkdir(exist_ok=True,parents=True)
            self.link.touch()
        return self.link.exists() or (self.root/".art-cache/usage.sqlite").exists()

    def target(self, folder):
        if folder not in self.folders:
            raise ValueError("Choose an existing folder.")
        dest = inside(self.assets, self.assets / folder_path(folder))
        if not dest.is_dir():
            raise ValueError("The destination folder no longer exists.")
        return dest

    def new_category(self, name, parent=""):
        with self.lock:
            self.refresh()
            dest = inside(self.assets, self.target(parent) / valid_name(name))
            if not visible_folder(dest.relative_to(self.assets)):
                raise ValueError("Choose a different folder name.")
            self.before_write()
            dest.mkdir()
            if name.casefold() == "not approved" and self.observe_project():
                (dest / ".gdignore").touch(exist_ok=False)
            self.last_scan = -1
            return dest.relative_to(self.assets).as_posix()

    def import_file(self, category, name, data):
        ext = Path(valid_name(name)).suffix.lower()
        if ext not in MEDIA or not 0 < len(data) <= MAX_BYTES:
            raise ValueError("Choose a supported file up to 256 MB.")
        info = inspect_file(io.BytesIO(data), ext, len(data), verify=True)
        if info.get("imageNames"):
            raise ValueError("This FBX links to separate images. Drop the entire downloaded folder.")
        with self.lock:
            self.refresh()
            if category not in self.folders:
                raise ValueError("Choose an existing library folder.")
            base = self.target(category)
            dest = inside(self.root, base / name)
            if dest.exists():
                raise FileExistsError("That name is already in this folder. Rename the incoming file first.")
            if ext in {".glb",".fbx"} and Path(str(dest)+".studio.json").exists():
                raise FileExistsError("Model settings already exist here. Choose a different name.")
            # Only publish a complete file. A concurrent Explorer copy must win over our import.
            with tempfile.TemporaryDirectory(dir=base, prefix=".import-") as staging:
                tmp = Path(staging) / "asset.tmp"
                with tmp.open("xb") as temp:
                    temp.write(data)
                self.before_write()
                if os.name == "nt":
                    tmp.rename(dest)  # Windows rename refuses to replace an existing destination.
                else:
                    os.link(tmp, dest)
            self.last_scan = -1
            return self.asset_id(dest, True)

    def import_folder(self, category, name, data):
        parts = unpack(data, valid_name)
        valid_name(name)
        effect=effects.CATEGORY in category.split("/") and any(p.as_posix().lower() in effects.PREVIEWS for p in parts)
        if effect:
            effects.validate_effect({p.as_posix():v for p,v in parts.items()})
        for path, payload in parts.items():
            if path.name.lower().endswith((".glb.studio.json",".fbx.studio.json")):
                validate_settings(path,parts)
                continue
            if effect and path.suffix.lower() in effects.SOURCES:
                continue
            ext = path.suffix.lower()
            if ext not in MEDIA:
                raise ValueError("The folder contains a file that cannot be imported here.")
            inspect_file(io.BytesIO(payload), ext, len(payload), verify=True)
        with self.lock:
            self.refresh()
            if category not in self.folders:
                raise ValueError("Choose an existing folder.")
            base = self.target(category)
            location = publish(base, name, parts, self.before_write)
            self.last_scan = -1
            main = next((p for p in parts if p.suffix.lower() in {".glb",".fbx"}), next(iter(parts)))
            if effect:
                main=next(p for p in parts if p.as_posix().lower() in effects.PREVIEWS)
            return self.asset_id(location / main, True)

    def asset_id(self, path, managed=False):
        if managed:
            stat = path.stat()
            if stat.st_ino and stat.st_nlink == 1:
                return unique_id(f"{self.assets}:{stat.st_dev}:{stat.st_ino}")
        if path.is_relative_to(self.art):
            return unique_id(path.relative_to(self.art).as_posix())
        return unique_id(path.relative_to(self.assets).as_posix() + "|")

    def add(self, path):
        try:
            stat = path.stat()
            rel = path.relative_to(self.assets).as_posix()
            stamp = (stat.st_mtime_ns, stat.st_size)
            if self.meta.get(rel, (None,))[0] != stamp:
                with path.open("rb") as stream:
                    try:
                        info = inspect_file(stream, path.suffix.lower(), stat.st_size)
                    except ValueError as exc:
                        info = dict(error=str(exc))
                self.meta[rel] = stamp, info
            info = self.meta[rel][1].copy()
            if 'maps' in info:
                info['maps'] = [m.copy() for m in info['maps']]
        except OSError:
            return
        uid = self.asset_id(path, True)
        row = dict(id=uid, name=path.stem, path=rel, **describe(path.relative_to(self.assets)),
                   format=path.suffix[1:].upper(), size=stat.st_size,
                   version=f"{stat.st_mtime_ns:x}-{stat.st_size:x}", modified=stat.st_mtime_ns,
                   refs=[], **info)
        self.paths[uid], self.rows[uid] = path, row
        return row

    def link_art(self):
        """Optional adjacent metadata can link artwork, but can never create a card or change a path."""
        images = {path.relative_to(self.art).as_posix(): uid for uid,path in self.paths.items()
                  if path.is_relative_to(self.art)}
        for uid, row in self.rows.items():
            if row["format"] not in {"GLB","FBX"}:
                continue
            try:
                info = self.settings.get(uid,{})
                row["refs"] = [images[ref] for ref in info.get("references",[]) if isinstance(ref,str) and ref in images]
                if info.get("main") is True:
                    row["primary"]=True
                if isinstance(info.get("turn"),int):
                    row["turn"] = info["turn"]
                if isinstance(info.get("finish"),str):
                    row["finish"] = info["finish"]
            except (OSError,ValueError,AttributeError,TypeError):
                self.warning = "Check the artwork links beside " + row["name"] + "."

    def refresh(self, force=False):
        with self.lock:
            if not force and self.last_scan >= 0 and time.monotonic() - self.last_scan < 1.5:
                return
            if self.watch:
                changed=self.watch.changed()
                if not force and self.last_scan>=0 and not changed:
                    self.last_scan=time.monotonic()
                    return
            self.warning = ""
            self.paths, self.rows, self.attachments, self.settings = {}, {}, {}, {}
            inside(self.root, self.assets)
            if not self.assets.is_dir():
                raise ValueError("Library folder unavailable. Reconnect the drive or change folders.")
            self.folders = []
            paths = []
            for directory, names in folders_under(self.assets):
                rel = directory.relative_to(self.assets)
                self.folders.append("/".join(rel.parts))
                effect = effects.CATEGORY in rel.parts
                for name in names:
                    path = directory / name
                    if (name.startswith(".") or path.is_symlink() or
                            path.suffix.lower() not in MEDIA and not (effect and path.suffix.lower() in effects.SOURCES)):
                        continue
                    if path.is_file():
                        paths.append(path)
            models, glbs, candidates = [], [], []
            for path in effects.collect(self, paths):
                if path.suffix.lower() in IMAGE_TYPES:
                    candidates.append(path)
                    continue
                row = self.add(path)
                if not row or row["format"] not in ("GLB","FBX"):
                    continue
                try:
                    settings = model_settings(path)
                    self.settings[row["id"]] = settings
                    if settings:
                        # Preview and edit requests must also expire when only the sidecar changes.
                        row["version"] = hashlib.sha256(json.dumps([row["version"],settings]).encode()).hexdigest()[:24]
                except (ValueError,OSError):
                    self.warning = "Could not read preview settings for " + row["name"]
                    row["error"] = self.warning
                if row["format"] == "FBX":
                    models.append(row)
                elif "maps" in row:
                    glbs.append(row)
            used = link_maps(self, models, candidates) | link_glb(self, glbs, candidates)
            for path in candidates:
                if path not in used:
                    self.add(path)
            self.link_art()
            self.meta = {r["path"]: self.meta[r["path"]] for r in self.rows.values()}
            self.revision = hashlib.sha256(json.dumps([self.rows, self.folders, self.warning],
                                                      sort_keys=True).encode()).hexdigest()
            self.sorted_rows = sorted(self.rows.values(), key=lambda r: (r["format"] not in ("GLB","FBX"),
                        not r.get("primary"),r["status"]=="Not Approved",len(r["tags"]),-r["modified"],r["path"]))
            self.last_scan = time.monotonic()

    def snapshot(self, force=False):
        with self.lock:
            self.refresh(force)
            rows = self.sorted_rows
            return dict(project=self.observe_project(), folders=self.folders, items=rows,
                        revision=self.revision, warning=self.warning, prefix=self.prefix,
                        label=self.assets.name, directory=str(self.assets))

    def resolve(self, uid):
        with self.lock:
            if uid in self.attachments:
                path, meta = self.attachments[uid]
                return inside(self.root, path), meta
            return inside(self.assets, self.paths[uid]), self.rows[uid]


def thumbnail(path,size=(480,420)):
    with Image.open(path, formats=["JPEG", "PNG", "WEBP"]) as image:
        image.thumbnail(size)
        thumb = ImageOps.exif_transpose(image).convert("RGBA")
        output = io.BytesIO()
        thumb.save(output, format="WEBP", quality=84)
        return output.getvalue()

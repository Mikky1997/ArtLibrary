"""FBX companion images and length-delimited, local folder drops."""
from __future__ import annotations

from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import posixpath
import re
import struct
import tempfile

from media_types import IMAGE_TYPES, unique_id


def purpose(name):
    key = name.casefold().replace("_", "")
    for fragments, label in [
        (("normal", "nrm"), "Normal"), (("metallicroughness", "metalrough"), "Metallic + roughness"),
        (("metal",), "Metallic"), (("rough",), "Roughness"), (("ao.", "occlusion"), "Occlusion"),
        (("albedo", "color", "diffuse", "rgb", "paint"), "Base color"),
        (("emiss",), "Emission"), (("opacity","alpha"), "Opacity")]:
        if any(fragment in key for fragment in fragments):
            return label
    return "Image"


def fbx_info(stream):
    raw = stream.read()
    if not raw.startswith(b"Kaydara FBX Binary  \0\x1a\0") and not (
            b"FBXHeaderExtension:" in raw[:8192] and b"FBXVersion:" in raw[:8192]):
        raise ValueError("This file is not an FBX scene.")
    if b"Geometry" not in raw or b"Vertices" not in raw:
        raise ValueError("No FBX mesh found.")
    # Retain basenames only. Never open absolute source-machine paths stored in the file.
    names = {}
    companions = set()
    for match in re.finditer(rb"\.(?:png|jpe?g|webp)\b", raw, re.IGNORECASE):
        end = match.end()
        part = re.split(rb'[\x00-\x1f\\/"<>:?*|]',raw[max(0,end-512):end])[-1]
        name = part.decode("utf-8", "replace").strip()
        names.setdefault(name.casefold(), name)
        prefix=raw[max(0,end-512):end-len(part)].lower()
        if prefix.endswith((b".fbm/",b".fbm\\")):
            companions.add(name.casefold())
    return {"imageNames": list(names.values()), "companionNames":sorted(companions), "textures": len(names)}


def parse_settings(data):
    try:
        info = json.loads(data.decode("utf-8-sig"))
    except (ValueError, RecursionError) as exc:
        raise ValueError("Invalid model settings.") from exc
    if not isinstance(info,dict) or not isinstance(info.get("textures",[]),list):
        raise ValueError("Invalid model metadata.")
    return info


def validate_settings(side, files):
    """Resolve folder imports only against the incoming files, never the destination."""
    model = side.with_suffix("").with_suffix("")
    if model not in files or len(files[side]) > 65536:
        raise ValueError("Check the matching model and settings size for "+side.name)
    info = parse_settings(files[side])
    for entry in info.get("textures",[]):
        if not isinstance(entry,dict) or not isinstance(entry.get("role"),str):
            raise ValueError("Invalid texture entry in "+side.name)
        rel = entry.get("file")
        if not isinstance(rel,str) or rel.startswith("/") or ":" in rel or "\\" in rel:
            raise ValueError("Invalid texture path in "+side.name)
        path = Path(posixpath.normpath(posixpath.join(model.parent.as_posix(),rel)))
        if path not in files or path.suffix.lower() not in IMAGE_TYPES:
            raise ValueError("Missing texture in the selected folder · "+rel)


def model_settings(path):
    side = Path(str(path)+".studio.json")
    if side.exists() or side.is_symlink():
        if side.is_symlink() or not side.is_file() or side.stat().st_size>65536:
            raise ValueError("Invalid model settings.")
        return parse_settings(side.read_bytes())
    return {}


def link_glb(catalog, models, images):
    """Link explicitly declared maps and Godot-extracted copies of embedded images."""
    used = set()
    if not models:
        return used
    indexed = {p:p for p in images}
    extracted = {}
    if any(row.get("maps") for row in models):
        for image in images:
            extracted.setdefault((image.parent, image.stem.casefold()), image)
    for row in models:
        path = catalog.paths[row["id"]]
        settings = catalog.settings.get(row["id"],{})
        missing = []
        digest = hashlib.sha256(row["version"].encode())
        embedded = list(row.get("maps",[]))
        bindings = []
        for info in settings.get("textures",[]) if isinstance(settings.get("textures"),list) else []:
            if not isinstance(info,dict) or not isinstance(info.get("file"),str) or not isinstance(info.get("role"),str):
                missing.append("Invalid texture entry")
                continue
            rel = info["file"]
            if Path(rel).is_absolute() or ":" in rel or "\\" in rel:
                missing.append("Invalid texture path")
                continue
            img = Path(os.path.normpath(path.parent/rel))
            base = catalog.assets
            if img not in indexed or not img.is_relative_to(base):
                missing.append(rel)
                continue
            bindings.append((indexed[img],dict(name=rel,role=info["role"])))
        for part in embedded:
            # Godot extracts embedded images as Model_Image.jpg on import.
            name = path.stem+"_"+part["name"]
            candidate = extracted.get((path.parent,name.casefold()))
            if candidate:
                bindings.append((candidate,part))
                part["extracted"] = True
        for img, info in bindings:
            try:
                stat = img.stat()
            except OSError:
                missing.append(info["name"])
                continue
            uid = unique_id("texture:"+img.relative_to(catalog.root).as_posix())
            stamp = f"{stat.st_mtime_ns:x}-{stat.st_size:x}"
            info.update(id=uid,path=img.relative_to(catalog.assets).as_posix(),version=stamp,format=img.suffix[1:].upper(),size=stat.st_size)
            catalog.attachments[uid] = (img,info)
            if not info.get("extracted"):
                row["maps"].append(info)
                row["size"] += stat.st_size
            digest.update((uid+stamp).encode())
            used.add(img)
        if bindings or missing:
            row.update(textures=len(row["maps"]),missing=missing,version=digest.hexdigest()[:24])
        if isinstance(settings.get("tints"),dict):
            row["tints"] = {k:v for k,v in settings["tints"].items() if isinstance(v,str) and re.fullmatch("#[0-9a-fA-F]{6}",v)}
    return used


def link_maps(catalog, models, images):
    """Only consume explicitly named images or a matching sibling .fbm folder."""
    used = set()
    if not models:
        return used
    by_folder = defaultdict(dict)
    for image in images:
        by_folder[image.parent].setdefault(image.name.casefold(),[]).append(image)
    for row in models:
        path = catalog.paths[row["id"]]
        sidecar = path.with_suffix(".fbm")
        siblings = by_folder.get(path.parent,{})
        companion = by_folder.get(sidecar,{})
        names = row.pop("imageNames", [])
        companions = row.pop("companionNames",[])
        if not names:
            names = [group[0].name for group in companion.values()]
        maps, missing = [], []
        digest = hashlib.sha256(row["version"].encode())
        for name in names:
            exact = companion.get(name.casefold())
            hits = exact or siblings.get(name.casefold(),[])
            if len(hits) != 1 or (not exact and (sidecar.is_dir() or name.casefold() in companions)):
                missing.append(name)
                continue
            file = hits[0]
            try:
                stat = file.stat()
            except OSError:
                missing.append(name)
                continue
            uid = unique_id("texture:" + file.relative_to(catalog.root).as_posix())
            stamp = f"{stat.st_mtime_ns:x}-{stat.st_size:x}"
            maps.append(dict(id=uid, path=file.relative_to(catalog.assets).as_posix(), name=file.name, role=purpose(file.name), version=stamp,
                             format=file.suffix[1:].upper(), size=stat.st_size))
            catalog.attachments[uid] = (file, maps[-1])
            digest.update((uid+stamp).encode())
            row["size"] += stat.st_size
            used.add(file)
        row.update(maps=maps, missing=missing, textures=len(maps), version=digest.hexdigest()[:24])
        if row["tags"] and path.stem.lower().startswith(("tripo_", "model")):
            row["name"] = path.parent.name
    return used


def unpack(data, valid_name):
    if len(data)<4:
        raise ValueError("Missing file list.")
    length, = struct.unpack_from("<I", data)
    if not 1 <= length <= 1024*1024 or length+4>len(data):
        raise ValueError("Invalid file list.")
    entries = json.loads(data[4:length+4])
    if not isinstance(entries,list) or not 1<=len(entries)<=500:
        raise ValueError("Choose a folder with at most 500 files.")
    offset = length + 4
    result = {}
    seen = set()
    for entry in entries:
        if not isinstance(entry,dict) or not isinstance(entry.get("path"),str):
            raise ValueError("Invalid file entry.")
        parts = entry["path"].split("/")
        if len(parts)>16:
            raise ValueError("Folder is too deeply nested.")
        relative = Path(*(valid_name(p) for p in parts))
        key = relative.as_posix().casefold()
        size = entry.get("size")
        if key in seen or type(size) is not int or size<=0 or size+offset>len(data):
            raise ValueError("Incomplete folder or duplicate file.")
        seen.add(key)
        result[relative] = data[offset:offset+size]
        offset += size
    if offset != len(data):
        raise ValueError("Unexpected data after the last file.")
    return result


def publish(base, folder, files, before_write):
    target = base / folder
    if target.exists() or target.is_symlink():
        raise FileExistsError("A folder with that name already exists. Choose a different name.")
    with tempfile.TemporaryDirectory(prefix=".incoming-", dir=base) as tmp:
        root = Path(tmp)/"package"
        for rel, data in files.items():
            dest = root / rel
            dest.parent.mkdir(parents=True,exist_ok=True)
            with dest.open("xb") as out:
                out.write(data)
        before_write()
        root.rename(target)
    return target

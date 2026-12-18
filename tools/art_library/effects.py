"""A video is the only live preview of an effect. Treat sources strictly as data."""
import hashlib
from pathlib import Path
import posixpath
import re

CATEGORY="Visual Effects"
SOURCES={".tscn",".tres",".gdshader",".gdshaderinc"}
PREVIEWS={"preview.webm","preview.mp4"}
DEPENDENCIES=SOURCES|{".jpg",".jpeg",".webp",".png",".ogg",".wav",".mp3",".glb"}
LINK=re.compile(r'(?:\bpath\s*=\s*|#include\s*)["\']([^"\']+)["\']')
SCRIPT=re.compile(r'(?i)\b(?:GDScript|CSharpScript|Script|script/source|EditorPlugin|GDExtension)\b|\.(?:gd|cs|dll|gdextension)\b')


def validate_effect(files,base=""):
    """Inspect self-contained paths without loading engine resources or executing a shader."""
    for name,data in files.items():
        if Path(name).suffix.lower() not in SOURCES:
            continue
        if len(data)>4*1024**2:
            raise ValueError("Effect source exceeds 4 MB.")
        text=data.decode("utf-8-sig")
        if SCRIPT.search(text) or "\x00" in text:
            raise ValueError("Remove scripts from the effect or share a recording by itself.")
        if name.lower().endswith((".tscn",".tres")) and not text.lstrip().startswith(("[gd_scene","[gd_resource")):
            raise ValueError("Invalid effect resource · "+name)
        for path in LINK.findall(text):
            target=posixpath.normpath(posixpath.join(posixpath.dirname(name),path))
            if base and path.startswith(base+"/"):
                target=path[len(base)+1:]
            if target not in files or "\\" in path:
                raise ValueError("Missing or external effect file · "+path)
        if any(not base or not path.startswith(base+"/") or path[len(base)+1:] not in files
               for path in re.findall(r'res://[^"\']+',text)):
            raise ValueError("Check external resource paths in "+name)


def collect(lib,paths):
    from catalog import inside
    grouped=set()
    for preview in sorted((p for p in paths if p.name.lower() in PREVIEWS and CATEGORY in p.relative_to(lib.assets).parts),key=lambda p:len(p.parts)):
        if preview in grouped:
            continue
        directory=preview.parent
        if directory.name in (CATEGORY, "Approved", "Not Approved"):
            continue
        row=lib.add(preview)
        if not row:
            continue
        items=[p for p in paths if p.is_relative_to(directory) and p.suffix.lower() in DEPENDENCIES]
        if not any(p.suffix.lower() in SOURCES for p in items):
            items=[]  # A recording alone has no texture dependencies.
        row.update(name=directory.name,effect=True,sources=[])
        digest=hashlib.sha256(row["version"].encode())
        grouped.add(preview)
        try:
            data={}
            for p in sorted(items):
                relative=p.relative_to(directory).as_posix()
                if p.suffix.lower() in SOURCES and inside(lib.root,p).stat().st_size>4*1024**2:
                    raise ValueError("Effect source exceeds 4 MB.")
                data[relative]=p.read_bytes() if p.suffix.lower() in SOURCES else b""
                stat=p.stat()
                digest.update(f"{relative}|{stat.st_mtime_ns}|{stat.st_size}".encode())
                row["size"]+=stat.st_size
                row["sources"].append(relative)
            validate_effect(data,"res://"+directory.relative_to(lib.root).as_posix())
        except (OSError,ValueError) as exc:
            row["missing"]=[str(exc)]
        row["version"]=digest.hexdigest()[:24]
        grouped.update(items)
    return [p for p in paths if p not in grouped and p.suffix.lower() not in SOURCES]

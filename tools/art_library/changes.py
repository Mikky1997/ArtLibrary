"""Guard local changes to a file and its dependencies."""
import os
from pathlib import Path
import secrets
import time

from bundles import model_settings
from catalog import inside, valid_name, folders_under, STATUSES, RASTERS
from reference_index import ReferenceIndex


class Locked(ValueError):
    pass


def move_set(root, pairs):
    """Check every destination before moving anything. Roll back on a partial failure."""
    for src, dst in pairs:
        inside(root,src)
        inside(root,dst)
        if not src.is_file():
            raise Locked("A file changed on disk. Refresh the library.")
        if dst.exists():
            raise FileExistsError("A file at the destination already exists.")
    moved = []
    try:
        for src, dst in pairs:
            dst.parent.mkdir(parents=True, exist_ok=True)
            if os.name == "nt":
                src.rename(dst)
            else:
                os.link(src,dst)
                src.unlink()
            moved.append((dst,src))
    except OSError:
        for new, old in reversed(moved):
            if not old.exists():
                new.rename(old)
        raise


def check_external_maps(lib, paths):
    """A narrow view can hide a sibling model that still needs one of these textures."""
    images = {p for p in paths if p.suffix.lower() in RASTERS}
    if not images:
        return
    scope = lib.root
    for parent in (lib.assets, *lib.assets.parents):
        if parent.name.casefold()=="assets" or (parent/".git").exists() or parent==lib.root!=lib.assets:
            scope = parent
            break
    if scope==lib.assets:
        return
    for folder,names in folders_under(scope):
        if folder.is_relative_to(lib.assets):
            continue
        for name in names:
            if name.lower().endswith(".fbx") and any(img.parent==(folder/name).with_suffix(".fbm") for img in images):
                raise Locked("This texture belongs to an FBX outside this folder.")
            if not name.casefold().endswith(".glb.studio.json"):
                continue
            model=folder/name[:-len(".studio.json")]
            if not model.is_file():
                continue
            try:
                maps=model_settings(model).get("textures",[])
            except (OSError, ValueError) as exc:
                raise Locked("Check the model settings beside "+model.name+" first.") from exc
            for entry in maps:
                if isinstance(entry,dict) and isinstance(entry.get("file"),str):
                    if Path(os.path.normpath(folder/entry["file"])) in images:
                        raise Locked("A texture is shared with a model outside this folder.")


def parts(lib, row, extras=True):
    uid = row["id"]
    paths = [lib.paths[uid]]
    paths.extend([paths[0].parent/name for name in row.get("sources",[])])
    for m in row.get("maps", []):
        if "id" not in m:
            continue
        if any(other["id"]!=uid and any(ref.get("id")==m["id"] for ref in other.get("maps",[]))
               for other in lib.rows.values()):
            raise Locked("A texture is shared by two models. Keep the files together.")
        paths.append(lib.attachments[m["id"]][0])
    check_external_maps(lib,paths)
    if extras:
        for source in list(paths):
            for suffix in (".import",".uid",".studio.json"):
                side = Path(str(source)+suffix)
                if side.is_file():
                    paths.append(side)
    return list(dict.fromkeys(paths))


class Changes:
    def __init__(self, library):
        self.lib = library
        self.undo = {}
        self.report = None
        self.index = ReferenceIndex(library)

    def check(self):
        with self.lib.lock:
            self.lib.refresh(True)
            self.report = self.index.check(self.lib,force=True)
            return self.report

    def ensure_free(self, uid):
        current = self.report
        if current["uses"].get(uid):
            raise Locked("In use. Open Where Used and remove every reference first.")
        if current["issues"]:
            raise Locked("Scan incomplete. Resolve the reported references before changing files.")

    def bin(self):
        return inside(self.lib.root, self.lib.root/".art-cache/gallery/trash"/
                      (time.strftime("%Y%m%d-%H%M%S")+"-"+secrets.token_hex(8)))

    def apply(self, req):
        with self.lib.lock:
            lib = self.lib
            action = req.get("action")
            if action=="undo":
                restore = self.undo.get(req.get("undo"))
                if not restore:
                    raise Locked("Undo is no longer available.")
                lib.before_write()
                move_set(lib.root, restore)
                del self.undo[req["undo"]]
                lib.last_scan = -1
                return {"message":"Restored to the original folder."}
            if lib.observe_project() and self.index.worker and (self.index.pending or self.index.lock.locked()):
                raise Locked("Usage is being checked. Wait for Where Used to finish.")
            self.check()
            uid = req.get("id")
            row = lib.rows.get(uid)
            if not row or row["version"]!=req.get("version") or row["path"]!=req.get("path"):
                raise Locked("The file changed. Refresh the library first.")
            self.ensure_free(uid)
            if action not in {"delete","approve","move","rename","unapprove"}:
                raise ValueError("Unknown operation.")
            src = lib.paths[uid]
            sources = parts(lib,row)
            if action=="delete":
                trash = self.bin()
                pairs = [(p, trash/p.relative_to(lib.assets)) for p in sources]
                lib.before_write()
                move_set(lib.root,pairs)
                token = secrets.token_hex(16)
                self.undo[token] = [(b,a) for a,b in pairs]
                lib.last_scan = -1
                return {"message":"Moved to Trash.", "undo":token}
            if row.get("error") or row.get("missing"):
                raise Locked("Fix the missing or unreadable files first.")
            dest = src
            state = None
            if action == "move":
                folder = lib.target(req.get("category"))
                dest = folder / src.name
            elif action in {"approve", "unapprove"}:
                state = "Approved" if action == "approve" else "Not Approved"
                parts_rel = src.relative_to(lib.assets).parts
                previous = next((i for i in reversed(range(len(parts_rel)-1))
                                 if parts_rel[i].casefold() in {s.casefold() for s in STATUSES}), None)
                if previous is None or row["status"] == state:
                    raise Locked("Select an existing approval folder.")
                base = lib.assets.joinpath(*parts_rel[:previous]) / state
                dest = base.joinpath(*parts_rel[previous+1:])
            if row.get("effect") and action!="delete" and any(
                    b"res://" in p.read_bytes() for p in sources if p.suffix.lower() in {".tscn",".tres",".gdshader",".gdshaderinc"}):
                raise Locked("This effect contains project paths. Convert them to relative paths before moving it.")
            if row.get("effect") and action=="move":
                raise Locked("Keep effects under Visual Effects to retain their package.")
            if action=="rename" and row.get("effect"):
                dest=src.parent.with_name(valid_name(req.get("name")))/src.name
            elif action=="rename":
                dest = src.with_name(valid_name(valid_name(req.get("name"))+src.suffix))
            if src==dest:
                raise Locked("Choose a different name or folder.")
            inside(lib.root,dest)
            backup = []
            if dest.exists():
                if row.get("effect") or action!="approve" or not dest.is_file():
                    raise FileExistsError("A file with that name already exists.")
                old_row = next((r for r in lib.rows.values() if lib.paths[r["id"]]==dest),None)
                if not old_row:
                    raise Locked("The destination changed. Refresh first.")
                if req.get("previous")!=old_row["version"]:
                    return {"conflict":{"name":old_row["name"],"version":old_row["version"],
                                        "size":old_row["size"],"locked":bool(self.report["uses"].get(old_row["id"]))}}
                if req.get("choice")=="both":
                    if len(sources)>1 and row["format"]=="FBX":
                        dest = dest.parent.with_name(dest.parent.name+" "+secrets.token_hex(2))/dest.name
                        if not dest.is_relative_to(base):
                            raise Locked("Place this FBX in its own subfolder first.")
                    else:
                        count = 2
                        while (candidate:=dest.with_name(f"{dest.stem} {count}{dest.suffix}")).exists():
                            count += 1
                        dest = candidate
                elif req.get("choice")=="replace":
                    self.ensure_free(old_row["id"])
                    if row["format"]=="FBX":
                        raise Locked("Keep both FBX packages to protect their separate textures.")
                    # Keep Godot's existing import settings and identity for the same path.
                    backup = [(dest,self.bin()/dest.name)]
                else:
                    raise Locked("Choose Replace or Keep Both.")
            if dest.parent != src.parent and any(not path.is_relative_to(src.parent) for path in sources):
                raise Locked("This package uses a sibling folder. Keep its textures in place.")
            lib.before_write()
            if state == "Not Approved" and lib.observe_project():
                inside(lib.root,base).mkdir(parents=True,exist_ok=True)
                ignore=inside(lib.root,base/".gdignore")
                if not ignore.exists():
                    ignore.touch(exist_ok=False)
            pairs = []
            for path in sources:
                if path==src:
                    new = dest
                elif str(path) in (str(src)+".import",str(src)+".uid",str(src)+".studio.json"):
                    new = Path(str(dest)+str(path)[len(str(src)):])
                else:
                    new = path if dest.parent == src.parent else dest.parent/path.relative_to(src.parent)
                if path!=new:
                    pairs.append((path,new))
            move_set(lib.root,backup)
            try:
                move_set(lib.root,pairs)
            except Exception:
                if backup:
                    move_set(lib.root,[(b,a) for a,b in backup])
                raise
            lib.last_scan = -1
            folder = "/".join(dest.parent.relative_to(lib.assets).parts)
            return dict(message="Saved in "+(folder or lib.assets.name), id=lib.asset_id(dest, True),
                        category=folder)

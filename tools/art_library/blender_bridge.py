"""Validate an explicit model selection and hand it to a fresh, independent Blender."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

from catalog import Catalog, inside, valid_name, folder_path, RASTERS
from changes import Locked, move_set
import transfers


def choose(profile):
    # Executable paths are accepted only from the native chooser, never from HTTP input.
    from tkinter import Tk, filedialog
    root = Tk()
    root.withdraw()
    try:
        root.attributes("-topmost", True)
        name = filedialog.askopenfilename(parent=root, title="Locate Blender",
                                          filetypes=[("Blender", "blender.exe")])
    finally:
        root.destroy()
    if not name:
        return {"path": ""}
    exe = Path(name).resolve()
    if exe.name.lower() != "blender.exe" or not exe.is_file():
        raise Locked("Choose blender.exe.")
    profile.mkdir(parents=True, exist_ok=True)
    (profile/"blender.txt").write_text(str(exe), encoding="utf-8")
    return {"path": str(exe)}


def executable(profile):
    preference = profile/"blender.txt"
    if preference.is_file():
        exe = Path(preference.read_text(encoding="utf-8").strip())
        if exe.is_absolute() and exe.name.lower() == "blender.exe" and exe.is_file():
            return exe
    base = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))/"Blender Foundation"
    versions = list(base.glob("Blender */blender.exe"))
    versions = [p for p in versions if p.is_file()]
    if versions:
        return max(versions, key=lambda p: tuple(map(int, re.findall(r"\d+", p.parent.name))))
    raise Locked("Blender was not found. Locate blender.exe and try again.")


def check_model(row, pick=None):
    if not row or (pick and (row["path"] != pick["path"] or row["version"] != pick["version"])):
        raise Locked("This model changed. Refresh and select it again.")
    if row.get("missing"):
        raise Locked(row["name"]+" needs these textures: "+", ".join(row["missing"]))
    if row["format"] not in ("GLB", "FBX") or row.get("error"):
        raise Locked("Choose a complete GLB or FBX and check its textures.")


def manifest(lib, row):
    def resolve(name):
        return str(inside(lib.assets, lib.assets/folder_path(name)))
    maps = []
    for entry in row.get("maps", []):
        if entry.get("id") and not entry.get("extracted"):
            filename = resolve(entry["path"])
            if Path(filename).suffix.lower() not in RASTERS:
                raise Locked("Unsupported texture type.")
            maps.append({"file": filename, "role": entry["role"]})
    return dict(file=resolve(row["path"]), maps=maps, name=row["name"])


def local_models(lib, picks):
    with lib.lock:
        lib.refresh(True)
        models = []
        for pick in picks:
            row = lib.rows.get(pick["id"])
            check_model(row, pick)
            models.append(manifest(lib, row))
        return models


def remote_models(hub, view, picks, job):
    # Reuse copy's pinned blob verification, path checks, size bounds and map resolution.
    models = []
    for i, pick in enumerate(picks):
        transfers.advance()
        row = view.remote.items.get(pick["id"])
        check_model(row, pick)
        root = job/("model-%d" % i)
        root.mkdir()
        lib = Catalog(root, root)
        copy = view.remote.copy(dict(pick, folder="", subfolder=""), lib,
                                lambda: hub.check_current(view))
        lib.refresh(True)
        item = lib.rows.get(copy["id"])
        check_model(item)
        models.append(manifest(lib, item))
    return models


def publish(hub, view, req, job, models):
    """Stage on the destination volume. Commit the entire comparison or roll back."""
    key, scope = req["destination"], req["destinationScope"]
    dest = hub.view(key, scope, edit=True)
    lib = dest.catalog
    with lib.lock:
        lib.refresh(True)
        parent = lib.target(req["folder"])
        target = parent
        if req.get("subfolder"):
            target = inside(lib.assets, target/valid_name(req["subfolder"]))
        pairs = []
        with tempfile.TemporaryDirectory(dir=parent, prefix=".incoming-") as temp:
            for i, model in enumerate(models):
                source = job/("model-%d" % i)
                prefix = Path() if len(models) == 1 else Path(valid_name(f'{i+1:02} {Path(model["file"]).stem}'[:150].rstrip(" .")))
                for file in source.rglob("*"):
                    if not file.is_file():
                        continue
                    rel = prefix/file.relative_to(source)
                    path = inside(lib.assets, target/rel)
                    if file.suffix.lower() in (".fbx", ".glb") and Path(str(path)+".studio.json").exists():
                        raise FileExistsError("Model settings already exist in this folder.")
                    if file.suffix.lower()==".fbx" and path.with_suffix(".fbm").exists():
                        raise FileExistsError("A matching FBX texture folder already exists here.")
                    tmp = Path(temp)/rel
                    tmp.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(file, tmp)
                    pairs.append((tmp, path))
                for entry in [model, *model["maps"]]:
                    entry["file"] = str(target/prefix/Path(entry["file"]).relative_to(source))
            hub.check_current(view)
            hub.check_current(dest)
            lib.before_write()
            transfers.advance(finish=True)
            move_set(lib.root, pairs)
        lib.last_scan = -1
    return target


def launch(exe, job, models):
    # The server keeps this request alive until the importer acknowledges packing.
    # A one-file launcher's own extraction directory can disappear after shutdown.
    script = job/"import_models.py"
    shutil.copyfile(Path(__file__).with_name("blender_import.py"), script)
    data = job/"models.json"
    data.write_text(json.dumps(models), encoding="utf-8")
    status = job/"result.json"
    args = [str(exe), "--factory-startup", "--disable-autoexec", "--python-exit-code", "3",
            "--python", str(script), "--", str(data)]
    try:
        process = subprocess.Popen(args, cwd=exe.parent, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
    except OSError as exc:
        raise Locked("Could not launch Blender. Check the selected executable.") from exc
    while not status.is_file():
        if process.poll() is not None and not status.is_file():
            raise Locked("Blender closed before completing the import.")
        time.sleep(.15)
    result = json.loads(status.read_text(encoding="utf-8"))
    if not result.get("ok"):
        raise Locked("Blender import failed. "+result.get("error","Check the model files."))


def open_models(hub, key, scope, req):
    picks = req["models"]
    if (not scope or not isinstance(picks, list) or not 1 <= len(picks) <= 3
            or len({p["id"] for p in picks}) != len(picks)):
        raise Locked("Select one to three different models in one library.")
    view = hub.view(key, scope)
    mode = req["mode"]
    if mode not in (("temporary", "download") if view.remote else ("local",)):
        raise Locked("Choose the file source again.")
    if mode == "download":
        if req["destination"] == key or not req["destinationScope"]:
            raise Locked("Choose another library for the download.")
        destination = hub.view(req["destination"], req["destinationScope"])
        if not destination.catalog or not destination.write:
            raise Locked("Choose a writable library for the download.")
        if req.get("subfolder"):
            valid_name(req["subfolder"])
    exe = executable(hub.profile.parent)
    with tempfile.TemporaryDirectory(prefix="ArtLibrary-Blender-", ignore_cleanup_errors=True) as temp:
        job = Path(temp)
        models = (remote_models(hub, view, picks, job) if view.remote
                  else local_models(view.catalog, picks))
        hub.check_current(view)
        saved = publish(hub, view, req, job, models) if mode == "download" else None
        transfers.advance(finish=True)
        try:
            launch(exe, job, models)
        except Locked as error:
            if saved:
                raise Locked(f"{error} Your files are saved in {saved}.") from error
            raise
    return {"opened": len(models)}

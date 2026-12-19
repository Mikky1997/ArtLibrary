"""Local folders and optional, independently scoped GitHub views."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import threading

from catalog import Catalog, folder_path, inside, project_root
from changes import Changes, Locked
from github import GitHub, address
from sharing import Remote, directories, descend
from watch import ChangeFlags
from previews import Publisher


class ReadOnly(Locked):
    pass


def installation(root):
    return hashlib.sha256(os.path.normcase(str(root.resolve())).encode()).hexdigest()


def default_profile(root):
    return Path(os.getenv("LOCALAPPDATA", Path.home()))/"Art Library"/installation(root)


def default_assets(root):
    if root.is_dir():
        for p in root.iterdir():
            if p.name in ("assets","Assets") and p.is_dir():
                return inside(root,p)
    return None


def absolute(value):
    if not isinstance(value,str) or not value or not Path(value).is_absolute() or value.startswith(("\\\\","//")):
        raise Locked("Choose an absolute folder path on this PC.")
    folder = Path(value).resolve()
    if not folder.is_dir():
        raise Locked("That folder is unavailable. Choose a folder on this PC.")
    return folder


def picker():
    """Run the native chooser on its own thread. Never open it without a button press."""
    from tkinter import Tk, filedialog
    root = Tk()
    root.withdraw()
    try:
        root.attributes("-topmost", True)
        return filedialog.askdirectory(parent=root, title="Choose a folder", mustexist=True) or ""
    finally:
        root.destroy()


def checkout(root,url):
    """Read local Git metadata only. Do not fetch, checkout, commit or run hooks."""
    program = shutil.which("git")
    if not program or not (root/".git").exists():
        raise Locked("Choose the root of a local Git checkout.")
    def read(*args):
        result = subprocess.run([program, "--no-pager", *args],cwd=root,capture_output=True,
                                env={k:v for k,v in os.environ.items() if not k.startswith("GIT_")},
                                creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),timeout=8)
        if result.returncode:
            raise Locked("Check the checkout’s origin, branch and first commit.")
        return result.stdout.decode("utf-8").strip()
    try:
        origin = read("config","--local","--get","remote.origin.url")
        for prefix in ("git@github.com:", "ssh://git@github.com/"):
            if origin.startswith(prefix):
                origin = "https://github.com/"+origin[len(prefix):]
        if address(origin).casefold() != url.casefold():
            raise Locked("That checkout belongs to a different GitHub repository.")
        return read("symbolic-ref","--short","HEAD"), read("rev-parse","--verify","HEAD")
    except (OSError,subprocess.TimeoutExpired) as exc:
        raise Locked("Could not verify this Git checkout.") from exc


class View:
    def __init__(self, key, *, catalog=None, remote=None, write=False, branch="", head=""):
        self.key = key
        self.scope = secrets.token_hex(12)
        self.catalog = catalog
        self.remote = remote
        self.branch, self.head = branch, head
        self.write = write
        self.changes = None
        self.publisher = Publisher() if catalog and not key.isdecimal() else None
        if catalog:
            catalog.watch = ChangeFlags([catalog.assets])
            self.changes = Changes(catalog)

    def close(self):
        if self.catalog:
            self.catalog.watch.close()
            self.changes.index.close()

    def snapshot(self, force=False):
        if self.catalog:
            data = self.catalog.snapshot(force)
            if data["project"]:
                index = self.changes.index
                with self.catalog.lock:
                    index.start()
                    if index.report.get("revision") != data["revision"]:
                        index.request()
        else:
            data = self.remote.snapshot()
        return dict(data, tab=self.key, scope=self.scope, remote=bool(self.remote),
                    branch=self.branch, canWrite=self.write)


class Libraries:
    def __init__(self, root, profile=None, api=None):
        self.root = root
        self.api = api
        self.lock = threading.RLock()
        self.auth = threading.Lock()
        self.views = {}
        # Keep user-specific checkout paths outside the project and its Git history.
        profile = profile or default_profile(root)
        # Leave the previous single-folder profile intact, including for an open older window.
        self.profile = profile/"tabs.json"
        source = self.profile if self.profile.is_file() else profile/"libraries.json"
        # Ordered by the user. Tab IDs stay the same across reorders and renames.
        self.records = {}
        self.last_local = ""
        self.cache_mb = 256
        if source.is_file():
            saved = json.loads(source.read_text(encoding="utf-8"))
            if saved.get("cacheMB") in (256,512,1024):
                self.cache_mb = saved["cacheMB"]
            if "tabs" in saved:
                self.records = saved["tabs"]
                self.last_local = saved.get("lastLocal", "")
            else:
                if saved.get("local"):
                    self.records["local"] = {"path": saved["local"]}
                self.records.update(saved.get("repos", {}))
            for key, item in self.records.items():
                if "url" in item:
                    if not key.isdecimal():
                        raise Locked("Invalid repository tab.")
                    item["url"] = address(item["url"])
                elif not isinstance(item.get("path"), str) or key.isdecimal():
                    raise Locked("Invalid local folder tab.")
        elif path := default_assets(root):
            self.local(path, remember=False)

    def save(self):
        self.profile.parent.mkdir(exist_ok=True,parents=True)
        tmp = self.profile.with_suffix(".tmp-"+secrets.token_hex(5))
        tmp.write_text(json.dumps({"tabs": self.records, "lastLocal": self.last_local, "cacheMB":self.cache_mb}), encoding="utf-8")
        tmp.replace(self.profile)

    def startup(self):
        # Never contact GitHub or start a watcher for every saved tab on launch.
        with self.lock:
            for key in dict.fromkeys([self.last_local, *self.records]):
                if "path" in self.records.get(key, {}):
                    try:
                        # A previous window may still have a view of a disconnected drive.
                        if not Path(self.records[key]["path"]).is_dir():
                            continue
                        return self.view(key)
                    except (OSError, ValueError):
                        continue  # Keep disconnected drives in the tab list for retry or removal.
        return None

    def tabs(self):
        with self.lock:
            result = []
            for key, item in self.records.items():
                view = self.views.get(key)
                if "path" in item:
                    path = Path(item["path"])
                    title = (path.parent.name if path.name.casefold()=="assets" else "") or path.name or str(path)
                    result.append(dict(tab=key, kind="local", name=item.get("alias") or title,
                                       title=title, directory=str(path), access="Write", sharedPreviews=bool(item.get("sharedPreviews"))))
                else:
                    title = item["url"].removeprefix("https://github.com/")
                    result.append(dict(tab=key, kind="github", name=item.get("alias") or title.split("/")[-1],
                                       title=title, folder=item["folder"], linked=bool(item.get("checkout")),
                                       access=("Write" if view.write else "Read") if view else ""))
            return result

    def arrange(self, req):
        with self.lock:
            key = req["tab"]
            if key not in self.records:
                raise Locked("This tab has been closed.")
            order = req.get("order", list(self.records))
            if not isinstance(order, list) or len(order)!=len(self.records) or set(order)!=self.records.keys():
                raise Locked("The list of tabs changed. Refresh before reordering.")
            if "cacheMB" in req and req["cacheMB"] not in (256,512,1024):
                raise Locked("Choose a supported cache size.")
            if "sharedPreviews" in req and ("path" not in self.records[key] or type(req["sharedPreviews"]) is not bool):
                raise ReadOnly("Only local folders can generate shared previews.")
            if "name" in req:
                name = req["name"].strip()
                if len(name)>60 or any(ord(c)<32 for c in name):
                    raise Locked("Choose a tab name up to 60 characters long.")
                self.records[key]["alias"] = name
            if "sharedPreviews" in req:
                self.records[key]["sharedPreviews"] = req["sharedPreviews"]
            self.cache_mb = req.get("cacheMB",self.cache_mb)
            self.records = {k:self.records[k] for k in order}
            self.save()
            return {"tabs": self.tabs()}

    def replace(self, key, view=None):
        with self.lock:
            old = self.views.pop(key,None)
            if old:
                old.close()
            if view:
                self.views[key] = view
                if view.catalog:
                    view.catalog.before_write = lambda: self.check_current(view)

    def local(self, path, remember=True):
        path = absolute(str(path))
        with self.lock:
            for key, item in self.records.items():
                if "path" in item and Path(item["path"]) == path:
                    return self.select({"tab": key})
            key = "local" if not self.records and not self.profile.exists() else "folder-"+secrets.token_hex(8)
            catalog = Catalog(project_root(path),path)
            self.replace(key,View(key,catalog=catalog,write=True))
            self.records[key] = {"path":str(path)}
            self.last_local = key
            if remember:
                self.save()
            return {"tab":key}

    def preview_view(self, key, scope=None):
        with self.lock:
            if not self.records.get(key,{}).get("sharedPreviews") or key.isdecimal():
                raise ReadOnly("Enable shared thumbnails for this local folder first.")
            view = self.view(key,scope)
        def check():
            self.check_current(view)
            if not self.records.get(key,{}).get("sharedPreviews"):
                raise ReadOnly("Shared thumbnails are disabled.")
        return view,check

    def select(self, req):
        key = req["tab"]
        if key.isdecimal():
            return self.open_repo({"tab":key})
        with self.lock:
            self.view(key)
            if self.last_local != key:
                self.last_local = key
                self.save()
            return {"tab":key}

    def destination(self, req):
        key = req["tab"]
        if key.isdecimal():
            if not self.records.get(key,{}).get("checkout"):
                raise ReadOnly("Link a writable checkout first.")
            self.open_repo({"tab":key})
        view = self.view(key)
        if not view.catalog or not view.write:
            raise ReadOnly("Choose a writable folder or linked checkout.")
        lib = view.catalog
        with lib.lock:
            lib.refresh()
            return dict(tab=key, scope=view.scope, directory=str(lib.assets), branch=view.branch,
                        folders=lib.folders, label=lib.assets.name)

    def connect(self,url,key=None):
        with self.auth:
            if self.api is None:
                self.api = GitHub()
        try:
            meta = self.api.repository(url)
        except ValueError:
            if isinstance(self.api, GitHub):
                self.api = None
            raise
        if key and str(meta["id"]) != key:
            raise Locked("Repository identity changed. Remove the tab and connect again.")
        return meta

    def options(self,req):
        key = req.get("tab")
        url = self.records[key]["url"] if key else address(req["url"])
        meta = self.connect(url,key)
        root = self.api.root_tree(url,meta["default_branch"])
        folder = req.get("folder","")
        names = sorted(directories(self.api,url,descend(self.api,url,root,folder)),key=str.casefold)
        saved = self.records.get(str(meta["id"]))
        return dict(url=url,tab=str(meta["id"]),folders=names,folder=folder,existing=bool(saved),
                    suggested=saved["folder"] if saved else next((n for n in names if n in ("assets","Assets")),""),
                    canWrite=bool(meta["permissions"].get("push")) and not meta.get("archived"))

    def open_repo(self,req):
        key = req.get("tab")
        stored = self.records.get(key)
        if key and (not stored or "url" not in stored):
            raise Locked("This tab is no longer open.")
        url = stored["url"] if stored else address(req["url"])
        meta = self.connect(url,key)
        key = str(meta["id"])
        stored = self.records.get(key,{})
        folder = req.get("folder",stored.get("folder"))
        writable = bool(meta["permissions"].get("push")) and not meta.get("archived")
        link = req.get("checkout",stored.get("checkout",""))
        if not writable:
            if req.get("checkout"):
                raise ReadOnly("Read access only. Copy to a local folder to make changes.")
            link = ""
        if link:
            path = absolute(link)
            branch, head = checkout(path,url)
            directory = inside(path,path/folder_path(folder))
            current = self.views.get(key)
            if (current and current.catalog and current.catalog.assets == directory
                    and current.branch == branch and current.head == head and stored.get("checkout")==link
                    and current.catalog.assets.is_dir()):
                return dict(tab=key)
            catalog = Catalog(project_root(directory),directory)
            view = View(key,catalog=catalog,write=True,branch=branch,head=head)
        else:
            branch = meta["default_branch"]
            root = self.api.root_tree(url,branch)
            if folder is None:
                folders=directories(self.api,url,root)
                folder=next((n for n in folders if n in ("assets","Assets")),"")
            current = self.views.get(key)
            if (current and current.remote and current.remote.api is self.api
                    and current.remote.folder == folder and current.remote.root == root
                    and current.write == writable and current.branch == branch):
                return dict(tab=key)
            view = View(key,remote=Remote(self.api,url,key,root,folder),write=writable,branch=branch)
        with self.lock:
            if req.get("tab") and self.records.get(key) is not stored:
                view.close()
                raise Locked("This tab changed. Reopen it.")
            self.records[key] = dict(url=url,folder=folder,checkout=link,alias=stored.get("alias",""))
            self.save()
            self.replace(key,view)
        return dict(tab=key)

    def remove(self,req):
        with self.lock:
            key = req["tab"]
            del self.records[key]
            self.replace(key)
            if self.last_local == key:
                self.last_local = ""
            self.save()
            if not any("url" in item for item in self.records.values()):
                self.api = None
            return {"removed":True, "tabs":self.tabs()}

    def check_current(self,view):
        # An import, usage scan or dependency download can outlive an open tab or branch.
        # No network access here. Recheck Git locally immediately before touching files.
        if self.views.get(view.key) is not view:
            raise Locked("That library changed. Open it again.")
        if view.catalog and view.key.isdecimal():
            stored = self.records[view.key]
            path = absolute(stored["checkout"])
            if (checkout(path,stored["url"]) != (view.branch,view.head)
                    or inside(path,path/folder_path(stored["folder"])) != view.catalog.assets):
                raise Locked("The linked checkout changed. Refresh before editing.")

    def view(self,key,scope=None,*,edit=False):
        with self.lock:
            view = self.views.get(key)
            if not view and scope is None and "path" in self.records.get(key,{}):
                path = absolute(self.records[key]["path"])
                view = View(key, catalog=Catalog(project_root(path),path), write=True)
                self.replace(key,view)
            if not view or (scope is not None and view.scope != scope):
                raise Locked("That library changed. Open it again.")
            if edit and (not scope or not view.catalog or not view.write):
                raise ReadOnly("This view is read only. Choose a writable library.")
            if key.isdecimal() and edit:
                stored = self.records[key]
                meta = self.connect(stored["url"],key)
                if not meta["permissions"].get("push") or meta.get("archived"):
                    self.replace(key)
                    raise ReadOnly("Write access changed. Refresh the repository.")
                self.check_current(view)
            return view

    def close(self):
        for view in self.views.values():
            view.close()

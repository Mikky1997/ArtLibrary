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


class ReadOnly(Locked):
    pass


def installation(root):
    return hashlib.sha256(os.path.normcase(str(root.resolve())).encode()).hexdigest()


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
        profile = profile or Path(os.getenv("LOCALAPPDATA",Path.home()))/"Art Library"/installation(root)
        self.profile = profile/"libraries.json"
        self.config = {"repos":{}}
        if self.profile.is_file():
            try:
                saved = json.loads(self.profile.read_text(encoding="utf-8"))
                for key, item in saved["repos"].items():
                    if key.isdecimal():
                        self.config["repos"][key] = dict(url=address(item["url"]), folder=item["folder"],
                                                         checkout=item.get("checkout",""))
                if saved.get("local"):
                    self.config["local"] = saved["local"]
            except (OSError,ValueError,KeyError,AttributeError,TypeError):
                self.config = {"repos":{}}
        try:
            path = absolute(self.config["local"]) if self.config.get("local") else default_assets(root)
            if path:
                self.local(path,remember=False)
        except (OSError,ValueError):
            pass  # Missing drive. Offer another folder without repointing a saved library.

    def save(self):
        self.profile.parent.mkdir(exist_ok=True,parents=True)
        tmp = self.profile.with_suffix(".tmp-"+secrets.token_hex(5))
        tmp.write_text(json.dumps(self.config),encoding="utf-8")
        tmp.replace(self.profile)

    def tabs(self):
        with self.lock:
            return [dict(tab=k, name=r["url"].removeprefix("https://github.com/"),
                         folder=r["folder"], linked=bool(r.get("checkout")),
                         access=("Write" if self.views[k].write else "Read") if k in self.views else "")
                    for k,r in self.config["repos"].items()]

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
        catalog = Catalog(project_root(path),path)
        with self.lock:
            if remember:
                self.config["local"] = str(path)
                self.save()
            self.replace("local",View("local",catalog=catalog,write=True))
        return {"tab":"local"}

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
        url = self.config["repos"][key]["url"] if key else address(req["url"])
        meta = self.connect(url,key)
        root = self.api.root_tree(url,meta["default_branch"])
        folder = req.get("folder","")
        names = sorted(directories(self.api,url,descend(self.api,url,root,folder)),key=str.casefold)
        saved = self.config["repos"].get(str(meta["id"]))
        return dict(url=url,tab=str(meta["id"]),folders=names,folder=folder,existing=bool(saved),
                    suggested=saved["folder"] if saved else next((n for n in names if n in ("assets","Assets")),""),
                    canWrite=bool(meta["permissions"].get("push")) and not meta.get("archived"))

    def open_repo(self,req):
        key = req.get("tab")
        stored = self.config["repos"].get(key)
        if key and not stored:
            raise Locked("This tab is no longer open.")
        url = stored["url"] if stored else address(req["url"])
        meta = self.connect(url,key)
        key = str(meta["id"])
        stored = self.config["repos"].get(key,{})
        folder = req.get("folder",stored.get("folder"))
        writable = bool(meta["permissions"].get("push")) and not meta.get("archived")
        link = req.get("checkout",stored.get("checkout",""))
        if not writable:
            if req.get("checkout"):
                raise ReadOnly("Read access only. Copy to My Library to make changes.")
            link = ""
        if link:
            path = absolute(link)
            branch, head = checkout(path,url)
            catalog = Catalog(project_root(path/folder_path(folder)),inside(path,path/folder_path(folder)))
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
            if req.get("tab") and self.config["repos"].get(key) is not stored:
                view.close()
                raise Locked("This tab changed. Reopen it.")
            self.config["repos"][key] = dict(url=url,folder=folder,checkout=link)
            self.save()
            self.replace(key,view)
        return dict(tab=key)

    def remove(self,req):
        with self.lock:
            key = req["tab"]
            del self.config["repos"][key]
            self.save()
            self.replace(key)
            if not self.config["repos"]:
                self.api = None
        return {"removed":True}

    def check_current(self,view):
        # An import, usage scan or dependency download can outlive an open tab or branch.
        # No network access here. Recheck Git locally immediately before touching files.
        if self.views.get(view.key) is not view:
            raise Locked("That library changed. Open it again.")
        if view.key != "local":
            stored = self.config["repos"][view.key]
            path = absolute(stored["checkout"])
            if (checkout(path,stored["url"]) != (view.branch,view.head)
                    or inside(path,path/folder_path(stored["folder"])) != view.catalog.assets):
                raise Locked("The linked checkout changed. Refresh before editing.")

    def view(self,key,scope=None,*,edit=False):
        with self.lock:
            view = self.views.get(key)
            if not view or (scope is not None and view.scope != scope):
                raise Locked("That library changed. Open it again.")
            if edit and (not scope or not view.catalog or not view.write):
                raise ReadOnly("This view is read only. Choose a writable library.")
            if key!="local" and edit:
                stored = self.config["repos"][key]
                meta = self.connect(stored["url"],key)
                if not meta["permissions"].get("push") or meta.get("archived"):
                    self.replace(key)
                    raise ReadOnly("Write access changed. Refresh the repository.")
                self.check_current(view)
            return view

    def close(self):
        for view in self.views.values():
            view.close()

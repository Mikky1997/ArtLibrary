"""Local Art Library. Open the browser by default, or run just the loopback server."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import errno
import hashlib
import threading
import http.client
import webbrowser
import io
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import re
from pathlib import Path
import secrets
import shutil
import sys
import time
from urllib.parse import urlsplit, parse_qs
import subprocess

HERE = Path(__file__).resolve().parent
FROZEN = getattr(sys, "frozen", False)
from sharing import copy_local
import previews
import transfers
import updates
import lifetime
import blender_bridge
from catalog import MAX_BYTES, thumbnail, inspect_file, valid_name
from bundles import purpose
from libraries import Libraries, ReadOnly, absolute, default_assets, default_profile, installation, picker

STATIC = {"/": ("web/index.html", "text/html; charset=utf-8"),
          "/notices": ("dist/notices.txt", "text/plain; charset=utf-8"),
          "/app.js": ("dist/app.js", "text/javascript; charset=utf-8"),
          "/style.css": ("web/style.css", "text/css; charset=utf-8")}
TYPES = {"PNG": "image/png", "JPEG": "image/jpeg", "JPG": "image/jpeg",
         "SVG": "image/svg+xml", "WEBP": "image/webp", "GLB": "model/gltf-binary", "FBX":"application/octet-stream",
         "WAV":"audio/wav","OGG":"audio/ogg","MP3":"audio/mpeg","FLAC":"audio/flac",
         "M4A":"audio/mp4","MP4":"video/mp4","WEBM":"video/webm"}


class LocalServer(ThreadingHTTPServer):
    allow_reuse_address = False
    request_queue_size = 32

    def __init__(self, root, port=8767, *, profile=None, api=None):
        self.root = Path(root).resolve()
        self.identity = installation(self.root)
        self.transfers = transfers.Transfers()
        self.updater = None
        self.desktop = False
        self.pages = None
        self.stopping = False
        self.requests = 0
        self.restarting = threading.Event()
        self.activity = threading.Lock()
        self.posts = 0
        self.installing = False
        self.token = secrets.token_urlsafe(32)
        self.last_seen = time.monotonic()
        self.thumbs = lru_cache(maxsize=256)(lambda path, version: thumbnail(path))
        super().__init__(("127.0.0.1", port), Handler)
        try:
            self.libraries = Libraries(self.root,profile,api)
        except Exception:
            super().server_close()
            raise
        self.address = f"127.0.0.1:{self.server_port}"
        self.url = "http://" + self.address
        self.session = dict(root=self.identity, profile=installation(self.libraries.profile.parent),
                            instance=secrets.token_hex(16))

    def server_close(self):
        if hasattr(self,"libraries"):
            self.libraries.close()
        super().server_close()

    def run(self, idle_seconds):
        self.timeout = .5
        while not self.restarting.is_set():
            with self.activity:
                now = time.monotonic()
                closed = self.pages and self.pages.expired(now)
                idle = idle_seconds and idle_seconds > 0 and now - self.last_seen >= idle_seconds
                if self.stopping or ((closed or idle) and not self.requests and
                                    not (self.pages and self.pages.busy())):
                    self.stopping = True
                    break
            self.handle_request()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, kind, size, tag=None, segment=None):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(size))
        if kind.startswith(("audio/","video/")):
            self.send_header("Accept-Ranges","bytes")
            if segment:
                self.send_header("Content-Range","bytes "+segment)
        self.send_header("Cache-Control", "private, no-cache" if tag else "no-store")
        if tag:
            self.send_header("ETag", tag)
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self'; "
                         "img-src 'self' data: blob:; media-src 'self' blob:; connect-src 'self' data: blob:; "
                         "base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.end_headers()

    def binary(self, data, kind, code=200, tag=None):
        self.reply(code, kind, len(data), tag)
        self.wfile.write(data)

    def json(self, body, code=200, tag=None):
        self.binary(json.dumps(body, ensure_ascii=False).encode(), "application/json", code, tag)

    def file(self, path, kind, tag=None):
        with path.open("rb") as f:
            size=os.fstat(f.fileno()).st_size
            if "Range" in self.headers and kind.startswith(("audio/","video/")):
                m=re.fullmatch(r"bytes=(\d{0,18})-(\d{0,18})",self.headers["Range"])
                if not m or not (m[1] or m[2]):
                    return self.reply(416,kind,0,segment="*/"+str(size))
                start=int(m[1]) if m[1] else max(0,size-int(m[2]))
                end=min(size-1,int(m[2])) if m[1] and m[2] else size-1
                if end<start:
                    return self.reply(416,kind,0,segment="*/"+str(size))
                remaining=end-start+1
                self.reply(206,kind,remaining,tag,f"{start}-{end}/{size}")
                f.seek(start)
                while remaining:
                    chunk=f.read(min(remaining,128*1024))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining-=len(chunk)
                return
            self.reply(200, kind, size, tag)
            shutil.copyfileobj(f, self.wfile, length=128 * 1024)

    def cached(self, etag):
        if self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            self.send_header("ETag", etag)
            self.end_headers()
            return True
        return False

    def route(self):
        srv = self.server
        if self.headers.get("Host") != srv.address or self.headers.get("Origin", srv.url) != srv.url:
            return self.json({"error": "Use the local Art Library address."}, 403)
        url = urlsplit(self.path)
        args = parse_qs(url.query)
        # A disconnected tab must never keep a different service on this port alive.
        if self.command == "GET" and url.path == "/api/session":
            return self.json(srv.session)
        srv.last_seen = time.monotonic()
        hub = srv.libraries
        key = args.get("tab", ["local"])[0]
        scope = args.get("scope", [""])[0]
        if self.command == "POST":
            if (self.headers.get("Origin") != srv.url or
                    not secrets.compare_digest(self.headers.get("X-Local-Token", ""), srv.token)):
                return self.json({"error": "Refresh the gallery before importing."}, 403)
            name = args.get("name", [""])[0]
            if url.path == "/api/page":
                with srv.activity:
                    if srv.pages:
                        srv.pages.report(name, int(args["seq"][0]), args["state"][0], time.monotonic())
                return self.json({})
            if url.path == "/api/update":
                if not srv.updater:
                    raise ValueError("Updates are available in the Windows launcher.")
                action = args.get("action",[""])[0]
                if action!="install":
                    return self.json(srv.updater.request(action,name))
                with srv.activity:
                    if srv.posts!=1 or (srv.pages and srv.pages.busy()):
                        raise ValueError("Wait for the current file operation to finish, then try again.")
                    srv.installing=True
                try:
                    result=srv.updater.request(action,name)
                    return self.json(dict(result,restart=not srv.desktop))
                finally:
                    with srv.activity:
                        if srv.updater.previous and not srv.desktop:
                            srv.restarting.set()
                        else:
                            srv.installing=False
            if url.path == "/api/transfer":
                return self.json(srv.transfers.status(name,args.get("cancel")==["1"]))
            if url.path in ("/api/previews","/api/preview"):
                if url.path == "/api/previews":
                    view,check = hub.preview_view(key)
                    plan = view.publisher.plan(view.catalog,check)
                    return self.json(dict(plan,scope=view.scope))
                size=int(self.headers.get("Content-Length","-1"))
                if not scope or not 0<size<=previews.LIMIT:
                    raise ValueError("Invalid preview upload.")
                self.connection.settimeout(25)
                view,check = hub.preview_view(key,scope)
                view.publisher.publish(view.catalog,check,name,self.rfile.read(size))
                return self.json({"saved":True})
            if url.path in {"/api/pick","/api/local","/api/options","/api/open","/api/remove",
                            "/api/select","/api/arrange","/api/destination",
                            "/api/change","/api/copy","/api/scan","/api/blender","/api/pick-blender"}:
                size=int(self.headers.get("Content-Length","-1"))
                if not 0 < size <= 65536:
                    raise ValueError("Invalid request.")
                request=json.loads(self.rfile.read(size))
                if not isinstance(request,dict):
                    raise ValueError("Invalid request.")
                if url.path == "/api/pick":
                    return self.json({"path":picker()})
                if url.path == "/api/pick-blender":
                    return self.json(blender_bridge.choose(hub.profile.parent))
                if url.path == "/api/blender":
                    return self.json(blender_bridge.open_models(hub,key,scope,request))
                if url.path == "/api/local":
                    path = absolute(request["path"])
                    if request.get("detect"):
                        path = default_assets(path) or path
                    return self.json(hub.local(path))
                configs={"/api/open":hub.open_repo, "/api/remove":hub.remove, "/api/options":hub.options,
                         "/api/arrange":hub.arrange, "/api/select":hub.select, "/api/destination":hub.destination}
                if url.path in configs:
                    return self.json(configs[url.path](request))
                if url.path == "/api/copy":
                    view = hub.view(key,scope)
                    dest = hub.view(request["destination"],request["destinationScope"],edit=True)
                    if view is dest or (view.catalog and view.catalog.assets == dest.catalog.assets):
                        raise ValueError("Choose a different library as the destination.")
                    def check_source():
                        transfers.advance(finish=True)
                        hub.check_current(view)
                    if view.remote:
                        result = view.remote.copy(request,dest.catalog,check_source)
                    else:
                        result = copy_local(view.catalog,request,dest.catalog,check_source)
                    return self.json(result,201)
                view = hub.view(key,scope,edit=True)
                lib = view.catalog
                if url.path == "/api/scan":
                    if not lib.observe_project():
                        raise ValueError("Open a game library to rebuild references.")
                    view.changes.index.request(rebuild=True)
                    return self.json({"pending":True})
                result=view.changes.apply(request)
                if lib.observe_project():
                    view.changes.index.request()
                return self.json(result)
            view = hub.view(key,scope,edit=True)
            lib = view.catalog
            if url.path == "/api/folder":
                folder = lib.new_category(name,args.get("parent",[""])[0])
                return self.json({"folder": folder}, 201)
            if url.path in ("/api/import", "/api/package", "/api/inspect"):
                size = int(self.headers.get("Content-Length", "-1"))
                if not 0 < size <= MAX_BYTES:
                    return self.json({"error": "Choose a file up to 256 MB."}, 413)
                self.connection.settimeout(40)
                data = self.rfile.read(size)
                if len(data) != size:
                    raise ValueError("Incomplete transfer. Please try again.")
                if url.path=="/api/inspect":
                    ext = Path(valid_name(name)).suffix.lower()
                    if ext not in (".glb",".fbx"):
                        raise ValueError("Choose a GLB or FBX.")
                    info=inspect_file(io.BytesIO(data),ext,size)
                    if ext==".fbx":
                        info["maps"]=[dict(name=n,role=purpose(n),external=True) for n in info["imageNames"]]
                    return self.json(info)
                action = lib.import_file if url.path == "/api/import" else lib.import_folder
                uid = action(args.get("category", [""])[0], name, data)
                return self.json({"id": uid}, 201)
        elif url.path in STATIC:
            if url.path == "/" and srv.pages:
                with srv.activity:
                    srv.pages.reopening()
            filename, kind = STATIC[url.path]
            return self.file(HERE / filename, kind)
        elif url.path == "/api/identity":
            with srv.activity:
                if srv.pages and "reopen" in args:
                    srv.pages.reopening()
            return self.json(dict(root=srv.identity,version=updates.VERSION,
                                  profile=installation(hub.profile.parent)))
        elif url.path == "/api/version":
            return self.json(dict(root=srv.identity,version=updates.VERSION,
                                  automatic=bool(srv.updater and not srv.updater.disabled.exists()),
                                  enabled=bool(srv.updater),desktop=srv.desktop))
        elif url.path=="/api/usage":
            view = hub.view(key,scope)
            if not view.catalog:
                raise ReadOnly("Open a local project to see references.")
            index=view.changes.index
            report=index.report
            pending=index.pending or not report or report.get("revision")!=view.catalog.revision and bool(report.get("time"))
            tag='"'+scope+'-'+str(report.get("serial",0))+'-'+str(int(pending))+'"'
            if not self.cached(tag):
                self.json(dict(report,pending=pending),tag=tag)
            return
        elif url.path == "/api/library":
            view = hub.view(key) if "tab" in args else hub.startup()
            if view is None:
                return self.json(dict(token=srv.token,session=srv.session,tabs=hub.tabs(),empty=True,cacheMB=hub.cache_mb))
            snapshot = view.snapshot("refresh" in args)
            tabs=hub.tabs()
            signature=hashlib.sha256(json.dumps([tabs,snapshot["project"],hub.cache_mb]).encode()).hexdigest()[:16]
            tag = '"'+view.scope+'-'+snapshot["revision"]+'-'+signature+'"'
            if not self.cached(tag):
                self.json(dict(snapshot, token=srv.token, session=srv.session, tabs=tabs, cacheMB=hub.cache_mb), tag=tag if view.catalog else None)
            return
        elif url.path == "/api/details":
            view=hub.view(key,scope)
            uid=args["id"][0]
            if not view.remote:
                raise ValueError("Choose a GitHub tab.")
            view.remote.check(uid,args["v"][0])
            return self.json(view.remote.items[uid])
        elif url.path.startswith(("/media/", "/thumb/")):
            _,kind,tab,media_scope,uid=url.path.split("/")
            view=hub.view(tab,media_scope)
            if view.remote:
                data,fmt=view.remote.media(uid,args.get("v",[""])[0],kind=="thumb")
                return self.binary(data,TYPES[fmt])
            path, row = view.catalog.resolve(uid)
            etag = '"' + row["version"] + '"'
            if self.cached(etag):
                return
            if row["format"]=="SVG":
                if row.get("error"):
                    raise ValueError(row["error"])
                data=path.read_bytes()
                inspect_file(io.BytesIO(data),".svg",len(data))
                return self.binary(data,TYPES["SVG"],tag=etag)
            if url.path.startswith("/thumb/"):
                return self.binary(srv.thumbs(path, row["version"]), "image/webp", tag=etag)
            return self.file(path, TYPES[row["format"]], etag)
        self.json({"error": "Item not found."}, 404)

    def dispatch(self):
        try:
            with self.server.transfers.track(self.headers.get("X-Download-ID")):
                self.route()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except (KeyError, FileNotFoundError):
            self.json({"error": "The file moved. Refresh the library."}, 404)
        except FileExistsError as exc:
            self.json({"error": str(exc) if exc.errno is None else "That name already exists."}, 409)
        except (TypeError,AttributeError,IndexError):
            self.json({"error":"Invalid library metadata. Refresh the repository or check the selected files."},400)
        except ReadOnly as exc:
            self.json({"error": str(exc)}, 403)
        except ValueError as exc:
            self.json({"error": str(exc)}, 400)
        except OSError:
            self.json({"error": "Cannot read or write that location. Check the file and folder permissions."}, 422)

    def do_GET(self):
        srv=self.server
        post = self.command == "POST" and self.path.partition("?")[0] != "/api/page"
        with srv.activity:
            if srv.stopping:
                return self.json({"error":"Art Library is closing."},409)
            if post and srv.installing:
                return self.json({"error":"Art Library is updating. Retry after the restart."},409)
            srv.requests += 1
            srv.posts += post
        try:
            self.dispatch()
        finally:
            with srv.activity:
                srv.requests -= 1
                srv.posts -= post

    do_POST = do_GET


def existing_browser_server(root, port, profile=None):
    """Reuse only a matching Art Library installation, never another local service."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        conn.request("GET", "/api/identity?reopen=1")
        response = conn.getresponse()
        expected = dict(root=installation(root), version=updates.VERSION,
                        profile=installation(profile or default_profile(root)))
        if response.status == 200 and json.loads(response.read(1024)) == expected:
            return f"http://127.0.0.1:{port}/"
    except (OSError, ValueError, http.client.HTTPException):
        pass
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser()
    default = Path(sys.executable).resolve().parent if FROZEN else HERE.parents[1]
    if FROZEN and default.name=="Studio" and default.parent.name=="assets":
        default=default.parent.parent
    parser.add_argument("--root", type=Path, default=default)
    parser.add_argument("--profile",type=Path)
    parser.add_argument("--port",type=int)
    parser.add_argument("--capture", type=Path, help="Capture the offscreen Windows window and exit.")
    parser.add_argument("--no-open", action="store_true", help="Serve the web app without opening a browser.")
    parser.add_argument("--resume-browser", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--no-tray", action="store_true", help="Run without a Windows notification icon.")
    parser.add_argument("--desktop", action="store_true", help="Use the optional WebView2 window.")
    parser.add_argument("--idle-seconds", type=int, help="Stop the local server when idle.")
    parser.add_argument("--no-updates",action="store_true",help="Disable release checks for this session.")
    parser.add_argument("--verify-update",help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.verify_update is not None:
        return 0 if args.verify_update==updates.VERSION and all((HERE/file).is_file() for file,_ in STATIC.values()) else 1
    root = args.root.resolve()
    desktop_mode = (args.desktop or args.capture) and not args.no_open
    browser_mode = not desktop_mode and not args.no_open
    port = args.port if args.port is not None else (0 if desktop_mode else 8767)
    managed = browser_mode or (args.no_open and args.resume_browser)
    with ExitStack() as stack:
        if managed:
            profile = args.profile or default_profile(root)
            slot = profile / ("browser-" + installation(root) + "-" + updates.VERSION + ".lock")
            find = lambda number: existing_browser_server(root, number, profile)
            owner = stack.enter_context(lifetime.browser_slot(slot, find))
            if not owner:
                return
            publish, previous = owner
        # A stopped tab can reconnect only on its original loopback address.
        ports = [port]
        if browser_mode and args.port is None and previous and previous != port:
            ports.insert(0, previous)
        for number in ports:
            try:
                listener = LocalServer(root, number, profile=args.profile)
                break
            except OSError as error:
                if not browser_mode or error.errno not in (errno.EADDRINUSE, 10048):
                    raise
                if number == port:
                    existing = find(port)
                    if existing:
                        webbrowser.open(existing)
                        return
        else:
            listener = LocalServer(root, 0, profile=args.profile)
        server = stack.enter_context(listener)
        if managed:
            server.pages = lifetime.Pages()
            publish(server.server_port)
            if FROZEN and os.name == "nt" and not args.no_tray:
                stack.enter_context(lifetime.tray(server, HERE/"desktop"/"ArtLibraryWindow.exe", updates.VERSION))
        server.desktop=bool(desktop_mode)
        if FROZEN and not args.capture and not args.no_updates:
            server.updater=updates.Updater(Path(sys.executable),server.libraries.profile.parent)
        if sys.stdout:
            print("Art Library running at " + server.url, flush=True)
        if browser_mode:
            webbrowser.open(server.url + "/")
            if args.idle_seconds is None:
                args.idle_seconds = 1800
        if desktop_mode:
            desktop = (HERE if FROZEN else HERE.parents[1]/".art-cache"/"gallery")/"desktop"
            profile = server.libraries.profile.parent/"WebView"
            command = [str(desktop/"ArtLibraryWindow.exe"),server.url,str(profile.resolve())]
            if args.capture:
                command.append(str(args.capture.resolve()))
            thread = threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                return subprocess.run(command,creationflags=subprocess.CREATE_NO_WINDOW).returncode
            finally:
                server.shutdown()
                thread.join()
        server.run(args.idle_seconds)
    if server.restarting.is_set():
        command=["--no-open","--root",str(root),"--port",str(server.server_port)]
        if managed:
            command.append("--resume-browser")
        if args.no_tray:
            command.append("--no-tray")
        if args.profile:
            command.extend(["--profile",str(args.profile.resolve())])
        if args.idle_seconds:
            command.extend(["--idle-seconds",str(args.idle_seconds)])
        updater=server.updater
        updates.restart(updater.exe,updater.previous,command,server.server_port,server.identity,updater.offer.version)


if __name__ == "__main__":
    sys.exit(main())

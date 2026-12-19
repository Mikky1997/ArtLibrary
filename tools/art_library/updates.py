"""Optional updates for the portable Windows launcher, independent of library tabs."""
from dataclasses import dataclass
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import tempfile
import threading
import time
from urllib.parse import urlsplit
import zipfile


VERSION = "1.0.2"
REPO = "Mikky1997/ArtLibrary"
LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
ASSET = "ArtLibrary-Windows-x64.zip"
LAUNCHER = "Art Library/Open Studio.exe"
LIMIT = 96 * 1024**2


def fetch(url, limit, timeout):
    """No Git credentials, repo URLs from tabs, cookies or arbitrary redirect hosts."""
    for _ in range(4):
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.netloc not in {
                "api.github.com","github.com","release-assets.githubusercontent.com","objects.githubusercontent.com"}:
            raise ValueError("Unexpected update download address.")
        conn = http.client.HTTPSConnection(parts.netloc, timeout=timeout)
        try:
            conn.request("GET", parts.path + ("?" + parts.query if parts.query else ""),
                         headers={"User-Agent":"Art-Library/"+VERSION})
            response = conn.getresponse()
            if response.status in (301,302,303,307,308):
                url = response.getheader("Location","")
                continue
            if response.status != 200:
                raise ValueError("GitHub could not provide the update. Try again later.")
            data = response.read(limit+1)
            if len(data)>limit:
                raise ValueError("Unexpected update size.")
            return data
        finally:
            conn.close()
    raise ValueError("Too many redirects while downloading the update.")


@dataclass(frozen=True)
class Release:
    version: str
    size: int
    digest: str

    @property
    def url(self):
        return f"https://github.com/{REPO}/releases/download/v{self.version}/{ASSET}"


def latest():
    data = json.loads(fetch(LATEST, 1024*1024, 5))
    tag = data["tag_name"]
    if data["draft"] or data["prerelease"] or not re.fullmatch(r"v[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}",tag):
        return None
    if tuple(map(int,tag[1:].split("."))) <= tuple(map(int,VERSION.split("."))):
        return None
    assets = [a for a in data["assets"] if a["name"]==ASSET and a["state"]=="uploaded"]
    if len(assets)==1:
        asset=assets[0]
        release=Release(tag[1:],asset["size"],asset.get("digest") or "")
        if (type(release.size) is int and 0<release.size<=LIMIT and
                re.fullmatch("sha256:[0-9a-f]{64}",release.digest) and asset["browser_download_url"]==release.url):
            return release
    raise ValueError("This release has no verifiable Windows download yet.")


def download(release):
    data = fetch(release.url,release.size,60)
    if len(data)!=release.size or "sha256:"+hashlib.sha256(data).hexdigest()!=release.digest:
        raise ValueError("The download failed verification. Your current version is unchanged.")
    # Never extract arbitrary paths or run a script supplied by a release.
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        files=[f for f in package.infolist() if f.filename==LAUNCHER]
        if len(files)!=1 or not 0<files[0].file_size<=LIMIT:
            raise ValueError("Unexpected Windows update package.")
        content=package.read(files[0])
        if not content.startswith(b"MZ"):
            raise ValueError("Invalid Windows launcher.")
        return content


def launch(exe, args):
    return subprocess.Popen([str(exe),*args],cwd=exe.parent,
                            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),
                            env={**os.environ,"PYINSTALLER_RESET_ENVIRONMENT":"1"})


def replace_launcher(exe, release):
    content=download(release)
    folder=Path(tempfile.mkdtemp(prefix=".art-library-update-",dir=exe.parent))
    staged=folder/"new.exe"
    previous=folder/(exe.name+".previous")
    try:
        with staged.open("xb") as stream:
            stream.write(content)
        # Check that the packaged app actually boots and matches the release tag.
        if launch(staged,["--verify-update",release.version]).wait(timeout=45)!=0:
            raise ValueError("The new launcher could not start. Your current version is unchanged.")
        exe.rename(previous)
        try:
            staged.rename(exe)
        except OSError:
            previous.rename(exe)
            raise
        return previous
    finally:
        if not previous.exists():
            staged.unlink(missing_ok=True)
            folder.rmdir()


def restart(exe, previous, args, port, identity, version):
    """The old listener has closed. Restore the old launcher if the replacement exits early."""
    child=None
    try:
        child=launch(exe,args)
    except OSError:
        pass
    if child:
        for _ in range(120):
            if child.poll() is not None:
                break
            conn=http.client.HTTPConnection("127.0.0.1",port,timeout=.5)
            try:
                conn.request("GET","/api/version")
                result=json.loads(conn.getresponse().read(1024))
                if result.get("root")==identity and result.get("version")==version:
                    return
            except (OSError,http.client.HTTPException,ValueError):
                pass
            finally:
                conn.close()
            time.sleep(.25)
        # Never replace a live process that might still be finishing startup.
        if child.poll() is None:
            return
    exe.rename(previous.with_name("failed.exe"))
    previous.rename(exe)
    launch(exe,args)


class Updater:
    def __init__(self, exe, profile):
        self.exe=exe
        self.preference=profile/"skipped-release.txt"
        self.disabled=profile/"startup-updates-off"
        self.lock=threading.Lock()
        self.offer=None
        self.previous=None
        self.checked=0

    def request(self,action,version):
        if not self.lock.acquire(blocking=False):
            raise ValueError("An update check is already in progress.")
        try:
            if self.previous:
                raise ValueError("The update is already installed. Reopen Art Library.")
            if action in ("enable","disable"):
                if action=="disable":
                    self.disabled.parent.mkdir(parents=True,exist_ok=True)
                    self.disabled.touch()
                else:
                    self.disabled.unlink(missing_ok=True)
                return {}
            if action in ("startup","check"):
                if action=="startup" and self.disabled.exists():
                    return {}
                if action=="check" or not self.checked or time.monotonic()-self.checked>900:
                    self.offer=latest()
                    self.checked=time.monotonic()
                if not self.offer:
                    return {}
                if action=="startup" and self.preference.is_file() and self.preference.read_text()==self.offer.version:
                    return {}
                return dict(version=self.offer.version,size=self.offer.size)
            if not self.offer or version!=self.offer.version:
                raise ValueError("The available release changed. Check again.")
            if action=="keep":
                self.preference.parent.mkdir(parents=True,exist_ok=True)
                temp=self.preference.with_suffix("."+secrets.token_hex(8)+".tmp")
                temp.write_text(version,encoding="ascii")
                temp.replace(self.preference)
                return {}
            if action=="install":
                self.previous=replace_launcher(self.exe,self.offer)
                return dict(version=version)
            raise ValueError("Unknown update action.")
        except (OSError,http.client.HTTPException,subprocess.SubprocessError,zipfile.BadZipFile,
                TypeError,KeyError,json.JSONDecodeError) as exc:
            if action in ("startup","check"):
                raise ValueError("Could not check for updates. Check your connection and try again.") from exc
            raise ValueError("Update failed. Check your connection and folder permissions, then try again.") from exc
        finally:
            self.lock.release()

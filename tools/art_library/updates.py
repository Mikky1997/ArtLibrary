"""Optional updates for the portable Windows launcher, independent of library tabs."""
from dataclasses import dataclass
import hashlib
import http.client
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

import transfers


VERSION = "1.0.6"
REPO = "Mikky1997/ArtLibrary"
LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
LIMIT = 96 * 1024**2
CHUNK = 256 * 1024


def read_body(response, limit, deadline, data=None):
    """Yield to cancellation and enforce a deadline even on a trickling connection."""
    if data is None:
        data = bytearray()
    while len(data) <= limit:
        transfers.advance()
        if time.monotonic() >= deadline:
            raise TimeoutError("Update download timed out.")
        chunk = response.read1(min(CHUNK, limit + 1 - len(data)))
        if time.monotonic() >= deadline:
            raise TimeoutError("Update download timed out.")
        if not chunk:
            return bytes(data)
        transfers.advance(len(chunk))
        data.extend(chunk)
    raise ValueError("Unexpected update size.")


def asset_name(version):
    return f"ArtLibrary-{version}.exe"


def fetch(url, limit, timeout, partial=None):
    if partial is None:
        return fetch_once(url, limit, timeout, time.monotonic()+10, None)
    # New connections can recover from a dead or painfully slow release CDN stream.
    # Keep the exact prefix for another attempt, including a user-initiated Retry.
    transfers.advance(len(partial))
    deadline = time.monotonic()+120
    for attempt, seconds in enumerate((20, 40, 60)):
        transfers.advance()
        try:
            data = fetch_once(url, limit, timeout, min(deadline,time.monotonic()+seconds), partial)
            if len(data)<limit:
                raise http.client.IncompleteRead(b"",limit-len(data))
            return data
        except (OSError,http.client.HTTPException):
            if attempt==2 or time.monotonic()>=deadline:
                raise


def fetch_once(url, limit, timeout, deadline, partial):
    """No Git credentials, repo URLs from tabs, cookies or arbitrary redirect hosts."""
    headers={"User-Agent":"Art-Library/"+VERSION}
    if partial:
        headers["Range"]=f"bytes={len(partial)}-"
    for _ in range(4):
        transfers.advance()
        if time.monotonic() >= deadline:
            raise TimeoutError("Update download timed out.")
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.netloc not in {
                "api.github.com","github.com","release-assets.githubusercontent.com","objects.githubusercontent.com"}:
            raise ValueError("Unexpected update download address.")
        conn = http.client.HTTPSConnection(parts.netloc, timeout=timeout)
        try:
            conn.request("GET", parts.path + ("?" + parts.query if parts.query else ""),headers=headers)
            with conn.getresponse() as response:
                if response.status in (301,302,303,307,308):
                    url = response.getheader("Location","")
                    continue
                if response.status==206 and partial:
                    expected=f"bytes {len(partial)}-{limit-1}/{limit}"
                    if response.getheader("Content-Range")!=expected:
                        raise ValueError("Unexpected update range. Retry the download.")
                elif response.status==200:
                    if partial:
                        # This mirror supplied the complete file instead of a range.
                        transfers.advance(-len(partial))
                        partial.clear()
                elif response.status in (408, 500, 502, 503, 504):
                    raise OSError("Update server temporarily unavailable.")
                else:
                    raise ValueError("GitHub could not provide the update. Try again later.")
                return read_body(response, limit, deadline, partial)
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
        return f"https://github.com/{REPO}/releases/download/v{self.version}/{asset_name(self.version)}"


def latest():
    data = json.loads(fetch(LATEST, 1024*1024, 5))
    tag = data["tag_name"]
    if data["draft"] or data["prerelease"] or not re.fullmatch(r"v[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}",tag):
        return None
    if tuple(map(int,tag[1:].split("."))) <= tuple(map(int,VERSION.split("."))):
        return None
    assets = [a for a in data["assets"] if a["name"]==asset_name(tag[1:]) and a["state"]=="uploaded"]
    if len(assets)==1:
        asset=assets[0]
        release=Release(tag[1:],asset["size"],asset.get("digest") or "")
        if (type(release.size) is int and 0<release.size<=LIMIT and
                re.fullmatch("sha256:[0-9a-f]{64}",release.digest) and asset["browser_download_url"]==release.url):
            return release
    raise ValueError("This release has no verifiable Windows download yet.")


def download(release,partial=None):
    data = fetch(release.url,release.size,12,bytearray() if partial is None else partial)
    if len(data)!=release.size or "sha256:"+hashlib.sha256(data).hexdigest()!=release.digest:
        raise ValueError("The download failed verification. Your current version is unchanged.")
    if not data.startswith(b"MZ"):
        raise ValueError("Invalid Windows launcher.")
    return data


def launch(exe, args):
    return subprocess.Popen([str(exe),*args],cwd=exe.parent,
                            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),
                            env={**os.environ,"PYINSTALLER_RESET_ENVIRONMENT":"1"})


def replace_launcher(exe, release, content):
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
        self.prepared=None
        self.partial=bytearray()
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
                    offer=latest()
                    if offer!=self.offer:
                        self.prepared=None
                        self.partial.clear()
                    self.offer=offer
                    self.checked=time.monotonic()
                if not self.offer:
                    return {}
                if action=="startup" and self.preference.is_file() and self.preference.read_text()==self.offer.version:
                    return {}
                return dict(version=self.offer.version,size=self.offer.size,ready=self.prepared is not None)
            if not self.offer or version!=self.offer.version:
                raise ValueError("The available release changed. Check again.")
            if action=="keep":
                self.prepared=None
                self.partial.clear()
                self.preference.parent.mkdir(parents=True,exist_ok=True)
                temp=self.preference.with_suffix("."+secrets.token_hex(8)+".tmp")
                temp.write_text(version,encoding="ascii")
                temp.replace(self.preference)
                return {}
            if action=="download":
                # Nothing on disk changes until the browser asks to install this verified offer.
                if self.prepared is None:
                    try:
                        content=download(self.offer,self.partial)
                        transfers.advance(finish=True)
                    except ValueError:
                        # Never reuse cancelled, invalid or unverified complete files.
                        self.partial.clear()
                        raise
                    self.partial.clear()
                    self.prepared=content
                return dict(version=version,ready=True)
            if action=="install":
                if self.prepared is None:
                    raise ValueError("Download and verify the update first. Check for updates again.")
                self.previous=replace_launcher(self.exe,self.offer,self.prepared)
                self.prepared=None
                return dict(version=version)
            raise ValueError("Unknown update action.")
        except (OSError,http.client.HTTPException,subprocess.SubprocessError,
                TypeError,KeyError,json.JSONDecodeError) as exc:
            if action in ("startup","check"):
                raise ValueError("Could not check for updates. Check your connection and try again.") from exc
            if action=="download":
                reason="The download timed out." if isinstance(exc,TimeoutError) else "The download was interrupted."
                if len(self.partial)>=self.offer.size:
                    self.partial.clear()
                if self.partial:
                    raise ValueError(reason+" Retry to resume. Your current version is unchanged.") from exc
                raise ValueError(reason+" Your current version is unchanged. Retry when connected.") from exc
            raise ValueError("Update failed. Check your connection and folder permissions, then try again.") from exc
        finally:
            self.lock.release()

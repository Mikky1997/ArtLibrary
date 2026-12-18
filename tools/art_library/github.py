"""Authenticated, revision-pinned GitHub transport. No checkout, preview files or persisted tokens."""
import hashlib
import http.client
import json
import os
import re
import shutil
import subprocess
import tempfile
from urllib.parse import quote

from changes import Locked
import transfers

LIMIT = 100 * 1024**2
PROFILE = re.compile(r"https://github\.com/([A-Za-z0-9][A-Za-z0-9-]{0,38})/([A-Za-z0-9_][A-Za-z0-9_.-]{0,99})")
SHA = re.compile(r"[0-9a-f]{40}")


def address(value):
    if not isinstance(value,str):
        raise ValueError("Enter a GitHub repository URL.")
    url=value.strip().removesuffix("/").removesuffix(".git")
    if not PROFILE.fullmatch(url):
        raise ValueError("Use a GitHub HTTPS repository link without credentials or query parameters.")
    return url


def endpoint(url):
    return "/repos/"+"/".join(PROFILE.fullmatch(address(url)).groups())


def credential():
    program=shutil.which("git")
    if not program:
        raise ValueError("Install Git for Windows including Git Credential Manager to sign in.")
    env={k:v for k,v in os.environ.items() if not k.startswith("GIT_")}
    env["GIT_TERMINAL_PROMPT"]="0"
    try:
        with tempfile.TemporaryDirectory() as tmp:
            result=subprocess.run([program,"-c","credential.helper=","-c","credential.helper=manager",
                                   "credential","fill"],cwd=tmp,input=b"protocol=https\nhost=github.com\n\n",
                                  capture_output=True,env=env,timeout=150,
                                  creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    except (OSError,subprocess.TimeoutExpired) as exc:
        raise ValueError("Check Git for Windows and complete sign-in in Git Credential Manager.") from exc
    token=next((v[9:] for v in result.stdout.splitlines() if v.startswith(b"password=")),None)
    if result.returncode or not token:
        raise ValueError("Install Git Credential Manager with Git for Windows and sign in to GitHub.")
    return token


class GitHub:
    def __init__(self):
        self.token=credential()

    def request(self,path,*,limit=2**20,optional=(),raw=False):
        transfers.advance()
        conn=http.client.HTTPSConnection("api.github.com",timeout=90)
        headers={"User-Agent":"Nevermore-Art-Library","Authorization":b"Bearer "+self.token,
                 "Accept":"application/vnd.github.raw+json" if raw else "application/vnd.github+json"}
        try:
            conn.request("GET",path,headers=headers)
            response=conn.getresponse()
            if response.status in optional:
                return None
            if response.status in (409,422):
                raise Locked("This repository has no readable branch yet.")
            if response.status==401:
                raise ValueError("GitHub sign-in expired. Refresh the tab and sign in again.")
            if response.status in (403,429):
                if response.getheader("X-RateLimit-Remaining")=="0" or response.status==429:
                    raise ValueError("GitHub request limit reached. Wait and retry.")
                raise ValueError("GitHub denied access. Check repository permissions and organization access.")
            if response.status==404:
                raise ValueError("GitHub could not find this resource. Check the address, invitation and signed-in account.")
            if not 200<=response.status<300:
                raise ValueError(f"GitHub returned {response.status}. Check your sign-in, access and the repository address.")
            if raw and transfers.current.get():
                data=bytearray()
                while len(data)<=limit:
                    transfers.advance()
                    chunk=response.read(min(128*1024,limit+1-len(data)))
                    if not chunk:
                        break
                    transfers.advance(len(chunk))
                    data.extend(chunk)
                data=bytes(data)
            else:
                data=response.read(limit+1)
            if len(data)>limit:
                raise ValueError("This download exceeds the library limit.")
            return data if raw else json.loads(data)
        except (OSError,http.client.HTTPException,json.JSONDecodeError) as exc:
            raise ValueError("GitHub could not finish. Check the connection and refresh before retrying.") from exc
        finally:
            conn.close()

    def repository(self,url):
        meta=self.request(endpoint(url))
        if (meta["full_name"].casefold()!=endpoint(url)[7:].casefold()
                or not meta.get("permissions",{}).get("pull")):
            raise Locked("This GitHub account cannot read that repository.")
        return meta

    def root_tree(self,url,branch):
        ref=self.request(endpoint(url)+"/git/ref/heads/"+quote(branch),optional=(404,409))
        if not ref:
            return None
        sha=ref["object"]["sha"]
        if not SHA.fullmatch(sha):
            raise Locked("Invalid branch revision.")
        return self.request(endpoint(url)+"/git/commits/"+sha)["tree"]["sha"]

    def tree(self,url,sha,recursive=False):
        if not SHA.fullmatch(sha):
            raise Locked("Invalid folder revision.")
        suffix="?recursive=1" if recursive else ""
        return self.request(endpoint(url)+"/git/trees/"+sha+suffix,limit=40*1024**2)

    def blob(self,url,entry):
        size=entry["size"]
        sha=entry["sha"]
        if not SHA.fullmatch(sha) or not 0 < size <= LIMIT:
            raise Locked("Use a GitHub file up to 100 MiB.")
        data=self.request(endpoint(url)+"/git/blobs/"+sha,raw=True,limit=size)
        if len(data)!=size or hashlib.sha1(f"blob {size}\0".encode()+data).hexdigest()!=sha:
            raise Locked("The file does not match this revision. Refresh the repository.")
        if data.startswith(b"version https://git-lfs.github.com/spec/"):
            raise Locked("Git LFS stores this file separately. Download it with Git LFS and open the local folder.")
        return data

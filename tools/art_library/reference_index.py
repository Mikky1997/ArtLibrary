"""Per-project saved dependency graph. The gallery and scene revisions are independent."""
from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import threading
import time

from catalog import inside
from usage import TEXT, read_record, resolve, unavailable

VERSION=2
EXTENSIONS=tuple(TEXT|{".res",".scn",".import",".uid"})


def inventory(root,issues):
    """Use Win32 directory metadata without reopening thousands of unchanged files."""
    stamps={}
    def visit(folder,prefix):
        try:
            with os.scandir(folder) as it:
                entries=list(it)
            if any(f.name==".gdignore" for f in entries):
                return
            for entry in entries:
                if entry.name.startswith(".") or entry.name in {"node_modules","__pycache__"}:
                    continue
                name=prefix+entry.name
                if entry.is_symlink() or entry.is_junction():
                    issues.add("Linked project path · "+name)
                elif entry.is_dir(follow_symlinks=False):
                    visit(entry.path,name+"/")
                elif entry.name.lower().endswith(EXTENSIONS):
                    stat=entry.stat(follow_symlinks=False)
                    stamps[name]=(stat.st_mtime_ns,stat.st_size,stat.st_birthtime_ns if os.name=="nt" else stat.st_ctime_ns)
        except OSError:
            issues.add("Could not read · "+prefix)
    visit(root,"")
    return stamps


def update(path,root,stamps,rebuild,verify):
    """Refresh changed outgoing links in a single transaction. UIDs resolve across all files."""
    db=sqlite3.connect(path,timeout=3)
    try:
        with db:
            if rebuild or db.execute("PRAGMA user_version").fetchone()[0]!=VERSION:
                db.execute("DROP TABLE IF EXISTS sources")
                db.execute(f"PRAGMA user_version={VERSION}")
            db.execute("CREATE TABLE IF NOT EXISTS sources(name TEXT PRIMARY KEY, stamp TEXT, record TEXT)")
            saved={n:(s,r) for n,s,r in db.execute("SELECT name,stamp,record FROM sources")}
            db.executemany("DELETE FROM sources WHERE name=?",((n,) for n in saved.keys()-stamps.keys()))
            records={}
            parsed=[]
            for name,signature in stamps.items():
                # Restores can preserve timestamps and sizes. Compare the bytes on
                # reopen and before destructive actions, but only reparse changed files.
                stamp=repr(signature)
                if not verify and name in saved and saved[name][0].startswith(stamp+"|"):
                    fingerprint=saved[name][0]
                else:
                    try:
                        data=(root/name).read_bytes()
                        fingerprint=stamp+"|"+hashlib.sha256(data).hexdigest()
                    except OSError:
                        records[name]=[None,[],["Could not read · "+name],[]]
                        db.execute("DELETE FROM sources WHERE name=?",(name,))
                        continue
                if name in saved and saved[name][0]==fingerprint:
                    item=json.loads(saved[name][1])
                    if not isinstance(item,list) or len(item)!=4:
                        raise ValueError("Invalid index entry.")
                    records[name]=item
                    continue
                parsed.append(name)
                item=read_record(root/name,name,data)
                records[name]=item
                db.execute("INSERT OR REPLACE INTO sources VALUES (?,?,?)",(name,fingerprint,json.dumps(item)))
        return records,parsed
    finally:
        db.close()


class ReferenceIndex:
    def __init__(self,lib):
        self.lib=lib
        self.path=inside(lib.root,lib.root/".art-cache/usage.sqlite")
        self.lock=threading.Lock()
        self.last=None
        self.parsed=[]
        self.report={}
        self.pending=True
        self.rebuild=False
        self.wake=threading.Event()
        self.stop=threading.Event()
        self.worker=None
        self.serial=0

    def start(self):
        if not self.worker:
            self.worker=threading.Thread(target=self.run,name="Saved scene references",daemon=True)
            self.worker.start()

    def close(self):
        self.stop.set()
        self.wake.set()
        if self.worker:
            self.worker.join(timeout=5)

    def request(self,rebuild=False):
        self.pending=True
        if rebuild:
            self.rebuild=True
        self.wake.set()

    def run(self):
        while not self.stop.is_set():
            self.wake.clear()
            try:
                # Hold the gallery lock only long enough to take an immutable view.
                with self.lib.lock:
                    if self.lib.last_scan<0:
                        self.lib.refresh()
                    view=copy.copy(self.lib)
                self.check(view)
            except Exception:
                self.last=None
                self.fail("Usage check failed. Try Rebuild and check project access.")
            self.wake.wait(2.5)

    def fail(self,message):
        self.serial+=1
        self.report=dict(issues=[message],time=None,missing=[],scenes=0,uses={},revision="",serial=self.serial)
        self.pending=False
        return self.report

    def check(self,view,force=False):
        with self.lock:
            rebuild=self.rebuild
            self.rebuild=False
            if not (view.root/"project.godot").is_file():
                self.last=None
                result=unavailable(view)
            else:
                issues=set()
                stamps=inventory(view.root,issues)
                # Skip decoding and graph work when neither project nor library changed.
                signature=(view.revision,stamps,tuple(sorted(issues)))
                if not force and not rebuild and signature==self.last and self.path.exists():
                    self.pending=self.rebuild
                    return self.report
                self.pending=True
                inside(view.root,self.path).parent.mkdir(exist_ok=True,parents=True)
                try:
                    try:
                        records,self.parsed=update(self.path,view.root,stamps,rebuild,force or self.last is None)
                        result=resolve(view,records,issues)
                    except (sqlite3.DatabaseError,ValueError,TypeError,KeyError,IndexError,AttributeError) as exc:
                        if isinstance(exc,sqlite3.OperationalError):
                            raise
                        # This disposable file contains no art. Preserve any damaged record for diagnosis.
                        self.path.replace(self.path.with_suffix(".damaged-"+str(time.time_ns())))
                        records,self.parsed=update(self.path,view.root,stamps,True,True)
                        result=resolve(view,records,issues)
                    self.last=None if any(s.startswith("Could not read") for s in result["issues"]) else signature
                except (OSError,sqlite3.Error) as exc:
                    self.last=None
                    return self.fail("Cannot update the saved reference record. Check access to .art-cache and rebuild.")
            self.serial+=1
            result.update(revision=view.revision,serial=self.serial,parsed=len(self.parsed))
            self.report=result
            self.pending=self.rebuild
            return result

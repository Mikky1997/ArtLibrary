"""Cooperative progress and cancellation while GitHub bytes are arriving."""
from contextlib import contextmanager
from contextvars import ContextVar
import re
import threading

current = ContextVar("current_download", default=None)


class Download:
    def __init__(self):
        self.received = 0
        self.cancelled = False
        self.finishing = False
        self.lock = threading.Lock()

    def advance(self, size=0, *, finish=False):
        with self.lock:
            if self.cancelled:
                raise ValueError("Download cancelled.")
            self.received += size
            self.finishing |= finish

    def status(self, cancel):
        with self.lock:
            if cancel and not self.finishing:
                self.cancelled = True
            return dict(received=self.received, finishing=self.finishing, cancelled=self.cancelled)


class Transfers:
    def __init__(self):
        self.active = {}
        self.lock = threading.Lock()

    @contextmanager
    def track(self, key):
        if not key:
            yield
            return
        if not re.fullmatch("[0-9a-f-]{36}",key):
            raise ValueError("Invalid download ID.")
        job = Download()
        with self.lock:
            if key in self.active:
                raise ValueError("Download already active.")
            self.active[key] = job
        token = current.set(job)
        try:
            yield
        finally:
            current.reset(token)
            with self.lock:
                self.active.pop(key,None)

    def status(self,key,cancel):
        with self.lock:
            job = self.active.get(key)
        return job.status(cancel) if job else {}


def advance(size=0, *, finish=False):
    job = current.get()
    if job:
        job.advance(size,finish=finish)

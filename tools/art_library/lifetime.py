"""Browser lifetime, launcher rendezvous and the Windows notification area."""
from contextlib import contextmanager
import errno
import os
import re
import subprocess
import threading
import time
import webbrowser


class Pages:
    """Access under the server activity lock. Expire abandoned browser sessions."""
    GRACE = 15
    EXPIRE = 150

    def __init__(self):
        self.sessions = {}
        self.deadline = None

    def report(self, page, sequence, state, now):
        if (not re.fullmatch("[0-9a-f]{32}", page) or not 0 < sequence < 2**53
                or state not in ("open", "busy", "closed")):
            raise ValueError("Invalid browser session.")
        # A keepalive request sent on pagehide can overtake the previous heartbeat.
        if page in self.sessions and sequence <= self.sessions[page][0]:
            return
        self.sessions[page] = (sequence, state, now)
        self._schedule(now)

    def _schedule(self, now):
        if any(state != "closed" for _, state, _ in self.sessions.values()):
            self.deadline = None
        elif self.deadline is None:
            self.deadline = now + self.GRACE

    def expired(self, now):
        stale = [key for key, (_, _, seen) in self.sessions.items() if now - seen >= self.EXPIRE]
        for key in stale:
            del self.sessions[key]
        if stale:
            self._schedule(now)
        return self.deadline is not None and now >= self.deadline

    def busy(self):
        return any(state == "busy" for _, state, _ in self.sessions.values())

    def reopening(self):
        # Give a new browser page time to load and report itself.
        if self.deadline is not None:
            self.deadline = time.monotonic() + self.GRACE


@contextmanager
def browser_slot(path, find):
    """Lock one byte for the server lifetime. A second launcher reads the actual port,
    including when the default was unavailable. The OS releases the lock on a crash.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b", buffering=0) as handle:
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            handle.seek(32)
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as error:
                if error.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                    raise
                handle.seek(0)
                value = handle.read(5).strip()
                if value.isdigit() and 0 < int(value) <= 65535:
                    url = find(int(value))
                    if url:
                        webbrowser.open(url)
                        yield None
                        return
                time.sleep(.1)
            else:
                handle.seek(0)
                previous = handle.read(5).strip()
                preferred = int(previous) if previous.isdigit() and 1024 <= int(previous) <= 65535 else None

                def publish(port):
                    handle.truncate(0)
                    handle.write(str(port).encode("ascii"))

                yield publish, preferred
                return
        raise RuntimeError("Art Library is still starting or shutting down. Try again shortly.")


def tray_command(server, command):
    if command in ("open", "updates"):
        with server.activity:
            if server.stopping or server.installing:
                return "updating" if server.installing else None
            server.pages.reopening()
        webbrowser.open(server.url + ("/#updates" if command == "updates" else "/"))
    elif command == "quit":
        with server.activity:
            if server.installing:
                return "updating"
            server.stopping = True


@contextmanager
def tray(server, host, version):
    """Keep the icon and any relaunch scoped to this process and its own loopback URL."""
    try:
        child = subprocess.Popen([str(host), "--tray", version], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
    except OSError:
        # A missing Windows host must not prevent opening the browser.
        yield
        return

    def commands():
        try:
            for line in child.stdout:
                reply = tray_command(server, line.strip())
                if reply:
                    print(reply, file=child.stdin, flush=True)
        except (OSError, ValueError):
            pass

    reader = threading.Thread(target=commands, daemon=True)
    reader.start()
    try:
        yield
    finally:
        try:
            child.stdin.close()
        except OSError:
            pass
        try:
            child.wait(timeout=2)
        except subprocess.TimeoutExpired:
            child.terminate()
            child.wait()
        reader.join(timeout=1)
        child.stdout.close()

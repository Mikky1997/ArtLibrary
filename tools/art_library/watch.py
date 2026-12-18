"""Cheap recursive change flags for Explorer drops. Fall back to normal refresh on error."""
import os

if os.name=="nt":
    import ctypes
    from ctypes import wintypes

    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    start=kernel.FindFirstChangeNotificationW
    start.argtypes=(wintypes.LPCWSTR,wintypes.BOOL,wintypes.DWORD)
    start.restype=wintypes.HANDLE
    wait=kernel.WaitForSingleObject
    wait.argtypes=(wintypes.HANDLE,wintypes.DWORD)
    advance=kernel.FindNextChangeNotification
    advance.argtypes=(wintypes.HANDLE,)
    close=kernel.FindCloseChangeNotification
    close.argtypes=(wintypes.HANDLE,)


class ChangeFlags:
    def __init__(self,folders):
        self.handles=[]
        if os.name=="nt":
            for folder in folders:
                # file and directory names, size, modification time
                handle=start(str(folder),True,1|2|8|16)
                if handle in (None,ctypes.c_void_p(-1).value):
                    self.close()
                    break
                self.handles.append(handle)

    def changed(self):
        if not self.handles:
            return True
        dirty=False
        for handle in self.handles:
            state=wait(handle,0)
            if state==258:  # WAIT_TIMEOUT
                continue
            dirty=True
            if state!=0 or not advance(handle):
                self.close()
                break
        return dirty

    def close(self):
        for handle in self.handles:
            close(handle)
        self.handles.clear()

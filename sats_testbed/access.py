"""Use the existing SATS project lock across desktop versions."""

import os
from contextlib import contextmanager

from .i18n import tr


@contextmanager
def project_lock(lock_path):
    message = tr("Já existe um SATS Testbed aberto para esta pasta. Feche essa janela e tente novamente.")
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        api = ctypes.WinDLL("kernel32", use_last_error=True)
        create_file = api.CreateFileW
        create_file.argtypes = (
            wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
            wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
        )
        create_file.restype = wintypes.HANDLE
        handle = create_file(str(lock_path), 0xC0000000, 0, None, 4, 0x80, None)
        if handle == ctypes.c_void_p(-1).value:
            code = ctypes.get_last_error()
            if code in (32, 33):
                raise OSError(message)
            raise ctypes.WinError(code)
        api.CloseHandle.argtypes = (wintypes.HANDLE,)
        try:
            yield
        finally:
            api.CloseHandle(handle)
    else:
        import fcntl

        with lock_path.open("a+b") as file:
            try:
                fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise OSError(message) from error
            yield

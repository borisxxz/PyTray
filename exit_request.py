"""Session-local, single-purpose exit request for Windows PyTray."""
import ctypes as ct
from ctypes import wintypes as w

_kernel = ct.WinDLL('kernel32', use_last_error=True)
_security = ct.WinDLL('advapi32', use_last_error=True)


def _bind(fn, result, *args):
    fn.restype = result
    fn.argtypes = args
    return fn


class _Attributes(ct.Structure):
    _fields_ = [('length', w.DWORD), ('descriptor', w.LPVOID), ('inherit', w.BOOL)]


_current = _bind(_kernel.GetCurrentProcess, w.HANDLE)
_close = _bind(_kernel.CloseHandle, w.BOOL, w.HANDLE)
_free = _bind(_kernel.LocalFree, w.LPVOID, w.LPVOID)
_open_token = _bind(_security.OpenProcessToken, w.BOOL, w.HANDLE, w.DWORD, ct.POINTER(w.HANDLE))
_token_info = _bind(_security.GetTokenInformation, w.BOOL, w.HANDLE, w.DWORD, w.LPVOID,
                    w.DWORD, ct.POINTER(w.DWORD))
_sid_text = _bind(_security.ConvertSidToStringSidW, w.BOOL, w.LPVOID, ct.POINTER(w.LPWSTR))
_descriptor = _bind(_security.ConvertStringSecurityDescriptorToSecurityDescriptorW,
                    w.BOOL, w.LPCWSTR, w.DWORD, ct.POINTER(w.LPVOID), ct.POINTER(w.DWORD))
_create = _bind(_kernel.CreateEventW, w.HANDLE, ct.POINTER(_Attributes), w.BOOL, w.BOOL, w.LPCWSTR)
_open = _bind(_kernel.OpenEventW, w.HANDLE, w.DWORD, w.BOOL, w.LPCWSTR)
_signal = _bind(_kernel.SetEvent, w.BOOL, w.HANDLE)
_wait = _bind(_kernel.WaitForSingleObject, w.DWORD, w.HANDLE, w.DWORD)


def _user_sid() -> str:
    """Read TokenUser from the process, independent of environment variables."""
    token = w.HANDLE()
    if not _open_token(_current(), 8, ct.byref(token)):  # TOKEN_QUERY
        raise ct.WinError(ct.get_last_error())
    try:
        size = w.DWORD()
        _token_info(token, 1, None, 0, ct.byref(size))  # TokenUser
        if not size.value:
            raise ct.WinError(ct.get_last_error())
        buf = ct.create_string_buffer(size.value)
        if not _token_info(token, 1, buf, size, ct.byref(size)):
            raise ct.WinError(ct.get_last_error())
        # TOKEN_USER begins with SID_AND_ATTRIBUTES.Sid, a pointer into buf.
        text = w.LPWSTR()
        if not _sid_text(w.LPVOID.from_buffer(buf), ct.byref(text)):
            raise ct.WinError(ct.get_last_error())
        try:
            return text.value
        finally:
            _free(text)
    finally:
        _close(token)


def _name(sid: str) -> str:
    return 'Local\\PyTray.Exit.v1.' + sid


def listen() -> int:
    """Create a fresh auto-reset event. Never adopt a pre-existing event."""
    sid = _user_sid()
    descriptor = w.LPVOID()
    if not _descriptor(f'D:P(A;;GA;;;{sid})', 1, ct.byref(descriptor), None):
        raise ct.WinError(ct.get_last_error())
    try:
        attrs = _Attributes(ct.sizeof(_Attributes), descriptor, False)
        ct.set_last_error(0)
        handle = _create(ct.byref(attrs), False, False, _name(sid))
        error = ct.get_last_error()
        if not handle:
            raise ct.WinError(error)
        if error == 183:  # ERROR_ALREADY_EXISTS
            _close(handle)
            raise ct.WinError(error)
        return handle
    finally:
        _free(descriptor)


def requested(handle: int) -> bool:
    return _wait(handle, 0) == 0  # WAIT_OBJECT_0, no blocking on Tk's thread


def request_exit() -> int:
    """0 = signaled, 1 = no listener, 3 = OS/access error. Never create an event."""
    try:
        handle = _open(0x0002, False, _name(_user_sid()))  # EVENT_MODIFY_STATE
    except OSError:
        return 3
    if not handle:
        return 1 if ct.get_last_error() == 2 else 3  # ERROR_FILE_NOT_FOUND
    try:
        return 0 if _signal(handle) else 3
    finally:
        _close(handle)

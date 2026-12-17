"""logins - the settings files, with the logins in them encrypted. The same file is in FamilyCut, ProfMute and SubSync.

The Plex token, the Jellyfin API key and the ntfy login are never written to disk as they are: Windows encrypts them (its Data Protection
API, the same one browsers use for saved passwords) for this Windows account on this PC. The three programs run as the
same user, so each can still use what was typed into another; a copy of the file is of no use on another PC or in
another account. Nothing else in the settings is secret, so the rest stays readable.

A settings file from before this (logins in plain text) is rewritten the first time it is read, and by the installer:
    python logins.py        rewrites this program's own settings file
"""
import base64
import ctypes
import json
import os
import sys
from ctypes import wintypes
from pathlib import Path

HERE = Path(__file__).resolve().parent
FILES = ("familycut_settings.json", "profmute_gui.json", "subsync_settings.json")
# (a topic counts as a password on a public ntfy server: whoever knows it can read the messages)
SECRET = {"plex": ("token",), "jellyfin": ("key",), "ntfy": ("topic", "user", "password")}
MARK = "dpapi:"                                  # an encrypted value starts with this


class _Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]


def _windows(call, data):
    """CryptProtectData or CryptUnprotectData on bytes, never showing a window. Raises OSError."""
    crypt, kernel = ctypes.WinDLL("crypt32", use_last_error=True), ctypes.WinDLL("kernel32")
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    buf, out = ctypes.create_string_buffer(data, len(data)), _Blob()
    given = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    if not getattr(crypt, call)(ctypes.byref(given), None, None, None, None, 1, ctypes.byref(out)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        kernel.LocalFree(out.data)


def lock(text):
    """A login -> what is saved. Raises OSError when Windows cannot encrypt it (then nothing is saved)."""
    if not text or text.startswith(MARK):
        return text
    return MARK + base64.b64encode(_windows("CryptProtectData", text.encode("utf-8"))).decode("ascii")


def unlock(text):
    """What was saved -> the login; "" when it was saved by another account or on another PC (it is typed in again)."""
    if not text.startswith(MARK):
        return text
    try:
        return _windows("CryptUnprotectData", base64.b64decode(text[len(MARK):])).decode("utf-8")
    except (OSError, ValueError):
        return ""


def _each(data, change):
    """A copy of the settings with every login in it changed by change()."""
    out = dict(data)
    for part, keys in SECRET.items():
        if isinstance(out.get(part), dict):
            out[part] = {k: change(v) if k in keys and isinstance(v, str) else v for k, v in out[part].items()}
    return out


def write(path, data):
    """Save settings, their logins encrypted. The file is replaced in one go, so it is never half written."""
    path = Path(path)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    text = json.dumps(_each(data, lock), indent=1)
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def read(path):
    """Settings from a file, their logins readable. Raises OSError or ValueError when there are none. Logins found in
    plain text are encrypted in the file at once (in a sister program's file only when that program is new enough to
    read them)."""
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path.name} does not hold settings")
    plain = []
    _each(data, lambda v: plain.append(v) if v and not v.startswith(MARK) else v)
    if plain and (path.parent / "logins.py").is_file():
        try:
            write(path, data)
        except OSError:
            pass                                 # read-only, or open elsewhere: done the next time
    return _each(data, unlock)


if __name__ == "__main__":
    for name in FILES:
        if (HERE / name).is_file():
            try:
                read(HERE / name)
            except (OSError, ValueError):
                sys.exit(1)

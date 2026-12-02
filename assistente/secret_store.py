"""Stores secrets for this PC (the Gmail app password) encrypted by Windows (DPAPI).

Only your Windows user, on this computer, can decrypt them: copying the file to another PC
or another account does not help an attacker. Outside Windows (Linux/WSL tests) there is no
DPAPI: the secret is only encoded, in a file readable by its owner alone.
"""
import base64
import ctypes
import sys

ENTROPY = b"Nyx-secret-store-v1"    # binds the secret to this program
CRYPTPROTECT_UI_FORBIDDEN = 0x1


if sys.platform == "win32":
    from ctypes import wintypes

    class _DataBlob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    def _blob(data):
        buffer = ctypes.create_string_buffer(data, len(data))
        return _DataBlob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char))), buffer

    def _dpapi(function, data):
        # The buffers must stay referenced until the call returns.
        data_in, _keep_in = _blob(data)
        entropy, _keep_entropy = _blob(ENTROPY)
        data_out = _DataBlob()
        if not function(ctypes.byref(data_in), None, ctypes.byref(entropy), None, None,
                        CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(data_out)):
            raise ctypes.WinError()
        try:
            return ctypes.string_at(data_out.pbData, data_out.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(data_out.pbData)


def protect(data: bytes) -> str:
    if sys.platform == "win32":
        encrypted = _dpapi(ctypes.windll.crypt32.CryptProtectData, data)
        return "dpapi:" + base64.b64encode(encrypted).decode()
    return "plain:" + base64.b64encode(data).decode()


def unprotect(text: str) -> bytes:
    kind, _, payload = text.partition(":")
    data = base64.b64decode(payload)
    if kind == "dpapi":
        if sys.platform != "win32":
            raise ValueError("This secret was created on Windows and only opens there.")
        return _dpapi(ctypes.windll.crypt32.CryptUnprotectData, data)
    if kind == "plain":
        return data
    raise ValueError("Unknown secret format.")

"""Windows DPAPI 凭据加密。

数据库只保存 `dpapi:` 前缀的 base64 密文；旧版本的明文值在首次启动时迁移。
同一 Windows 用户下的进程仍可解密，这属于 DPAPI 的边界，不是本模块的缺陷。
"""
from __future__ import annotations

import base64
import ctypes
import sys
from ctypes import wintypes

PREFIX = "dpapi:"
CRYPTPROTECT_UI_FORBIDDEN = 0x1


class SecretError(RuntimeError):
    """加密或解密失败。"""


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


def _require_windows() -> None:
    if not sys.platform.startswith("win"):
        raise SecretError("凭据加密仅支持 Windows")


def _blob(data: bytes):
    buffer = ctypes.create_string_buffer(data, len(data))
    blob = _DATA_BLOB(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    return blob, buffer


def _crypt32():
    _require_windows()
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(_DATA_BLOB),
        wintypes.LPCWSTR,
        ctypes.POINTER(_DATA_BLOB),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_DATA_BLOB),
    ]
    crypt32.CryptProtectData.restype = wintypes.BOOL
    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DATA_BLOB),
        ctypes.POINTER(wintypes.LPWSTR),
        ctypes.POINTER(_DATA_BLOB),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_DATA_BLOB),
    ]
    crypt32.CryptUnprotectData.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    return crypt32, kernel32


def is_encrypted(value: str) -> bool:
    return str(value or "").startswith(PREFIX)


def protect(text: str) -> str:
    """把明文加密成 `dpapi:<base64>`；空字符串原样返回。"""
    text = str(text or "")
    if not text:
        return ""
    crypt32, kernel32 = _crypt32()
    blob_in, keepalive = _blob(text.encode("utf-8"))
    blob_out = _DATA_BLOB()
    ok = crypt32.CryptProtectData(
        ctypes.byref(blob_in),
        "JobTracker credential",
        None,
        None,
        None,
        CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(blob_out),
    )
    if not ok:
        raise SecretError("加密失败：%s" % ctypes.WinError())
    try:
        encrypted = ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        if blob_out.pbData:
            kernel32.LocalFree(blob_out.pbData)
    del keepalive
    return PREFIX + base64.b64encode(encrypted).decode("ascii")


def unprotect(value: str) -> str:
    """解密 `dpapi:` 值；旧版明文原样返回，便于迁移。"""
    value = str(value or "")
    if not value or not is_encrypted(value):
        return value
    try:
        encrypted = base64.b64decode(value[len(PREFIX):], validate=True)
    except (ValueError, TypeError) as exc:
        raise SecretError("凭据格式损坏，请重新输入") from exc
    crypt32, kernel32 = _crypt32()
    blob_in, keepalive = _blob(encrypted)
    blob_out = _DATA_BLOB()
    description = wintypes.LPWSTR()
    ok = crypt32.CryptUnprotectData(
        ctypes.byref(blob_in),
        ctypes.byref(description),
        None,
        None,
        None,
        CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(blob_out),
    )
    if not ok:
        raise SecretError("无法解密本机凭据，请重新输入")
    try:
        plain = ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        if blob_out.pbData:
            kernel32.LocalFree(blob_out.pbData)
        if description:
            kernel32.LocalFree(description)
    del keepalive
    return plain.decode("utf-8", errors="replace")

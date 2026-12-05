"""Хранение токенов и паролей: Windows шифрует их средствами системы (DPAPI), macOS хранит в связке ключей,
Linux — в хранилище секретов рабочего стола (libsecret, команда secret-tool), если оно есть."""
import base64
import os
import shutil
import subprocess
import sys
import uuid

KEYCHAIN_SERVICE = "BatchMouse"
OLD_KEYCHAIN_SERVICES = ("PinCrate", "Pacepost")      # записи под прежними названиями по-прежнему читаются


_READ_CACHE = {}     # расшифрованные значения на время работы программы: каждое чтение из связки ключей — это запуск команды


def _dpapi(data, encrypt):
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buffer = ctypes.create_string_buffer(data, len(data))
    source = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    target = Blob()
    function = ctypes.windll.crypt32.CryptProtectData if encrypt else ctypes.windll.crypt32.CryptUnprotectData
    if not function(ctypes.byref(source), None, None, None, None, 0, ctypes.byref(target)):
        raise OSError("DPAPI failed")
    try:
        return ctypes.string_at(target.pbData, target.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(target.pbData, ctypes.c_void_p))


def _keychain_store(text, slot):
    account = slot or uuid.uuid4().hex
    subprocess.run(["security", "add-generic-password", "-a", account, "-s", KEYCHAIN_SERVICE, "-w", text, "-U"],
                   check=True, capture_output=True, timeout=15)
    return account


def _keychain_read(account):
    last = None
    for service in (KEYCHAIN_SERVICE,) + OLD_KEYCHAIN_SERVICES:
        try:
            result = subprocess.run(["security", "find-generic-password", "-a", account, "-s", service, "-w"],
                                    check=True, capture_output=True, text=True, timeout=15)
            return result.stdout.rstrip("\n")
        except Exception as exc:
            last = exc
    raise last


def _libsecret_available():
    return sys.platform.startswith("linux") and shutil.which("secret-tool") is not None


def _libsecret_store(text, slot):
    account = slot or uuid.uuid4().hex
    subprocess.run(["secret-tool", "store", "--label=BatchMouse", "service", KEYCHAIN_SERVICE, "account", account],
                   input=text, text=True, check=True, capture_output=True, timeout=15)
    return account


def _libsecret_read(account):
    for service in (KEYCHAIN_SERVICE,) + OLD_KEYCHAIN_SERVICES:
        try:
            result = subprocess.run(["secret-tool", "lookup", "service", service, "account", account],
                                    check=True, capture_output=True, text=True, timeout=15)
        except Exception:
            continue
        if result.stdout:
            return result.stdout
    raise OSError("secret not found")


def protect(text, slot=None):
    """Строка для записи в базу. Пустая строка остаётся пустой. slot — постоянное имя записи в связке ключей Mac."""
    _READ_CACHE.clear()
    if not text:
        return ""
    raw = text.encode("utf-8")
    if sys.platform == "darwin":
        try:
            return "keychain:" + _keychain_store(text, slot)
        except Exception:
            pass
    elif _libsecret_available():
        try:
            return "libsecret:" + _libsecret_store(text, slot)
        except Exception:
            pass
    elif os.name == "nt":
        try:
            return "dpapi:" + base64.b64encode(_dpapi(raw, True)).decode("ascii")
        except Exception:
            pass
    return "plain:" + base64.b64encode(raw).decode("ascii")


def unprotect(stored):
    if not stored:
        return ""
    if stored in _READ_CACHE:
        return _READ_CACHE[stored]
    try:
        if stored.startswith("keychain:"):
            value = _READ_CACHE[stored] = _keychain_read(stored[9:])
            return value
        if stored.startswith("libsecret:"):
            value = _READ_CACHE[stored] = _libsecret_read(stored[10:])
            return value
        if stored.startswith("dpapi:"):
            return _dpapi(base64.b64decode(stored[6:]), False).decode("utf-8")
        if stored.startswith("plain:"):
            return base64.b64decode(stored[6:]).decode("utf-8")
    except Exception:
        return ""
    return stored          # значение, сохранённое прежними версиями без шифрования

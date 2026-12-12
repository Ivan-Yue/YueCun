"""Local model preferences and the optional OpenAI-compatible audio endpoint."""

import base64
import ctypes
import hashlib
import io
import json
import re
import secrets
import wave
from ctypes import wintypes
from dataclasses import dataclass, field
from urllib.error import HTTPError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request, build_opener, ProxyHandler

import archive


LOCAL_MODELS = ("tiny", "base", "small", "medium", "large-v3", "turbo")
DEFAULT_BASE = "https://api.openai.com/v1"
DEFAULT_API_MODEL = "gpt-transcribe"
RATE = 16000
CHUNK_BYTES = 5 * 60 * RATE * 2
LOOPBACK = {"localhost", "127.0.0.1", "::1"}


class Blob(ctypes.Structure):
    _fields_ = (("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte)))


def preferences_path():
    return archive.CONFIG.with_name("preferences.json")


def load_preferences(config):
    path = preferences_path()
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    return {key: config[key] for key in ("language", "theme", "transcription") if key in config}


def store_preferences(values):
    path = preferences_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    archive.atomic_write(path, json.dumps(values, ensure_ascii=False, indent=2).encode("utf-8"))


def _protect(data, decrypt=False):
    backing = ctypes.create_string_buffer(data, len(data))
    source = Blob(len(data), ctypes.cast(backing, ctypes.POINTER(ctypes.c_ubyte)))
    target = Blob()
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    function = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    function.argtypes = (ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p,
                         ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob))
    function.restype = wintypes.BOOL
    if not function(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(target)):
        raise archive.ArchiveError("无法读取或保存当前 Windows 账户的 API 密钥。")
    try:
        return ctypes.string_at(target.data, target.size)
    finally:
        free = ctypes.WinDLL("kernel32").LocalFree
        free.argtypes = (ctypes.c_void_p,)
        free.restype = ctypes.c_void_p
        free(target.data)


def _endpoint(base):
    try:
        url = urlsplit(archive.web_url(base))
        port = url.port
        if (url.query or url.fragment or url.username is not None or url.password is not None
                or (url.scheme != "https" and url.hostname not in LOOPBACK)):
            raise ValueError
        host = f"[{url.hostname}]" if ":" in url.hostname else url.hostname
        identity = f"{host}:{port}" if port else host
        path = url.path.rstrip("/").removesuffix("/audio/transcriptions")
        if not path:
            path = "/v1"
        return urlunsplit((url.scheme, identity, path, "", ""))
    except (archive.ArchiveError, ValueError):
        raise archive.ArchiveError("API 基础地址须为 HTTPS，或为本机 HTTP 地址。") from None


def visible(config):
    saved = config.get("transcription", {})
    return {"mode": saved.get("mode", "local"), "local_model": saved.get("local_model", "small"),
            "base_url": saved.get("base_url", DEFAULT_BASE), "api_model": saved.get("api_model", DEFAULT_API_MODEL),
            "has_key": bool(saved.get("protected_key"))}


def save_settings(config, fields):
    old = config.get("transcription", {})
    prefs = visible(config)
    mode = "api" if fields.get("mode") == "api" else "local"
    model = fields.get("local_model") or prefs["local_model"]
    if model not in LOCAL_MODELS:
        raise archive.ArchiveError("请选择支持的本机 Whisper 模型。")
    updated = {**old, "mode": mode, "local_model": model}
    if fields.get("clear_key"):
        updated.pop("protected_key", None)
    if mode == "api":
        base = _endpoint(fields.get("base_url", "").strip())
        api_model = fields.get("api_model", "").strip()
        key = fields.get("api_key", "").strip()
        if not re.fullmatch(r"[\w.:-]+(?:/[\w.:-]+)*", api_model, re.ASCII) or len(api_model) > 200:
            raise archive.ArchiveError("请输入服务商提供的有效转写模型 ID。")
        if key and (not key.isascii() or any(ord(char) <= 32 or ord(char) >= 127 for char in key) or len(key) > 4096):
            raise archive.ArchiveError("API Key 格式无效。")
        protected = updated.get("protected_key", "") if old.get("base_url") == base else ""
        if key:
            protected = base64.b64encode(_protect(key.encode("ascii"))).decode("ascii")
        if not protected and urlsplit(base).hostname not in LOOPBACK:
            raise archive.ArchiveError("请填写此转写服务的 API Key。")
        updated.update(base_url=base, api_model=api_model, protected_key=protected)
    return updated


@dataclass(frozen=True)
class Settings:
    mode: str = "local"
    local_model: str = "small"
    base_url: str = DEFAULT_BASE
    api_model: str = DEFAULT_API_MODEL
    protected_key: str = field(default="", repr=False)

    @classmethod
    def from_config(cls, config):
        saved = config.get("transcription", {})
        current = visible(config)
        return cls(current["mode"], current["local_model"], current["base_url"],
                   current["api_model"], saved.get("protected_key", ""))

    def api_key(self):
        if self.protected_key:
            try:
                return _protect(base64.b64decode(self.protected_key, validate=True), decrypt=True).decode("ascii")
            except ValueError:
                raise archive.ArchiveError("无法读取或保存当前 Windows 账户的 API 密钥。") from None
        if urlsplit(self.base_url).hostname not in LOOPBACK:
            raise archive.ArchiveError("请填写此转写服务的 API Key。")
        return ""


class NoRedirect(archive.SafeRedirect):
    def redirect_request(self, *args, **kwargs):
        raise archive.ArchiveError("转写 API 返回了重定向，请核对设置中的基础地址。")


def request_text(settings, pcm, key):
    audio = io.BytesIO()
    with wave.open(audio, "wb") as wav:
        wav.setparams((1, 2, RATE, 0, "NONE", ""))
        wav.writeframes(pcm)
    boundary = secrets.token_hex(24)
    prefix = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\n{settings.api_model}\r\n"
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"audio.wav\"\r\n"
        "Content-Type: audio/wav\r\n\r\n"
    ).encode()
    data = prefix + audio.getvalue() + f"\r\n--{boundary}--\r\n".encode()
    headers = {"Content-Type": f"multipart/form-data; boundary={boundary}", "Accept": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    base = _endpoint(settings.base_url)
    request = Request(base + "/audio/transcriptions", data=data, headers=headers, method="POST")
    handlers = [NoRedirect()]
    if urlsplit(base).hostname in LOOPBACK:
        handlers.append(ProxyHandler({}))
    try:
        with build_opener(*handlers).open(request, timeout=180) as response:
            payload = response.read(1024 * 1024 + 1)
    except HTTPError as exc:
        raise archive.ArchiveError(f"转写 API 返回 HTTP {exc.code}，请核对模型、权限或额度。") from None
    except OSError:
        raise archive.ArchiveError("转写 API 连接失败或超时。") from None
    try:
        result = json.loads(payload)
        if len(payload) > 1024 * 1024 or not isinstance(result, dict) or not isinstance(result.get("text"), str):
            raise ValueError
    except (UnicodeError, ValueError):
        raise archive.ArchiveError("转写 API 未返回有效的 JSON 文本。") from None
    return result["text"].strip()


def transcribe_remote(settings, frames):
    pending = bytearray()
    offset = 0
    key = settings.api_key()

    def cached_text(pcm):
        identity = hashlib.sha256()
        identity.update(f"{settings.base_url}\n{settings.api_model}\n".encode())
        identity.update(pcm)
        cache = archive.CONFIG.parent / "cache" / "transcription" / (identity.hexdigest() + ".txt")
        try:
            return cache.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            result = request_text(settings, pcm, key)
        try:
            cache.parent.mkdir(parents=True, exist_ok=True)
            archive.atomic_write(cache, result.encode("utf-8"))
        except OSError:
            pass
        return result

    for frame in frames:
        pending.extend(frame)
        while len(pending) >= CHUNK_BYTES:
            yield offset, cached_text(bytes(pending[:CHUNK_BYTES]))
            del pending[:CHUNK_BYTES]
            offset += CHUNK_BYTES // (RATE * 2)
    if pending:
        yield offset, cached_text(bytes(pending))

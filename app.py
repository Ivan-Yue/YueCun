import base64
import ctypes
import hashlib
import html
import os
import re
import subprocess
import sys
import threading
import webbrowser
from collections import deque
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit

import webview
from markdown_it import MarkdownIt

import archive
import note_actions
import transcription
from appearance import ENGLISH, diagnostic, disk_usage, filesize, translate
from archive import (DOUYIN_HOSTS, LOCAL, ROOT, X_HOSTS, ArchiveError, canonical, host, month_ago,
                     source_folder, source_url, validate_name, web_url, x_handle)


PROJECT = Path(__file__).resolve().parent
UI = PROJECT / "ui"
THEMES = ("pearl", "mist", "night")
PLATFORMS = {"X": X_HOSTS, "抖音": DOUYIN_HOSTS}


def source_platform(url):
    domain = host(url)
    return next((name for name, domains in PLATFORMS.items() if domain in domains), "其他")


NOTE_NAME = re.compile(r"(\d{4}-\d{2}-\d{2})_\d{6} (.+) \[[0-9a-f]{20}\]")
IMAGE_MIMES = {extension: kind for kind, extension in archive.IMAGE_TYPES.items()}
IMAGE_BUDGET = 8 * 1024 * 1024


def note_metadata(path):
    match = NOTE_NAME.fullmatch(path.stem)
    date, title = match.groups() if match else ("", path.stem)
    try:
        with path.open(encoding="utf-8-sig", errors="replace") as note:
            for _ in range(32):
                line = note.readline(4096)
                if not line:
                    break
                if line.startswith("# ") and line[2:].strip():
                    title = html.unescape(re.sub(r"\\([^\w\s])", r"\1", line[2:].strip()))
                    break
    except OSError:
        pass
    return {"id": path.name, "title": title, "date": date}


def render_note(path):
    source = path.read_text(encoding="utf-8-sig", errors="replace")
    if source.startswith("<!-- archive:"):
        source = source.partition("\n")[2]
    parser = MarkdownIt("commonmark", {"html": False})
    remaining = IMAGE_BUDGET

    def image(tokens, index, options, env):
        nonlocal remaining
        token = tokens[index]
        alt = html.escape(token.content or "配图", quote=True)
        try:
            reference = urlsplit(token.attrGet("src") or "")
            filename = unquote(reference.path).removeprefix("./")
            media = path.parent / filename
            if (reference.scheme or reference.netloc or not filename or Path(filename).name != filename
                    or media.resolve().parent != path.parent.resolve() or media.is_symlink()):
                return f"<span>{alt}</span>"
            mime = IMAGE_MIMES.get(media.suffix.lower())
            size = media.stat().st_size
            if not mime or size <= 0 or size > remaining:
                return f"<span>{alt}</span>"
            data = media.read_bytes()
            if len(data) > remaining:
                return f"<span>{alt}</span>"
            remaining -= len(data)
        except (OSError, ValueError):
            return f"<span>{alt}</span>"
        encoded = base64.b64encode(data).decode("ascii")
        return f'<img loading="lazy" alt="{alt}" src="data:{mime};base64,{encoded}">'

    def link(tokens, index, options, env):
        token = tokens[index]
        href = token.attrGet("href") or ""
        if unquote(href).removeprefix("./") == path.stem + "--视频.mp4":
            return '<a href="#" data-video="true">'
        try:
            target = web_url(href)
        except ArchiveError:
            return "<a>"
        return f'<a href="#" data-original="{html.escape(target, quote=True)}">'

    parser.renderer.rules["image"] = image
    parser.renderer.rules["link_open"] = link
    return {"markup": parser.render(source)}


class Library:
    def __init__(self):
        self._config = archive.load_config()
        self._preferences = transcription.load_preferences(self._config)
        self._lock = threading.RLock()
        self._busy = False
        self._activity = deque(maxlen=1200)
        self._last_update = None
        self._revision = 0
        self._login = None

    def _language(self):
        return self._preferences.get("language", "zh")

    def _status(self, source):
        status = source.get("status", "待回填")
        if host(source["url"]) in X_HOSTS and not source.get("x_articles"):
            status = "待回填"
        match = re.fullmatch(r"(\d+) 篇新增", status)
        if match:
            return translate(self._language(), "{count} 篇新增", count=match[1])
        return translate(self._language(), status)

    def _find(self, name):
        source = next((item for item in self._config["sources"] if item["name"] == name), None)
        if source is None:
            raise ArchiveError("找不到该订阅源。")
        return source

    def _folder(self, name):
        return source_folder(Path(self._find(name).get("root", ROOT)), name)

    def _note_path(self, name, filename):
        if not filename or ":" in filename or filename != Path(filename).name or not filename.lower().endswith(".md"):
            raise ArchiveError("找不到该笔记。")
        folder = self._folder(name)
        path = folder / filename
        if not path.is_file() or path.is_symlink() or path.resolve().parent != folder.resolve():
            raise ArchiveError("找不到该笔记。")
        return path

    def _error(self, exc):
        return {"error": diagnostic(self._language(), str(exc))}

    def state(self):
        with self._lock:
            language = self._language()
            return {
                "preferences": {"language": language, "theme": self._preferences.get("theme", "pearl"),
                                "transcription": transcription.visible(self._preferences)},
                "platforms": list(PLATFORMS),
                "default_root": str(ROOT),
                "sources": [
                    {**item, "platform": source_platform(item["url"]),
                     "status_label": self._status(item), "is_x": host(item["url"]) in X_HOSTS,
                     "is_douyin": host(item["url"]) in DOUYIN_HOSTS,
                     "error": diagnostic(language, item.get("last_error", ""))}
                    for item in self._config["sources"]
                ],
                "translations": ENGLISH,
                "busy": self._busy,
                "revision": self._revision,
                "activity": [diagnostic(language, message) for message in self._activity],
                "last_update": self._last_update,
            }

    def notes(self, name):
        try:
            with self._lock:
                folder = self._folder(name)
            return [note_metadata(path) for path in sorted(folder.glob("*.md"), reverse=True) if not path.is_symlink()]
        except (ArchiveError, OSError) as exc:
            return self._error(exc)

    def note(self, name, filename):
        try:
            with self._lock:
                path = self._note_path(name, filename)
            return render_note(path)
        except (ArchiveError, OSError) as exc:
            return self._error(exc)

    def _raw(self):
        saved = self._preferences.get("raw_path")
        return Path(saved) if saved else None

    def raw_location(self):
        with self._lock:
            raw = self._raw()
            return str(raw) if raw and raw.is_dir() else ""

    def set_raw_location(self, value):
        try:
            with self._lock:
                path = archive.local_directory(value)
                raw = path if path.name.casefold() == "raw" else path / "Raw"
                if raw.resolve() != raw or any(
                        raw.is_relative_to(self._folder(s["name"])) or self._folder(s["name"]).is_relative_to(raw)
                        for s in self._config["sources"]):
                    raise ArchiveError("知识库 Raw 与笔记目录不能重叠。")
                raw.mkdir(parents=True, exist_ok=True)
                preferences = {**self._preferences, "raw_path": str(raw)}
                transcription.store_preferences(preferences)
                self._preferences = preferences
                return {"path": str(raw)}
        except (ArchiveError, OSError, ValueError) as exc:
            return self._error(exc)

    def copy_notes(self, name, items):
        index = completed = existing = 0
        try:
            with self._lock:
                if self._busy:
                    raise ArchiveError("更新进行中")
                raw = self._raw()
                if not raw or not raw.is_dir():
                    raise ArchiveError("请检查知识库 Raw 目录。")
                plans = []
                names = set()
                for index, item in enumerate(items):
                    path = self._note_path(name, item["id"])
                    filename = note_actions.raw_filename(item["title"], raw)
                    if filename.casefold() in names:
                        raise ArchiveError("本次入库有重名笔记，请分别命名。")
                    names.add(filename.casefold())
                    plans.append((path, *note_actions.prepare_copy(path, filename, raw)))
                for index, plan in enumerate(plans):
                    existing += note_actions.publish_copy(*plan, raw)
                    completed += 1
                return {"existing": existing}
        except (ArchiveError, OSError, ValueError) as exc:
            return {**self._error(exc), "index": index, "completed": completed}

    def manage_note(self, name, filename, action):
        try:
            with self._lock:
                if self._busy:
                    raise ArchiveError("更新进行中")
                path = self._note_path(name, filename)
                if action != "delete":
                    raise ArchiveError("找不到该笔记。")
                result = note_actions.delete_note(path)
                self._revision += 1
                return result
        except (ArchiveError, OSError, ValueError) as exc:
            return self._error(exc)

    def open_folder(self, name):
        try:
            with self._lock:
                path = self._folder(name)
            os.startfile(path)
            return {}
        except (ArchiveError, OSError) as exc:
            return self._error(exc)

    def open_note(self, name, filename):
        try:
            with self._lock:
                path = self._note_path(name, filename)
            os.startfile(path)
            return {}
        except (ArchiveError, OSError) as exc:
            return self._error(exc)

    def open_video(self, name, filename):
        try:
            with self._lock:
                note = self._note_path(name, filename)
                video = note.with_name(note.stem + "--视频.mp4")
                if not video.is_file() or video.is_symlink() or video.resolve().parent != note.parent.resolve():
                    raise ArchiveError("找不到该笔记关联的本地视频。")
            os.startfile(video)
            return {}
        except (ArchiveError, OSError) as exc:
            return self._error(exc)

    def connect_douyin(self, name=None):
        try:
            with self._lock:
                if self._busy:
                    raise ArchiveError("更新进行中")
                if self._login and self._login.poll() is None:
                    raise ArchiveError("抖音登录窗口已打开。")
                source = self._find(name) if name else {}
                url = source.get("douyin_profile") or source.get("url") or "https://www.douyin.com/"
                self._login = subprocess.Popen([sys.executable, str(PROJECT / "douyin_archive.py"), "--login", url])
            return {}
        except (ArchiveError, OSError) as exc:
            return self._error(exc)

    def open_original(self, url):
        try:
            webbrowser.open(web_url(url))
            return {}
        except (ArchiveError, OSError) as exc:
            return self._error(exc)

    def storage(self):
        with self._lock:
            folders = [self._folder(s["name"]) for s in self._config["sources"]]
        totals, partial = disk_usage(PROJECT, archive.CONFIG.parent, folders)
        return {"items": {**{key: filesize(size) for key, size in totals.items()},
                          "total": filesize(sum(totals.values()))}, "partial": partial}

    def save_preferences(self, values):
        try:
            theme = values["theme"] if values["theme"] in THEMES else "pearl"
            language = "en" if values["language"] == "en" else "zh"
            with self._lock:
                preferences = {**self._preferences, "theme": theme, "language": language}
                if "transcription" in values:
                    preferences["transcription"] = transcription.save_settings(preferences, values["transcription"])
                transcription.store_preferences(preferences)
                self._preferences = preferences
            if webview.windows:
                webview.windows[0].set_title(translate(language, "阅存 · 本地订阅知识库"))
            return self.state()
        except (ArchiveError, OSError) as exc:
            return self._error(exc)

    def save_source(self, values):
        try:
            with self._lock:
                if self._busy:
                    raise ArchiveError("更新进行中")
                current = self._find(values["current"]) if values.get("current") else None
                name = current["name"] if current else values["name"].strip()
                target = current["url"] if current else source_url(values["url"])
                if not current and "platform" in values:
                    platform = values["platform"]
                    if platform not in PLATFORMS or platform != source_platform(target):
                        raise ArchiveError("博主主页链接与所选平台不匹配，请检查链接或切换平台。")
                feed = values["feed"].strip()
                full = bool(values.get("full"))
                validate_name(name)
                if host(target) in X_HOSTS:
                    x_handle(target)
                    feed, full = "", False
                elif host(target) in DOUYIN_HOSTS:
                    from douyin_archive import resolve_profile
                    target, _ = resolve_profile(target)
                    feed, full = "", False
                elif feed:
                    web_url(feed)
                if current:
                    updated = {**current, "feed": feed, "trust_summary": full, "last_error": ""}
                    if feed != current.get("feed", "") or full != current.get("trust_summary", False):
                        updated.pop("checked", None)
                        updated.pop("cutoff", None)
                    sources = [updated if item is current else item for item in self._config["sources"]]
                else:
                    sources = self._config["sources"]
                    if any(name.casefold() == item["name"].casefold() for item in sources):
                        raise ArchiveError("该文件夹名已用于另一个来源。")
                    if any(canonical(target) == canonical(item.get("douyin_profile") or item["url"]) for item in sources):
                        raise ArchiveError("该网址已经添加。")
                    root = archive.local_directory(values.get("root", str(ROOT)))
                    folder = source_folder(root, name)
                    raw = self._raw()
                    if raw and (folder.is_relative_to(raw) or raw.is_relative_to(folder)):
                        raise ArchiveError("知识库 Raw 与笔记目录不能重叠。")
                    removed_folders = self._config.get("removed_folders", {})
                    previous = hashlib.sha256(canonical(target).encode("utf-8")).hexdigest()
                    if (folder.exists() and any(folder.iterdir())
                            and removed_folders.get(name.casefold()) != previous):
                        raise ArchiveError("同名文件夹已有内容。请换一个名称。")
                    source_folder(root, name, create=True)
                    updated = {"name": name, "url": target, "root": str(root), "feed": feed, "trust_summary": full,
                               "since": month_ago(datetime.now(LOCAL)).isoformat()}
                    sources = [*sources, updated]
                config = {**self._config, "sources": sources}
                if not current and name.casefold() in config.get("removed_folders", {}):
                    config["removed_folders"] = {key: value for key, value in config["removed_folders"].items()
                                                 if key != name.casefold()}
                archive.save_config(config)
                self._config = config
                self._revision += 1
                self._start([updated.copy()])
            return {"name": name}
        except (ArchiveError, OSError) as exc:
            return self._error(exc)

    def delete_source(self, name):
        try:
            with self._lock:
                if self._busy:
                    raise ArchiveError("更新进行中")
                source = self._find(name)
                sources = [item for item in self._config["sources"] if item is not source]
                removed = {**self._config.get("removed_folders", {})}
                # Keep only a digest so this URL can reclaim its saved-notes folder if added again.
                removed[name.casefold()] = hashlib.sha256(canonical(source["url"]).encode("utf-8")).hexdigest()
                config = {**self._config, "sources": sources, "removed_folders": removed}
                archive.save_config(config)
                self._config = config
                self._revision += 1
                return self.state()
        except (ArchiveError, OSError) as exc:
            return self._error(exc)

    def update(self):
        with self._lock:
            if self._login and self._login.poll() is None:
                return {**self.state(), "error": self._error(ArchiveError("请先关闭抖音登录窗口，再获取更新。"))["error"]}
            if not self._busy and self._config["sources"]:
                self._start([source.copy() for source in self._config["sources"]])
            return self.state()

    def _start(self, sources):
        self._busy = True
        self._last_update = None
        speech = transcription.Settings.from_config(self._preferences)

        def emit(message):
            with self._lock:
                self._activity.append(message)

        def worker():
            total, issues = 0, 0
            try:
                for item in sources:
                    item["last_error"] = ""
                    emit(f"\n{datetime.now(LOCAL):%H:%M:%S}  {item['name']}")
                    try:
                        saved, failed, coverage = archive.sync(item, emit, transcription=speech)
                        total += saved
                        issues += int(bool(failed or coverage))
                        item["status"] = "部分归档" if failed else ("历史待确认" if coverage else f"{saved} 篇新增")
                        emit(item["status"])
                    except ArchiveError as exc:
                        issues += 1
                        item.update(status="读取失败", last_error=str(exc))
                        emit(str(exc))
                    except Exception as exc:
                        issues += 1
                        item.update(status="读取失败", last_error=f"读取失败（{type(exc).__name__}），请核对订阅源或本地目录。")
                        emit(item["last_error"])
                    with self._lock:
                        self._find(item["name"]).update(item)
            finally:
                with self._lock:
                    try:
                        archive.save_config(self._config)
                    except OSError as exc:
                        emit(f"保存状态失败 · {exc}")
                        issues += 1
                    self._busy = False
                    self._last_update = {"saved": total, "issues": issues}
                    self._revision += 1

        threading.Thread(target=worker, daemon=True).start()


def application_html():
    css = (UI / "style.css").read_text(encoding="utf-8")
    js = (UI / "library.js").read_text(encoding="utf-8")
    page = (UI / "index.html").read_text(encoding="utf-8")
    css_hash = base64.b64encode(hashlib.sha256(css.encode()).digest()).decode()
    js_hash = base64.b64encode(hashlib.sha256(js.encode()).digest()).decode()
    policy = (f"default-src 'none'; style-src 'sha256-{css_hash}'; script-src 'sha256-{js_hash}'; "
              "img-src data:; base-uri 'none'; form-action 'none'")
    return page.replace("{{POLICY}}", policy).replace("{{STYLE}}", css).replace("{{SCRIPT}}", js)


def main():
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p)
    kernel.CreateMutexW.restype = ctypes.c_void_p
    key = "Local\\YueCunDesktop" + ("Portable" if archive.PORTABLE else "")
    mutex = kernel.CreateMutexW(None, False, key)
    if ctypes.get_last_error() == 183:
        ctypes.windll.user32.MessageBoxW(0, "阅存已经打开。", "阅存", 0)
        return
    try:
        library = Library()
        window = webview.create_window(
            translate(library._language(), "阅存 · 本地订阅知识库"), html=application_html(),
            js_api=library, width=1360, height=850, min_size=(880, 545), background_color="#e6dcef",
        )

        def confirm_close():
            with library._lock:
                busy, language = library._busy, library._language()
            return not busy or ctypes.windll.user32.MessageBoxW(
                0, translate(language, "是否退出？已写入的笔记会保留。"),
                translate(language, "更新进行中"), 4 | 32 | 256
            ) == 6

        window.events.closing += confirm_close
        webview.start(gui="edgechromium", private_mode=False, storage_path=str(archive.CONFIG.parent / "cache"))
    except Exception as exc:
        ctypes.windll.user32.MessageBoxW(0, str(exc), "阅存启动失败", 16)
    finally:
        if mutex:
            kernel.CloseHandle.argtypes = (ctypes.c_void_p,)
            kernel.CloseHandle(mutex)


if __name__ == "__main__":
    main()

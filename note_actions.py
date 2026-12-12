"""Local operations for Markdown and media created by archive_entry."""

import filecmp
import os
import re
import shutil
import tempfile
from pathlib import Path
from urllib.parse import unquote

import archive
from archive import ArchiveError


LINK = re.compile(r"(\]\(<?(?:\./)?)([^>\s)]+)")


def attachments(note):
    owned = re.compile(re.escape(note.stem) + r"--(?:图\d{2,}\.[a-z]+|视频\.mp4)", re.I)
    files = []
    for path in note.parent.iterdir():
        if not owned.fullmatch(path.name) or path.suffix.lower() not in (*archive.IMAGE_TYPES.values(), ".mp4"):
            continue
        if path.is_symlink() or not path.is_file() or path.resolve().parent != note.parent.resolve():
            raise ArchiveError("附件路径异常，操作已取消。")
        files.append(path)
    return files


def raw_filename(value, raw):
    stem = value.strip()
    if stem.lower().endswith(".md"):
        stem = stem[:-3].strip()
    filename = stem + ".md"
    if (not stem or stem.endswith(".") or re.search(archive.INVALID, stem)
            or Path(filename).is_reserved() or len(str(raw / filename).encode("utf-16-le")) >= 520):
        raise ArchiveError("请输入有效的 Windows 文件名，并检查名称长度。")
    return filename


def prepare_copy(note, filename, raw):
    assets = raw / "assets"
    if not raw.is_dir() or raw.resolve() != raw or assets.resolve() != assets:
        raise ArchiveError("请检查知识库 Raw 目录。")
    files = attachments(note)
    names = {p.name for p in files}

    def redirect(match):
        name = unquote(match[2])
        if name in names:
            return match[1] + "assets/" + match[2]
        if name.startswith(note.stem + "--"):
            raise ArchiveError("本地附件缺失，已取消入库。")
        return match[0]

    content = LINK.sub(redirect, note.read_bytes().decode("utf-8")).encode("utf-8")
    pending = []
    for src in [*files, note]:
        dest = raw / filename if src == note else assets / src.name
        if dest.is_symlink() or (dest.exists() and (not dest.is_file() or not (
                dest.read_bytes() == content if src == note else filecmp.cmp(src, dest, shallow=False)))):
            raise ArchiveError("知识库中有同名文件，内容不同，已取消入库。")
        if not dest.exists():
            pending.append((src, dest))
    return pending, content


def publish_copy(note, pending, content, raw):
    # Publish complete files exclusively, Markdown last. A retry reuses identical assets.
    (raw / "assets").mkdir(exist_ok=True)
    for src, dest in pending:
        with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False, suffix=".tmp") as stream:
            tmp = Path(stream.name)
            try:
                if src == note:
                    stream.write(content)
                else:
                    with src.open("rb") as source:
                        shutil.copyfileobj(source, stream)
                stream.close()
                if os.name == "nt":
                    tmp.rename(dest)  # Windows refuses to replace an existing file.
                else:
                    os.link(tmp, dest)
            finally:
                stream.close()
                tmp.unlink(missing_ok=True)
    return not pending


def delete_note(note):
    files = attachments(note)
    # Protect any matching attachment also referenced by another local Markdown file.
    if files:
        for other in note.parent.glob("*.md"):
            if other == note or other.is_symlink():
                continue
            text = unquote(other.read_text(encoding="utf-8", errors="replace")).casefold()
            files = [p for p in files if p.name.casefold() not in text]
    key = re.search(r" \[([0-9a-f]{20})\]$", note.stem)
    folder = Path(tempfile.mkdtemp(dir=note.parent, prefix=".removing-"))
    moved = []
    try:
        for path in [*files, note]:
            staged = folder / path.name
            path.rename(staged)
            moved.append((staged, path))
        if key:
            ignored = archive.dismissal_dir(note.parent)
            ignored.mkdir(parents=True, exist_ok=True)
            (ignored / key[1]).touch()
    except OSError:
        # Leave staged files recoverable if Windows also blocks a rollback.
        for staged, path in reversed(moved):
            staged.rename(path)
        folder.rmdir()
        raise
    for staged, _ in moved:
        staged.unlink()
    folder.rmdir()
    return {}

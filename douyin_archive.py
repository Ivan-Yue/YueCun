"""Read Douyin's browser-visible work list and archive videos with local transcripts."""

import html
import json
import os
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, build_opener

import archive
from archive import ArchiveError, DOUYIN_HOSTS, Entry, archive_entry, archive_stem
from transcription import RATE, Settings, transcribe_remote


POST_LIST = "/aweme/v1/web/aweme/post/"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140.0 Safari/537.36"
REFERER = "https://www.douyin.com/"
PROFILE_PATTERN = re.compile(r"/(?:share/)?user/(MS4wLjABAAAA[A-Za-z0-9_-]+)/?")
VIDEO_NAME = re.compile(r" \[([0-9a-f]{20})\]--视频\.mp4$", re.I)
MODEL_LOCK = threading.Lock()
VIDEO_WORKERS = min(4, max(1, (os.cpu_count() or 4) // 6))


class LoginNeeded(ArchiveError):
    pass


def browser_profile():
    return archive.CONFIG.parent / "douyin-browser"


def resolve_profile(url):
    target = archive.web_url(url)
    if archive.host(target) == "v.douyin.com":
        try:
            request = Request(target, headers={"User-Agent": UA})
            with build_opener(archive.SafeRedirect()).open(request, timeout=15) as response:
                target = response.geturl()
        except OSError as exc:
            raise ArchiveError("抖音短链暂时无法打开，请检查网络或改用完整博主主页。") from exc
    parts = urlsplit(target)
    match = PROFILE_PATTERN.fullmatch(parts.path)
    if parts.hostname not in DOUYIN_HOSTS or not match:
        raise ArchiveError("请填写抖音博主主页或博主主页分享短链。")
    return f"https://www.douyin.com/user/{match[1]}", match[1]


def signed_in(context):
    return any(cookie["name"] in {"sessionid", "sid_guard"} and cookie["value"]
               for cookie in context.cookies([REFERER]))


def profile_browser(launcher, *, visible):
    return launcher.chromium.launch_persistent_context(
        str(browser_profile()), channel="msedge", headless=not visible, locale="zh-CN", timeout=16000,
    )


def open_login(url=REFERER):
    from playwright.sync_api import Error, sync_playwright

    if url != REFERER:
        try:
            url, _ = resolve_profile(url)
        except ArchiveError:
            url = REFERER
    with sync_playwright() as launcher:
        context = profile_browser(launcher, visible=True)
        page = context.pages[0] if context.pages else context.new_page()
        try:
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=25000)
            except Error:
                pass
            # The user completes sign-in or site verification in the actual browser.
            while not page.is_closed():
                page.wait_for_timeout(500)
        except Error:
            if not page.is_closed():
                raise
        finally:
            context.close()


def scroll_posts(page, known_ids=()):
    point = page.evaluate("""(ids) => {
        const links = document.querySelectorAll("a[href*='/video/'], a[href*='/note/']");
        const matches = [...links].filter(link => ids.includes(new URL(link.href).pathname.split("/").pop()));
        const last = matches.at(-1) || links[links.length - 1];
        if (last) {
            last.scrollIntoView({block: "end"});
            for (let node = last.parentElement; node; node = node.parentElement) {
                if (node.scrollHeight > node.clientHeight + 50 &&
                    /auto|scroll/.test(getComputedStyle(node).overflowY)) {
                    node.scrollTop = node.scrollHeight;
                }
            }
        }
        window.scrollTo(0, document.documentElement.scrollHeight);
        const box = last?.getBoundingClientRect();
        return box && box.width && box.height ? {
            x: Math.max(1, Math.min(innerWidth - 1, box.x + box.width / 2)),
            y: Math.max(1, Math.min(innerHeight - 1, box.y + box.height / 2))
        } : null;
    }""", list(known_ids))
    if point:
        page.mouse.move(point["x"], point["y"])
    page.mouse.wheel(0, 1400)


def timestamp(row):
    try:
        return datetime.fromtimestamp(int(row["create_time"]), timezone.utc)
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        return None


def video_work(record):
    # The works tab also returns photo posts with a placeholder play address.
    video = record.get("video") or {}
    return (not record.get("images") and not record.get("image_post_info")
            and record.get("media_type") not in {43, "43"}
            and record.get("aweme_type") not in {163, "163"} and bool(video))


def collect_videos(profile, sec_uid, cutoff, emit=None):
    from playwright.sync_api import Error, sync_playwright

    pages = {}
    denied = set()
    rows = {}
    with sync_playwright() as launcher:
        try:
            context = profile_browser(launcher, visible=False)
        except Error as exc:
            raise ArchiveError("无法打开抖音浏览器会话。请关闭此前的抖音登录窗口后重试。") from exc
        try:
            page = context.pages[0] if context.pages else context.new_page()

            def receive(response):
                parts = urlsplit(response.url)
                query = parse_qs(parts.query)
                if (parts.hostname not in DOUYIN_HOSTS or parts.path != POST_LIST
                        or query.get("sec_user_id", [None])[0] != sec_uid):
                    return
                cursor = query.get("max_cursor", ["0"])[0]
                if response.status in {401, 403}:
                    denied.add(cursor)
                    return
                if response.status != 200:
                    return
                try:
                    data = response.json()
                except (ValueError, Error):
                    return
                if isinstance(data, dict) and data.get("status_code", 0) == 0 and isinstance(data.get("aweme_list"), list):
                    pages[cursor] = data

            page.on("response", receive)
            try:
                page.goto(profile, wait_until="domcontentloaded", timeout=24000)
            except Error:
                if not pages and not denied:
                    raise ArchiveError("抖音博主主页加载失败或超时。") from None
            page.wait_for_timeout(1100)
            cursor = "0"
            visited = set()
            anchor_ids = []
            coverage = False
            for _ in range(100):
                for attempt in range(17):
                    if cursor in pages:
                        break
                    if cursor != "0":
                        scroll_posts(page, anchor_ids)
                    page.wait_for_timeout(1100)
                data = pages.get(cursor)
                if data is None:
                    if not visited:
                        if cursor in denied or not signed_in(context):
                            raise LoginNeeded("抖音作品列表需要浏览器登录。请点「连接抖音」，扫码后关闭浏览器并重试。")
                        raise ArchiveError("抖音未返回作品列表。请在连接窗口核查访问提示后重试。")
                    coverage = True
                    break
                visited.add(cursor)
                items = data["aweme_list"]
                anchor_ids = [str(item.get("aweme_id") or "") for item in items]
                dates = []
                for item in items:
                    author = item.get("author") or {}
                    if author.get("sec_uid") != sec_uid:
                        continue
                    date = timestamp(item)
                    if date:
                        dates.append(date)
                    if not video_work(item):
                        continue
                    aweme_id = str(item.get("aweme_id") or "")
                    if not aweme_id.isascii() or not aweme_id.isdecimal():
                        continue
                    if date is None:
                        coverage = True
                    elif date >= cutoff:
                        rows[aweme_id] = item
                if emit and dates:
                    fmt = "%m-%d"
                    emit(f"抖音作品第 {len(visited)} 页 · {min(dates).astimezone(archive.LOCAL):{fmt}} 至 "
                         f"{max(dates).astimezone(archive.LOCAL):{fmt}}")
                if not data.get("has_more") or (dates and max(dates) < cutoff):
                    break
                next_cursor = str(data.get("max_cursor") or "")
                if not next_cursor or next_cursor in visited:
                    coverage = True
                    break
                cursor = next_cursor
            else:
                coverage = True
            return list(rows.values()), coverage
        finally:
            context.close()


def media_urls(record, names):
    video = record.get("video") or {}
    candidates = []
    for name in names:
        link = video.get(name) or {}
        candidates.extend(link.get("url_list") or [])
    return list(dict.fromkeys(url for url in candidates if isinstance(url, str) and url.startswith("https://")))


def valid_video(path):
    import av

    try:
        with av.open(str(path)) as media:
            return bool(media.streams.video)
    except (OSError, ValueError, av.error.FFmpegError):
        return False


def download_video(record, path):
    urls = media_urls(record, ("play_addr_h264", "play_addr", "download_addr"))
    for url in urls:
        staged = None
        try:
            request = Request(archive.web_url(url), headers={"User-Agent": UA, "Referer": REFERER})
            with build_opener(archive.SafeRedirect()).open(request, timeout=35) as response:
                kind = response.headers.get_content_type()
                length = response.headers.get("Content-Length")
                if response.status != 200 or (not kind.startswith("video/") and kind != "application/octet-stream"):
                    continue
                with NamedTemporaryFile(dir=path.parent, prefix=".下载-", suffix=".mp4", delete=False) as output:
                    staged = Path(output.name)
                    while chunk := response.read(1024 * 1024):
                        output.write(chunk)
            if (not length or staged.stat().st_size == int(length)) and valid_video(staged):
                staged.replace(path)
                return
        except (OSError, ValueError):
            continue
        finally:
            if staged is not None:
                staged.unlink(missing_ok=True)
    raise ArchiveError("未能下载可播放的抖音视频。")


def clock(seconds):
    ticks = max(0, int(seconds))
    return f"{ticks // 3600:02d}:{ticks // 60 % 60:02d}:{ticks % 60:02d}"


def caption_text(data):
    text = data.decode("utf-8-sig", errors="replace").replace("\r", "")
    if text.lstrip().startswith(("{", "[")):
        try:
            raw = json.loads(text)
        except ValueError:
            return []
        if isinstance(raw, dict):
            raw = raw.get("utterances") or raw.get("subtitles") or raw.get("segments")
        if not isinstance(raw, list):
            return []
        result = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            line = item.get("text") or item.get("content")
            if not isinstance(line, str) or not line.strip():
                continue
            start = item.get("start_time", item.get("start", 0))
            try:
                seconds = float(start) / (1000 if "start_time" in item else 1)
            except (ValueError, TypeError):
                seconds = 0
            result.append((clock(seconds), line.strip()))
        return result
    output = []
    for cue in re.split(r"\n\s*\n", text):
        timing = re.search(r"(?m)^((?:\d{2,}:)?\d{2}:\d{2})[.,]\d+\s+-->[^\n]*\n(.+)", cue, re.S)
        if timing is None:
            continue
        when = timing[1]
        line = html.unescape(re.sub(r"<[^>]*>", "", timing[2])).strip()
        if line:
            output.append((("00:" + when) if when.count(":") == 1 else when, line))
    return output


def original_captions(record):
    video = record.get("video") or {}
    tracks = (video.get("subtitle_infos") or (video.get("cla_info") or {}).get("caption_infos")
              or record.get("subtitle_infos") or [])
    if not isinstance(tracks, list):
        return []
    for track in sorted((item for item in tracks if isinstance(item, dict)),
                        key=lambda item: not str(item.get("language_code", "")).lower().startswith("zh")):
        url = track.get("url") or next(iter(track.get("url_list") or []), "")
        if not isinstance(url, str) or not url.startswith("https://"):
            continue
        try:
            data, _, _ = archive.fetch(url, {"Referer": REFERER}, limit=2 * 1024 * 1024)
            captions = caption_text(data)
            if captions:
                return captions
        except ArchiveError:
            continue
    return []


@lru_cache(maxsize=1)
def speech_model(name="small"):
    from faster_whisper import WhisperModel

    return WhisperModel(name, device="cpu", compute_type="int8",
                        cpu_threads=min(6, max(1, (os.cpu_count() or 4) // VIDEO_WORKERS)),
                        num_workers=VIDEO_WORKERS,
                        download_root=str(archive.CONFIG.parent / "cache" / "speech-models"))


def audio_frames(path):
    import av

    with av.open(str(path)) as media:
        if not media.streams.audio:
            return
        resampler = av.AudioResampler(format="s16", layout="mono", rate=RATE)
        for frame in media.decode(audio=0):
            yield from (part.to_ndarray().ravel() for part in resampler.resample(frame))
        yield from (part.to_ndarray().ravel() for part in resampler.resample(None))


def transcribe(path, settings=None):
    settings = settings or Settings()
    frames = audio_frames(path)
    if settings.mode == "api":
        return [(clock(offset), text) for offset, text in
                transcribe_remote(settings, (part.tobytes() for part in frames)) if text]

    import numpy as np

    audio = list(frames)
    if not audio:
        return []
    waveform = np.concatenate(audio).astype(np.float32) / 32768
    with MODEL_LOCK:
        model = speech_model(settings.local_model)
    segments, _ = model.transcribe(waveform, beam_size=3, vad_filter=True)
    return [(clock(segment.start), segment.text.strip()) for segment in segments if segment.text.strip()]


def video_entry(record, folder, emit, settings=None):
    aweme_id = str(record["aweme_id"])
    description = record.get("desc") or ""
    title = " ".join((record.get("item_title") or description or f"抖音视频 {aweme_id}").split())[:140]
    author = (record.get("author") or {}).get("nickname") or ""
    entry = Entry(f"https://www.douyin.com/video/{aweme_id}", title, timestamp(record), author)
    mp4 = folder / f"{archive_stem(entry, title)}--视频.mp4"
    if not valid_video(mp4):
        emit(f"下载抖音视频 · {title}")
        download_video(record, mp4)
    entry.video_name = mp4.name
    captions = original_captions(record)
    if captions:
        subtitle_heading = "抖音字幕"
    else:
        settings = settings or Settings()
        if settings.mode == "api":
            subtitle_heading = f"口播转写（{settings.api_model}，API 分段起点）"
            emit(f"API 转写口播 · {settings.api_model} · {title}")
        else:
            subtitle_heading = f"口播转写（本机 Whisper {settings.local_model}）"
            emit(f"本机转写口播 · Whisper {settings.local_model} · {title}")
        try:
            captions = transcribe(mp4, settings)
        except ArchiveError as exc:
            raise ArchiveError(f"视频已保存。{exc}") from exc
        except Exception as exc:
            raise ArchiveError("视频已保存。口播转写失败，下次更新会重试。") from exc
    text = "".join(f"<p><strong>{when}</strong> {html.escape(line)}</p>" for when, line in captions)
    if not text:
        text = "<p>未识别到可转写的语音。</p>"
    entry.body = f"<h2>作品文案</h2>{archive.plain_html(description)}<h2>{html.escape(subtitle_heading)}</h2>{text}"
    covers = media_urls(record, ("cover", "origin_cover"))
    if covers:
        try:
            picture, _, mime = archive.fetch(covers[0], {"Referer": REFERER}, limit=6 * 1024 * 1024)
            if picture and mime in archive.IMAGE_TYPES:
                import base64
                cover = base64.b64encode(picture).decode("ascii")
                entry.body = f'<p><img src="data:{mime};base64,{cover}" alt="封面"></p>' + entry.body
        except ArchiveError:
            emit(f"封面暂时无法下载 · {title}")
    return archive_entry(folder, entry, False)


def archive_videos(records, folder, now, emit, settings=None):
    noted = archive.local_notes(folder)
    ignored = archive.dismissed(folder)
    filmed = {matched[1] for video in folder.glob("*.mp4") if (matched := VIDEO_NAME.search(video.name))}
    pending = []
    seen = set()
    for record in sorted((item for item in records if video_work(item) and timestamp(item)), key=timestamp):
        if timestamp(record) > now:
            continue
        url = f"https://www.douyin.com/video/{record['aweme_id']}"
        entry = Entry(url, "", timestamp(record))
        if entry.key in ignored or entry.key in seen or (entry.key in noted and entry.key in filmed):
            continue
        seen.add(entry.key)
        pending.append(record)

    def save(record):
        try:
            note = video_entry(record, folder, emit, settings)
        except (ArchiveError, OSError) as exc:
            emit(f"保存失败 · {record['aweme_id']} · {exc}")
            return False
        emit(f"已保存 · {note.name}")
        return True

    with ThreadPoolExecutor(max_workers=VIDEO_WORKERS) as pool:
        saved = sum(pool.map(save, pending))
    return saved, len(pending) - saved


def sync_douyin(source, folder, now, emit, settings=None):
    profile, uid = resolve_profile(source["url"])
    source["douyin_profile"] = profile
    cutoff = now - timedelta(days=30)
    records, coverage = collect_videos(profile, uid, cutoff, emit)
    if coverage:
        emit("抖音作品列表只获得部分分页，最近 30 天的覆盖范围待确认。")
    saved, failed = archive_videos(records, folder, now, emit, settings)
    if not failed and not coverage:
        source["checked"] = now.isoformat()
    return saved, failed, coverage


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "--login":
    open_login(sys.argv[2] if len(sys.argv) > 2 else REFERER)

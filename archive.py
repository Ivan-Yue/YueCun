import base64
import binascii
import calendar
import hashlib
import html
import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import feedparser
from bs4 import BeautifulSoup
from markdownify import markdownify


PORTABLE = Path(__file__).with_name("portable.flag").is_file()
ROOT = Path.home() / "Documents" / "阅存"
LOCAL = timezone(timedelta(hours=7))
CONFIG = Path(os.environ.get("LOCALAPPDATA", Path.home())) / (
    "YueCun" if PORTABLE else "YueCunDev") / "sources.json"
X_HOSTS = {"x.com", "www.x.com", "twitter.com", "www.twitter.com", "mobile.twitter.com"}
DOUYIN_HOSTS = {"douyin.com", "www.douyin.com", "v.douyin.com", "www.iesdouyin.com", "iesdouyin.com"}
INVALID = r'[<>:"/\\|?*\x00-\x1f]'
MARKER = re.compile(r"<!-- archive: ([0-9a-f]{20}) (\S+) -->")


class ArchiveError(Exception):
    pass


class DownloadError(ArchiveError):
    def __init__(self, domain, status):
        self.status = status
        super().__init__(f"{domain} 返回 HTTP {status}。")


def web_url(url):
    try:
        parts = urlsplit(url)
        if (parts.scheme in {"http", "https"} and parts.hostname
                and parts.username is None and not any(ord(char) <= 32 for char in url)):
            return url
    except ValueError:
        pass
    raise ArchiveError("请输入有效的 HTTP 或 HTTPS 网址。")


def host(url):
    return urlsplit(url).hostname


def x_handle(url):
    handle = urlsplit(url).path.strip("/")
    if not re.fullmatch(r"[A-Za-z0-9_]{1,15}", handle):
        raise ArchiveError("请填写 X 博主主页，例如 https://x.com/example。")
    return handle


def source_url(value):
    url = web_url(value.strip().replace(r"\://", "://", 1))
    if host(url) in X_HOSTS and re.fullmatch(r"/[A-Za-z0-9_]{1,15}/?", urlsplit(url).path):
        return f"https://x.com/{x_handle(url).lower()}"
    return url


def validate_name(name):
    if (not name or len(name) > 64 or re.search(INVALID, name)
            or name.endswith((".", " ")) or Path(name).is_reserved()):
        raise ArchiveError("目录名需为 1–64 个字符，并符合 Windows 文件夹命名规则。")


def local_directory(value):
    value = value.strip().strip('"')
    path = Path(value)
    if (not path.is_absolute() or len(path.drive) != 2 or not path.drive[0].isalpha()
            or any(re.search(INVALID, part) or part.endswith((" ", ".")) or Path(part).is_reserved()
                   for part in path.parts[1:])):
        raise ArchiveError("请输入完整的本地文件夹路径。")
    if not Path(path.anchor).is_dir() or (path.exists() and not path.is_dir()):
        raise ArchiveError("盘符不可用，或路径指向了文件。")
    return path.resolve()


def source_folder(root, name, create=False):
    validate_name(name)
    folder = root / name
    if folder.resolve().parent != root.resolve():
        raise ArchiveError("来源目录指向归档目录之外。")
    if create:
        folder.mkdir(parents=True, exist_ok=True)
    return folder


def atomic_write(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
        pending = Path(output.name)
        try:
            output.write(data)
            output.close()
            pending.replace(path)
        finally:
            pending.unlink(missing_ok=True)


def load_config():
    return json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {"sources": []}


def save_config(config):
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(CONFIG, json.dumps(config, ensure_ascii=False, indent=2).encode("utf-8"))


class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        web_url(newurl)
        if req.has_header("Authorization"):
            raise ArchiveError("认证接口返回了意外的重定向。")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


OPENER = build_opener(SafeRedirect())


def fetch(url, headers=None, limit=12 * 1024 * 1024):
    target = web_url(url)
    request = Request(target, headers={"User-Agent": "Mozilla/5.0 YueCun/1.0", **(headers or {})})
    try:
        with OPENER.open(request, timeout=20) as response:
            data = response.read(limit + 1)
            if len(data) > limit:
                raise ArchiveError("响应超过下载大小限制。")
            return data, response.geturl(), response.headers.get_content_type()
    except HTTPError as exc:
        raise DownloadError(host(target), exc.code) from None
    except (OSError, URLError) as exc:
        raise ArchiveError(f"连接 {host(target)} 失败或超时。") from exc


def month_ago(now):
    year, month = (now.year, now.month - 1) if now.month > 1 else (now.year - 1, 12)
    return now.replace(year=year, month=month, day=min(now.day, calendar.monthrange(year, month)[1]))


def canonical(url):
    parts = urlsplit(url)
    if parts.hostname in X_HOSTS:
        status = re.search(r"/status/(\d+)", parts.path)
        if status:
            return f"https://x.com/i/status/{status[1]}"
        return "https://x.com" + parts.path.rstrip("/").lower()
    if parts.hostname == "mp.weixin.qq.com":
        query = parse_qs(parts.query)
        if all(key in query for key in ("__biz", "mid", "idx")):
            return "https://mp.weixin.qq.com/s?" + urlencode(
                {key: query[key][0] for key in ("__biz", "mid", "idx")}
            )
    if parts.hostname in DOUYIN_HOSTS:
        profile = re.fullmatch(r"/(?:share/)?user/(MS4wLjABAAAA[A-Za-z0-9_-]+)/?", parts.path)
        if profile:
            return f"https://www.douyin.com/user/{profile[1]}"
        post = re.fullmatch(r"/(?:video|note)/(\d+)/?", parts.path)
        if post:
            return f"https://www.douyin.com/video/{post[1]}"
    query = [(key, value) for key, values in parse_qs(parts.query, keep_blank_values=True).items()
             if not key.startswith("utm_") for value in values]
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path.rstrip("/"), urlencode(sorted(query)), ""))


@dataclass
class Entry:
    url: str
    title: str
    date: datetime
    author: str = ""
    body: str = ""
    summary: str = ""
    images: list = field(default_factory=list)
    error: str = ""
    article_id: str = ""
    video_name: str = ""

    @property
    def key(self):
        return hashlib.sha256(canonical(self.url).encode()).hexdigest()[:20]


def read_feed(url, discover=False):
    seen = set()
    entries = []
    skipped = 0
    while url:
        if url in seen or len(seen) >= 30:
            raise ArchiveError("订阅源分页循环或超过 30 页。")
        seen.add(web_url(url))
        data, final_url, content_type = fetch(url)
        parsed = feedparser.parse(
            data, response_headers={"content-location": final_url, "content-type": content_type},
            sanitize_html=False, resolve_relative_uris=False,
        )
        if not parsed.version:
            if discover:
                soup = BeautifulSoup(data, "html.parser")
                link = soup.select_one('link[rel~="alternate"][type="application/rss+xml"],'
                                       'link[rel~="alternate"][type="application/atom+xml"]')
                if link and link.get("href"):
                    url = urljoin(final_url, link["href"])
                    discover = False
                    continue
            raise ArchiveError("未找到有效的 RSS/Atom。请在编辑来源时填写可用的订阅源网址。")
        discover = False
        for item in parsed.entries:
            stamp = item.get("published_parsed") or item.get("created_parsed") or item.get("updated_parsed")
            try:
                link = web_url(urljoin(final_url, item["link"])) if item.get("link") else web_url(item.get("id", ""))
                date = datetime.fromtimestamp(calendar.timegm(stamp), timezone.utc) if stamp else None
            except (ArchiveError, ValueError, OverflowError):
                date = None
            if date is None:
                skipped += 1
                continue
            content = next((part for part in item.get("content", []) if part.get("value")), {})
            body = content.get("value", "")
            if content.get("type") == "text/plain":
                body = plain_html(body)
            summary = item.get("summary", "")
            if item.get("summary_detail", {}).get("type") == "text/plain":
                summary = plain_html(summary)
            media = item.get("media_content", []) + item.get("media_thumbnail", []) + item.get("enclosures", [])
            images = [urljoin(final_url, media_item.get("url") or media_item.get("href"))
                      for media_item in media
                      if (media_item.get("url") or media_item.get("href"))
                      and (media_item in item.get("media_thumbnail", []) or media_item.get("medium") == "image"
                           or media_item.get("type", "").startswith("image/"))]
            entries.append(Entry(link, item.get("title", ""), date, item.get("author", ""), body, summary, images))
        next_link = next((link.href for link in parsed.feed.get("links", [])
                          if link.get("rel") == "next" and link.get("href")), "")
        url = urljoin(final_url, next_link) if next_link else ""
    return entries, skipped


def plain_html(value):
    return "".join("<p>" + html.escape(p).replace("\n", "<br>") + "</p>" for p in value.split("\n\n"))


def fx_article_api(path):
    try:
        data, _, _ = fetch("https://api.fxtwitter.com/2/" + path)
        payload = json.loads(data)
    except DownloadError as exc:
        if exc.status == 429:
            raise ArchiveError("X 文章读取服务暂时限流，请稍后再试。") from None
        raise
    except ValueError:
        raise ArchiveError("X 文章读取服务返回了无法识别的响应。") from None
    if not isinstance(payload, dict) or payload.get("code") != 200:
        raise ArchiveError("X 文章读取服务未返回可用数据。")
    return payload


def read_x_articles(url, cutoff):
    handle = x_handle(url).lower()
    path = f"profile/{handle}/articles"
    params = {"count": 20}
    cursors = set()
    entries = []
    for _ in range(30):
        payload = fx_article_api(path + "?" + urlencode(params))
        rows = payload.get("results")
        if not isinstance(rows, list):
            raise ArchiveError("X 文章列表响应缺少文章记录。")
        if not rows:
            return entries
        dates = []
        for row in rows:
            author, article = row.get("author") or {}, row.get("article") or {}
            article_id = str(row.get("id", ""))
            if not article.get("title") or not article_id.isascii() or not article_id.isdecimal():
                continue
            if (author.get("screen_name") or author.get("username") or "").lower() != handle:
                continue
            try:
                date = parsedate_to_datetime(row["created_at"])
                if date.tzinfo is None:
                    raise ValueError
            except (KeyError, ValueError, TypeError):
                raise ArchiveError("X 文章列表含无法确认发布日期的文章。") from None
            dates.append(date)
            if date >= cutoff:
                entries.append(Entry(f"https://x.com/{handle}/status/{article_id}",
                                     article["title"], date, author.get("name", handle), article_id=article_id))
        cursor = (payload.get("cursor") or {}).get("bottom")
        # Articles are newest-first. Using the newest date of the page also tolerates a pinned post.
        if not cursor or (dates and max(dates) < cutoff):
            return entries
        if cursor in cursors:
            raise ArchiveError("X 文章列表分页重复，暂时无法确认历史覆盖。")
        cursors.add(cursor)
        params["cursor"] = cursor
    raise ArchiveError("X 文章列表超过 30 页，暂时无法确认历史覆盖。")


def article_body(entry):
    from x_article_format import render_article

    row = fx_article_api(f"status/{entry.article_id}").get("status") or {}
    article = row.get("article") or {}
    if str(row.get("id")) != entry.article_id or not (article.get("content") or {}).get("blocks"):
        raise ArchiveError("X 未提供该文章的完整正文。")
    return render_article(article)


def get_entries(source, cutoff):
    url = source["url"]
    feed = source.get("feed", "")
    domain = host(url)
    if domain in X_HOSTS:
        return read_x_articles(url, cutoff), 0, False
    if not feed and domain == "mp.weixin.qq.com":
        raise ArchiveError("请在编辑来源时填写该公众号的单账号 RSS/Atom 订阅地址。")
    entries, skipped = read_feed(feed or url, discover=not feed)
    return entries, skipped, True


IMAGE_TYPES = {
    "image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp",
    "image/gif": ".gif", "image/avif": ".avif", "image/bmp": ".bmp",
    "image/tiff": ".tiff", "image/x-icon": ".ico", "image/vnd.microsoft.icon": ".ico",
}


def entry_content(entry, trust_summary):
    if entry.error:
        raise ArchiveError(entry.error)
    base = entry.url
    if entry.article_id:
        return BeautifulSoup(article_body(entry), "html.parser"), base
    if entry.body or (entry.summary and (trust_summary or host(base) in {"www.douyin.com", "douyin.com"})):
        return BeautifulSoup(entry.body or entry.summary, "html.parser"), base
    try:
        data, base, _ = fetch(entry.url)
    except ArchiveError as exc:
        raise ArchiveError(f"读取原文失败。{exc}") from exc
    soup = BeautifulSoup(data, "html.parser")
    article = soup.select_one("#js_content, article, [itemprop='articleBody']")
    if article is None or not (article.get_text(strip=True) or article.find("img")):
        raise ArchiveError("未提取到原文正文。可改用提供全文的订阅源。")
    return article, base


def source_image(image):
    src = image.get("data-src") or image.get("data-original") or image.get("data-lazy-src") or ""
    if src:
        return src
    candidates = image.get("data-srcset") or image.get("srcset") or ""
    if candidates and not candidates.startswith("data:"):
        options = candidates.split(",")[-1].strip().split()
        if options:
            return options[0]
    return image.get("src", "")


def read_image(src, base):
    if src.startswith("data:"):
        metadata, _, payload = src.removeprefix("data:").partition(",")
        mime, _, encoding = metadata.partition(";")
        try:
            if encoding != "base64" or mime not in IMAGE_TYPES:
                raise ValueError
            data = base64.b64decode(payload, validate=True)
        except (ValueError, binascii.Error):
            raise ArchiveError("正文含有无法保存的内嵌图片。") from None
        return data, IMAGE_TYPES[mime]
    url = web_url(urljoin(base, src))
    referer = urlunsplit(urlsplit(base)._replace(query="", fragment=""))
    data, _, mime = fetch(url, {"Referer": referer}, limit=30 * 1024 * 1024)
    extension = IMAGE_TYPES.get(mime)
    if not extension or not data:
        raise ArchiveError(f"{host(url)} 未返回可保存的图片。")
    return data, extension


def archive_stem(entry, title):
    clean_title = re.sub(INVALID, "_", title)[:45].rstrip(" .") or "无标题"
    date = entry.date.astimezone(LOCAL)
    return f"{date:%Y-%m-%d_%H%M%S} {clean_title} [{entry.key}]"


def archive_entry(folder, entry, trust_summary):
    body, base = entry_content(entry, trust_summary)
    tags = BeautifulSoup("", "html.parser")
    for tag in body.select("script, style, iframe, noscript, object, embed, form, button, nav"):
        tag.decompose()
    title = " ".join((entry.title or body.get_text(" ", strip=True)[:65] or "无标题").split())
    date = entry.date.astimezone(LOCAL)
    stem = archive_stem(entry, title)
    note = folder / (stem + ".md")
    seen_images = {}
    for item in body.select("a[href]"):
        try:
            item["href"] = web_url(urljoin(base, item["href"]))
        except ArchiveError:
            del item["href"]
    existing = {urljoin(base, source_image(image)) for image in body.find_all("img")}
    for image_url in dict.fromkeys(entry.images):
        if image_url not in existing:
            body.append(tags.new_tag("img", src=image_url))
    for video in body.select("video[poster]"):
        poster = video["poster"]
        if urljoin(base, poster) not in existing:
            video.insert_before(tags.new_tag("img", src=poster))
    with tempfile.TemporaryDirectory(prefix=".下载-", dir=folder) as temp:
        for image in body.find_all("img"):
            src = source_image(image)
            if not src:
                image.decompose()
                continue
            url = urljoin(base, src)
            if url not in seen_images:
                data, extension = read_image(src, base)
                filename = f"{stem}--图{len(seen_images) + 1:02d}{extension}"
                (Path(temp) / filename).write_bytes(data)
                seen_images[url] = filename
            image["src"] = "./" + quote(seen_images[url])
            image["alt"] = " ".join((image.get("alt") or "配图").split())
        text = markdownify(str(body), heading_style="ATX", bullets="-", wrap=False).strip()
        if not text:
            raise ArchiveError("正文与图片均为空。")
        heading = markdownify(html.escape(title), heading_style="ATX").strip()
        author = markdownify(html.escape(" ".join(entry.author.split()))).strip()
        metadata = f"发布日期：{date:%Y-%m-%d %H:%M:%S %z}\n\n"
        if author:
            metadata += f"作者：{author}\n\n"
        if entry.video_name:
            metadata += f"[本地视频](./{quote(entry.video_name)})\n\n"
        original = quote(entry.url, safe=":/?#[]@!$&'()*+,;=%~-._")
        text = (f"<!-- archive: {entry.key} {entry.date.isoformat()} -->\n"
                f"# {heading}\n\n{metadata}[查看原文](<{original}>)\n\n{text}\n")
        staged = Path(temp) / note.name
        staged.write_text(text, encoding="utf-8")
        for filename in seen_images.values():
            (Path(temp) / filename).replace(folder / filename)
        staged.replace(note)
    return note


def dismissal_dir(folder):
    digest = hashlib.sha256(str(folder.resolve()).casefold().encode()).hexdigest()
    return CONFIG.parent / "dismissed" / digest


def dismissed(folder):
    return {path.name for path in dismissal_dir(folder).glob("*")}


def local_notes(folder):
    result = {}
    for path in folder.glob("*.md"):
        with path.open(encoding="utf-8", errors="replace") as note:
            match = MARKER.fullmatch(note.readline(180).strip())
        if match:
            try:
                date = datetime.fromisoformat(match[2])
            except ValueError:
                continue
            if date.tzinfo:
                result[match[1]] = date
    return result


def sync(source, emit, root=ROOT, now=None, transcription=None):
    folder = source_folder(Path(source.get("root", root)), source["name"], create=True)
    now = now or datetime.now(LOCAL)
    if host(source["url"]) in DOUYIN_HOSTS:
        from douyin_archive import sync_douyin
        return sync_douyin(source, folder, now, emit, transcription)
    if host(source["url"]) in X_HOSTS and not source.get("x_articles"):
        start = (now - timedelta(days=30)).isoformat()
        source.update(since=start, cutoff=start, checked="", initial_gap=False, x_articles=True)
    since = datetime.fromisoformat(source["since"])
    local = local_notes(folder)
    ignored = dismissed(folder)
    successful = source.get("checked", "")
    cutoff = datetime.fromisoformat(source.get("cutoff", source["since"])) if local else since
    entries, skipped, feed = get_entries(source, cutoff)
    earliest = min((entry.date for entry in entries), default=None)
    initial_gap = feed and (not successful or source.get("initial_gap", False)) and (earliest is None or earliest > since)
    update_gap = feed and bool(successful) and (earliest is None or earliest > datetime.fromisoformat(successful))
    if initial_gap:
        emit("订阅源未能证实首次回填覆盖整月。")
    if update_gap:
        emit("订阅源未覆盖至上次检查时间，可能存在历史缺口。")
    if skipped:
        emit(f"跳过 {skipped} 条缺少可用日期或原文链接的记录。")
    saved = failed = 0
    for entry in sorted(entries, key=lambda entry: entry.date):
        if entry.key in ignored or entry.key in local or not cutoff <= entry.date <= now:
            continue
        try:
            note = archive_entry(folder, entry, source.get("trust_summary", False))
        except (ArchiveError, OSError) as exc:
            failed += 1
            emit(f"保存失败 · {entry.title[:45]} · {exc}")
        else:
            saved += 1
            local[entry.key] = entry.date
            emit(f"已保存 · {note.name}")
    if not (failed or skipped):
        source["cutoff"] = max(since, min(max(local.values(), default=since), now) - timedelta(days=7)).isoformat()
        source["checked"] = now.isoformat()
        source["initial_gap"] = initial_gap
    return saved, failed + skipped, initial_gap or update_gap

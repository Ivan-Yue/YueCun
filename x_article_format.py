"""Convert the structured body returned by FxEmbed into HTML for the archive."""

from html import escape
from urllib.parse import urlsplit


BLOCKS = {
    "header-one": "h2", "header-two": "h3", "header-three": "h4",
    "header-four": "h5", "header-five": "h6", "blockquote": "blockquote",
}
STYLES = {"BOLD": "strong", "ITALIC": "em", "UNDERLINE": "u",
          "STRIKETHROUGH": "s", "CODE": "code"}
LISTS = {"ordered-list-item": "ol", "unordered-list-item": "ul"}


def public_url(url):
    try:
        parts = urlsplit(url)
        if parts.scheme in {"http", "https"} and parts.hostname and parts.username is None:
            return escape(url, quote=True)
    except ValueError:
        pass
    return ""


def image_tag(url, alt=""):
    src = public_url(url)
    if not src:
        return ""
    return f'<img src="{src}" alt="{escape(alt, quote=True)}">'


def media_image(media):
    info = media.get("media_info") or {}
    return image_tag(info.get("original_img_url") or info.get("preview_image_url") or "",
                     info.get("alt_text") or "")


def format_text(block, entities):
    # Draft.js uses JavaScript string offsets, in UTF-16 code units.
    raw = block.get("text", "").encode("utf-16-le")
    length = len(raw) // 2
    decorations = []
    for item in block.get("inlineStyleRanges", []):
        tag = STYLES.get(item.get("style"))
        if tag:
            decorations.append((item["offset"], item["offset"] + item["length"], f"<{tag}>", f"</{tag}>"))
    for item in block.get("entityRanges", []):
        entity = entities.get(str(item.get("key")), {})
        href = public_url((entity.get("data") or {}).get("url") or "")
        if entity.get("type") == "LINK" and href:
            decorations.append((item["offset"], item["offset"] + item["length"], f'<a href="{href}">', "</a>"))
    bounds = {0, length}
    for start, end, _, _ in decorations:
        bounds.update((max(0, min(start, length)), max(0, min(end, length))))
    boundaries = sorted(bounds)
    rendered = []
    for left, right in zip(boundaries, boundaries[1:]):
        content = escape(raw[left * 2:right * 2].decode("utf-16-le", errors="replace"))
        active = [(opening, closing) for start, end, opening, closing in decorations if start <= left and right <= end]
        for opening, closing in active:
            content = opening + content + closing
        rendered.append(content)
    return "".join(rendered).replace("\n", "<br>")


def embedded_block(block, entities, media):
    snippets = []
    for item in block.get("entityRanges", []):
        entity = entities.get(str(item.get("key")), {})
        kind, data = entity.get("type"), entity.get("data") or {}
        if kind == "DIVIDER":
            snippets.append("<hr>")
        elif kind == "MEDIA":
            for media_item in data.get("mediaItems", []):
                snippets.append(media_image(media.get(str(media_item.get("mediaId")), {})))
        else:
            href = public_url(data.get("url") or "")
            post_id = str(data.get("tweetId") or data.get("tweet_id") or "")
            if not href and post_id.isascii() and post_id.isdecimal():
                href = f"https://x.com/i/status/{post_id}"
            if href:
                snippets.append(f'<p><a href="{href}">{href}</a></p>')
    return "".join(snippets)


def render_article(article):
    content = article["content"]
    entities = {str(item["key"]): item["value"] for item in content.get("entityMap", [])}
    media = {str(item["media_id"]): item for item in article.get("media_entities") or [] if item.get("media_id")}
    cover = media_image(article.get("cover_media") or {})
    output = [f"<p>{cover}</p>"] if cover else []
    active_list = ""
    for block in content["blocks"]:
        kind = block.get("type")
        list_tag = LISTS.get(kind, "")
        if active_list != list_tag:
            if active_list:
                output.append(f"</{active_list}>")
            if list_tag:
                output.append(f"<{list_tag}>")
            active_list = list_tag
        if kind == "atomic":
            output.append(embedded_block(block, entities, media))
        elif kind == "code-block":
            output.append("<pre><code>" + escape(block.get("text", "")) + "</code></pre>")
        else:
            tag = "li" if list_tag else BLOCKS.get(kind, "p")
            output.append(f"<{tag}>{format_text(block, entities)}</{tag}>")
    if active_list:
        output.append(f"</{active_list}>")
    body = "".join(output)
    for image in map(media_image, media.values()):
        if image and image not in body:
            body += f"<p>{image}</p>"
    return body

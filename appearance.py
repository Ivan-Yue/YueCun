"""Interface strings and disk usage for the desktop app."""

import os
import re
from pathlib import Path


ENGLISH = {
    "笔记存储路径": "Notes folder",
    "将在此目录下按自定义名称创建子文件夹。": "A subfolder will be created using your custom name.",
    "设置知识库路径": "Set library location",
    "知识库路径": "Library path",
    "可输入知识库根目录或 Raw 目录。缺少 Raw 时会自动创建，保存后继续为笔记命名。": "Enter your library folder or its Raw folder. Raw will be created if needed. Continue to name your notes.",
    "保存并继续": "Save and continue",
    "请输入完整的本地文件夹路径。": "Enter an absolute local folder path.",
    "盘符不可用，或路径指向了文件。": "The drive is unavailable or the path is a file.",
    "知识库 Raw 与笔记目录不能重叠。": "Raw and a source folder cannot overlap.",
    "全部展开": "Expand all",
    "全部折叠": "Collapse all",
    "订阅平台": "Platform",
    "抖音": "Douyin",
    "其他": "Other",
    "博主主页链接与所选平台不匹配，请检查链接或切换平台。": "Check the profile URL or select the matching platform.",
    "新名称仅用于 Raw 中的副本，自动添加 .md 后缀。": "Only the Raw copy is renamed. The .md extension is added automatically.",
    "入库名称": "New file name",
    "确认": "Confirm",
    "请输入有效的 Windows 文件名，并检查名称长度。": "Enter a valid Windows file name and check its length.",
    "本次入库有重名笔记，请分别命名。": "Choose different file names for these notes.",
    "多选": "Select",
    "已选 {count} 篇": "{count} selected",
    "将删除 {count} 篇笔记": "Delete {count} notes",
    "已入库 {count} 篇": "{count} in Raw",
    "已删除 {count} 篇": "{count} deleted",
    "失败 {count} 篇": "{count} failed",
    "一键入库": "Copy to Raw",
    "删除": "Delete",
    "删除本地笔记": "Delete local note",
    "永久删除": "Delete permanently",
    "将永久删除本地 Markdown 和专属图片、视频。已入库的副本不受影响。":
        "Permanently delete the local Markdown and its exclusive images and videos. Copies in Raw will be kept.",
    "正在删除…": "Deleting…",
    "正在复制到 Raw…": "Copying to Raw…",
    "已删除本地笔记": "Local note deleted",
    "已在知识库 Raw 中": "Already in Raw",
    "已复制到知识库 Raw": "Copied to Raw",
    "操作失败，请检查文件及目录权限。": "Operation failed. Check file and folder permissions.",
    "附件路径异常，操作已取消。": "Invalid attachment path. Operation cancelled.",
    "请检查知识库 Raw 目录。": "Check the Raw folder in your vault.",
    "本地附件缺失，已取消入库。": "Missing attachment. Copy cancelled.",
    "知识库中有同名文件，内容不同，已取消入库。": "A file with this name has different content. Copy cancelled.",
    "阅存": "Note Archive",
    "阅存 · 本地订阅知识库": "Note Archive · Local Library",
    "本地知识库": "Local library",
    "就绪": "Ready",
    "订阅源": "Sources",
    "关闭": "Close",
    "找不到该订阅源。": "The source could not be found.",
    "找不到该笔记。": "The note could not be found.",
    "暂无订阅源": "No sources yet",
    "选择订阅源查看已归档的原文。": "Select a source to see its archived articles.",
    "编辑来源": "Edit source",
    "删除订阅": "Remove source",
    "取消": "Cancel",
    "删除后将停止获取「{name}」的更新。已归档的笔记和图片会保留。":
        "Updates for “{name}” will stop. Archived notes and images will be kept.",
    "打开笔记存放目录": "Open notes folder",
    "设置": "Settings",
    "获取更新": "Fetch updates",
    "本地笔记": "Local notes",
    "更新记录": "Activity",
    "返回阅读": "Back to reading",
    "筛选标题": "Filter by title",
    "Markdown 预览": "Markdown preview",
    "打开 Markdown": "Open Markdown",
    "暂无笔记": "No notes yet",
    "没有匹配的笔记": "No matching notes",
    "选择一篇笔记查看原文。": "Select a note to read the original.",
    "回填进度与结果可在「更新记录」查看。": "See Activity for backfill progress.",
    "添加订阅源后，即可回填近期发布的原文。": "Add a source to archive its recent articles.",
    "{count} 篇已归档笔记": "{count} archived notes",
    "无法读取此文件。": "This file could not be read.",
    "打开失败": "Could not open",
    "填写第一个订阅源": "Add your first source",
    "添加网址": "Add source",
    "自定义名称（用作文件夹名）": "Custom name (also used as the folder name)",
    "博主主页链接": "Creator profile URL",
    "博主主页或 RSS / Atom 地址": "Profile URL or RSS / Atom URL",
    "其他平台的 RSS / Atom 地址（公众号需要填写）": "RSS / Atom URL (required for WeChat)",
    "订阅源的 description 字段提供全文": "The feed description contains the full text",
    "X 自动归档 Articles。抖音支持博主主页短链，下载视频并生成口播笔记。":
        "X archives Articles. Douyin profile links download videos and create transcripts.",
    "抖音视频与口播": "Douyin videos and transcripts",
    "连接抖音": "Connect Douyin",
    "抖音要求登录时，请在专用浏览器中完成扫码或验证。完成后关闭窗口，再点击获取更新。":
        "If Douyin requires sign-in or verification, complete it in the dedicated browser. Close that window before fetching updates.",
    "抖音登录窗口已打开。": "The Douyin login window is open.",
    "请先关闭抖音登录窗口，再获取更新。": "Close the Douyin login window before fetching updates.",
    "找不到该笔记关联的本地视频。": "The video linked to this note could not be found.",
    "该文件夹名已用于另一个来源。": "Another source already uses this folder name.",
    "该网址已经添加。": "This URL is already in the library.",
    "同名文件夹已有内容。请换一个名称。": "That folder already contains files. Choose another name.",
    "无法保存": "Could not save",
    "保存并获取": "Save and fetch",
    "添加并回填": "Add and backfill",
    "外观与语言": "Appearance & language",
    "界面语言": "Display language",
    "界面皮肤": "Theme",
    "转写模型": "Transcription",
    "转写方式": "Transcription mode",
    "本机 Whisper": "Local Whisper",
    "兼容 OpenAI 的转写 API": "OpenAI-compatible transcription API",
    "本机模型": "Local model",
    "在电脑上识别口播，无 API 费用。首次使用新模型时下载权重。":
        "Transcribe on this computer without API charges. Model weights download on first use.",
    "API 基础地址": "API base URL",
    "转写模型 ID": "Transcription model ID",
    "已保存密钥。同一地址留空即可沿用，切换地址请填写新密钥。":
        "A key is saved. Leave blank to keep it for the same URL, or enter a new key when switching URLs.",
    "密钥由当前 Windows 账户加密保存。": "The key is encrypted for the current Windows account.",
    "缺少原字幕时，音频会发送到所填服务商，可能产生费用。请填写支持语音转写的模型。":
        "When source captions are unavailable, the audio is sent to your provider and may incur charges. Use a speech-to-text model.",
    "清除已保存的 API Key": "Clear saved API key",
    "请选择支持的本机 Whisper 模型。": "Choose a supported local Whisper model.",
    "API 基础地址须为 HTTPS，或为本机 HTTP 地址。": "Enter an HTTPS API URL or a loopback HTTP address.",
    "请输入服务商提供的有效转写模型 ID。": "Enter a valid transcription model ID from your provider.",
    "API Key 格式无效。": "The API key format is invalid.",
    "请填写此转写服务的 API Key。": "Enter the API key for this transcription endpoint.",
    "无法读取或保存当前 Windows 账户的 API 密钥。": "The API key could not be decrypted or saved for this Windows account.",
    "转写 API 返回了重定向，请核对设置中的基础地址。": "The transcription API redirected unexpectedly. Check its base URL.",
    "转写 API 连接失败或超时。": "The transcription API connection failed or timed out.",
    "转写 API 未返回有效的 JSON 文本。": "The transcription API did not return a valid JSON transcript.",
    "暖雾": "Warm pearl",
    "浅蓝": "Cool mist",
    "夜间": "Night",
    "平台连接": "Connections",
    "关于阅存": "About Note Archive",
    "存储": "Storage",
    "应用与运行环境": "Application and runtime",
    "配置与本地数据": "Settings and local data",
    "缓存与临时下载": "Cache and temporary downloads",
    "归档笔记与图片": "Archived notes and images",
    "合计": "Total",
    "正在统计…": "Calculating…",
    "刷新": "Refresh",
    "保存设置": "Save settings",
    "统计未能覆盖部分不可访问的目录或文件。": "Some folders or files were inaccessible and could not be counted.",
    "显示文件大小合计。归档内容单独统计，不计入缓存。":
        "Totals use file sizes. The archive is counted separately from the cache.",
    "正在检查 {count} 个来源…": "Checking {count} sources…",
    "{count} 篇新增": "{count} new",
    "{count} 条未归档": "{count} not archived",
    "历史覆盖待确认": "History coverage unverified",
    "部分归档": "Partial",
    "历史待确认": "Check history",
    "已回填": "Archived",
    "待回填": "Pending",
    "读取失败": "Failed",
    "读取失败（{error}），请核对订阅源或本地目录。":
        "Read failed ({error}). Check the feed or local folder.",
    "获取完成 · 新增 {count} 篇": "Update complete · {count} new",
    "{count} 个来源需查看更新记录": "Check Activity for {count} sources",
    "保存状态失败": "Could not save update status",
    "更新进行中": "Update in progress",
    "是否退出？已写入的笔记会保留。": "Quit now? Saved notes will be kept.",
    "请输入有效的 HTTP 或 HTTPS 网址。": "Enter a valid HTTP or HTTPS URL.",
    "请填写 X 博主主页，例如 https://x.com/example。": "Enter an X profile URL, such as https://x.com/example.",
    "目录名需为 1–64 个字符，并符合 Windows 文件夹命名规则。":
        "Use a Windows-compatible folder name of 1–64 characters.",
    "来源目录指向归档目录之外。": "The source folder points outside the archive.",
    "认证接口返回了意外的重定向。": "The authenticated endpoint redirected unexpectedly.",
    "响应超过下载大小限制。": "The response exceeded the download limit.",
    "订阅源分页循环或超过 30 页。": "Feed pagination repeated or exceeded 30 pages.",
    "未找到有效的 RSS/Atom。请在编辑来源时填写可用的订阅源网址。":
        "No valid RSS or Atom feed was found. Enter a working feed URL in Edit source.",
    "X 文章读取服务暂时限流，请稍后再试。": "The X article service is rate-limited. Try again later.",
    "X 文章读取服务返回了无法识别的响应。": "The X article service returned an unrecognized response.",
    "X 文章读取服务未返回可用数据。": "The X article service returned no usable data.",
    "X 文章列表响应缺少文章记录。": "The X article list response is missing its article records.",
    "X 文章列表含无法确认发布日期的文章。": "An item in the X article list has no verifiable publication date.",
    "X 文章列表分页重复，暂时无法确认历史覆盖。":
        "X article pagination repeated. History coverage could not be verified.",
    "X 文章列表超过 30 页，暂时无法确认历史覆盖。":
        "The X article list exceeded 30 pages. History coverage could not be verified.",
    "X 未提供该文章的完整正文。": "X did not provide the complete article body.",
    "请在编辑来源时填写该公众号的单账号 RSS/Atom 订阅地址。":
        "Enter the WeChat account's RSS or Atom feed in Edit source.",
    "请填写抖音博主主页或博主主页分享短链。": "Enter the Douyin creator's profile URL or share link.",
    "抖音作品列表需要浏览器登录。请点「连接抖音」，扫码后关闭浏览器并重试。":
        "Douyin requires sign-in to list posts. Choose Connect Douyin, sign in, then close the browser and try again.",
    "抖音作品列表只获得部分分页，最近 30 天的覆盖范围待确认。":
        "Douyin returned only part of the list. Full coverage of the last 30 days is unverified.",
    "视频已保存。口播转写失败，下次更新会重试。":
        "The video was saved. Transcription failed and will be retried on the next update.",
    "未提取到原文正文。可改用提供全文的订阅源。": "No article body was found. Try a feed that includes the full text.",
    "正文含有无法保存的内嵌图片。": "The article contains an inline image that could not be saved.",
    "正文与图片均为空。": "The article body and images are empty.",
    "订阅源未能证实首次回填覆盖整月。": "The feed could not verify coverage for the first month.",
    "订阅源未覆盖至上次检查时间，可能存在历史缺口。":
        "The feed does not reach the previous check. Some older content may be missing.",
}

DIAGNOSTICS = (
    (r"(\d+) 篇新增", "{0} new"),
    (r"已保存 · (.+)", "Saved · {0}"),
    (r"保存失败 · (.+) · (.+)", "Could not save · {0} · {1}"),
    (r"读取原文失败。(.+)", "Could not read the original. {0}"),
    (r"跳过 (\d+) 条缺少可用日期或原文链接的记录。", "Skipped {0} items with no usable date or original URL."),
    (r"连接 (\S+) 失败或超时。", "The connection to {0} failed or timed out."),
    (r"(\S+) 返回 HTTP (\d+)。", "{0} returned HTTP {1}."),
    (r"(\S+) 未返回可保存的图片。", "{0} returned no usable image."),
)


def translate(language, text, **values):
    translated = ENGLISH.get(text, text) if language == "en" else text
    return translated.format(**values) if values else translated


def diagnostic(language, message):
    if language == "en":
        for pattern, template in DIAGNOSTICS:
            match = re.fullmatch(pattern, message)
            if match:
                return template.format(*(diagnostic(language, value) for value in match.groups()))
    return translate(language, message)


def disk_usage(project, config_dir, folders):
    totals = dict.fromkeys(("app", "data", "cache", "archive"), 0)
    incomplete = False
    project = Path(project)
    config_dir = Path(config_dir)

    def visit(path, category):
        nonlocal incomplete
        try:
            if path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction()):
                return
            stat = path.stat()
            if path.is_dir():
                if path.name in {"__pycache__", "cache", "Cache"} or path.name.startswith(".下载-"):
                    category = "cache"
                with os.scandir(path) as children:
                    for child in children:
                        visit(Path(child.path), category)
            else:
                totals[category] += stat.st_size
        except FileNotFoundError:
            return
        except OSError:
            incomplete = True

    for name in ("app.py", "appearance.py", "archive.py", "douyin_archive.py", "x_article_format.py",
                 "requirements.txt", "README.md", "Start.bat", "transcription.py", "note_actions.py", "ui", ".venv", "__pycache__"):
        visit(project / name, "app")
    visit(config_dir, "data")
    if (project / "portable.flag").is_file():
        visit(project.parent / "runtime", "app")
    for folder in set(folders):
        visit(folder, "archive")
    return totals, incomplete


def filesize(size):
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if size < 1024 or unit == "TiB":
            return f"{int(size):,} {unit}" if unit == "B" else f"{size:,.1f} {unit}"
        size /= 1024

"""Render the real UI with fictional, offline data. Run from the project root."""
from pathlib import Path
import sys
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app

titles = [
    "给一条笔记留下一条回去的路",
    "用一张纸，安排下周的阅读",
    "从七次散步里找到同一个问题",
    "在细节消失以前，把它写下来",
    "旧书页边的三种符号",
    "如何整理一周的观察记录",
]
article = """# 给一条笔记留下一条回去的路

作者：纸上漫游　·　2026-12-10　·　演示笔记

周末清理书桌时，我从一本旧书里抖出一张车票。背面只有一句话，“路边的树，为什么总往同一个方向倾斜？”

这句话在笔记里也有一份。我更喜欢车票上的版本，因为上面还有日期、车次和目的地。

## 我开始多记三件事

- **出处**　这句话是在哪里读到的？
- **缘由**　当时我正在想什么问题？
- **下一步**　下次需要它的时候，会从哪里找起？

## 两分钟的整理

我给那条笔记加上车次，把它放进“沿途的植物”文件夹，又写下一条提醒：下次坐同一班车，记得看看铁路另一侧的树。

> 留一条线索，让下一次阅读从上次停下的地方开始。
"""
sources = []
for platform, name in [("X","纸上漫游"),("X","城市手记"),("抖音","山野观察室"),("抖音","慢速实验室")]:
    sources.append(dict(name=name, platform=platform, status_label="2 篇新增" if not sources else "已更新",
                        is_x=platform=="X", is_douyin=platform=="抖音", error=""))
state = dict(sources=sources, preferences=dict(language="zh", theme="pearl"), platforms=["X","抖音"],
             revision=1, busy=False, activity=["09:15  纸上漫游","2 篇新增","","09:16  城市手记","已更新"])
notes = [dict(title=t,id=str(i),date=f"2026-12-{10-i:02d}") for i,t in enumerate(titles)]
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="msedge")
    page = browser.new_page(viewport=dict(width=1440,height=880))
    page.route("**/*", lambda route: route.abort())
    page.set_content(app.application_html())
    page.evaluate("""async ([state,notes,markup])=>{
        window.pywebview={api:{notes:async()=>notes,note:async()=>({markup})}};
        bind(); selectTab('preview'); await applyState(state);
    }""", [state,notes,app.MarkdownIt().render(article)])
    assert page.locator(".note-card").count()==6
    page.screenshot(path="docs/reading.png")
    page.click("#multi-note")
    for i in [0,2]:
        page.locator(".note-card").nth(i).click()
    assert page.locator(".note-row input:checked").count()==2
    page.click("#remove-note")
    assert page.locator("#remove-dialog").is_visible()
    page.click("#remove-dialog [data-close]")
    page.click("#activity-tab")
    assert not page.is_visible("#source-title")
    page.screenshot(path="docs/activity.png")
    page.click("#back-to-reading")
    page.click("#toggle-groups")
    assert not page.is_visible(".source-row")
    browser.close()

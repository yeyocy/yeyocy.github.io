# -*- coding: utf-8 -*-
"""为 README 生成真实截图：首页 / 咨询对话 / 脱敏上传 / 案件报告。"""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8005"
OUT = Path(r"E:\ai-career\05-legal-agent\docs\screenshots")
OUT.mkdir(parents=True, exist_ok=True)

CASE = ("我在公司干了3年2个月，月薪12000，公司一直没签书面合同，"
        "上周说我严重违纪把我辞退了，没给任何补偿。")


def snap(page, name, full=False):
    p = OUT / name
    page.screenshot(path=str(p), full_page=full)
    print("saved", p, p.stat().st_size // 1024, "KB")


with sync_playwright() as pw:
    # 用本机已装的 Chrome，避免再下载 playwright 浏览器内核
    browser = pw.chromium.launch(channel="chrome")
    ctx = browser.new_context(viewport={"width": 1440, "height": 950},
                              device_scale_factor=2)
    page = ctx.new_page()

    # 1. 作品集首页
    page.goto(BASE + "/", wait_until="networkidle")
    page.wait_for_timeout(1200)
    snap(page, "01-landing.png", full=True)

    # 2. 咨询对话
    page.goto(BASE + "/client", wait_until="networkidle")
    page.wait_for_timeout(600)
    page.fill("#input", "讲点真实的维权案件")
    page.click("#send")
    page.wait_for_selector(".row.ai .bubble", timeout=120000)
    page.wait_for_timeout(1500)
    snap(page, "02-chat-consult.png")

    # 3. 案件分析报告
    page2 = ctx.new_page()
    page2.goto(BASE + "/client", wait_until="networkidle")
    page2.wait_for_timeout(600)
    page2.fill("#input", CASE)
    page2.click("#send")
    try:
        page2.wait_for_selector(".rep", timeout=240000)
        page2.wait_for_timeout(1500)
        snap(page2, "03-case-report.png")
    except Exception as e:  # noqa: BLE001
        print("报告截图失败：", type(e).__name__, e)
        snap(page2, "03-case-report-fallback.png")

    browser.close()
print("done")

"""Take screenshots of the web page with the project's own headless Chromium (.playwright). Needs everything running."""

import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(ROOT / ".playwright"))
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "results" / "screens")
OUT.mkdir(parents=True, exist_ok=True)
URL = "http://127.0.0.1:8501/"
LOGINS = dict(re.findall(r"^\| (S\d+) \| .*? \| (\S+) \|$", (ROOT / "data" / "DEMO_LOGINS.md").read_text(), re.M))


def login(page, student):
    page.goto(URL)
    page.fill("#student-id", student)
    page.fill("#password", LOGINS[student])
    page.click("#login-button")
    page.wait_for_selector("#app:not([hidden])")


def ask(page, text, wait=60000):
    before = page.locator(".msg.bot").count()
    page.fill("#input", text)
    page.press("#input", "Enter")
    page.wait_for_function("n => document.querySelectorAll('.msg.bot:not(.typing)').length > n && !document.querySelector('.typing')",
                           arg=before, timeout=wait)


with sync_playwright() as p:
    browser = p.chromium.launch()
    for name, size in (("desktop", {"width": 1440, "height": 900}), ("mobile", {"width": 390, "height": 844})):
        context = browser.new_context(viewport=size)
        page = context.new_page()
        page.goto(URL)
        page.screenshot(path=OUT / f"{name}-1-login.png")
        login(page, "S1001")
        page.wait_for_timeout(300)
        page.screenshot(path=OUT / f"{name}-2-start.png")
        if name == "desktop":
            ask(page, "What classes do I have tomorrow?")
            ask(page, "How do I connect to the campus WiFi?")
            ask(page, "Which exams am I registered for?")
            page.screenshot(path=OUT / f"{name}-3-chat.png")
            page.set_input_files("#file", str(ROOT / "photos" / "sample.png")) if (ROOT / "photos" / "sample.png").exists() else None
        else:
            ask(page, "what is for lunch today, vegan please")
            page.screenshot(path=OUT / f"{name}-3-chat.png")
            page.click("#menu-button")
            page.wait_for_timeout(300)
            page.screenshot(path=OUT / f"{name}-4-menu.png")
        context.close()
    browser.close()
print("saved to", OUT)

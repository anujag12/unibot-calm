"""Browser checks for voice, photo, safe rendering and separate sessions. Needs everything running."""

import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(ROOT / ".playwright"))
from playwright.sync_api import sync_playwright  # noqa: E402

AUDIO, PHOTO, OUT = sys.argv[1], sys.argv[2], ROOT / "results" / "screens"
URL = "http://127.0.0.1:8501/"
LOGINS = dict(re.findall(r"^\| (S\d+) \| .*? \| (\S+) \|$", (ROOT / "data" / "DEMO_LOGINS.md").read_text(), re.M))


def login(page, student):
    page.goto(URL)
    page.fill("#student-id", student)
    page.fill("#password", LOGINS[student])
    page.click("#login-button")
    page.wait_for_selector("#app:not([hidden])")


def settle(page, count, timeout=120000):
    page.wait_for_function("n => document.querySelectorAll('.msg.bot:not(.typing)').length > n && !document.querySelector('.typing')",
                           arg=count, timeout=timeout)


results = []
with sync_playwright() as p:
    browser = p.chromium.launch(args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
                                      f"--use-file-for-fake-audio-capture={AUDIO}"])
    # voice: the transcript must land in the box, not be sent
    context = browser.new_context(permissions=["microphone"])
    page = context.new_page()
    login(page, "S1001")
    page.click("#mic")
    page.wait_for_timeout(4500)
    page.screenshot(path=OUT / "voice-recording.png")
    page.click("#mic")
    page.wait_for_function("() => document.getElementById('input').value.length > 0", timeout=90000)
    heard = page.input_value("#input")
    results.append(("voice transcript in box, not sent", bool(heard) and page.locator(".msg.user").count() == 0, heard))
    page.screenshot(path=OUT / "voice-transcript.png")

    # photo: thumbnail shown, report flow starts
    page.fill("#input", "")
    page.set_input_files("#file", PHOTO)
    page.screenshot(path=OUT / "photo-attached.png")
    page.press("#input", "Enter")
    settle(page, 0)
    page.screenshot(path=OUT / "photo-sent.png")
    results.append(("photo shown in the bubble", page.locator(".msg.user img").count() == 1, ""))
    results.append(("bot replied about the report", page.locator(".msg.bot").count() >= 1,
                    page.locator(".msg.bot").last.inner_text()[:100]))

    # safe rendering: a hostile reply must stay text
    dialogs = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
    page.route("**/api/chat", lambda route: route.fulfill(json={"replies": [{"text": "<img src=x onerror=alert(1)> <b>bold</b>\nhttps://evil.example/x", "buttons": []}]}))
    page.fill("#input", "test")
    page.press("#input", "Enter")
    page.wait_for_timeout(800)
    last = page.locator(".msg.bot .bubble").last
    results.append(("hostile reply stays plain text", last.locator("img, b").count() == 0 and not dialogs and last.locator("a").count() == 0,
                    last.inner_text()[:60]))
    page.unroute("**/api/chat")

    # logout returns to the login page and drops the session
    page.click("#logout")
    page.wait_for_selector("#login:not([hidden])")
    page.reload()
    results.append(("after logout the page asks for login", page.locator("#login").is_visible(), ""))
    context.close()

    # two separate browsers stay separate
    a, b = browser.new_context().new_page(), browser.new_context().new_page()
    login(a, "S1001"); login(b, "S1002")
    results.append(("two sessions show different students",
                    a.inner_text("#profile-name") != b.inner_text("#profile-name"), f"{a.inner_text('#profile-name')} / {b.inner_text('#profile-name')}"))
    browser.close()

for name, ok, detail in results:
    print("PASS" if ok else "FAIL", name, "|", detail)
sys.exit(0 if all(r[1] for r in results) else 1)

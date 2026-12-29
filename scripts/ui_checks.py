"""Check the web page in a headless browser: layout, keyboard use, phone size, chat history. Needs the services running.
Creates one short chat for the demo student S1010 and deletes it again.
Usage: PLAYWRIGHT_BROWSERS_PATH="$PWD/.playwright" .venv-app/bin/python scripts/ui_checks.py [url]"""

import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8501"
PASSWORD = re.search(r"^\| S1010 \| .*? \| (\S+) \|$", (ROOT / "data" / "DEMO_LOGINS.md").read_text(), re.M)[1]
results = []


def check(name: str, ok) -> None:
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", name, flush=True)


def login(page, password=PASSWORD) -> None:
    page.fill("#login input >> nth=0", "S1010")
    page.fill("input[type=password]", password)
    page.keyboard.press("Enter")


with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1280, "height": 800})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(URL)
    check("login page names no project files", "data/" not in page.inner_text("body"))
    login(page, "wrong")
    page.wait_for_function("() => document.querySelector('#login-error').textContent.trim() !== ''")
    check("a wrong password is marked on the field", page.locator("[aria-invalid=true]").count() > 0)
    login(page)
    page.wait_for_selector("#input", state="visible")
    check("one visible main heading", page.locator("h1:visible").count() == 1)
    for toggle, target in (("#shortcuts-toggle", "#shortcuts"), ("#history-toggle", "#history")):
        closed = not page.is_visible(target)
        page.click(toggle)
        opened = page.get_attribute(toggle, "aria-expanded") == "true"
        page.click(toggle)
        check(f"{target} starts closed, opens and closes", closed and opened and not page.is_visible(target))
    page.fill("#input", "thanks")
    page.keyboard.press("Enter")
    page.wait_for_function("() => document.querySelector('#chat').innerText.includes('welcome')")
    check("a message gets an answer", True)
    page.click("#history-toggle")
    page.wait_for_function("() => document.querySelector('#history').innerText.includes('thanks')")
    check("the chat appears in the history", page.is_visible("#history"))
    page.evaluate("async () => { for (const c of await (await fetch('/api/chats')).json()) if (c.current)"
                  " await fetch('/api/chats/' + c.id, { method: 'DELETE' }); }")

    phone = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    small = phone.new_page()
    small.on("pageerror", lambda e: errors.append(str(e)))
    small.goto(URL)
    login(small)
    small.wait_for_selector("#input", state="visible")
    check("no sideways scrolling on a phone", small.evaluate("() => document.documentElement.scrollWidth <= innerWidth"))
    check("input text is at least 16 px on a phone",
          small.evaluate("() => parseFloat(getComputedStyle(document.querySelector('#input')).fontSize) >= 16"))
    tiny = small.evaluate("() => [...document.querySelectorAll('button')].filter(b => b.offsetParent && b.checkVisibility("
                          "{visibilityProperty: true})).filter(b => b.getBoundingClientRect().height < 44)"
                          ".map(b => b.id || b.textContent.trim())")
    check(f"touch targets are at least 44 px {tiny or ''}", not tiny)
    check(f"no script errors {errors or ''}", not errors)
    browser.close()

print(f"{sum(results)} of {len(results)} passed")
sys.exit(0 if all(results) else 1)

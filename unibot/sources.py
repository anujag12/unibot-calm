"""Turn the file paths that document search cites into the page's web address."""

import re

from .db import ROOT

# The index stores relative paths such as ../data/docs/wifi.txt
PATH = re.compile(r"(?:[^\s\[\]]*/)?data/docs/([a-z_]+)\.txt")


def web_links(text: str) -> str:
    def replace(match):
        page = ROOT / "data" / "docs" / f"{match.group(1)}.txt"
        if not page.exists():
            return match.group(0)
        return page.read_text(encoding="utf-8").splitlines()[1].removeprefix("Web page: ")

    return tidy_sources(PATH.sub(replace, text or ""))


def tidy_sources(text: str) -> str:
    """Keep only the sources that the answer refers to, each once. The small model sometimes lists unrelated pages."""
    body, mark, listed = text.partition("\nSources:\n")
    if not mark:
        return text
    cited, kept = set(re.findall(r"\[(\d+)\]", body)), {}
    for number, address in re.findall(r"^\[(\d+)\] (\S+)", listed, re.M):
        if (number in cited or not cited) and number not in kept and address not in kept.values():
            kept[number] = address
    return body + mark + "\n".join(f"[{n}] {a}" for n, a in kept.items()) if kept else text

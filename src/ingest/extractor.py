from __future__ import annotations

from bs4 import BeautifulSoup

from src.utils import clean_text


def extract_page_content(html: str) -> dict[str, str]:
    """Extract title and main visible text from a Groww MF page.

    This intentionally uses simple, robust extraction (no link-following).
    """
    soup = BeautifulSoup(html, "lxml")

    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()

    title = ""
    if soup.title and soup.title.get_text(strip=True):
        title = soup.title.get_text(" ", strip=True)
    h1 = soup.find("h1")
    if h1 and h1.get_text(strip=True):
        title = h1.get_text(" ", strip=True)

    # Prefer main-like containers when present; fall back to body.
    root = soup.find("main") or soup.find("article") or soup.body or soup

    # Collect text from common content tags in document order.
    parts: list[str] = []
    seen: set[str] = set()
    for el in root.find_all(["h1", "h2", "h3", "h4", "p", "li", "td", "th", "span", "div"], recursive=True):
        text = el.get_text(" ", strip=True)
        if not text:
            continue
        # Skip very short UI fragments except likely labels/values.
        if len(text) < 2:
            continue
        # De-duplicate repeated lines caused by nested tags.
        if text in seen:
            continue
        # Avoid huge nav/footer blobs by ignoring extremely repeated menu-like short items.
        seen.add(text)
        parts.append(text)

    # A second pass to reduce noise from nested duplicates while preserving order.
    deduped: list[str] = []
    prev = ""
    for line in parts:
        if line == prev:
            continue
        # Drop lines that are pure duplicates of a longer line already captured nearby.
        if deduped and line in deduped[-1] and len(line) < 40:
            continue
        deduped.append(line)
        prev = line

    extracted_text = clean_text("\n".join(deduped))
    return {"title": title.strip(), "text": extracted_text}

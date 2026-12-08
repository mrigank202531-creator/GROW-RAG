from __future__ import annotations

import hashlib
import json
import time
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

from src.utils import clean_text, ensure_dir, now_iso, slugify_url, write_json, write_text


DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


class _SimpleHTMLExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._ignore_depth = 0
        self._in_title = False
        self._title_parts: list[str] = []
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs):  # type: ignore[override]
        if tag in {"script", "style", "noscript", "svg"}:
            self._ignore_depth += 1
        if tag == "title":
            self._in_title = True
        if tag in {"br", "p", "li", "tr", "td", "th", "h1", "h2", "h3", "h4", "div", "section"}:
            self._parts.append("\n")

    def handle_endtag(self, tag: str):  # type: ignore[override]
        if tag in {"script", "style", "noscript", "svg"} and self._ignore_depth > 0:
            self._ignore_depth -= 1
        if tag == "title":
            self._in_title = False
        if tag in {"p", "li", "tr", "td", "th", "h1", "h2", "h3", "h4", "div", "section"}:
            self._parts.append("\n")

    def handle_data(self, data: str):  # type: ignore[override]
        if self._ignore_depth > 0:
            return
        text = " ".join(data.split())
        if not text:
            return
        if self._in_title:
            self._title_parts.append(text)
        self._parts.append(text)

    def extract(self, html: str) -> dict[str, str]:
        self.feed(html)
        self.close()
        title = " ".join(self._title_parts).strip()
        text = clean_text("\n".join(self._parts))
        # Try to pick first meaningful line as title fallback
        if not title:
            for line in text.splitlines():
                if len(line) >= 5:
                    title = line[:120]
                    break
        return {"title": title, "text": text}


def extract_page_content(html: str) -> dict[str, str]:
    return _SimpleHTMLExtractor().extract(html)


def load_config(config_path: str | Path = "config/app.json") -> dict[str, Any]:
    path = Path(config_path)
    config = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise ValueError("Invalid config format: expected a JSON object")
    return config


def _validate_allowlist(urls: list[str]) -> list[str]:
    if not urls:
        raise ValueError("sources.allowed_urls is empty")
    # Keep only exact configured URLs and preserve order while removing duplicates.
    seen: set[str] = set()
    cleaned: list[str] = []
    for url in urls:
        if not isinstance(url, str) or not url.startswith("https://groww.in/"):
            raise ValueError(f"Invalid or non-allowlisted URL in config: {url}")
        if url not in seen:
            seen.add(url)
            cleaned.append(url)
    return cleaned


def fetch_url(url: str, timeout: int = 20, retries: int = 2) -> tuple[str, int]:
    """Fetch a single allowlisted URL. No link following/crawling."""
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = Request(url, headers=DEFAULT_HEADERS)
            with urlopen(req, timeout=timeout) as resp:  # nosec - URL is allowlisted config input
                html = resp.read().decode("utf-8", errors="ignore")
                status = getattr(resp, "status", 200)
                return html, int(status)
        except Exception as exc:  # noqa: BLE001 - simple demo scraper
            last_exc = exc
            if attempt < retries:
                time.sleep(1 + attempt)
    assert last_exc is not None
    raise last_exc


def scrape_allowed_pages(config_path: str | Path = "config/app.json") -> list[dict[str, Any]]:
    config = load_config(config_path)
    allowed_urls = _validate_allowlist(config.get("sources", {}).get("allowed_urls", []))

    paths = config.get("paths", {})
    raw_dir = Path(paths.get("raw_dir", "data/raw"))
    raw_pages_dir = Path(paths.get("raw_pages_dir", raw_dir / "pages"))
    metadata_file = Path(paths.get("raw_metadata_file", raw_dir / "metadata.json"))
    ensure_dir(raw_pages_dir)

    records: list[dict[str, Any]] = []
    for url in allowed_urls:
        slug = slugify_url(url)
        html_path = raw_pages_dir / f"{slug}.html"
        text_path = raw_pages_dir / f"{slug}.txt"

        try:
            html, status_code = fetch_url(url)
            extracted = extract_page_content(html)
            title = extracted["title"] or slug.replace("-", " ").title()
            text = extracted["text"]

            write_text(html_path, html)
            write_text(text_path, text)

            record = {
                "source_url": url,
                "page_title": title,
                "fetched_at": now_iso(),
                "http_status": status_code,
                "content_path": str(html_path.as_posix()),
                "text_path": str(text_path.as_posix()),
                "content_hash": hashlib.sha256(html.encode("utf-8")).hexdigest(),
                "char_count": len(text),
            }
        except Exception as exc:  # noqa: BLE001 - capture per-page failure in metadata
            record = {
                "source_url": url,
                "page_title": None,
                "fetched_at": now_iso(),
                "http_status": None,
                "content_path": str(html_path.as_posix()),
                "text_path": str(text_path.as_posix()),
                "content_hash": None,
                "char_count": 0,
                "error": str(exc),
            }
        records.append(record)
        print(f"[scrape] {url} -> {record.get('http_status')} ({record.get('char_count', 0)} chars)")

    write_json(metadata_file, records)
    print(f"[scrape] Wrote metadata: {metadata_file} ({len(records)} records)")
    return records


if __name__ == "__main__":
    scrape_allowed_pages()

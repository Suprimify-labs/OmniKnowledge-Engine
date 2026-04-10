from __future__ import annotations

import mimetypes
import re
from dataclasses import dataclass
from pathlib import Path

from bs4 import BeautifulSoup
from pypdf import PdfReader


@dataclass
class ProcessedDocument:
    title: str | None
    text: str
    content_type: str | None


def _guess_content_type(path: Path, provided: str | None) -> str | None:
    if provided:
        return provided
    ct, _ = mimetypes.guess_type(str(path))
    return ct


def _normalize_newlines(s: str) -> str:
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


class DocumentProcessor:
    def process_path(self, path: str, content_type: str | None = None) -> ProcessedDocument:
        p = Path(path)
        ct = _guess_content_type(p, content_type)
        suffix = p.suffix.lower()

        if suffix == ".pdf" or (ct and "pdf" in ct):
            reader = PdfReader(str(p))
            pages = []
            for page in reader.pages:
                pages.append(page.extract_text() or "")
            text = "\n\n".join(pages)
            title = p.stem
            return ProcessedDocument(title=title, text=_normalize_newlines(text), content_type=ct or "application/pdf")

        raw = p.read_bytes()
        # HTML
        if suffix in {".html", ".htm"} or (ct and "html" in ct):
            soup = BeautifulSoup(raw, "lxml")
            title = (soup.title.string.strip() if soup.title and soup.title.string else p.stem)
            for tag in soup(["script", "style", "noscript"]):
                tag.extract()
            text = soup.get_text("\n")
            return ProcessedDocument(title=title, text=_normalize_newlines(text), content_type=ct or "text/html")

        # Markdown / code / text
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("latin-1", errors="replace")

        title = p.stem
        return ProcessedDocument(title=title, text=_normalize_newlines(text), content_type=ct)


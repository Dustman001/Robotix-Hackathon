"""PDF text per page, figure-caption detection and page rendering (pypdfium2).

pypdfium2 returns soft hyphens as ``\\x02`` and line breaks as ``\\r\\n`` (verified on paper 01,
2026-12-07: ``ge\\x02\\r\\nnetic``). Page text is normalised once here so that quotes are verified
against the same text the model was shown.

Everything here is blocking: call it through ``asyncio.to_thread``. PDFium is not thread-safe, even
across separate documents (pypdfium2 docs; concurrent figure renders crashed natively with
0xc000001d on 2026-12-07), so every PDFium call holds ``_PDFIUM_LOCK``. PNG encoding, which needs
no PDFium, runs outside it.
"""

from __future__ import annotations

import io
import re
import threading
from dataclasses import dataclass
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image

LOW_TEXT_CHARS = 200

_PDFIUM_LOCK = threading.Lock()

_SOFT_HYPHEN_BREAK = re.compile(r"[\x02­][ \t]*\n[ \t]*")
_CAPTION_RE = re.compile(
    r"^[ \t]*(?:Extended Data\s+)?(?:Figure|FIGURE|Fig\.?|FIG\.?)\s*(\d+[A-Za-z]?)\b",
    re.MULTILINE,
)


class PdfError(Exception):
    """The PDF could not be opened or read."""


@dataclass
class PdfPages:
    path: Path
    pages: list[str]  # index 0 = PDF page 1

    def page(self, number: int) -> str | None:
        if 1 <= number <= len(self.pages):
            return self.pages[number - 1]
        return None


def normalise_page_text(raw: str) -> str:
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    text = _SOFT_HYPHEN_BREAK.sub("", text)
    text = text.replace("\x02", "").replace("­", "")
    return "\n".join(line.rstrip() for line in text.split("\n"))


def extract_pages(path: Path) -> PdfPages:
    with _PDFIUM_LOCK:
        return _extract_pages(path)


def _extract_pages(path: Path) -> PdfPages:
    try:
        doc = pdfium.PdfDocument(path)
    except (pdfium.PdfiumError, OSError) as err:
        raise PdfError(f"could not open {path.name}: {err}") from err
    pages: list[str] = []
    try:
        for index in range(len(doc)):
            page = doc[index]
            try:
                textpage = page.get_textpage()
                try:
                    pages.append(normalise_page_text(textpage.get_text_bounded()))
                finally:
                    textpage.close()
            finally:
                page.close()
    except pdfium.PdfiumError as err:
        raise PdfError(f"could not read {path.name}: {err}") from err
    finally:
        doc.close()
    return PdfPages(path=path, pages=pages)


def figure_pages(pages: list[str]) -> list[tuple[int, list[str]]]:
    """``(page number, figure labels)`` for every page carrying a figure caption line."""
    found: list[tuple[int, list[str]]] = []
    for number, text in enumerate(pages, start=1):
        labels: list[str] = []
        for match in _CAPTION_RE.finditer(text):
            line_start = text.rfind("\n", 0, match.start()) + 1
            prefix = text[line_start : match.start()].strip()
            label = f"{'Extended Data ' if 'Extended' in match.group(0) else ''}Figure {match.group(1)}"
            if not prefix and label not in labels:
                labels.append(label)
        if labels:
            found.append((number, labels))
    return found


def render_page_png(path: Path, page_number: int, dpi: int) -> bytes:
    with _PDFIUM_LOCK:
        image = _render_page(path, page_number, dpi)
    buffer = io.BytesIO()
    try:
        image.save(buffer, format="PNG")
    except (OSError, ValueError) as err:  # CR-4: a bad page degrades that figure only
        raise PdfError(f"could not encode page {page_number} of {path.name}: {err}") from err
    return buffer.getvalue()


def _render_page(path: Path, page_number: int, dpi: int) -> Image.Image:
    try:
        doc = pdfium.PdfDocument(path)
    except (pdfium.PdfiumError, OSError) as err:
        raise PdfError(f"could not open {path.name}: {err}") from err
    try:
        if not 1 <= page_number <= len(doc):
            raise PdfError(f"{path.name} has no page {page_number}")
        page = doc[page_number - 1]
        try:
            bitmap = page.render(scale=dpi / 72)
            try:
                # to_pil() shares the bitmap's buffer; copy before the bitmap is closed.
                image: Image.Image = bitmap.to_pil().copy()
                return image
            finally:
                bitmap.close()
        finally:
            page.close()
    except (pdfium.PdfiumError, ValueError, OSError) as err:
        # CR-4: PdfiumError is a RuntimeError; the figure stage only degrades on PdfError.
        raise PdfError(f"could not render page {page_number} of {path.name}: {err}") from err
    finally:
        doc.close()


def paper_text_for_prompt(pages: list[str], max_chars: int) -> tuple[str, bool]:
    """``<page n="…">`` blocks up to ``max_chars``; returns the text and whether it was truncated."""
    blocks: list[str] = []
    used = 0
    for number, text in enumerate(pages, start=1):
        block = f'<page n="{number}">\n{text}\n</page>'
        if used + len(block) > max_chars:
            return "\n".join(blocks), True
        blocks.append(block)
        used += len(block) + 1
    return "\n".join(blocks), False


def low_text_pages(pages: list[str]) -> list[int]:
    return [n for n, text in enumerate(pages, start=1) if len(text.strip()) < LOW_TEXT_CHARS]

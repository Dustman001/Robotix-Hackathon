from pathlib import Path

import pytest
from pdf_builder import write_pdf

from investigator.pdf_text import (
    PdfError,
    extract_pages,
    figure_pages,
    low_text_pages,
    normalise_page_text,
    paper_text_for_prompt,
    render_page_png,
)


def test_extract_pages_from_built_pdf(tmp_path: Path) -> None:
    pdf = write_pdf(tmp_path / "p.pdf", ["Introduction text here.", "Results: the score was 0.581."])
    pages = extract_pages(pdf)
    assert len(pages.pages) == 2
    assert "Introduction text here." in pages.pages[0]
    assert "the score was 0.581" in (pages.page(2) or "")
    assert pages.page(3) is None and pages.page(0) is None


def test_normalise_joins_soft_hyphen_and_crlf() -> None:
    raw = "the ge\x02\r\nnetic relative risk\r\nremained con­\nstant"
    assert normalise_page_text(raw) == "the genetic relative risk\nremained constant"


def test_figure_pages_detects_captions() -> None:
    pages = [
        "Methods only. As shown in Figure 2, nothing here starts a line.",
        "Figure 1. Incidence by score.\nMore text",
        "Fig. 3 | Survival\nExtended Data Fig. 4 Something",
    ]
    assert figure_pages(pages) == [(2, ["Figure 1"]), (3, ["Figure 3", "Extended Data Figure 4"])]


def test_no_captions_no_figure_pages() -> None:
    assert figure_pages(["Plain text.", "See Figure 1 in the text body."]) == []


def test_render_page_png_returns_png(tmp_path: Path) -> None:
    pdf = write_pdf(tmp_path / "p.pdf", ["Figure 1. A caption"])
    png = render_page_png(pdf, 1, 72)
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    with pytest.raises(PdfError):
        render_page_png(pdf, 2, 72)


def test_render_failure_becomes_pdf_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # CR-4: a page pdfium cannot render raises PdfError (the figure degrades), not PdfiumError
    import pypdfium2 as pdfium

    def broken_render(self: object, **kw: object) -> object:
        raise pdfium.PdfiumError("Failed to render page")

    pdf = write_pdf(tmp_path / "p.pdf", ["Figure 1. A caption"])
    monkeypatch.setattr(pdfium.PdfPage, "render", broken_render)
    with pytest.raises(PdfError, match="could not render page 1"):
        render_page_png(pdf, 1, 72)


def test_png_encode_failure_becomes_pdf_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # CR-25: the encode branch of the CR-4 fix
    from PIL import Image

    def broken_save(self: object, *args: object, **kw: object) -> None:
        raise OSError("encoder error -2")

    pdf = write_pdf(tmp_path / "p.pdf", ["Figure 1. A caption"])
    monkeypatch.setattr(Image.Image, "save", broken_save)
    with pytest.raises(PdfError, match="could not encode page 1"):
        render_page_png(pdf, 1, 72)


def test_corrupt_pdf_raises(tmp_path: Path) -> None:
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"not a pdf at all")
    with pytest.raises(PdfError):
        extract_pages(bad)


def test_prompt_text_truncates_and_flags() -> None:
    text, truncated = paper_text_for_prompt(["a" * 50, "b" * 50], max_chars=1000)
    assert not truncated and '<page n="1">' in text and '<page n="2">' in text
    text, truncated = paper_text_for_prompt(["a" * 50, "b" * 50], max_chars=80)
    assert truncated and '<page n="2">' not in text


def test_low_text_pages() -> None:
    assert low_text_pages(["x" * 300, "short"]) == [2]


async def test_concurrent_renders_and_extracts_are_safe(tmp_path: Path) -> None:
    import asyncio

    pdf = write_pdf(tmp_path / "p.pdf", [f"Figure {i}. Caption {i}" for i in range(1, 7)])
    renders = [asyncio.to_thread(render_page_png, pdf, n, 72) for n in range(1, 7)]
    extracts = [asyncio.to_thread(extract_pages, pdf) for _ in range(6)]
    results = await asyncio.gather(*renders, *extracts)
    assert all(isinstance(r, bytes) and r.startswith(b"\x89PNG") for r in results[:6])
    assert all(len(r.pages) == 6 for r in results[6:])  # type: ignore[union-attr]

"""Locate and verify quotes in a text.

The model's quotes are only trusted if the code can find them in the original text. Matching
is done on a normalised form (Unicode NFKC, unified quotes/dashes, markdown emphasis and link
syntax removed, lower-case, collapsed whitespace) with an index map back to the original
offsets. For highlighting the model's article quotes, a near-exact fallback (≥ 90 % similarity,
anchored on the quote's first words) absorbs small extraction differences. Evidence quotes use
``evidence_span``: an exact match on whole words (a one-word change such as an inserted "not"
stays above 90 % similarity, so the fuzzy path must never verify evidence — CR-1), at least
``MIN_EVIDENCE_WORDS`` long, expanded to the whole source sentence so that a quote cut short of a
negation ("associated with an increase" from "was not associated with an increase") is shown in
its context (CR-18).
"""

from __future__ import annotations

import difflib
import re
import unicodedata

MIN_FUZZY_CHARS = 12
FUZZY_RATIO = 0.90
MAX_ANCHORS = 200
MIN_EVIDENCE_WORDS = 4
MAX_CONTEXT_CHARS = 300
_SENTENCE_END = frozenset(".!?")

_CHAR_MAP = {
    "‘": "'",
    "’": "'",
    "‚": "'",
    "‛": "'",
    "′": "'",
    "“": '"',
    "”": '"',
    "„": '"',
    "‟": '"',
    "″": '"',
    "«": '"',
    "»": '"',
    "‐": "-",
    "‑": "-",
    "‒": "-",
    "–": "-",
    "—": "-",
    "―": "-",
    "−": "-",
}
_DROP_CHARS = frozenset("*_`#>")
_LINK_RE = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")


def _strip_links(text: str) -> tuple[str, list[int]]:
    """Replace ``[t](u)`` with ``t``; return the new text and a map to original offsets."""
    out: list[str] = []
    index: list[int] = []
    pos = 0
    for m in _LINK_RE.finditer(text):
        for i in range(pos, m.start()):
            out.append(text[i])
            index.append(i)
        start = m.start(1)
        for i in range(start, m.end(1)):
            out.append(text[i])
            index.append(i)
        pos = m.end()
    for i in range(pos, len(text)):
        out.append(text[i])
        index.append(i)
    return "".join(out), index


def normalize(text: str) -> tuple[str, list[int]]:
    """Return the normalised text and, for each of its characters, the original offset."""
    stripped, base_index = _strip_links(text)
    out: list[str] = []
    index: list[int] = []
    prev_space = True
    for ch, orig in zip(stripped, base_index, strict=True):
        for c in unicodedata.normalize("NFKC", ch):
            c = _CHAR_MAP.get(c, c)
            if c in _DROP_CHARS:
                continue
            if c.isspace():
                if prev_space:
                    continue
                out.append(" ")
                index.append(orig)
                prev_space = True
                continue
            for lc in c.lower():
                out.append(lc)
                index.append(orig)
            prev_space = False
    if out and out[-1] == " ":
        out.pop()
        index.pop()
    return "".join(out), index


def _to_original(index: list[int], start: int, end: int) -> tuple[int, int]:
    return index[start], index[end - 1] + 1


def _anchor_positions(nq: str, nt: str) -> list[int]:
    words = nq.split(" ")
    anchor = " ".join(words[:3])
    positions: list[int] = []
    pos = nt.find(anchor)
    while pos != -1 and len(positions) < MAX_ANCHORS:
        positions.append(pos)
        pos = nt.find(anchor, pos + 1)
    if not positions and len(words) > 3:
        # The quote may differ in its first words; try its last three words as anchor.
        tail = " ".join(words[-3:])
        pos = nt.find(tail)
        while pos != -1 and len(positions) < MAX_ANCHORS:
            positions.append(max(0, pos + len(tail) - len(nq)))
            pos = nt.find(tail, pos + 1)
    return positions


def _on_word_boundaries(nt: str, start: int, end: int) -> bool:
    before_ok = start == 0 or not nt[start - 1].isalnum() or not nt[start].isalnum()
    after_ok = end == len(nt) or not nt[end].isalnum() or not nt[end - 1].isalnum()
    return before_ok and after_ok


def locate_exact(quote: str, text: str) -> tuple[int, int] | None:
    """Find ``quote`` in ``text`` after normalisation only (no fuzzy matching).

    The match must start and end on word boundaries, so "significant" is not found inside
    "insignificant" (CR-18).
    """
    nq, _ = normalize(quote)
    if not nq:
        return None
    nt, index = normalize(text)
    pos = nt.find(nq)
    while pos != -1:
        if _on_word_boundaries(nt, pos, pos + len(nq)):
            return _to_original(index, pos, pos + len(nq))
        pos = nt.find(nq, pos + 1)
    return None


def _is_sentence_end(text: str, i: int) -> bool:
    if text[i] == "\n":
        return True
    return text[i] in _SENTENCE_END and (i + 1 == len(text) or text[i + 1].isspace())


def sentence_bounds(text: str, start: int, end: int) -> tuple[int, int]:
    """Widen ``[start, end)`` to the sentence(s) containing it, at most ``MAX_CONTEXT_CHARS`` each way.

    A sentence ends at ``.``, ``!`` or ``?`` followed by whitespace, or at a newline.
    """
    lo = start
    floor = max(0, start - MAX_CONTEXT_CHARS)
    while lo > floor and not _is_sentence_end(text, lo - 1):
        lo -= 1
    if lo == floor and lo > 0 and not _is_sentence_end(text, lo - 1):
        # No sentence start within reach: begin at the next word.
        while lo < start and not text[lo].isspace():
            lo += 1
    while lo < start and text[lo].isspace():
        lo += 1

    hi = end
    if not any(_is_sentence_end(text, i) for i in range(max(start, end - 1), end)):
        ceiling = min(len(text), end + MAX_CONTEXT_CHARS)
        while hi < ceiling and not _is_sentence_end(text, hi):
            hi += 1
        if hi < len(text) and text[hi] in _SENTENCE_END:
            hi += 1
        elif hi == ceiling and hi < len(text):
            while hi > end and not text[hi - 1].isspace():
                hi -= 1
    while hi > end and text[hi - 1].isspace():
        hi -= 1
    return lo, hi


def evidence_span(quote: str, text: str) -> tuple[int, int] | None:
    """Return the source span to show for an evidence quote, or ``None`` if it isn't verified.

    Verified means: at least ``MIN_EVIDENCE_WORDS`` words, found exactly (after normalisation) on
    word boundaries. The returned span covers the whole sentence around the match.
    """
    nq, _ = normalize(quote)
    if len(nq.split()) < MIN_EVIDENCE_WORDS:
        return None
    span = locate_exact(quote, text)
    if span is None:
        return None
    return sentence_bounds(text, *span)


def locate(quote: str, text: str) -> tuple[int, int] | None:
    """Find ``quote`` in ``text``; return original ``(start, end)`` offsets or ``None``."""
    nq, _ = normalize(quote)
    if not nq:
        return None
    nt, index = normalize(text)
    if not nt:
        return None
    exact = nt.find(nq)
    if exact != -1:
        return _to_original(index, exact, exact + len(nq))
    if len(nq) < MIN_FUZZY_CHARS:
        return None

    window = int(len(nq) * 1.3) + 1
    best: tuple[float, int, int] | None = None
    for pos in _anchor_positions(nq, nt):
        chunk = nt[pos : pos + window]
        matcher = difflib.SequenceMatcher(None, nq, chunk, autojunk=False)
        ratio = matcher.ratio()
        # ratio() compares against the whole window; also score the best aligned slice.
        blocks = [b for b in matcher.get_matching_blocks() if b.size]
        if not blocks:
            continue
        start = pos + blocks[0].b
        end = pos + blocks[-1].b + blocks[-1].size
        aligned = difflib.SequenceMatcher(None, nq, nt[start:end], autojunk=False).ratio()
        score = max(ratio, aligned)
        if score >= FUZZY_RATIO and (best is None or score > best[0]):
            best = (score, start, end)
    if best is None:
        return None
    return _to_original(index, best[1], best[2])


def verify(quote: str, text: str) -> bool:
    return locate(quote, text) is not None

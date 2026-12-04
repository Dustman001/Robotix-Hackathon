"""Locate and verify quotes in a text.

The model's quotes are only trusted if the code can find them in the original text. Matching
is done on a normalised form (Unicode NFKC, unified quotes/dashes, markdown emphasis and link
syntax removed, lower-case, collapsed whitespace) with an index map back to the original
offsets. For highlighting the model's article quotes, a near-exact fallback (≥ 90 % similarity,
anchored on the quote's first words) absorbs small extraction differences. Evidence quotes use
``locate_exact``: a one-word change such as an inserted "not" stays above 90 % similarity, so the
fuzzy path must never decide whether evidence is verified (CR-1).
"""

from __future__ import annotations

import difflib
import re
import unicodedata

MIN_FUZZY_CHARS = 12
FUZZY_RATIO = 0.90
MAX_ANCHORS = 200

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


def locate_exact(quote: str, text: str) -> tuple[int, int] | None:
    """Find ``quote`` in ``text`` after normalisation only (no fuzzy matching)."""
    nq, _ = normalize(quote)
    if not nq:
        return None
    nt, index = normalize(text)
    exact = nt.find(nq)
    if exact == -1:
        return None
    return _to_original(index, exact, exact + len(nq))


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

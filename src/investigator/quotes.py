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
MIN_UNSPACED_CHARS = 12
MAX_CONTEXT_CHARS = 300
ELLIPSIS = "…"
_SENTENCE_END = frozenset(".!?")
_FULLWIDTH_END = frozenset("。！？")
# Scripts written without spaces between words: Thai, Lao, Myanmar, Khmer, kana, CJK (CR-29).
_UNSPACED_RANGES = (
    (0x0E00, 0x0EFF),  # Thai, Lao
    (0x1000, 0x109F),  # Myanmar
    (0x1780, 0x17FF),  # Khmer
    (0x3040, 0x30FF),  # Hiragana, Katakana
    (0x3400, 0x4DBF),  # CJK Extension A
    (0x4E00, 0x9FFF),  # CJK Unified Ideographs
    (0xF900, 0xFAFF),  # CJK Compatibility Ideographs
)
_UNSPACED_RE = re.compile("[" + "".join(f"{chr(a)}-{chr(b)}" for a, b in _UNSPACED_RANGES) + "]")
# Abbreviations whose full stop does not end a sentence (lower-cased, without the final dot).
_ABBREVIATIONS = frozenset(
    {
        "al",
        "e.g",
        "i.e",
        "vs",
        "fig",
        "figs",
        "dr",
        "drs",
        "mr",
        "mrs",
        "ms",
        "prof",
        "approx",
        "cf",
        "no",
        "vol",
        "ref",
        "refs",
        "eq",
        "eqs",
        "ca",
        "st",
        "jr",
        "sr",
        "inc",
        "ltd",
        "dept",
    }
)
_BLOCK_START_RE = re.compile(r"[ \t]*(?:[#>|*+-]|\d+[.)][ \t])")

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


def _is_word_char(c: str) -> bool:
    # Characters of unspaced scripts have no word boundaries to respect (CR-29).
    return c.isalnum() and not _UNSPACED_RE.match(c)


def _on_word_boundaries(nt: str, start: int, end: int) -> bool:
    before_ok = start == 0 or not _is_word_char(nt[start - 1]) or not _is_word_char(nt[start])
    after_ok = end == len(nt) or not _is_word_char(nt[end]) or not _is_word_char(nt[end - 1])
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


def _is_paragraph_break(text: str, i: int) -> bool:
    """A newline ends a sentence only before a blank line or a markdown block (CR-28).

    A single newline inside a paragraph is a hard wrap (PDF text, wrapped markdown).
    """
    j = i + 1
    while j < len(text) and text[j] in " \t\r":
        j += 1
    if j == len(text) or text[j] == "\n":
        return True
    return _BLOCK_START_RE.match(text, i + 1) is not None


def _word_before(text: str, i: int) -> str:
    j = i
    while j > 0 and (text[j - 1].isalnum() or text[j - 1] == "."):
        j -= 1
    return text[j:i].lower()


def _is_sentence_end(text: str, i: int) -> bool:
    ch = text[i]
    if ch == "\n":
        return _is_paragraph_break(text, i)
    if ch in _FULLWIDTH_END:
        return True
    if ch not in _SENTENCE_END:
        return False
    if i + 1 < len(text) and not text[i + 1].isspace():
        return False  # "0.5", "e.g.x", "U.S."
    if ch == "." and _word_before(text, i) in _ABBREVIATIONS:
        return False  # "et al.", "Fig.", "Dr."
    j = i + 1
    while j < len(text) and text[j].isspace() and text[j] != "\n":
        j += 1
    # A new sentence doesn't start with a lower-case letter ("... et al. in adults").
    return j == len(text) or not text[j].islower()


def sentence_bounds(text: str, start: int, end: int) -> tuple[int, int, bool, bool]:
    """Widen ``[start, end)`` to the sentence(s) containing it, at most ``MAX_CONTEXT_CHARS`` each way.

    A sentence ends at ``.``, ``!`` or ``?`` followed by whitespace (not after a known
    abbreviation, not before a lower-case word), at ``。！？``, or at a paragraph break.
    Returns ``(lo, hi, cut_left, cut_right)``; the flags say the cap stopped the widening before
    the sentence boundary, so the caller can mark the shown text as partial.
    """
    lo = start
    floor = max(0, start - MAX_CONTEXT_CHARS)
    while lo > floor and not _is_sentence_end(text, lo - 1):
        lo -= 1
    cut_left = lo == floor and lo > 0 and not _is_sentence_end(text, lo - 1)
    if cut_left:
        # No sentence start within reach: begin at the next word.
        while lo < start and not text[lo].isspace():
            lo += 1
    while lo < start and text[lo].isspace():
        lo += 1

    hi = end
    cut_right = False
    if not any(_is_sentence_end(text, i) for i in range(max(start, end - 1), end)):
        ceiling = min(len(text), end + MAX_CONTEXT_CHARS)
        while hi < ceiling and not _is_sentence_end(text, hi):
            hi += 1
        if hi < len(text) and (text[hi] in _SENTENCE_END or text[hi] in _FULLWIDTH_END):
            hi += 1
        elif hi == ceiling and hi < len(text):
            cut_right = True
            while hi > end and not text[hi - 1].isspace():
                hi -= 1
    while hi > end and text[hi - 1].isspace():
        hi -= 1
    return lo, hi, cut_left, cut_right


def _long_enough(nq: str) -> bool:
    if len(nq.split()) >= MIN_EVIDENCE_WORDS:
        return True
    # Unspaced scripts (Chinese, Japanese, Thai...) have no words to count: count characters.
    return len(_UNSPACED_RE.findall(nq)) >= MIN_UNSPACED_CHARS


def evidence_span(quote: str, text: str) -> tuple[int, int, bool, bool] | None:
    """Return the source span to show for an evidence quote, or ``None`` if it isn't verified.

    Verified means: at least ``MIN_EVIDENCE_WORDS`` words (or ``MIN_UNSPACED_CHARS`` characters
    of an unspaced script), found exactly (after normalisation) on word boundaries. The returned
    span covers the whole sentence around the match; see ``sentence_bounds`` for the flags.
    """
    nq, _ = normalize(quote)
    if not _long_enough(nq):
        return None
    span = locate_exact(quote, text)
    if span is None:
        return None
    return sentence_bounds(text, *span)


def evidence_display(quote: str, text: str) -> str | None:
    """The text to show for a verified evidence quote: its source sentence, ``…`` where cut."""
    span = evidence_span(quote, text)
    if span is None:
        return None
    lo, hi, cut_left, cut_right = span
    shown = text[lo:hi]
    if cut_left:
        shown = f"{ELLIPSIS} {shown}"
    if cut_right:
        shown = f"{shown} {ELLIPSIS}"
    return shown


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

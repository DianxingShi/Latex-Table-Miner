"""PDF rasterization. Serialize MuPDF access, keep TeX workers independent."""

from __future__ import annotations

import base64
import io
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock

import pymupdf as fitz
from PIL import Image

PDF_LOCK = Lock()

CAPTION = re.compile(
    r"^\s*(?:Table\s+|表\s*)(?:[A-Z]?\d+|[A-Z](?=\.\d)|[IVXLCDM]+)(?:\.\d+)*"
    r"(?:\s*[.:|：]\s*|\s+(?=(?-i:[A-Z\u3400-\u9fff])))",
    re.IGNORECASE,
)


def _words(text):
    normalized = unicodedata.normalize("NFKC", text).lower().replace("-\n", "")
    return set(re.findall(r"\w{2,}", normalized))


def _nearby(page, blocks, anchor, vocabulary):
    """Prefer adjacent table-like blocks over prose, on either side of a caption."""
    cap = fitz.Rect(anchor[:4])
    half = page.rect.width / 2
    left, right = 0, page.rect.width
    if cap.x1 < half + 4:
        right = half
    elif cap.x0 > half - 4:
        left = half
    candidates = []
    for above in (True, False):
        edge = cap.y0 if above else cap.y1
        box = fitz.Rect()
        words = set()
        for block in sorted(blocks, key=lambda b: -b[3] if above else b[1]):
            x0, y0, x1, y1, text = block[:5]
            if not left < (x0 + x1) / 2 < right or not text.strip() and not block[6]:
                continue
            if above and y1 > cap.y0 + 2 or not above and y0 < cap.y1 - 2:
                continue
            gap = edge - y1 if above else y0 - edge
            if gap > (26 if box.is_empty else 15) or CAPTION.match(text):
                break
            if block[6] == 1:
                # An image in a cell may occupy the gap between the row and caption.
                box |= fitz.Rect(block[:4])
                edge = min(edge, y0) if above else max(edge, y1)
                continue
            lines = text.strip().splitlines()
            tokens = _words(text)
            if (
                len(text) > 120
                and len(text) / len(lines) > 32
                and not re.search(r"\d+\.\d+", text)
                and len(tokens & vocabulary)
                < max(4, min(20, len(vocabulary), len(tokens)) * 0.4)
            ):
                break
            box |= fitz.Rect(block[:4])
            words.update(tokens)
            edge = min(edge, y0) if above else max(edge, y1)
        score = len(words & vocabulary)
        if score >= 2 and box.height > 10 and box.width > 48:
            candidates.append((score, box))
    if candidates:
        rect = max(candidates, key=lambda item: item[0])[1]
        return (
            (rect + (-7, -7, 7, 7))
            & page.rect
            & fitz.Rect(left, 0, right, page.rect.height)
        )


def _table_citations(page, clip, seen):
    """Read linked [n] labels from the crop. Ignore years, ranges and ambiguous links."""
    text = None
    for link in page.get_links():
        dest = link.get("nameddest") or ""
        area = link["from"]
        if not dest.startswith("cite.") or not clip.intersects(area):
            continue
        if text is None:
            text = page.get_textpage()
        # hyperref typically places the brackets just outside the link rectangle.
        value = text.extractTextbox(area + (-2, -1, 2, 1))
        numbers = re.findall(r"\[([1-9][0-9]{0,3})\]", value)
        if len(numbers) == 1:
            seen.setdefault(dest[5:], set()).add(int(numbers[0]))


@dataclass
class PaperPDF:
    """One in-memory paper. Rasterize large clips only when TeX actually failed."""

    data: bytes = field(repr=False)
    shots: dict = field(default_factory=dict)
    citations: dict[str, int] = field(default_factory=dict)
    regions: dict[int, tuple[int, tuple]] = field(default_factory=dict)

    def original_crop(self, index: int) -> bytes | None:
        if index not in self.regions:
            return None
        number, bounds = self.regions[index]
        clip = fitz.Rect(bounds)
        scale = min(3, 2400 / clip.width, 3200 / clip.height)
        with PDF_LOCK, fitz.open(stream=self.data, filetype="pdf") as pdf:
            pix = pdf[number].get_pixmap(matrix=fitz.Matrix(scale, scale), clip=clip)
            return pix.tobytes("png")


def scan_pdf(
    data: bytes, cards: list[dict], cancelled=lambda: False, *, read_citations=False
) -> PaperPDF:
    """Match by caption content (not fragile ordinal positions), then verify cell text."""
    remaining = {
        card["index"]: (
            _words(card["caption"][:180]),
            _words(" ".join(cell for row in card["rows"] for cell in row)),
        )
        for card in cards
        if card["caption"]
    }
    result = PaperPDF(data)
    with_graphics = {card["index"] for card in cards if card.get("graphics")}
    seen = {}
    with PDF_LOCK, fitz.open(stream=data, filetype="pdf") as pdf:
        for page in pdf:
            if cancelled() or not remaining or page.number >= 300:
                break
            blocks = [b for b in page.get_text("blocks") if b[6] == 0]
            image_blocks = None
            for anchor in blocks:
                if not CAPTION.match(anchor[4]) or not remaining:
                    continue
                tokens = _words(CAPTION.sub("", anchor[4])[:220])
                scores = [
                    (
                        len(tokens & cap) / max(1, min(len(cap), len(tokens))),
                        len(tokens & cap),
                        i,
                    )
                    for i, (cap, _) in remaining.items()
                ]
                ratio, hits, index = max(scores)
                if ratio < 0.48 or hits < 2:
                    continue
                nearby = blocks
                if index in with_graphics:
                    if image_blocks is None:
                        image_blocks = [
                            (*im["bbox"], "", i, 1)
                            for i, im in enumerate(page.get_image_info())
                        ]
                    nearby = blocks + image_blocks
                clip = _nearby(page, nearby, anchor, remaining[index][1])
                if clip:
                    if read_citations:
                        _table_citations(page, clip, seen)
                    scale = min(380 / clip.width, 212 / clip.height, 2)
                    pix = page.get_pixmap(
                        matrix=fitz.Matrix(scale, scale),
                        clip=clip,
                        colorspace=fitz.csGRAY,
                    )
                    result.regions[index] = page.number, tuple(clip)
                    result.shots[index] = {
                        "page": page.number + 1,
                        "data": base64.b64encode(
                            pix.tobytes("jpeg", jpg_quality=61)
                        ).decode("ascii"),
                    }
                    del remaining[index]
    result.citations = {
        key: next(iter(values)) for key, values in seen.items() if len(values) == 1
    }
    return result


def thumbnails(data: bytes, cards: list[dict], cancelled=lambda: False) -> dict:
    return scan_pdf(data, cards, cancelled).shots


def render_pdf(path: Path) -> bytes:
    with PDF_LOCK, fitz.open(path) as pdf:
        if len(pdf) > 24:
            raise ValueError("More than 24 pages in one table")
        clips = []
        for page in pdf:
            box = fitz.Rect()
            for kind, bounds in page.get_bboxlog():
                if kind != "ignore-text":
                    box |= fitz.Rect(bounds)
            if not box.is_empty:
                clips.append((page.number, (box + (-6, -6, 6, 6)) & page.rect))
        if not clips or any(c.is_empty for _, c in clips):
            raise ValueError("The compiled table has no visible content")
        scale = min(
            3,
            3000 / max(c.width for _, c in clips),
            7200 / sum(c.height for _, c in clips),
        )
        pages = []
        for number, clip in clips:
            pix = pdf[number].get_pixmap(
                matrix=fitz.Matrix(scale, scale), clip=clip, alpha=False
            )
            pages.append(Image.frombytes("RGB", (pix.width, pix.height), pix.samples))
    merged = Image.new(
        "RGB", (max(im.width for im in pages), sum(im.height for im in pages)), "white"
    )
    y = 0
    for page in pages:
        merged.paste(page, (0, y))
        y += page.height
    output = io.BytesIO()
    merged.save(output, "PNG", compress_level=2)
    return output.getvalue()

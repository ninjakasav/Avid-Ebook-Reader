"""The per-book note document: every highlight and note of a book as one Markdown note.

It reads as an ordinary note on the server and can be edited there::

    # Dune · Frank Herbert
    #avid/books

    ## The Desert Planet · p. 42
    > I must not fear. Fear is the mind-killer.

    The litany as a breathing exercise.
    <!-- avid {"u":"7f3c2a","k":"h","c":"yellow","cfi":"epubcfi(…)","p":42,…} -->

    <!-- avid:book {"md5":"2c3e…","id":"urn:isbn:…","v":1} -->

Each entry ends with a marker comment carrying what the text can't show (its uid, colour,
place and times); Markdown renderers hide it. Parsing is forgiving: text edited on the
server comes back as the entry's note, text added by hand without a marker becomes a new
note with no place, and the marker alone keeps an entry whose text was cleared.

This module knows nothing about any note service.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass

from avid.core.annotations import Annotation, sort_key

VERSION = 1
DEFAULT_TAG = "avid/books"
UNPLACED_HEADING = "Notes"

_MARKER = re.compile(r"^\s*<!--\s*avid\s+(\{.*\})\s*-->\s*$")
_BOOK_MARKER = re.compile(r"^\s*<!--\s*avid:book\s+(\{.*\})\s*-->\s*$")
_HEADING = re.compile(r"^##\s+(.*)$")
_TAG_LINE = re.compile(r"^(#[^\s#][^\s]*\s*)+$")


@dataclass(frozen=True)
class BookKey:
    """What ties a note to a book: KOReader's partial MD5 of the file (the same file on
    every device) and the book's identifier, if it has one."""

    md5: str
    identifier: str = ""

    def marker(self) -> str:
        data = {"md5": self.md5, "id": self.identifier, "v": VERSION}
        return f"<!-- avid:book {_json(data)} -->"


@dataclass
class Parsed:
    annotations: list[Annotation]
    key: BookKey | None


def _json(data: dict) -> str:
    # "--" may not appear inside an HTML comment; \u002d reads back as "-".
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return text.replace("--", "-\\u002d")


def _time(t: float) -> float:
    return round(t, 3)


def heading(a: Annotation) -> str:
    if not a.cfi:
        return UNPLACED_HEADING
    parts = [a.chapter.strip()] if a.chapter.strip() else []
    if a.page:
        parts.append(f"p. {a.page}")
    return " · ".join(parts) or "Note"


def render(
    title: str,
    authors: str,
    annotations: list[Annotation],
    key: BookKey | None,
    tag: str = DEFAULT_TAG,
) -> str:
    """The note for a book. Entries come in book order; deleted ones are left out.
    Without a key it is for reading only: no markers, so Avid can't take it back."""
    head = f"# {title} · {authors}" if authors else f"# {title}"
    lines = [head]
    tag = tag.strip().lstrip("#")
    if tag:
        lines.append(f"#{tag}")
    lines.append("")
    for a in sorted((a for a in annotations if not a.deleted), key=sort_key):
        lines.append(f"## {heading(a)}")
        if a.quote.strip():
            lines.extend(f"> {line}".rstrip() for line in a.quote.strip().splitlines())
            lines.append("")
        if a.body.strip():
            lines.extend(a.body.strip().splitlines())
        if key is None:
            if lines[-1]:
                lines.append("")
            continue
        meta = {
            "u": a.uid,
            "k": "h" if a.kind == "highlight" else "n",
            "c": a.color,
            "cfi": a.cfi,
            "ch": a.chapter,
            "p": a.page,
            "f": round(a.fraction, 6),
            "t": _time(a.created_at),
            "m": _time(a.updated_at),
        }
        if a.xpointer:
            meta["xp"] = a.xpointer
        lines.append(f"<!-- avid {_json(meta)} -->")
        lines.append("")
    if key is not None:
        lines.append(key.marker())
    return "\n".join(lines).rstrip("\n") + "\n"


def _split_entry(block: list[str]) -> tuple[list[str], str, str]:
    """A block's lines before its heading (text added by hand), its quote and its note."""
    start = next((i for i, line in enumerate(block) if _HEADING.match(line)), None)
    before = block[:start] if start is not None else []
    rest = block[start + 1 :] if start is not None else block
    quote: list[str] = []
    body: list[str] = []
    for line in rest:
        if not body and (line.startswith(">") or (not line.strip() and quote and not body)):
            if line.startswith(">"):
                quote.append(line[1:].removeprefix(" "))
            continue
        body.append(line)
    return before, "\n".join(quote).strip(), "\n".join(body).strip()


def _number(value: object) -> float:
    """A marker's number, or 0 when it is missing or damaged."""
    if not isinstance(value, (int, float, str)):
        return 0.0
    try:
        number = float(value)
    except (ValueError, OverflowError):
        return 0.0
    return number if math.isfinite(number) else 0.0


def _loose_notes(lines: list[str]) -> list[Annotation]:
    """Text without a marker: one new note per `##` section (or one for all of it).
    Its uid comes from its text, so parsing it twice gives the same note."""
    sections: list[list[str]] = [[]]
    for line in lines:
        if _HEADING.match(line):
            sections.append([])
        else:
            sections[-1].append(line)
    notes = []
    for section in sections:
        text = "\n".join(section).strip()
        if not text:
            continue
        uid = "x" + hashlib.sha1(text.encode(), usedforsecurity=False).hexdigest()[:11]
        notes.append(Annotation(uid=uid, kind="note", body=text, created_at=0, updated_at=0))
    return notes


def parse(content: str) -> Parsed:
    lines = content.replace("\r\n", "\n").split("\n")
    key: BookKey | None = None
    annotations: list[Annotation] = []
    loose: list[str] = []
    block: list[str] = []

    # The title and the tag line at the top are the document's own, not an entry's.
    i = 0
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i < len(lines) and lines[i].startswith("# "):
        i += 1
    while i < len(lines) and (not lines[i].strip() or _TAG_LINE.match(lines[i].strip())):
        i += 1

    for line in lines[i:]:
        book = _BOOK_MARKER.match(line)
        if book:
            try:
                data = json.loads(book.group(1))
                key = BookKey(str(data.get("md5", "")), str(data.get("id", "")))
            except (ValueError, AttributeError):
                pass
            continue
        marker = _MARKER.match(line)
        if not marker:
            block.append(line)
            continue
        try:
            meta = json.loads(marker.group(1))
            if not isinstance(meta, dict) or not meta.get("u"):
                raise ValueError("no uid")
        except ValueError:
            block.append(line)
            continue
        before, quote, body = _split_entry(block)
        loose.extend(before)
        block = []
        kind = "highlight" if meta.get("k") == "h" else "note"
        created = _number(meta.get("t"))
        annotations.append(
            Annotation(
                uid=str(meta["u"]),
                kind=kind,
                cfi=str(meta.get("cfi") or ""),
                quote=quote,
                body=body,
                color=str(meta.get("c") or "yellow"),
                chapter=str(meta.get("ch") or ""),
                page=int(_number(meta.get("p"))),
                fraction=_number(meta.get("f")),
                xpointer=str(meta.get("xp") or ""),
                created_at=created,
                updated_at=_number(meta.get("m")) or created,
            )
        )
    loose.extend(block)
    annotations.extend(_loose_notes(loose))
    return Parsed(annotations, key)

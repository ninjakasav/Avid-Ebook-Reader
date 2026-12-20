"""Fuzzy search over a library's books: title, series and author.

Every word of the query must match a word of one of those fields. A word matches, from
best to worst: exactly, as the start of a word ("prat" → Pratchett), inside the field
("potter" in "Harrypotter"), as initials ("hp" → Harry Potter), or with a typo (one
for words of 4–7 letters, two from 8). Accents, case and punctuation are ignored, so
"ryunosuke" finds Ryūnosuke and "c++" finds "C++".
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

# How much a match in each field counts.
FIELD_WEIGHTS = {"title": 1.0, "series": 0.9, "authors": 0.8}

EXACT, PREFIX, INSIDE, INITIALS, TYPO = 1.0, 0.9, 0.7, 0.6, 0.5
COVERAGE = 0.3  # bonus for a query that covers all of a field


def normalise(text: str) -> str:
    """Lower case, no accents, punctuation to spaces; '+' and '#' kept (C++, C#)."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w+#]+", " ", plain).replace("_", " ").split())


@dataclass
class _Field:
    weight: float
    text: str  # normalised, words separated by single spaces
    words: list[str]
    joined: str  # without spaces, for matches across word breaks


class SearchIndex:
    """Books prepared once for searching as the user types."""

    def __init__(self, books: list[dict]) -> None:
        self._entries: list[tuple[dict, list[_Field]]] = []
        for book in books:
            fields = []
            for name, weight in FIELD_WEIGHTS.items():
                text = normalise(book.get(name) or "")
                if text:
                    words = text.split()
                    fields.append(_Field(weight, text, words, "".join(words)))
            self._entries.append((book, fields))

    def search(self, query: str) -> list[tuple[dict, float]]:
        """Matching books with their scores, best first; ties keep the input order."""
        tokens = normalise(query).split()
        if not tokens:
            return [(book, 0.0) for book, _ in self._entries]
        results = []
        for position, (book, fields) in enumerate(self._entries):
            total = 0.0
            hits = [0] * len(fields)  # query words matched in each field
            for token in tokens:
                scores = [score_token(token, f) * f.weight for f in fields]
                best = max(scores, default=0.0)
                if best == 0.0:
                    break
                total += best
                for i, score in enumerate(scores):
                    hits[i] += score > 0
            else:
                # The more of a field the query covers, the closer the match:
                # "dune" is nearer to Dune than to Dune Messiah.
                total += COVERAGE * max(
                    min(1.0, n / len(f.words)) * f.weight for n, f in zip(hits, fields, strict=True)
                )
                results.append((-total, position, book))
        results.sort(key=lambda r: (r[0], r[1]))
        return [(book, -neg) for neg, _, book in results]


def score_token(token: str, field: _Field) -> float:
    if token in field.words:
        return EXACT
    if any(word.startswith(token) for word in field.words):
        return PREFIX
    if len(token) >= 3 and token in field.joined:
        return INSIDE
    if len(token) >= 2 and _initials_match(token, field.words):
        return INITIALS
    allowed = 2 if len(token) >= 8 else 1 if len(token) >= 4 else 0
    if allowed:
        for word in field.words:
            # Compare with the whole word, and with its start for a word still being typed.
            for target in (word, word[: len(token)]):
                if abs(len(target) - len(token)) <= allowed and (
                    distance(token, target, allowed) <= allowed
                ):
                    return TYPO
    return 0.0


def _initials_match(token: str, words: list[str]) -> bool:
    initials = "".join(w[0] for w in words)
    return token in initials


def distance(a: str, b: str, limit: int) -> int:
    """Edit distance with swaps of neighbours (Damerau), or limit + 1 once it is over."""
    if a == b:
        return 0
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    previous2: list[int] = []
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cost = ca != cb
            current[j] = min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + cost)
            if i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                current[j] = min(current[j], previous2[j - 2] + 1)
        if min(current) > limit:
            return limit + 1
        previous2, previous = previous, current
    return previous[-1]

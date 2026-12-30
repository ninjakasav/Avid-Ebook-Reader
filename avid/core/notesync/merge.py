"""Three-way merge of a book's annotations: this device, the server, and the last sync.

Entries are matched by uid. The rule for each, by where it is now:

- changed on one side only: take that side;
- changed on both: the newer edit wins, and the other note's text is kept under it;
- deleted on one side and untouched on the other: delete it;
- deleted on one side and edited on the other: keep the edit;
- new on either side: keep it.

Text is never silently dropped. Pure functions, no I/O.
"""

from __future__ import annotations

from dataclasses import dataclass

from avid.core.annotations import Annotation, sort_key

CONFLICT_NOTE = "*Also edited on another device:*"


@dataclass
class Merged:
    annotations: list[Annotation]
    changed_local: bool  # this device must take something from the server
    changed_remote: bool  # the server must take something from this device


def _same(a: Annotation | None, b: Annotation | None) -> bool:
    if a is None or b is None:
        return a is b
    return a.content() == b.content()


def _both_edited(local: Annotation, remote: Annotation) -> Annotation:
    newer, older = (local, remote) if local.updated_at >= remote.updated_at else (remote, local)
    result = newer.with_()
    extra = older.body.strip()
    if extra and extra != newer.body.strip() and extra not in newer.body:
        result.body = f"{newer.body.strip()}\n\n{CONFLICT_NOTE}\n{extra}".strip()
    return result


def merge(
    local: list[Annotation],
    deleted_local: set[str],
    remote: list[Annotation],
    base: list[Annotation],
) -> Merged:
    """`local` is this device's live annotations, `deleted_local` the uids deleted here
    since the last sync, `remote` what the server's note holds and `base` what it held
    at the last sync."""
    mine = {a.uid: a for a in local}
    theirs = {a.uid: a for a in remote}
    before = {a.uid: a for a in base}
    out: dict[str, Annotation] = {}

    for uid in dict.fromkeys([*mine, *theirs, *before, *deleted_local]):
        m, t, b = mine.get(uid), theirs.get(uid), before.get(uid)
        if m is not None and t is not None:
            if _same(m, t) or _same(t, b):
                out[uid] = m  # the same, or only this device changed it
            elif _same(m, b):
                out[uid] = _keep_local_fields(t, m)  # only the server changed it
            else:
                out[uid] = _both_edited(m, _keep_local_fields(t, m))
        elif m is not None:  # not on the server
            if b is None or not _same(m, b):
                out[uid] = m  # new here, or deleted there but edited here
        elif t is not None:  # not here
            if uid in deleted_local or b is not None:
                if b is not None and not _same(t, b):
                    out[uid] = t  # deleted here but edited there
            else:
                out[uid] = t  # new on the server

    merged = sorted(out.values(), key=sort_key)
    changed_local = _differs(merged, local) or bool(deleted_local - set(out))
    changed_remote = _differs(merged, remote)
    return Merged(merged, changed_local, changed_remote)


def _keep_local_fields(remote: Annotation, local: Annotation) -> Annotation:
    """The server's edit, with what only this device knows (its XPointer, page and
    place, when the server's copy lost them)."""
    result = remote.with_()
    if result.cfi == local.cfi:
        result.page = result.page or local.page
        result.fraction = result.fraction or local.fraction
    if not result.xpointer:
        result.xpointer = local.xpointer
    if result.xpointer == local.xpointer:
        result.xpointer_end = local.xpointer_end
    if not result.created_at:
        result.created_at = local.created_at
    return result


def _differs(a: list[Annotation], b: list[Annotation]) -> bool:
    left = {x.uid: x.content() for x in a}
    right = {x.uid: x.content() for x in b}
    return left != right

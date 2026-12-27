"""Export notes…: a book's highlights and notes, saved to a file the user picks."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QObject, QStandardPaths, QUrl, Slot

from avid.core.annotations import AnnotationStore
from avid.core.db import Database
from avid.core.libraries import LibraryStore
from avid.core.notesync.export import export_notes, notes_file_name
from avid.ui.format import to_path
from avid.ui.settings import AppSettings


class NotesExporter(QObject):
    def __init__(self, db: Database, parent: QObject) -> None:
        super().__init__(parent)
        self._saved = AppSettings(db)
        self._library = LibraryStore(db)
        self._annotations = AnnotationStore(db)

    @Slot(int, result=QUrl)
    def notesFile(self, book_id: int) -> QUrl:
        """Where Export notes… offers to save a book's notes."""
        book = self._library.book_info(book_id)
        folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        name = notes_file_name(book.title if book else "")
        return QUrl.fromLocalFile(os.path.join(folder, name))

    @Slot(int, str, bool, result=str)
    def exportNotes(self, book_id: int, path_or_url: str, plain: bool) -> str:
        """Save a book's highlights and notes as Markdown, or as plain text without Avid's
        markers. Returns an error message, or "" when the file was written."""
        book = self._library.book_info(book_id)
        if book is None:
            return "This book is no longer in the library."
        annotations = self._annotations.list(book_id)
        path = Path(to_path(path_or_url))
        try:
            export_notes(book, annotations, path, plain=plain, tag=self._saved.notes_tag)
        except OSError as exc:
            return f"The notes could not be saved: {exc.strerror or exc}."
        return ""

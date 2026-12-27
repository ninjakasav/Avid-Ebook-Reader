"""'Watch the folder for changes': file-system events, debounced into a rescan."""

from __future__ import annotations

import contextlib
from collections.abc import Callable

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer
from watchdog.observers.api import ObservedWatch

from avid.core.metadata import format_of


class _Handler(FileSystemEventHandler):
    def __init__(self, library_id: int, notify: Callable[[int], None]) -> None:
        self.library_id = library_id
        self.notify = notify

    def on_any_event(self, event: FileSystemEvent) -> None:
        if event.event_type in ("opened", "closed_no_write"):
            return
        paths = [event.src_path, getattr(event, "dest_path", "")]
        if event.is_directory or any(format_of(str(p)) for p in paths if p):
            self.notify(self.library_id)


class LibraryWatcher:
    """One observer thread; one watch per library. ``notify`` runs on that thread."""

    def __init__(self, notify: Callable[[int], None]) -> None:
        self.notify = notify
        self.observer = Observer()
        self.observer.daemon = True
        self.watches: dict[int, ObservedWatch] = {}
        self.observer.start()

    def set_watched(self, libraries: dict[int, str]) -> None:
        """Watch exactly these {library id: root} folders."""
        for library_id, watch in list(self.watches.items()):
            if libraries.get(library_id) != watch.path:  # not watched now, or relocated
                self.observer.unschedule(self.watches.pop(library_id))
        for library_id, root in libraries.items():
            if library_id not in self.watches:
                # Offline or unreadable folders are skipped; the next rescan reports them.
                with contextlib.suppress(OSError):
                    self.watches[library_id] = self.observer.schedule(
                        _Handler(library_id, self.notify), root, recursive=True
                    )

    def stop(self) -> None:
        self.observer.stop()
        self.observer.join(timeout=2)

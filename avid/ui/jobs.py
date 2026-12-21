"""Running core work off the GUI thread and delivering results back to it."""

from __future__ import annotations

import logging
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any

from PySide6.QtCore import QObject, Qt, Signal, Slot


class _Invoker(QObject):
    """Lives in the GUI thread. Callables emitted from any thread run there."""

    call = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self.call.connect(self._run, Qt.ConnectionType.QueuedConnection)

    @Slot(object)
    def _run(self, fn: Callable[[], None]) -> None:
        try:
            fn()
        except Exception:
            logging.getLogger("avid.jobs").exception("a job's result handler failed")


class JobRunner(QObject):
    def __init__(self, workers: int = 4, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._pool = ThreadPoolExecutor(workers, thread_name_prefix="avid-job")
        self._invoker = _Invoker()

    def on_gui(self, fn: Callable[[], None]) -> None:
        """Run fn on the GUI thread (from any thread)."""
        self._invoker.call.emit(fn)

    def submit(
        self,
        fn: Callable[[], Any],
        on_done: Callable[[Any], None] | None = None,
        on_error: Callable[[BaseException], None] | None = None,
    ) -> Future:
        def run() -> None:
            try:
                value = fn()
            except BaseException as exc:
                # Bind exc now: Python unbinds it when the except block ends.
                if on_error is not None:
                    self.on_gui(lambda err=exc, cb=on_error: cb(err))
                else:
                    import traceback

                    traceback.print_exception(exc)
                return
            if on_done is not None:
                self.on_gui(lambda cb=on_done: cb(value))

        return self._pool.submit(run)

    def shutdown(self) -> None:
        self._pool.shutdown(wait=True, cancel_futures=True)

"""Processing progress reporter for fraud_screen."""

from dataclasses import dataclass, field
import time


@dataclass
class ProgressEvent:
    """A single progress event emitted during pipeline processing."""
    elapsed_seconds: float
    stage: str
    message: str
    current_file: str = ""
    current_sheet: str = ""
    files_done: int = 0
    files_total: int = 0
    sheets_done: int = 0
    sheets_total: int = 0
    records_count: int = 0
    flags_count: int = 0


class ProgressReporter:
    """Lightweight progress reporter with optional streaming callback.

    If callback is None (e.g. CLI or test mode), all emit() calls are
    no-ops aside from recording the event internally.
    """

    def __init__(self, callback=None):
        self.callback = callback
        self.start_time = time.time()
        self.events: list[ProgressEvent] = []

    def emit(self, stage: str, message: str, **kwargs):
        """Emit a progress event.

        Parameters
        ----------
        stage :
            Logical stage name (e.g. 'start', 'inventory', 'read_workbook').
        message :
            Human-readable status message.
        **kwargs :
            Additional fields passed to ProgressEvent (current_file,
            current_sheet, files_done, files_total, etc.).
        """
        event = ProgressEvent(
            elapsed_seconds=round(time.time() - self.start_time, 1),
            stage=stage,
            message=message,
            **kwargs,
        )
        self.events.append(event)
        if self.callback:
            self.callback(event)

    @property
    def elapsed(self) -> float:
        """Seconds since the reporter was created."""
        return round(time.time() - self.start_time, 1)

    @property
    def last_event(self) -> ProgressEvent | None:
        """Most recent event, or None if no events have been emitted."""
        return self.events[-1] if self.events else None

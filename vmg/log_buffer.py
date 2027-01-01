"""
Buffer log records from process start until the log window exists.

The log window is constructed inside the main window, long after the
interesting launch messages.  Without a buffer, debug messages during
launch are dropped twice over: the root logger level is INFO, and no
log-window handler is attached yet.

Stdlib only, no Qt, so vmg/__init__ can install this before any heavy
import.  The log window drains the buffer when it is constructed;
records after that go straight to its handler as before.
"""

import logging
import threading

_MAX_RECORDS = 2000


class BufferingLogHandler(logging.Handler):
    """Collect records (all levels) until drained by the log window."""

    def __init__(self, capacity=_MAX_RECORDS):
        super().__init__(level=logging.DEBUG)
        self.capacity = capacity
        self._records = []
        self._lock = threading.Lock()

    def emit(self, record):
        with self._lock:
            if len(self._records) < self.capacity:
                self._records.append(record)

    def drain(self):
        """Return buffered records and stop buffering."""
        with self._lock:
            records = self._records
            self._records = []
        logging.getLogger().removeHandler(self)
        return records


_buffer_handler = None


def install():
    """Install the early-record buffer on the root logger (once)."""
    global _buffer_handler
    if _buffer_handler is None:
        _buffer_handler = BufferingLogHandler()
        logging.getLogger().addHandler(_buffer_handler)
    return _buffer_handler


def drain_into(handler):
    """Replay buffered records through handler; no-op if not installed."""
    global _buffer_handler
    if _buffer_handler is None:
        return 0
    records = _buffer_handler.drain()
    _buffer_handler = None
    for record in records:
        handler.emit(record)
    return len(records)

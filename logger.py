"""
logger.py  —  Quartz Logger
"""
import logging
import os
import time
import threading
import contextlib
import contextvars
from logging.handlers import RotatingFileHandler
import config
from config import LOG_FILE, LOG_MAX_BYTES, LOG_BACKUP_COUNT


_request_id = contextvars.ContextVar("quartz_request_id", default="-")


class RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = _request_id.get()
        return True


@contextlib.contextmanager
def request_context(request_id: str):
    token = _request_id.set(request_id or "-")
    try:
        yield
    finally:
        _request_id.reset(token)


class SafeRotatingFileHandler(RotatingFileHandler):
    """Windows-safe rotating file handler with exponential backoff and overflow cap under WinError 32.

    Fides Dilim F2: while an external reader/antivirus holds the log file open, avoid sleeping
    on every write and cap file growth until the lock clears, then recover rotation cleanly.
    """

    def __init__(
        self,
        filename,
        mode="a",
        maxBytes=0,
        backupCount=0,
        encoding=None,
        delay=False,
        errors=None,
        *,
        rollover_retry_base_s: float = 0.5,
        rollover_retry_max_s: float = 60.0,
        transient_retry_s: float = 0.02,
        max_overflow_bytes: int | None = None,
        clock=None,
    ):
        super().__init__(
            filename,
            mode=mode,
            maxBytes=maxBytes,
            backupCount=backupCount,
            encoding=encoding,
            delay=delay,
            errors=errors,
        )
        self._retry_base_s = max(0.01, float(rollover_retry_base_s))
        self._retry_max_s = max(self._retry_base_s, float(rollover_retry_max_s))
        self._transient_retry_s = max(0.0, float(transient_retry_s))
        self._max_overflow_bytes = max_overflow_bytes
        self._clock = clock or time.monotonic
        self._rollover_locked = False
        self._rollover_failures = 0
        self._next_rollover_attempt = 0.0
        self.dropped_records = 0

    def _overflow_cap(self) -> int:
        if self._max_overflow_bytes is not None:
            return max(0, int(self._max_overflow_bytes))
        if self.maxBytes <= 0:
            return 0
        return self.maxBytes * 2

    def _current_file_size(self) -> int:
        if self.stream is not None:
            try:
                self.stream.seek(0, 2)
                return int(self.stream.tell())
            except OSError:
                pass
        try:
            return int(os.path.getsize(self.baseFilename))
        except OSError:
            return 0

    def _reopen_append(self) -> None:
        if self.stream is None:
            try:
                self.stream = self._open()
            except OSError:
                self.stream = None

    def shouldRollover(self, record):
        if self.maxBytes <= 0:
            return 0
        if self._rollover_locked:
            return 1 if self._clock() >= self._next_rollover_attempt else 0
        return super().shouldRollover(record)

    def doRollover(self):
        try:
            super().doRollover()
            self._on_rollover_success()
            return
        except (PermissionError, OSError):
            if self.stream:
                try:
                    self.stream.close()
                except Exception:
                    pass
                self.stream = None
            # Only perform a single brief transient retry on the very first lock encounter;
            # while locked, subsequent retries happen without blocking once backoff elapses.
            if self._rollover_failures == 0 and self._transient_retry_s > 0:
                time.sleep(self._transient_retry_s)
                try:
                    super().doRollover()
                    self._on_rollover_success()
                    return
                except (PermissionError, OSError):
                    pass
            self._rollover_failures += 1
            delay = min(
                self._retry_max_s,
                self._retry_base_s * (2 ** (self._rollover_failures - 1)),
            )
            self._rollover_locked = True
            self._next_rollover_attempt = self._clock() + delay
            self._reopen_append()

    def _on_rollover_success(self) -> None:
        dropped = self.dropped_records
        self._rollover_locked = False
        self._rollover_failures = 0
        self._next_rollover_attempt = 0.0
        if dropped > 0 and self.stream is not None:
            notice = f"[logger] dropped {dropped} record(s) while log file was locked{self.terminator}"
            enc = self.encoding or "utf-8"
            if self.maxBytes <= 0 or len(notice.encode(enc, errors="replace")) < self.maxBytes:
                try:
                    self.stream.write(notice)
                    self.stream.flush()
                except OSError:
                    pass
        self.dropped_records = 0

    def emit(self, record):
        try:
            if self.shouldRollover(record):
                self.doRollover()
            if self._rollover_locked and self.maxBytes > 0:
                cap = self._overflow_cap()
                if cap > 0:
                    msg = self.format(record) + self.terminator
                    rec_len = len(msg.encode(self.encoding or "utf-8", errors="replace"))
                    if self._current_file_size() + rec_len > cap:
                        self.dropped_records += 1
                        return
            logging.FileHandler.emit(self, record)
        except Exception:
            self.handleError(record)


_handlers_lock = threading.Lock()
_shared_console_handler: logging.StreamHandler | None = None
_shared_file_handlers: dict[tuple[str, int, int], SafeRotatingFileHandler] = {}


def _get_shared_console_handler(fmt: logging.Formatter) -> logging.StreamHandler:
    global _shared_console_handler
    with _handlers_lock:
        if _shared_console_handler is None:
            ch = logging.StreamHandler()
            ch.setLevel(logging.INFO)
            ch.setFormatter(fmt)
            ch.addFilter(RequestIdFilter())
            _shared_console_handler = ch
        return _shared_console_handler


def _get_shared_file_handler(fmt: logging.Formatter) -> SafeRotatingFileHandler | None:
    current_log_file = getattr(config, "LOG_FILE", LOG_FILE)
    max_bytes = getattr(config, "LOG_MAX_BYTES", LOG_MAX_BYTES)
    backup_count = getattr(config, "LOG_BACKUP_COUNT", LOG_BACKUP_COUNT)
    key = (os.path.abspath(current_log_file), max_bytes, backup_count)
    with _handlers_lock:
        if key not in _shared_file_handlers:
            try:
                fh = SafeRotatingFileHandler(
                    current_log_file, maxBytes=max_bytes,
                    backupCount=backup_count, encoding="utf-8")
                fh.setLevel(logging.DEBUG)
                fh.setFormatter(fmt)
                fh.addFilter(RequestIdFilter())
                _shared_file_handlers[key] = fh
            except Exception:
                return None
        return _shared_file_handlers[key]


def get_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    logger.setLevel(logging.DEBUG)

    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)s] "
        "%(name)s [req=%(request_id)s]: %(message)s",
        datefmt="%H:%M:%S",
    )

    # Attach singleton console handler
    ch = _get_shared_console_handler(fmt)
    if ch not in logger.handlers:
        logger.addHandler(ch)

    # Attach singleton file handler
    fh = _get_shared_file_handler(fmt)
    if fh is not None and fh not in logger.handlers:
        logger.addHandler(fh)

    return logger

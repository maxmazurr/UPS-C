"""Small bounded application journal; never record raw protocol/auth payloads.

File: client/event_log.py
Author: Maksym Mazur
Project: KIV/UPS - Network Tic-Tac-Toe (10x10, five-in-a-row)
"""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


logger = logging.getLogger("tictactoe.client")
logger.addHandler(logging.NullHandler())
logger.propagate = False
logger.setLevel(logging.INFO)


class _ConsoleHandler(logging.StreamHandler):
    """Console output, used when the log file is not available."""

    def handleError(self, record):
        """Ignore a failed write."""
        # A closed console must not terminate a GUI or network callback either.
        pass


class _FileHandler(RotatingFileHandler):
    """Log file that gives way to the console after the first write error."""

    def __init__(self, path, fallback):
        """Keep the current file and two older ones, each up to 1 MiB."""
        super().__init__(path, maxBytes=1024 * 1024, backupCount=2, encoding="utf-8")
        self.fallback = fallback
        self.failed = False

    def emit(self, record):
        """Write a record to the file, or to the console if the file has failed."""
        if self.failed:
            self.fallback.emit(record)
        else:
            super().emit(record)

    def handleError(self, record):
        """Report the failed file once and continue on the console."""
        self.failed = True
        self.fallback.emit(logging.LogRecord(logger.name, logging.WARNING, __file__, 0,
                                            "log_unavailable; using console", (), None))
        self.fallback.emit(record)


def close_logging() -> None:
    """Close the journal; later messages are ignored."""
    for handler in logger.handlers[:]:
        logger.removeHandler(handler)
        try:
            handler.close()
        except (OSError, ValueError):
            pass
    logger.addHandler(logging.NullHandler())


def configure_logging(path: Path | None = None) -> Path | None:
    """Configure once at application startup; I/O failures fall back to console."""
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    fallback = _ConsoleHandler()
    fallback.setFormatter(formatter)
    try:
        path = (path if path is not None else Path.home() / ".tictactoe" / "client.log").absolute()
        for handler in logger.handlers:
            if isinstance(handler, _FileHandler) and Path(handler.baseFilename) == path:
                return path
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = _FileHandler(path, fallback)
        handler.setFormatter(formatter)
    except (OSError, RuntimeError):
        close_logging()
        logger.handlers.clear()
        logger.addHandler(fallback)
        logger.warning("log_unavailable; using console")
        return None
    close_logging()
    logger.handlers.clear()
    logger.addHandler(handler)
    return path


def log_game_event(event, game) -> None:
    """Only parsed, accepted state fields; no frames, credentials or heartbeat noise."""
    fields = {
        "state": ("opponent_login", "opponent_status", "self_ready", "opponent_ready"),
        "start": ("symbol",), "restore": ("symbol",), "turn": ("symbol",),
        "update": ("row", "column", "symbol"),
        "timer": ("timer", "symbol", "milliseconds"),
        "end": ("result", "symbol", "reason"), "ack": ("success", "message"),
    }
    if event.kind not in fields or event.data.get("message") == "PONG":
        return
    details = {key: str(event.data[key])[:128] for key in fields[event.kind] if key in event.data}
    level = logging.WARNING if event.kind == "ack" and not event.data.get("success") else logging.INFO
    logger.log(level, "game event=%s room=%r phase=%s self=%s turn=%s details=%r",
               event.kind, game.room_name, game.phase, game.symbol, game.turn, details)

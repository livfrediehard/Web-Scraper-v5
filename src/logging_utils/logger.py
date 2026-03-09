"""
Logging utilities - structured JSON + human-readable logging.
"""
import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional


class JsonFormatter(logging.Formatter):
    """Formats log records as JSON for structured logging."""

    def format(self, record: logging.LogRecord) -> str:
        log_data: Dict[str, Any] = {
            "timestamp": datetime.utcfromtimestamp(record.created).isoformat() + "Z",
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)
        if hasattr(record, "extra"):
            log_data.update(record.extra)
        return json.dumps(log_data, ensure_ascii=False)


def setup_run_logger(log_dir: Path, domain: str) -> logging.Logger:
    """
    Set up a per-run logger that writes to both a human-readable log
    and a JSON-lines log file.
    """
    log_dir.mkdir(parents=True, exist_ok=True)

    logger_name = f"scraper.{domain}.{datetime.now().strftime('%H%M%S%f')}"
    logger = logging.getLogger(logger_name)
    logger.setLevel(logging.DEBUG)
    logger.propagate = False

    # Human-readable file handler
    human_log = log_dir / "run.log"
    fh = logging.FileHandler(human_log, encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(
        logging.Formatter(
            "%(asctime)s [%(levelname)s] %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )
    logger.addHandler(fh)

    # JSON structured file handler
    json_log = log_dir / "run.jsonl"
    jh = logging.FileHandler(json_log, encoding="utf-8")
    jh.setLevel(logging.DEBUG)
    jh.setFormatter(JsonFormatter())
    logger.addHandler(jh)

    return logger


def get_app_logger() -> logging.Logger:
    """Return the application-level logger."""
    return logging.getLogger("scraper.app")


def configure_app_logging(level: int = logging.INFO):
    """Configure the root application logger to stdout."""
    logger = logging.getLogger("scraper")
    logger.setLevel(level)
    if not logger.handlers:
        ch = logging.StreamHandler()
        ch.setLevel(level)
        ch.setFormatter(
            logging.Formatter(
                "%(asctime)s [%(levelname)s] %(name)s - %(message)s",
                datefmt="%H:%M:%S",
            )
        )
        logger.addHandler(ch)


class RunLogger:
    """
    Wraps a logger for a specific scraping run.
    Provides convenience methods and tracks log messages for GUI display.
    """

    def __init__(self, logger: logging.Logger, callback=None):
        self._logger = logger
        self._callback = callback  # callable(level, message) for GUI updates
        self._messages = []

    def _emit(self, level: str, message: str, **extra):
        record_level = getattr(logging, level.upper(), logging.INFO)
        self._logger.log(record_level, message)
        entry = {
            "timestamp": datetime.now().isoformat(),
            "level": level.upper(),
            "message": message,
            **extra,
        }
        self._messages.append(entry)
        if self._callback:
            self._callback(level.upper(), message)

    def info(self, message: str, **extra):
        self._emit("INFO", message, **extra)

    def debug(self, message: str, **extra):
        self._emit("DEBUG", message, **extra)

    def warning(self, message: str, **extra):
        self._emit("WARNING", message, **extra)

    def error(self, message: str, **extra):
        self._emit("ERROR", message, **extra)

    def get_messages(self):
        return list(self._messages)

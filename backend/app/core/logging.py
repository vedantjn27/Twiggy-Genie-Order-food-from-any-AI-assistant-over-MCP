"""Allowlisted structured logs: never serialize headers, bodies or exception text."""

import json
import logging
import sys
from datetime import UTC, datetime

SAFE_FIELDS = ("request_id", "method", "route", "status_code", "duration_ms", "error_type")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": record.msg if isinstance(record.msg, str) and not record.args else "log_event",
        }
        for field in SAFE_FIELDS:
            if hasattr(record, field):
                payload[field] = getattr(record, field)
        if record.exc_info and record.exc_info[0]:
            payload["error_type"] = record.exc_info[0].__name__
        return json.dumps(payload, ensure_ascii=True)


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("twiggy")
    logger.handlers = [handler]
    logger.setLevel(level)
    logger.propagate = False
    # Uvicorn's access log includes raw URLs; our middleware logs route templates only.
    logging.getLogger("uvicorn.access").disabled = True
    # Driver diagnostics can contain connection details. Application logs report safe types.
    logging.getLogger("pymongo").setLevel(logging.CRITICAL)
    for library in ("httpx", "httpx2", "google_genai", "groq"):
        logging.getLogger(library).setLevel(logging.WARNING)

"""One JSON object per log line."""

import json
import logging
import sys

# Extra keys copied into the JSON when a log call passes them.
FIELDS = (
    "request_id",
    "method",
    "path",
    "status",
    "latency_ms",
    "run_id",
    "state",
    "model_calls",
    "tokens_in",
    "tokens_out",
    "cost_usd",
)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {"level": record.levelname, "message": record.getMessage()}
        entry.update({f: getattr(record, f) for f in FIELDS if hasattr(record, f)})
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry)


def get_logger() -> logging.Logger:
    logger = logging.getLogger("agentdesk")
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger

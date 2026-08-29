"""JSON logging with request correlation IDs."""
import json
import logging
import uuid
from datetime import datetime, timezone
from flask import g, request


class JsonFormatter(logging.Formatter):
    def __init__(self, service_name):
        super().__init__()
        self.service_name = service_name

    def format(self, record):
        event = {
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "service": self.service_name, "level": record.levelname,
            "message": record.getMessage(),
        }
        fields = ("correlation_id", "method", "path", "status_code",
                  "duration_seconds", "video_id", "username", "comment_count", "error")
        for key in fields:
            if hasattr(record, key) and getattr(record, key) is not None:
                event[key] = getattr(record, key)
        return json.dumps(event)


class StructuredLogger:
    def __init__(self, service_name):
        self.logger = logging.getLogger(service_name)
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter(service_name))
        self.logger.handlers.clear()
        self.logger.addHandler(handler)
        self.logger.setLevel(logging.INFO)
        self.logger.propagate = False

    def _write(self, level, message, **fields):
        fields.update(correlation_id=getattr(g, "correlation_id", None),
                      method=request.method, path=request.path)
        getattr(self.logger, level)(message, extra=fields)

    def info(self, message, **fields):
        self._write("info", message, **fields)

    def error(self, message, **fields):
        self._write("error", message, **fields)


def correlation_id_middleware(app, logger):
    @app.before_request
    def start_request():
        incoming_id = request.headers.get("X-Correlation-ID", "").strip()
        g.correlation_id = incoming_id if 0 < len(incoming_id) <= 128 else str(uuid.uuid4())
        g.request_started = datetime.now(timezone.utc)

    @app.after_request
    def finish_request(response):
        response.headers["X-Correlation-ID"] = g.correlation_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        duration = (datetime.now(timezone.utc) - g.request_started).total_seconds()
        logger.info("Request completed", status_code=response.status_code,
                    duration_seconds=round(duration, 6))
        return response

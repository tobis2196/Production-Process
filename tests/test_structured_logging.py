import io
import json

from flask import Flask, jsonify

from shared.structured_logging import (
    StructuredLogger,
    correlation_id_middleware,
    propagate_correlation_id,
)


def create_test_app(log_output):
    app = Flask(__name__)
    logger = StructuredLogger("test-service")
    logger.logger.handlers[0].setStream(log_output)
    correlation_id_middleware(app, logger)

    @app.get("/test")
    def test_route():
        logger.info("Test event", result="success")
        return jsonify({"outgoing_headers": propagate_correlation_id()})

    return app


def parse_log_lines(log_output):
    return [json.loads(line) for line in log_output.getvalue().splitlines()]


def test_generates_and_propagates_correlation_id():
    log_output = io.StringIO()
    client = create_test_app(log_output).test_client()

    response = client.get("/test")
    correlation_id = response.headers["X-Correlation-ID"]

    assert response.status_code == 200
    assert response.json["outgoing_headers"]["X-Correlation-ID"] == correlation_id
    assert all(log["correlation_id"] == correlation_id for log in parse_log_lines(log_output))


def test_preserves_incoming_correlation_id_and_logs_request_fields():
    log_output = io.StringIO()
    client = create_test_app(log_output).test_client()

    response = client.get("/test", headers={"X-Correlation-ID": "trace-123"})
    logs = parse_log_lines(log_output)
    completion_log = logs[-1]

    assert response.headers["X-Correlation-ID"] == "trace-123"
    assert completion_log["message"] == "Request completed"
    assert completion_log["service"] == "test-service"
    assert completion_log["method"] == "GET"
    assert completion_log["path"] == "/test"
    assert completion_log["status_code"] == 200
    assert "duration_seconds" in completion_log


def test_logger_works_outside_a_request_context():
    log_output = io.StringIO()
    logger = StructuredLogger("startup-service")
    logger.logger.handlers[0].setStream(log_output)

    logger.info("Service starting")

    log = parse_log_lines(log_output)[0]
    assert log["service"] == "startup-service"
    assert log["message"] == "Service starting"
    assert "correlation_id" not in log


def test_adds_browser_security_headers():
    log_output = io.StringIO()
    response = create_test_app(log_output).test_client().get("/test")

    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert response.headers["Permissions-Policy"] == "camera=(), microphone=(), geolocation=()"

import json
import os

from flask import Flask, jsonify, request, session
from flask_session import Session
from prometheus_client import Counter, CONTENT_TYPE_LATEST, generate_latest

from shared.redis_connection import create_redis_client
from shared.structured_logging import StructuredLogger, correlation_id_middleware


app = Flask(__name__)
app.secret_key = os.environ["SECRET_KEY"]
app.config["SESSION_TYPE"] = "redis"
app.config["SESSION_PERMANENT"] = False
app.config["SESSION_USE_SIGNER"] = True
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
app.config["SESSION_KEY_PREFIX"] = os.getenv("SESSION_KEY_PREFIX", "ttube:")
app.config["SESSION_REDIS"] = create_redis_client(db=1, decode_responses=False)
Session(app)

logger = StructuredLogger("comments-svc")
correlation_id_middleware(app, logger)
comments_store = create_redis_client(db=2)

COMMENTS_TOTAL = Counter(
    "comments_operations_total",
    "Number of comment operations",
    ["operation", "status"],
)


def comments_key(video_id):
    return f"video:{video_id}:comments"


@app.get("/health")
def health_check():
    return jsonify({"status": "healthy"}), 200


@app.get("/ready")
def readiness_check():
    try:
        comments_store.ping()
        return jsonify({"status": "ready", "redis": "connected"}), 200
    except Exception as error:
        logger.error("Readiness check failed", error=str(error))
        return jsonify({"status": "not_ready"}), 503


@app.get("/metrics")
def metrics():
    return generate_latest(), 200, {"Content-Type": CONTENT_TYPE_LATEST}


@app.route("/comments/<video_id>", methods=["GET", "POST"])
def comments(video_id):
    if request.method == "GET":
        stored_comments = comments_store.lrange(comments_key(video_id), 0, -1)
        result = [json.loads(item) for item in stored_comments]
        COMMENTS_TOTAL.labels(operation="read", status="success").inc()
        logger.info("Comments retrieved", video_id=video_id, comment_count=len(result))
        return jsonify(result), 200

    data = request.get_json(silent=True) or {}
    text = data.get("text", "").strip()
    if not text or len(text) > 1000:
        COMMENTS_TOTAL.labels(operation="create", status="invalid").inc()
        return jsonify({"error": "Comment must contain 1 to 1000 characters"}), 400

    comment = {"username": session.get("username", "Guest"), "text": text}
    comments_store.rpush(comments_key(video_id), json.dumps(comment))
    COMMENTS_TOTAL.labels(operation="create", status="success").inc()
    logger.info("Comment created", video_id=video_id, username=comment["username"])
    return jsonify(comment), 201

if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=5000)

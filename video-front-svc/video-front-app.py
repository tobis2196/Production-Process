from flask import Flask, render_template, redirect, session, jsonify, request, g
from flask_session import Session
import requests
from functools import wraps
import os
import time
from prometheus_client import Counter, Histogram, CONTENT_TYPE_LATEST, generate_latest

from shared.structured_logging import (
    StructuredLogger,
    correlation_id_middleware,
    propagate_correlation_id,
)
from shared.redis_connection import create_redis_client

app = Flask(__name__)
app.secret_key = os.environ['SECRET_KEY']
app.config['SESSION_TYPE'] = 'redis'
app.config['SESSION_PERMANENT'] = False
app.config['SESSION_USE_SIGNER'] = True
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['SESSION_COOKIE_SECURE'] = os.getenv('SESSION_COOKIE_SECURE', 'false').lower() == 'true'
app.config['SESSION_KEY_PREFIX'] = 'ttube:'
app.config['SESSION_REDIS'] = create_redis_client(db=1, decode_responses=False)
Session(app)

logger = StructuredLogger('video-front-svc')
correlation_id_middleware(app, logger)

REQUEST_COUNT = Counter(
    'video_front_requests_total', 'Frontend request count',
    ['method', 'endpoint', 'status']
)
REQUEST_LATENCY = Histogram(
    'video_front_request_duration_seconds', 'Frontend request latency',
    ['method', 'endpoint']
)


@app.before_request
def start_metrics_timer():
    g.metrics_start = time.monotonic()


@app.after_request
def record_request_metrics(response):
    endpoint = request.endpoint or 'unknown'
    REQUEST_COUNT.labels(request.method, endpoint, response.status_code).inc()
    metrics_start = getattr(g, 'metrics_start', None)
    if metrics_start is not None:
        REQUEST_LATENCY.labels(request.method, endpoint).observe(
            time.monotonic() - metrics_start
        )
    return response

VIDEO_CATALOG_SERVICE = os.getenv(
    "VIDEO_CATALOG_URL", "http://video-catalog-svc:5000"
)

# Make username available to all templates
@app.context_processor
def inject_user():
    username = session.get('username')
    return dict(username=username)

# Authentication decorator
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'username' not in session:
            return redirect('/login')
        return f(*args, **kwargs)
    return decorated_function

@app.route('/')
def home():
    """ Redirect to login if not authenticated, otherwise to videos """
    if 'username' in session:
        return redirect('/videos')
    return redirect('/login')

@app.route('/health')
def health_check():
    """Health check endpoint for Kubernetes liveness probe"""
    return jsonify({"status": "healthy"}), 200

@app.route('/ready')
def readiness_check():
    """Readiness check endpoint - verifies dependencies"""
    try:
        # Check Redis session store
        test_redis = app.config['SESSION_REDIS']
        test_redis.ping()
        return jsonify({"status": "ready", "redis": "connected"}), 200
    except Exception as e:
        logger.error("Readiness check failed", error=str(e))
        return jsonify({"status": "not_ready", "error": str(e)}), 503


@app.route('/metrics')
def metrics():
    return generate_latest(), 200, {'Content-Type': CONTENT_TYPE_LATEST}

@app.route('/videos')
@login_required
def video_list():
    """ Fetches video data from the catalog service and renders the HTML page. """
    try:
        response = requests.get(
            f"{VIDEO_CATALOG_SERVICE}/videos",
            headers=propagate_correlation_id(),
            timeout=5,
        )
        response.raise_for_status()  # Raise exception for HTTP errors
        videos = response.json().get("videos", [])
    except requests.exceptions.RequestException as e:
        videos = []  # Fallback to an empty list if request fails
        logger.error("Failed to fetch video list", error=str(e))

    logger.info("Video list rendered", video_count=len(videos))
    return render_template("video-front.html.j2", videos=videos)


@app.route('/videos/<video_id>')
@login_required
def video_detail(video_id):
    """ Fetch a single video's details and render the page. """
    try:
        response = requests.get(
            f"{VIDEO_CATALOG_SERVICE}/videos/{video_id}",
            headers=propagate_correlation_id(),
            timeout=5,
        )
        response.raise_for_status()
        video = response.json()
    except requests.exceptions.RequestException as e:
        logger.warning("Video detail not found", video_id=video_id, error=str(e))
        return "Video not found", 404

    return render_template("video-detail.html.j2", video=video, comments=video.get("comments", []))


# Compatibility routes for historical /front prefix
@app.route('/front/videos')
def front_video_list():
    return redirect('/videos', code=302)


@app.route('/front/videos/<video_id>')
def front_video_detail(video_id):
    return redirect(f'/videos/{video_id}', code=302)


if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=5000)

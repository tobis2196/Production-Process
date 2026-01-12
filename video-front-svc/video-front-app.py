from flask import Flask, render_template, request, redirect, session, url_for
from flask_session import Session
import requests
from functools import wraps
import redis
import sys
import os

app = Flask(__name__)
app.secret_key = "super_secret_key"  # Must match user-auth-svc
app.config['SESSION_TYPE'] = 'redis'
app.config['SESSION_PERMANENT'] = False
app.config['SESSION_USE_SIGNER'] = True
app.config['SESSION_KEY_PREFIX'] = 'ttube:'
app.config['SESSION_REDIS'] = redis.Redis(
    host=os.getenv('REDIS_HOST', 'video-db'),
    port=int(os.getenv('REDIS_PORT', 6379)),
    password=os.getenv('REDIS_PASSWORD', None),
    db=1
)
Session(app)

VIDEO_CATALOG_SERVICE = "http://video-catalog-svc:5000"
USER_AUTH_SERVICE = "http://user-auth-svc:5000"

# Make username available to all templates
@app.context_processor
def inject_user():
    username = session.get('username')
    print(f"DEBUG inject_user: username={username}, session={dict(session)}", file=sys.stderr, flush=True)
    return dict(username=username)

# Authentication decorator
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'username' not in session:
            return redirect('http://localhost:85/login')
        return f(*args, **kwargs)
    return decorated_function

@app.route('/')
def home():
    """ Redirect to login if not authenticated, otherwise to videos """
    if 'username' in session:
        return redirect('/videos')
    return redirect('http://localhost:85/login')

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
        print(f"Readiness check failed: {e}", file=sys.stderr, flush=True)
        return jsonify({"status": "not_ready", "error": str(e)}), 503

@app.route('/videos')
@login_required
def video_list():
    """ Fetches video data from the catalog service and renders the HTML page. """
    print(f"DEBUG video_list: username in session={session.get('username')}", file=sys.stderr, flush=True)
    try:
        response = requests.get(f"{VIDEO_CATALOG_SERVICE}/videos", timeout=5)
        response.raise_for_status()  # Raise exception for HTTP errors
        videos = response.json().get("videos", [])
    except requests.exceptions.RequestException as e:
        videos = []  # Fallback to an empty list if request fails
        print(f"Error fetching videos: {e}")
    
    print(f"DEBUG: Current session username: {session.get('username')}")  # Debug log
    return render_template("video-front.html.j2", videos=videos)


@app.route('/videos/<video_id>')
@login_required
def video_detail(video_id):
    """ Fetch a single video's details and render the page. """
    try:
        response = requests.get(f"{VIDEO_CATALOG_SERVICE}/videos/{video_id}", timeout=5)
        response.raise_for_status()
        video = response.json()
    except requests.exceptions.RequestException as e:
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
    app.run(debug=True, host="0.0.0.0", port=5000)
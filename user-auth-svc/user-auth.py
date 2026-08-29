from flask import Flask, request, session, redirect, render_template, jsonify, g
from flask_session import Session
from werkzeug.security import check_password_hash, generate_password_hash
import os
import logging
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from functools import wraps
import time
import re

# Try to import structured logging
try:
    from shared.structured_logging import StructuredLogger, correlation_id_middleware
    from shared.redis_connection import create_redis_client
    USE_STRUCTURED_LOGGING = True
except ImportError:
    USE_STRUCTURED_LOGGING = False

# Prometheus metrics
REQUEST_COUNT = Counter(
    'user_auth_requests_total',
    'Total request count',
    ['method', 'endpoint', 'status']
)
REQUEST_LATENCY = Histogram(
    'user_auth_request_duration_seconds',
    'Request latency',
    ['method', 'endpoint']
)
AUTH_OPERATIONS = Counter(
    'user_auth_operations_total',
    'Authentication operations',
    ['operation', 'status']
)

# Setup logging
if USE_STRUCTURED_LOGGING:
    logger = StructuredLogger('user-auth-svc')
else:
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    logger = logging.getLogger(__name__)

app = Flask(__name__, static_folder="static", template_folder="templates")

# Configuration from environment variables
app.secret_key = os.environ['SECRET_KEY']
app.config['SESSION_TYPE'] = 'redis'
app.config['SESSION_PERMANENT'] = False
app.config['SESSION_USE_SIGNER'] = True
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['SESSION_COOKIE_SECURE'] = os.getenv('SESSION_COOKIE_SECURE', 'false').lower() == 'true'
app.config['SESSION_KEY_PREFIX'] = os.getenv('SESSION_KEY_PREFIX', 'ttube:')
app.config['SESSION_REDIS'] = create_redis_client(
    db=int(os.getenv('REDIS_DB', '1')), decode_responses=False
)
Session(app)

# Initialize correlation ID middleware
if USE_STRUCTURED_LOGGING:
    correlation_id_middleware(app, logger)


class ValidationError(Exception):
    """Custom exception for validation errors"""
    pass


class AuthenticationError(Exception):
    """Custom exception for authentication errors"""
    pass


class UserAuthService:
    """User authentication service with production-grade patterns"""
    
    def __init__(self):
        self.users = create_redis_client(db=int(os.getenv('USERS_REDIS_DB', '3')))
        self.redirect_url = os.getenv('REDIRECT_URL', '/videos')
        
    def validate_username(self, username):
        """Validate username format"""
        if not username or not isinstance(username, str):
            raise ValidationError("Username is required")
        
        username = username.strip()
        
        if len(username) < 3:
            raise ValidationError("Username must be at least 3 characters")
        
        if len(username) > 50:
            raise ValidationError("Username must be less than 50 characters")
        
        if not re.match(r'^[a-zA-Z0-9_-]+$', username):
            raise ValidationError("Username can only contain letters, numbers, hyphens, and underscores")
        
        return username
    
    def validate_password(self, password):
        """Validate password strength"""
        if not password or not isinstance(password, str):
            raise ValidationError("Password is required")
        
        if len(password) < 6:
            raise ValidationError("Password must be at least 6 characters")
        
        if len(password) > 100:
            raise ValidationError("Password must be less than 100 characters")
        
        return password
    
    def register_user(self, username, password):
        """Register a new user"""
        username = self.validate_username(username)
        password = self.validate_password(password)
        
        user_key = f"user:{username}"
        if self.users.exists(user_key):
            AUTH_OPERATIONS.labels(operation='register', status='duplicate').inc()
            raise AuthenticationError("User already exists. Please login instead.")
        
        password_hash = generate_password_hash(password)
        self.users.hset(user_key, mapping={"password_hash": password_hash})
        AUTH_OPERATIONS.labels(operation='register', status='success').inc()
        logger.info(f"New user registered: {username}")
        return username
    
    def authenticate_user(self, username, password):
        """Authenticate user credentials"""
        username = self.validate_username(username)
        password = self.validate_password(password)
        
        user_info = self.users.hgetall(f"user:{username}")
        
        if not user_info:
            AUTH_OPERATIONS.labels(operation='login', status='user_not_found').inc()
            raise AuthenticationError("User not found. Please register first.")
        
        if not check_password_hash(user_info['password_hash'], password):
            AUTH_OPERATIONS.labels(operation='login', status='invalid_password').inc()
            raise AuthenticationError("Invalid password. Please try again.")
        
        AUTH_OPERATIONS.labels(operation='login', status='success').inc()
        logger.info(f"User authenticated: {username}")
        return username


# Initialize service
auth_service = UserAuthService()


def track_metrics(f):
    """Decorator to track request metrics"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        start_time = time.time()
        status = 200
        
        try:
            response = f(*args, **kwargs)
            if isinstance(response, tuple):
                status = response[1] if len(response) > 1 else 200
            return response
        except Exception as e:
            status = 500
            raise
        finally:
            duration = time.time() - start_time
            REQUEST_COUNT.labels(
                method=request.method,
                endpoint=request.endpoint or 'unknown',
                status=status
            ).inc()
            REQUEST_LATENCY.labels(
                method=request.method,
                endpoint=request.endpoint or 'unknown'
            ).observe(duration)
    
    return decorated_function


@app.route('/health')
def health_check():
    """Health check endpoint for Kubernetes liveness probe"""
    return jsonify({"status": "healthy"}), 200


@app.route('/ready')
def readiness_check():
    """Readiness check endpoint - verifies dependencies"""
    try:
        test_redis = app.config['SESSION_REDIS']
        test_redis.ping()
        return jsonify({"status": "ready", "redis": "connected"}), 200
    except Exception as e:
        logger.error(f"Readiness check failed: {e}")
        return jsonify({"status": "not_ready", "error": str(e)}), 503


@app.route('/metrics')
def metrics():
    """Prometheus metrics endpoint"""
    return generate_latest(), 200, {'Content-Type': CONTENT_TYPE_LATEST}


@app.route('/register', methods=['GET', 'POST'])
@track_metrics
def signup():
    """User registration endpoint"""
    if request.method == 'POST':
        try:
            username = request.form.get('username', '').strip()
            password = request.form.get('password', '')
            
            username = auth_service.register_user(username, password)
            session['username'] = username
            logger.info(f"User {username} registered and logged in")
            return redirect(auth_service.redirect_url)
            
        except ValidationError as e:
            logger.warning(f"Validation error during registration: {e}")
            return render_template('register.html.j2', error=str(e))
        except AuthenticationError as e:
            logger.warning(f"Registration error: {e}")
            return render_template('register.html.j2', error=str(e))
        except Exception as e:
            logger.exception("Unexpected error during registration")
            return render_template('register.html.j2', error="An unexpected error occurred"), 500
    
    return render_template('register.html.j2')


@app.route('/login', methods=['GET', 'POST'])
@track_metrics
def login():
    """User login endpoint"""
    if request.method == 'POST':
        try:
            username = request.form.get('username', '').strip()
            password = request.form.get('password', '')
            
            username = auth_service.authenticate_user(username, password)
            session['username'] = username
            logger.info(f"User {username} logged in successfully")
            return redirect(auth_service.redirect_url)
            
        except ValidationError as e:
            logger.warning(f"Validation error during login: {e}")
            return render_template('login.html.j2', error=str(e))
        except AuthenticationError as e:
            logger.warning(f"Authentication error: {e}")
            return render_template('login.html.j2', error=str(e))
        except Exception as e:
            logger.exception("Unexpected error during login")
            return render_template('login.html.j2', error="An unexpected error occurred"), 500
    
    return render_template('login.html.j2')


@app.route('/logout')
@track_metrics
def logout():
    """User logout endpoint"""
    username = session.get('username', 'unknown')
    session.pop('username', None)
    AUTH_OPERATIONS.labels(operation='logout', status='success').inc()
    logger.info(f"User {username} logged out")
    return redirect('/login')


@app.route('/')
def home():
    """Root endpoint - redirect to register"""
    return redirect('/register')


if __name__ == '__main__':
    app.run(debug=False, host="0.0.0.0", port=5000)

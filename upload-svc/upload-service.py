import os
import logging
from flask import Flask, request, jsonify, render_template, redirect, g
import requests
from werkzeug.utils import secure_filename
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from functools import wraps
import time

# Try to import structured logging
try:
    from shared.structured_logging import StructuredLogger, correlation_id_middleware, propagate_correlation_id
    USE_STRUCTURED_LOGGING = True
except ImportError:
    USE_STRUCTURED_LOGGING = False

# Prometheus metrics
REQUEST_COUNT = Counter(
    'upload_requests_total',
    'Total request count',
    ['method', 'endpoint', 'status']
)
REQUEST_LATENCY = Histogram(
    'upload_request_duration_seconds',
    'Request latency',
    ['method', 'endpoint']
)
UPLOAD_OPERATIONS = Counter(
    'upload_operations_total',
    'Upload operations',
    ['operation', 'status']
)
UPLOAD_SIZE = Histogram(
    'upload_file_size_bytes',
    'Size of uploaded files',
    buckets=[1024, 10240, 102400, 1048576, 10485760, 104857600, 1073741824]
)

# Setup logging
if USE_STRUCTURED_LOGGING:
    logger = StructuredLogger('upload-svc')
else:
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    logger = logging.getLogger(__name__)

# Configuration from environment variables
UPLOAD_FOLDER = os.getenv('UPLOAD_FOLDER', '/app/uploads')
VIDEO_CATALOG_URL = os.getenv('VIDEO_CATALOG_URL', 'http://video-catalog-svc:5000')
VIDEO_HOST = os.getenv('VIDEO_HOST', 'video-sharing.local')
FRONT_HOST = os.getenv('FRONT_HOST', 'localhost:5002')
MAX_FILE_SIZE = int(os.getenv('MAX_FILE_SIZE', 500 * 1024 * 1024))  # 500MB default
ALLOWED_EXTENSIONS = set(os.getenv('ALLOWED_EXTENSIONS', 'mp4,avi,mov,mkv,webm').split(','))

# Ensure upload folder exists
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = MAX_FILE_SIZE

# Initialize correlation ID middleware
if USE_STRUCTURED_LOGGING:
    correlation_id_middleware(app)


class ValidationError(Exception):
    """Custom exception for validation errors"""
    pass


class UploadError(Exception):
    """Custom exception for upload errors"""
    pass


class VideoUploadService:
    """Video upload service with production-grade patterns"""
    
    def __init__(self, upload_folder, catalog_url):
        self.upload_folder = upload_folder
        self.catalog_url = catalog_url
    
    def validate_file(self, file):
        """Validate uploaded file"""
        if not file or file.filename == '':
            raise ValidationError("No file selected")
        
        filename = file.filename.lower()
        if '.' not in filename:
            raise ValidationError("File must have an extension")
        
        ext = filename.rsplit('.', 1)[1]
        if ext not in ALLOWED_EXTENSIONS:
            raise ValidationError(f"File type not allowed. Allowed types: {', '.join(ALLOWED_EXTENSIONS)}")
        
        return True
    
    def validate_metadata(self, title, description):
        """Validate video metadata"""
        if not title or not title.strip():
            raise ValidationError("Title is required")
        
        if len(title) > 200:
            raise ValidationError("Title must be less than 200 characters")
        
        if len(description) > 1000:
            raise ValidationError("Description must be less than 1000 characters")
        
        return title.strip(), description.strip()
    
    def save_file(self, file):
        """Save uploaded file securely"""
        filename = secure_filename(file.filename)
        file_path = os.path.join(self.upload_folder, filename)
        
        try:
            file.save(file_path)
            file_size = os.path.getsize(file_path)
            UPLOAD_SIZE.observe(file_size)
            logger.info(f"File saved: {filename} ({file_size} bytes)")
            return filename
        except Exception as e:
            logger.error(f"Failed to save file: {e}")
            raise UploadError(f"Failed to save file: {e}")
    
    def register_video(self, username, title, description, filename):
        """Register video metadata with catalog service"""
        video_url = f"http://{VIDEO_HOST}/videos/{filename}"
        
        video_data = {
            'username': username,
            'title': title,
            'description': description,
            'video_url': video_url,
        }
        
        try:
            response = requests.post(
                f"{self.catalog_url}/add-video",
                json=video_data,
                timeout=10
            )
            response.raise_for_status()
            logger.info(f"Video registered in catalog: {filename}")
            return video_url
        except requests.Timeout:
            logger.error("Catalog service timeout")
            raise UploadError("Catalog service is not responding")
        except requests.RequestException as e:
            logger.error(f"Failed to register video: {e}")
            raise UploadError(f"Failed to register video in catalog: {e}")


# Initialize service
upload_service = VideoUploadService(UPLOAD_FOLDER, VIDEO_CATALOG_URL)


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
    """Readiness check endpoint - verifies upload directory"""
    try:
        exists = os.path.exists(UPLOAD_FOLDER)
        writeable = os.access(UPLOAD_FOLDER, os.W_OK) if exists else False
        
        if exists and writeable:
            return jsonify({
                "status": "ready",
                "upload_folder": UPLOAD_FOLDER,
                "writeable": True
            }), 200
        else:
            logger.warning(f"Upload folder not ready: exists={exists}, writeable={writeable}")
            return jsonify({
                "status": "not_ready",
                "upload_folder": UPLOAD_FOLDER,
                "exists": exists,
                "writeable": writeable
            }), 503
    except Exception as e:
        logger.error(f"Readiness check failed: {e}")
        return jsonify({"status": "not_ready", "error": str(e)}), 503


@app.route('/metrics')
def metrics():
    """Prometheus metrics endpoint"""
    return generate_latest(), 200, {'Content-Type': CONTENT_TYPE_LATEST}


@app.route('/add-video', methods=['POST'])
@track_metrics
def upload_video():
    """Upload a video file and register metadata"""
    try:
        # Validate file
        if "video" not in request.files:
            UPLOAD_OPERATIONS.labels(operation='upload', status='no_file').inc()
            return jsonify({"error": "No file uploaded"}), 400
        
        file = request.files["video"]
        upload_service.validate_file(file)
        
        # Get and validate metadata
        title = request.form.get('title', '')
        description = request.form.get('description', '')
        username = request.form.get('username', 'anonymous')
        
        title, description = upload_service.validate_metadata(title, description)
        
        # Save file
        filename = upload_service.save_file(file)
        
        # Register with catalog
        video_url = upload_service.register_video(username, title, description, filename)
        
        UPLOAD_OPERATIONS.labels(operation='upload', status='success').inc()
        logger.info(f"Video upload complete: {filename} by {username}")
        
        # Redirect back to the video list page
        return redirect(f"http://{FRONT_HOST}/videos")
        
    except ValidationError as e:
        UPLOAD_OPERATIONS.labels(operation='upload', status='validation_error').inc()
        logger.warning(f"Validation error: {e}")
        return jsonify({"error": "Invalid input", "details": str(e)}), 400
    except UploadError as e:
        UPLOAD_OPERATIONS.labels(operation='upload', status='upload_error').inc()
        logger.error(f"Upload error: {e}")
        return jsonify({"error": "Upload failed", "details": str(e)}), 500
    except Exception as e:
        UPLOAD_OPERATIONS.labels(operation='upload', status='error').inc()
        logger.exception("Unexpected error during upload")
        return jsonify({"error": "Internal server error"}), 500


@app.route('/upload', methods=['GET'])
@track_metrics
def upload_page():
    """Returns the upload page"""
    return render_template('upload.html.j2')


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)

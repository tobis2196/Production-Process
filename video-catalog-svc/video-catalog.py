from flask import Flask, request, jsonify, g
import json
import uuid
import os
import sys
import redis
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from functools import wraps
import time

# Add shared directory to path
shared_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'shared')
if os.path.exists(shared_path):
    sys.path.insert(0, shared_path)
    from structured_logging import StructuredLogger, correlation_id_middleware, propagate_correlation_id
    from redis_connection import create_redis_client
    USE_STRUCTURED_LOGGING = True
else:
    import logging
    USE_STRUCTURED_LOGGING = False

# Prometheus metrics
REQUEST_COUNT = Counter(
    'video_catalog_requests_total',
    'Total request count',
    ['method', 'endpoint', 'status']
)
REQUEST_LATENCY = Histogram(
    'video_catalog_request_duration_seconds',
    'Request latency',
    ['method', 'endpoint']
)
REDIS_OPS = Counter(
    'video_catalog_redis_operations_total',
    'Redis operations',
    ['operation', 'status']
)

app = Flask(__name__)

# Setup structured logging
if USE_STRUCTURED_LOGGING:
    logger = StructuredLogger('video-catalog-svc')
else:
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(__name__)


class RedisConnectionError(Exception):
    """Custom exception for Redis connection errors"""
    pass


class ValidationError(Exception):
    """Custom exception for input validation errors"""
    pass


class VideoCatalogService:
    """Video catalog service with production-grade patterns"""
    
    def __init__(self):
        self.catalog_key = os.getenv('CATALOG_KEY', 'video_catalog')
        self._redis_client = None
        
    @property
    def redis(self):
        """Lazy-loaded Redis connection with connection pooling"""
        if self._redis_client is None:
            try:
                self._redis_client = create_redis_client()
                self._redis_client.ping()
                mode = "sentinel" if os.getenv('REDIS_SENTINEL_HOSTS') else "direct"
                logger.info("Connected to Redis", connection_mode=mode)
            except redis.ConnectionError as e:
                logger.error(f"Failed to connect to Redis: {e}")
                raise RedisConnectionError(f"Cannot connect to Redis: {e}")
        return self._redis_client
    
    def validate_video_data(self, data):
        """Validate video data input"""
        required_fields = ["username", "title", "description", "video_url"]
        missing = [field for field in required_fields if field not in data]
        
        if missing:
            raise ValidationError(f"Missing required fields: {', '.join(missing)}")
        
        # Validate field types and lengths
        if not isinstance(data.get('title'), str) or not data['title'].strip():
            raise ValidationError("Title must be a non-empty string")
        
        if len(data['title']) > 200:
            raise ValidationError("Title must be less than 200 characters")
        
        if len(data.get('description', '')) > 1000:
            raise ValidationError("Description must be less than 1000 characters")
        
        return True
    
    def get_all_videos(self):
        """Retrieve all videos from catalog"""
        try:
            start_time = time.time()
            data = self.redis.hgetall(self.catalog_key)
            REDIS_OPS.labels(operation='hgetall', status='success').inc()
            
            videos = [json.loads(video) for video in data.values()]
            duration = time.time() - start_time
            logger.info("Retrieved videos from catalog", video_count=len(videos), duration_seconds=duration)
            return videos
        except redis.RedisError as e:
            REDIS_OPS.labels(operation='hgetall', status='error').inc()
            logger.error("Redis error retrieving videos", error=str(e), operation='hgetall')
            raise RedisConnectionError(f"Failed to retrieve videos: {e}")
        except json.JSONDecodeError as e:
            logger.error(f"JSON decode error: {e}")
            raise ValueError(f"Corrupted data in catalog: {e}")
    
    def get_video_by_id(self, video_id):
        """Get a specific video by ID"""
        try:
            video_data = self.redis.hget(self.catalog_key, video_id)
            REDIS_OPS.labels(operation='hget', status='success').inc()
            
            if not video_data:
                return None
            
            return json.loads(video_data)
        except redis.RedisError as e:
            REDIS_OPS.labels(operation='hget', status='error').inc()
            logger.error(f"Redis error retrieving video {video_id}: {e}")
            raise RedisConnectionError(f"Failed to retrieve video: {e}")
        except json.JSONDecodeError as e:
            logger.error(f"JSON decode error for video {video_id}: {e}")
            raise ValueError(f"Corrupted video data: {e}")
    
    def add_video(self, video_data):
        """Add a new video to the catalog"""
        self.validate_video_data(video_data)
        
        video_id = str(uuid.uuid4())
        video = {
            "video_id": video_id,
            "username": video_data["username"],
            "title": video_data["title"].strip(),
            "description": video_data["description"].strip(),
            "video_url": video_data["video_url"],
        }
        
        try:
            self.redis.hset(self.catalog_key, video_id, json.dumps(video))
            REDIS_OPS.labels(operation='hset', status='success').inc()
            logger.info(f"Added video {video_id} - '{video['title']}' by {video['username']}")
            return video_id
        except redis.RedisError as e:
            REDIS_OPS.labels(operation='hset', status='error').inc()
            logger.error(f"Redis error adding video: {e}")
            raise RedisConnectionError(f"Failed to add video: {e}")

    def delete_video(self, video_id):
        """Delete a video from the catalog."""
        try:
            deleted = self.redis.hdel(self.catalog_key, video_id)
            REDIS_OPS.labels(operation='hdel', status='success').inc()
            return deleted == 1
        except redis.RedisError as e:
            REDIS_OPS.labels(operation='hdel', status='error').inc()
            logger.error("Redis error deleting video", video_id=video_id, error=str(e))
            raise RedisConnectionError(f"Failed to delete video: {e}")


# Initialize service
catalog_service = VideoCatalogService()


def track_metrics(f):
    """Decorator to track request metrics"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        start_time = time.time()
        status = 200
        
        try:
            response = f(*args, **kwargs)
            if isinstance(response, tuple):
                status = response[1]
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
    """Readiness check endpoint - verifies Redis dependency"""
    try:
        catalog_service.redis.ping()
        return jsonify({"status": "ready", "redis": "connected"}), 200
    except Exception as e:
        logger.error(f"Readiness check failed: {e}")
        return jsonify({"status": "not_ready", "error": str(e)}), 503


@app.route('/metrics')
def metrics():
    """Prometheus metrics endpoint"""
    return generate_latest(), 200, {'Content-Type': CONTENT_TYPE_LATEST}


@app.route('/videos', methods=['GET'])
@track_metrics
def get_videos():
    """Retrieve the list of all videos."""
    try:
        videos = catalog_service.get_all_videos()
        return jsonify({"videos": videos}), 200
    except RedisConnectionError as e:
        return jsonify({"error": "Database unavailable", "details": str(e)}), 503
    except ValueError as e:
        return jsonify({"error": "Data corruption detected", "details": str(e)}), 500
    except Exception as e:
        logger.exception("Unexpected error in get_videos")
        return jsonify({"error": "Internal server error"}), 500


@app.route('/videos/<video_id>', methods=['GET'])
@track_metrics
def get_video(video_id):
    """Get details of a specific video."""
    try:
        video = catalog_service.get_video_by_id(video_id)
        
        if not video:
            logger.warning(f"Video {video_id} not found")
            return jsonify({"error": "Video not found"}), 404
        
        logger.info(f"Retrieved video {video_id}")
        return jsonify(video), 200
    except RedisConnectionError as e:
        return jsonify({"error": "Database unavailable", "details": str(e)}), 503
    except ValueError as e:
        return jsonify({"error": "Invalid video data", "details": str(e)}), 500
    except Exception as e:
        logger.exception(f"Unexpected error retrieving video {video_id}")
        return jsonify({"error": "Internal server error"}), 500


@app.route('/videos/<video_id>', methods=['DELETE'])
@track_metrics
def delete_video(video_id):
    """Delete one video from the catalog."""
    try:
        if not catalog_service.delete_video(video_id):
            return jsonify({"error": "Video not found"}), 404
        logger.info("Deleted video from catalog", video_id=video_id)
        return jsonify({"message": "Video deleted"}), 200
    except RedisConnectionError as e:
        return jsonify({"error": "Database unavailable", "details": str(e)}), 503
    except Exception:
        logger.exception("Unexpected error deleting video", video_id=video_id)
        return jsonify({"error": "Internal server error"}), 500


@app.route('/add-video', methods=['POST'])
@track_metrics
def add_video():
    """Add a new video to the catalog"""
    try:
        if not request.json:
            return jsonify({"error": "No JSON data provided"}), 400
        
        video_id = catalog_service.add_video(request.json)
        return jsonify({
            "message": "Video added successfully!",
            "video_id": video_id
        }), 201
    except ValidationError as e:
        logger.warning(f"Validation error: {e}")
        return jsonify({"error": "Invalid input", "details": str(e)}), 400
    except RedisConnectionError as e:
        return jsonify({"error": "Database unavailable", "details": str(e)}), 503
    except Exception as e:
        logger.exception("Unexpected error adding video")
        return jsonify({"error": "Internal server error"}), 500


# Initialize correlation ID middleware
if USE_STRUCTURED_LOGGING:
    correlation_id_middleware(app, logger)

if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=5000)

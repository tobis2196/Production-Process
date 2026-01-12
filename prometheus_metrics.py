# Prometheus Client for Python Services
# Add this to requirements.txt: prometheus-client==0.19.0

from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
from flask import Response
import time
import functools

# Define metrics
REQUEST_COUNT = Counter(
    'http_requests_total',
    'Total HTTP requests',
    ['method', 'endpoint', 'status']
)

REQUEST_LATENCY = Histogram(
    'http_request_duration_seconds',
    'HTTP request latency',
    ['method', 'endpoint']
)

ACTIVE_REQUESTS = Gauge(
    'http_requests_in_progress',
    'Number of requests currently being processed',
    ['method', 'endpoint']
)

REDIS_OPERATIONS = Counter(
    'redis_operations_total',
    'Total Redis operations',
    ['operation', 'status']
)

def track_metrics(f):
    """Decorator to track request metrics"""
    @functools.wraps(f)
    def decorated_function(*args, **kwargs):
        method = request.method
        endpoint = request.endpoint or 'unknown'
        
        ACTIVE_REQUESTS.labels(method=method, endpoint=endpoint).inc()
        start_time = time.time()
        
        try:
            response = f(*args, **kwargs)
            status = response.status_code if hasattr(response, 'status_code') else 200
            REQUEST_COUNT.labels(method=method, endpoint=endpoint, status=status).inc()
            return response
        except Exception as e:
            REQUEST_COUNT.labels(method=method, endpoint=endpoint, status=500).inc()
            raise
        finally:
            REQUEST_LATENCY.labels(method=method, endpoint=endpoint).observe(
                time.time() - start_time
            )
            ACTIVE_REQUESTS.labels(method=method, endpoint=endpoint).dec()
    
    return decorated_function

def metrics_endpoint():
    """Prometheus metrics endpoint"""
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)

def track_redis_operation(operation, success=True):
    """Track Redis operations"""
    status = 'success' if success else 'failure'
    REDIS_OPERATIONS.labels(operation=operation, status=status).inc()

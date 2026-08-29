"""
Structured logging utilities with correlation ID support for microservices.
This enables distributed tracing across service calls.
"""
import logging
import json
import uuid
from datetime import datetime, timezone
from flask import request, g, has_request_context
from functools import wraps


class StructuredLogger:
    """
    JSON-structured logger with correlation ID support
    """
    
    def __init__(self, service_name):
        self.service_name = service_name
        self.logger = logging.getLogger(service_name)
        
        # Configure JSON formatter
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter(service_name))
        
        self.logger.handlers.clear()
        self.logger.addHandler(handler)
        self.logger.setLevel(logging.INFO)
        self.logger.propagate = False
    
    def _add_context(self, extra):
        """Add correlation ID and service context to log record"""
        context = {'service': self.service_name}
        
        if has_request_context():
            context['correlation_id'] = getattr(g, 'correlation_id', None)
            context['endpoint'] = request.endpoint
            context['method'] = request.method
            context['path'] = request.path
        
        if extra:
            context.update(extra)
        
        return context
    
    def info(self, message, **kwargs):
        """Log info level with structured context"""
        self.logger.info(message, extra=self._add_context(kwargs))
    
    def warning(self, message, **kwargs):
        """Log warning level with structured context"""
        self.logger.warning(message, extra=self._add_context(kwargs))
    
    def error(self, message, **kwargs):
        """Log error level with structured context"""
        self.logger.error(message, extra=self._add_context(kwargs))
    
    def exception(self, message, **kwargs):
        """Log exception with structured context"""
        self.logger.exception(message, extra=self._add_context(kwargs))
    
    def debug(self, message, **kwargs):
        """Log debug level with structured context"""
        self.logger.debug(message, extra=self._add_context(kwargs))


class JsonFormatter(logging.Formatter):
    """
    Custom JSON formatter for structured logging
    """
    
    def __init__(self, service_name):
        super().__init__()
        self.service_name = service_name
    
    def format(self, record):
        """Format log record as JSON"""
        log_data = {
            'timestamp': datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z'),
            'service': self.service_name,
            'level': record.levelname,
            'message': record.getMessage(),
            'logger': record.name,
            'module': record.module,
            'function': record.funcName,
            'line': record.lineno
        }
        
        # Add correlation ID if available
        if hasattr(record, 'correlation_id') and record.correlation_id:
            log_data['correlation_id'] = record.correlation_id
        
        # Add request context if available
        if hasattr(record, 'endpoint') and record.endpoint:
            log_data['endpoint'] = record.endpoint
            log_data['method'] = record.method
            log_data['path'] = record.path
        
        # Add exception info if present
        if record.exc_info:
            log_data['exception'] = self.formatException(record.exc_info)
        
        # Add any extra fields
        for key, value in record.__dict__.items():
            if key not in ['name', 'msg', 'args', 'created', 'filename', 'funcName',
                          'levelname', 'lineno', 'module', 'msecs', 'message', 
                          'pathname', 'process', 'processName', 'relativeCreated',
                          'thread', 'threadName', 'exc_info', 'exc_text', 'stack_info',
                          'correlation_id', 'endpoint', 'method', 'path', 'service']:
                log_data[key] = value
        
        return json.dumps(log_data)


def correlation_id_middleware(app, logger=None):
    """
    Flask middleware to generate/extract correlation IDs from requests
    """
    
    @app.before_request
    def before_request():
        """Extract or generate correlation ID before each request"""
        # Try to get correlation ID from header (passed from upstream service)
        correlation_id = request.headers.get('X-Correlation-ID', '').strip()
        
        # If not present, generate a new one
        if not correlation_id or len(correlation_id) > 128:
            correlation_id = str(uuid.uuid4())
        
        # Store in Flask's g object for use throughout the request
        g.correlation_id = correlation_id
        g.request_start_time = datetime.now(timezone.utc)
    
    @app.after_request
    def after_request(response):
        """Add correlation ID to response headers"""
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        response.headers['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=()'
        if hasattr(g, 'correlation_id'):
            response.headers['X-Correlation-ID'] = g.correlation_id
        
        # Log request completion
        if hasattr(g, 'request_start_time'):
            duration = (datetime.now(timezone.utc) - g.request_start_time).total_seconds()
            request_logger = logger or app.logger
            request_fields = {
                'status_code': response.status_code,
                'duration_seconds': round(duration, 6)
            }
            if isinstance(request_logger, StructuredLogger):
                request_logger.info("Request completed", **request_fields)
            else:
                request_fields['correlation_id'] = getattr(g, 'correlation_id', None)
                request_logger.info("Request completed", extra=request_fields)
        
        return response


def propagate_correlation_id():
    """
    Get headers dict with correlation ID for outgoing requests
    Usage: requests.get(url, headers=propagate_correlation_id())
    """
    headers = {}
    if has_request_context() and hasattr(g, 'correlation_id'):
        headers['X-Correlation-ID'] = g.correlation_id
    return headers


def trace_function(func):
    """
    Decorator to trace function execution with correlation ID
    """
    @wraps(func)
    def wrapper(*args, **kwargs):
        logger = logging.getLogger(func.__module__)
        correlation_id = getattr(g, 'correlation_id', None)
        
        logger.info(
            f"Entering {func.__name__}",
            extra={'correlation_id': correlation_id, 'function': func.__name__}
        )
        
        try:
            result = func(*args, **kwargs)
            logger.info(
                f"Exiting {func.__name__}",
                extra={'correlation_id': correlation_id, 'function': func.__name__}
            )
            return result
        except Exception as e:
            logger.error(
                f"Error in {func.__name__}: {str(e)}",
                extra={'correlation_id': correlation_id, 'function': func.__name__}
            )
            raise
    
    return wrapper

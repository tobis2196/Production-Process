from redis.sentinel import Sentinel
import redis
import os
import time
import logging

class HARedisClient:
    def __init__(self, sentinel_hosts=None, master_name='mymaster', password=None):
        self.sentinel_hosts = sentinel_hosts or [
            ('redis-sentinel-1', 26379),
            ('redis-sentinel-2', 26379),
            ('redis-sentinel-3', 26379)
        ]
        self.master_name = master_name
        self.password = password or os.getenv('REDIS_PASSWORD')
        self.connection = None
        self.sentinel = None
        self._setup_logging()
        
    def _setup_logging(self):
        self.logger = logging.getLogger('HARedisClient')
        self.logger.setLevel(logging.INFO)
        handler = logging.StreamHandler()
        formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
        handler.setFormatter(formatter)
        self.logger.addHandler(handler)
    
    def _connect_with_retry(self, is_master=True):
        max_retries = 5
        retry_delay = 2
        
        for attempt in range(max_retries):
            try:
                if not self.sentinel:
                    self.sentinel = Sentinel(
                        self.sentinel_hosts,
                        socket_timeout=0.1,
                        password=self.password
                    )
                
                if is_master:
                    master = self.sentinel.discover_master(self.master_name)
                    self.connection = self.sentinel.master_for(
                        self.master_name,
                        socket_timeout=0.1,
                        password=self.password,
                        decode_responses=True
                    )
                else:
                    slave = self.sentinel.discover_slaves(self.master_name)
                    self.connection = self.sentinel.slave_for(
                        self.master_name,
                        socket_timeout=0.1,
                        password=self.password,
                        decode_responses=True
                    )
                
                self.connection.ping()  # Test connection
                self.logger.info(f"Successfully connected to Redis {'master' if is_master else 'slave'}")
                return True
                
            except (redis.ConnectionError, redis.TimeoutError) as e:
                self.logger.warning(f"Attempt {attempt + 1}/{max_retries} failed: {str(e)}")
                if attempt < max_retries - 1:
                    time.sleep(retry_delay)
                    retry_delay *= 2  # Exponential backoff
                else:
                    self.logger.error(f"Failed to connect to Redis after {max_retries} attempts")
                    raise
    
    def get_connection(self, is_master=True):
        if not self.connection:
            self._connect_with_retry(is_master)
        return self.connection
    
    def execute_with_retry(self, operation, *args, **kwargs):
        max_retries = 3
        retry_delay = 1
        
        for attempt in range(max_retries):
            try:
                return operation(*args, **kwargs)
            except (redis.ConnectionError, redis.TimeoutError) as e:
                self.logger.warning(f"Operation failed attempt {attempt + 1}/{max_retries}: {str(e)}")
                if attempt < max_retries - 1:
                    self._connect_with_retry()  # Try to reconnect
                    time.sleep(retry_delay)
                    retry_delay *= 2
                else:
                    self.logger.error(f"Operation failed after {max_retries} attempts")
                    raise
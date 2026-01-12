import unittest
from ha_redis_client import HARedisClient
import redis
import time
import os
import threading
import logging

class TestRedisFailover(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Setup logging
        logging.basicConfig(level=logging.INFO)
        cls.logger = logging.getLogger(__name__)
        
        # Initialize the HA Redis client
        cls.redis_client = HARedisClient(
            sentinel_hosts=[('redis-sentinel', 26379)],
            master_name='mymaster',
            password=os.getenv('REDIS_PASSWORD', 'your_test_password')
        )
        
    def setUp(self):
        self.redis = self.redis_client.get_connection()
        self.redis.flushdb()
        
    def test_continuous_operation_during_failover(self):
        """Test continuous operation during a simulated failover"""
        success_count = 0
        error_count = 0
        total_operations = 100
        
        def continuous_writes():
            nonlocal success_count, error_count
            for i in range(total_operations):
                try:
                    self.redis_client.execute_with_retry(
                        self.redis.set,
                        f"key_{i}",
                        f"value_{i}"
                    )
                    success_count += 1
                    time.sleep(0.1)  # Small delay between operations
                except Exception as e:
                    self.logger.error(f"Operation failed: {e}")
                    error_count += 1
                    
        # Start continuous writes in a separate thread
        write_thread = threading.Thread(target=continuous_writes)
        write_thread.start()
        
        # Simulate master failure by forcing a reconnection
        time.sleep(5)  # Let some writes happen first
        self.logger.info("Simulating master failure...")
        self.redis_client.connection = None
        
        # Wait for all operations to complete
        write_thread.join()
        
        self.logger.info(f"Successful operations: {success_count}")
        self.logger.info(f"Failed operations: {error_count}")
        
        # Assert that most operations succeeded
        self.assertGreater(success_count, total_operations * 0.8)  # At least 80% success rate
        
    def test_data_consistency_after_failover(self):
        """Test data consistency after a failover event"""
        # Write initial data
        test_data = {f"test_key_{i}": f"test_value_{i}" for i in range(10)}
        for key, value in test_data.items():
            self.redis.set(key, value)
            
        # Force a reconnection to simulate failover
        self.logger.info("Simulating failover...")
        self.redis_client.connection = None
        time.sleep(2)  # Wait for failover
        
        # Get a new connection
        new_redis = self.redis_client.get_connection()
        
        # Verify all data is present and correct
        for key, value in test_data.items():
            self.assertEqual(new_redis.get(key), value)
            
    def test_replica_lag(self):
        """Test replica lag during normal operation"""
        # Write a batch of data
        batch_size = 1000
        self.logger.info(f"Writing {batch_size} keys...")
        
        start_time = time.time()
        for i in range(batch_size):
            self.redis.set(f"lag_test_key_{i}", f"value_{i}")
            
        write_time = time.time() - start_time
        self.logger.info(f"Write time: {write_time:.2f} seconds")
        
        # Get a connection to a replica
        replica = self.redis_client.get_connection(is_master=False)
        
        # Verify data is replicated
        for i in range(batch_size):
            self.assertEqual(
                replica.get(f"lag_test_key_{i}"),
                f"value_{i}"
            )
            
    def tearDown(self):
        """Clean up after each test"""
        self.redis.flushdb()

if __name__ == '__main__':
    unittest.main()
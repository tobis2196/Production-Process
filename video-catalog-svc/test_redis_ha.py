import unittest
from ha_redis_client import HARedisClient
import redis
import time
import os
import json
import uuid

class TestRedisHA(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Initialize the HA Redis client
        cls.redis_client = HARedisClient(
            sentinel_hosts=[('redis-sentinel', 26379)],
            master_name='mymaster',
            password=os.getenv('REDIS_PASSWORD', 'your_test_password')
        )
        
    def setUp(self):
        self.redis = self.redis_client.get_connection()
        # Clear test data before each test
        self.redis.flushdb()
        
    def test_basic_connection(self):
        """Test basic Redis connectivity"""
        self.assertTrue(self.redis.ping())
        
    def test_write_and_read(self):
        """Test basic write and read operations"""
        test_key = f"test:{uuid.uuid4()}"
        test_value = {"name": "Test Video", "url": "http://example.com"}
        
        # Write data
        self.redis.set(test_key, json.dumps(test_value))
        
        # Read data
        retrieved_value = json.loads(self.redis.get(test_key))
        self.assertEqual(test_value, retrieved_value)
        
    def test_data_persistence(self):
        """Test that data persists after reconnection"""
        test_key = f"test:{uuid.uuid4()}"
        test_value = {"name": "Persistent Test", "url": "http://example.com"}
        
        # Write data
        self.redis.set(test_key, json.dumps(test_value))
        
        # Force a new connection
        self.redis = self.redis_client.get_connection()
        
        # Verify data persists
        retrieved_value = json.loads(self.redis.get(test_key))
        self.assertEqual(test_value, retrieved_value)
        
    def test_retry_mechanism(self):
        """Test the retry mechanism works"""
        test_key = f"test:{uuid.uuid4()}"
        test_value = {"name": "Retry Test", "url": "http://example.com"}
        
        # Simulate a failed operation and retry
        def operation():
            return self.redis_client.execute_with_retry(
                self.redis.set,
                test_key,
                json.dumps(test_value)
            )
            
        self.assertIsNone(operation())  # Should succeed
        retrieved_value = json.loads(self.redis.get(test_key))
        self.assertEqual(test_value, retrieved_value)
        
    def test_bulk_operations(self):
        """Test handling multiple operations"""
        test_data = {
            f"test:{uuid.uuid4()}": {"name": f"Video {i}", "url": f"http://example.com/video{i}"}
            for i in range(10)
        }
        
        # Write multiple entries
        for key, value in test_data.items():
            self.redis.set(key, json.dumps(value))
            
        # Read and verify all entries
        for key, value in test_data.items():
            retrieved_value = json.loads(self.redis.get(key))
            self.assertEqual(value, retrieved_value)
            
    def test_error_handling(self):
        """Test error handling capabilities"""
        # Test with invalid data type
        with self.assertRaises(Exception):
            self.redis.incr("non_numeric_key")
            
    def tearDown(self):
        """Clean up after each test"""
        self.redis.flushdb()

if __name__ == '__main__':
    unittest.main()
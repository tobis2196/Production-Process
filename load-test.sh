#!/bin/bash

echo "🚀 Starting Load Test on Video Sharing Microservices..."
echo "=================================================="
echo ""

# Test Video Catalog Service
echo "📹 Testing Video Catalog Service (100 requests)..."
for i in {1..100}; do
  curl -s http://localhost:5001/metrics > /dev/null &
done
wait
echo "✓ Video Catalog test complete"
echo ""

# Test Upload Service
echo "📤 Testing Upload Service (100 requests)..."
for i in {1..100}; do
  curl -s http://localhost:5003/metrics > /dev/null &
done
wait
echo "✓ Upload Service test complete"
echo ""

# Test User Auth Service
echo "🔐 Testing User Auth Service (100 requests)..."
for i in {1..100}; do
  curl -s http://localhost:5004/metrics > /dev/null &
done
wait
echo "✓ User Auth test complete"
echo ""

# Test Video Front Service
echo "🎬 Testing Video Front Service (50 requests)..."
for i in {1..50}; do
  curl -s http://localhost:5002/metrics > /dev/null &
done
wait
echo "✓ Video Front test complete"
echo ""

echo "=================================================="
echo "✅ Load Test Complete!"
echo ""
echo "📊 View results in:"
echo "   - Grafana: http://localhost:3000"
echo "   - Prometheus: http://localhost:9090"
echo "   - Kibana: http://localhost:5601"
echo ""
echo "💡 Check Prometheus query: rate(upload_requests_total[1m])"

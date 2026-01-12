#!/bin/bash

# Function to print section headers
print_header() {
    echo -e "\n\033[1;34m=== $1 ===\033[0m"
    echo "Press Enter to continue..."
    read
}

# Clear screen and start demo
clear
echo -e "\033[1;32mVideo Sharing Platform Demo\033[0m"
echo "Press Enter to start..."
read

# 1. System Overview
print_header "System Overview"
echo "Showing all running services in our Kubernetes cluster..."
kubectl get pods -n video-sharing

# 2. Health Checks
print_header "Health Checks"
echo "Checking Upload Service health..."
curl http://video-sharing.local/upload/health
echo -e "\n\nChecking Catalog Service health..."
curl http://video-sharing.local/catalog/health

# 3. Redis High Availability
print_header "Redis High Availability"
echo "Showing Redis cluster status..."
kubectl exec -n video-sharing redis-0 -- redis-cli info replication

# 4. Current Videos in Catalog
print_header "Current Video Catalog"
echo "Showing current videos in Redis..."
kubectl exec -n video-sharing redis-0 -- redis-cli HGETALL video_catalog

# 5. Upload Demo
print_header "Upload Demo"
echo "Creating test video file..."
echo "test demo content for video sharing platform" > /tmp/demo-video.txt
echo "Uploading test video..."
curl -X POST -F "video=@/tmp/demo-video.txt" \
    -F "title=Demo Video $(date +%H:%M:%S)" \
    -F "description=Demonstration video upload" \
    http://video-sharing.local/upload/add-video

# 6. Verify Upload
print_header "Verifying Upload"
echo "Checking Redis for new video entry..."
kubectl exec -n video-sharing redis-0 -- redis-cli HGETALL video_catalog

# 7. Service Logs
print_header "Service Logs"
echo "Showing recent Upload Service logs..."
kubectl logs -n video-sharing -l app=video-upload --tail=5
echo -e "\nShowing recent Redis logs..."
kubectl logs -n video-sharing redis-0 --tail=5

# End of demo
print_header "Demo Complete"
echo -e "\033[1;32mKey Features Demonstrated:\033[0m"
echo "✓ Microservices Architecture"
echo "✓ Health Monitoring"
echo "✓ Redis High Availability"
echo "✓ Video Upload & Storage"
echo "✓ Logging System"
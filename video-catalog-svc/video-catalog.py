from flask import Flask, request, jsonify
import redis
import json
import uuid

app = Flask(__name__)

# Connect to Redis
try:
    r = redis.Redis(host="video-db", port=6379, decode_responses=True)
    r.ping()  # Test connection
except redis.ConnectionError:
    print("🚨 Redis is not running! Make sure Redis is up before starting Flask.")

@app.route('/videos', methods=['GET'])
def get_videos():
    """
    Retrieve the list of all videos.
    """
    try:
        data = r.hgetall("video_catalog")
        videos = [json.loads(video) for video in data.values()]  # Convert to list
        return jsonify({"videos": videos})
    except Exception as e:
        return jsonify({"error": "Failed to retrieve videos", "details": str(e)}), 500

@app.route('/videos/<video_id>', methods=['GET'])
def get_video(video_id):
    """
    Get details of a specific video.
    """
    try:
        video = r.hget("video_catalog", video_id)
        if video:
            return jsonify(json.loads(video))
        return jsonify({"error": "Video not found"}), 404
    except Exception as e:
        return jsonify({"error": "Failed to retrieve video", "details": str(e)}), 500

@app.route('/add-video', methods=['POST'])
def add_video():
    """
    Add a new video to the catalog.
    """
    try:
        # Validate input
        if not all(key in request.json for key in ["username", "title", "description", "video_url"]):
            return jsonify({"error": "Missing required fields"}), 400

        video = {
            "video_id": str(uuid.uuid4()),  # Generate unique video ID
            "username": request.json["username"],
            "title": request.json["title"],
            "description": request.json["description"],
            "video_url": f"http://localhost:8080/videos/{request.json['video_url']}"
        }

        # Store in Redis
        r.hset("video_catalog", video["video_id"], json.dumps(video))

        return jsonify({"message": "Video added successfully!", "video_id": video["video_id"]})
    except Exception as e:
        return jsonify({"error": "Failed to add video", "details": str(e)}), 500

if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
from flask import Flask, request, jsonify
import redis
import json
import uuid

app = Flask(__name__)

# Connect to Redis
try:
    r = redis.Redis(host="video-db", port=6379, decode_responses=True)
    r.ping()  # Test connection
except redis.ConnectionError:
    print("🚨 Redis is not running! Make sure Redis is up before starting Flask.")

@app.route('/videos', methods=['GET'])
def get_videos():
    """
    Retrieve the list of all videos.
    """
    try:
        data = r.hgetall("video_catalog")
        videos = [json.loads(video) for video in data.values()]  # Convert to list
        return jsonify({"videos": videos})
    except Exception as e:
        return jsonify({"error": "Failed to retrieve videos", "details": str(e)}), 500

@app.route('/videos/<video_id>', methods=['GET'])
def get_video(video_id):
    """
    Get details of a specific video.
    """
    try:
        video = r.hget("video_catalog", video_id)
        if video:
            return jsonify(json.loads(video))
        return jsonify({"error": "Video not found"}), 404
    except Exception as e:
        return jsonify({"error": "Failed to retrieve video", "details": str(e)}), 500

@app.route('/add-video', methods=['POST'])
def add_video():
    """
    Add a new video to the catalog.
    """
    try:
        # Validate input
        if not all(key in request.json for key in ["username", "title", "description", "video_url"]):
            return jsonify({"error": "Missing required fields"}), 400

        video = {
            "video_id": str(uuid.uuid4()),  # Generate unique video ID
            "username": request.json["username"],
            "title": request.json["title"],
            "description": request.json["description"],
            "video_url": f"http://localhost:8080/videos/{request.json['video_url']}"  # Correcting video path
        }

        # Store in Redis
        r.hset("video_catalog", video["video_id"], json.dumps(video))

        return jsonify({"message": "Video added successfully!", "video_id": video["video_id"]})
    except Exception as e:
        return jsonify({"error": "Failed to add video", "details": str(e)}), 500

if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)

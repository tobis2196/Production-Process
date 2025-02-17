import os
import hashlib
import uuid
from flask import Flask, request, jsonify, render_template, redirect, session
import requests

UPLOAD_FOLDER = "/uploads"  # ✅ Absolute path for video storage
THUMBNAIL_FOLDER = "/thumbnails"  # ✅ Absolute path for thumbnails

app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["THUMBNAIL_FOLDER"] = THUMBNAIL_FOLDER
app.secret_key = "supersecretkey"  # Change this for security

# Ensure directories exist
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(THUMBNAIL_FOLDER, exist_ok=True)


def generate_filename(filename):
    """
    Generates a unique filename for uploaded files to prevent overwrites.
    """
    ext = filename.split('.')[-1]
    return f"{uuid.uuid4()}.{ext}"


@app.route('/add-video', methods=['POST'])
def upload_video():
    """
    Uploads a video file and optional thumbnail, then stores metadata.
    """
    if 'username' not in session:
        return redirect("/login")  # Ensure only logged-in users can upload

    if "video" not in request.files:
        return jsonify({"error": "No file part"}), 400

    file = request.files["video"]
    thumbnail = request.files.get("thumbnail")

    if not file or file.filename.strip() == "":
        return jsonify({"error": "No selected file"}), 400

    print("Received file:", file.filename)

    # Generate unique filenames for video and optional thumbnail
    video_filename = generate_filename(file.filename)
    video_path = os.path.join(app.config["UPLOAD_FOLDER"], video_filename)
    file.save(video_path)

    print(f"Video saved at: {video_path}")

    thumbnail_filename = None
    if thumbnail and thumbnail.filename.strip() != "":
        thumbnail_filename = generate_filename(thumbnail.filename)
        thumbnail_path = os.path.join(app.config["THUMBNAIL_FOLDER"], thumbnail_filename)
        thumbnail.save(thumbnail_path)
        print(f"Thumbnail saved at: {thumbnail_path}")

    # Generate URLs for video and thumbnail
    video_url = f"http://localhost:8080/videos/{video_filename}"
    thumbnail_url = f"http://localhost:8080/thumbnails/{thumbnail_filename}" if thumbnail_filename else None

    video_data = {
        "username": session['username'],
        "title": request.form.get("title", "Untitled").strip(),
        "description": request.form.get("description", "").strip(),
        "video_url": video_url,
        "thumbnail_url": thumbnail_url,
    }

    try:
        response = requests.post("http://video-catalog-svc:5000/add-video", json=video_data, timeout=5)
        response.raise_for_status()
    except requests.RequestException as e:
        return jsonify({"error": "Failed to send video metadata", "details": str(e)}), 500

    return redirect("http://localhost:5002/videos")


@app.route('/upload', methods=['GET'])
def upload_page():
    """
    Returns the upload page.
    """
    return render_template('upload.html.j2')


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)

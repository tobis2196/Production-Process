import os
from flask import Flask, request, jsonify, render_template, redirect
import requests
from werkzeug.utils import secure_filename

# Set the correct upload folder where Nginx can serve videos
UPLOAD_FOLDER = "/usr/share/nginx/html/videos"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

@app.route('/add-video', methods=['POST'])
def upload_video():
    """
    Uploads a video file and stores metadata.
    """
    if "video" not in request.files:
        print("🚨 No file uploaded!")  # Debugging output
        return jsonify({"error": "No file uploaded"}), 400

    file = request.files["video"]
    if file.filename.strip() == "":
        print("🚨 Empty filename detected!")  # Debugging output
        return jsonify({"error": "Empty filename"}), 400

    title = request.form['title']
    description = request.form['description']

    # Ensure filename is safe (removes spaces and special characters)
    filename = secure_filename(file.filename)
    file_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
    
    # Save the video file
    file.save(file_path)
    
    # Confirm file is saved
    if not os.path.exists(file_path):
        print("🚨 File was NOT saved correctly!")
        return jsonify({"error": "File upload failed"}), 500

    print(f"✅ Video saved at: {file_path}")  # Debugging output

    # Construct video URL to be served by Nginx
    video_url = f"http://localhost:8080/videos/{filename}"
    username = 'tobzz196'

    video = {
        'username': username,
        'title': title,
        'description': description,
        'video_url': video_url,
    }

    # Send video metadata to video catalog service
    try:
        response = requests.post("http://video-catalog-svc:5000/add-video", json=video, timeout=5)
        response.raise_for_status()  # Raises an error if request fails
    except requests.RequestException as e:
        print(f"🚨 Error sending metadata to catalog: {e}")
        return jsonify({"error": "Failed to update catalog", "details": str(e)}), 500

    print(f"✅ Video metadata sent to catalog: {video_url}")

    # Redirect back to the video list page
    return redirect("http://localhost:5002/videos")

@app.route('/upload', methods=['GET'])
def upload_page():
    """
    Returns the upload page.
    """
    return render_template('upload.html.j2')

if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)

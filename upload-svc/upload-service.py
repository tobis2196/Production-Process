import os
from flask import Flask, request, jsonify, render_template, redirect
import requests


UPLOAD_FOLDER = "uploads"

app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

# Ensure upload directory exists
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

@app.route('/add-video', methods=['POST'])
def upload_video():
    """
    Uploads a video file and stores metadata.
    """
    if "video" not in request.files:
        return jsonify({"error": "No file part"}), 400
    title = request.form['title']
    description = request.form['description']

    file = request.files["video"]
    if file.filename == "":
        return jsonify({"error": "No selected file"}), 400

    video_url = file.filename
    username = 'tobzz196'
    video = {
        'username' :username,
        'title' :title,
        'description' :description,
        'video_url' :video_url,
    }
    # Save file
    file_path = os.path.join(app.config["UPLOAD_FOLDER"], file.filename)
    file.save(file_path)
    requests.post("http://video-catalog-svc:5000/add-video", json=video, timeout=5)
    return redirect('localhost:5002/videos')


@app.route('/upload', methods=['GET'])
def add_product_page():
    '''
    return the add-product page
    '''
    return render_template('upload.html.j2')

if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)

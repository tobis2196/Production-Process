from flask import Flask, render_template, request
import requests

app = Flask(__name__)

VIDEO_CATALOG_SERVICE = "http://video-catalog-svc:5000"

@app.route('/videos')
def video_list():
    """ Fetches video data from the catalog service and renders the HTML page. """
    try:
        response = requests.get(f"{VIDEO_CATALOG_SERVICE}/videos", timeout=5)
        response.raise_for_status()  # Raise exception for HTTP errors
        videos = response.json().get("videos", [])
    except requests.exceptions.RequestException as e:
        videos = []  # Fallback to an empty list if request fails
        print(f"Error fetching videos: {e}")
    
    return render_template("video-front.html.j2", videos=videos)


@app.route('/videos/<video_id>')
def video_detail(video_id):
    """ Fetch a single video's details and render the page. """
    try:
        response = requests.get(f"{VIDEO_CATALOG_SERVICE}/videos/{video_id}")
        response.raise_for_status()
        video = response.json()
        video_url = f"{VIDEO_CATALOG_SERVICE}/static/videos/{video.get('filename')}"
    except requests.exceptions.RequestException as e:
        return "Video not found", 404
    
    return render_template("video-detail.html.j2", video=video, video_url=video_url, comments=video.get("comments", []))


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
from flask import Flask, request, jsonify, url_for, redirect, session
import redis
import json

app = Flask(__name__)

# Connect to Redis
r = redis.Redis(host='comments-db', port=6379, decode_responses=True)

# Add a Comment
@app.route('/add-comment', methods=['POST'])
def add_comment():
    username = session.get('username', 'Guest')  # Use 'Guest' if not logged in
    comment = request.form.get('comment')

    if not comment:
        return "Error: Missing comment.", 400

    save_comment(username, comment)  # Save comment with username (or Guest)
    return redirect(url_for('watch_video', video_title=video_title))

def save_comment(username, comment):
    comment_data = json.dumps({"username": username, "comment": comment})
    r.rpush("comments", comment_data)


# Get Comments for a Video
@app.route('/get-comments/<video_title>', methods=['GET'])
def get_comments(video_title):
    comments = [json.loads(comment) for comment in r.lrange(video_title, 0, -1)]
    return jsonify({"comments": comments})

if __name__ == '__main__':
    app.run(debug=True, host="0.0.0.0", port=5000)

from flask import Flask, request, session, redirect, render_template, jsonify
from flask_session import Session
import redis

app = Flask(__name__, static_folder="static", template_folder="templates")
app.secret_key = "super_secret_key"  # Change this in production!
app.config['SESSION_TYPE'] = 'redis'
app.config['SESSION_PERMANENT'] = False
app.config['SESSION_USE_SIGNER'] = True
app.config['SESSION_KEY_PREFIX'] = 'ttube:'
app.config['SESSION_REDIS'] = redis.Redis(
    host=os.getenv('REDIS_HOST', 'video-db'),
    port=int(os.getenv('REDIS_PORT', 6379)),
    password=os.getenv('REDIS_PASSWORD', None),
    db=1
)
Session(app)

@app.route('/health')
def health_check():
    """Health check endpoint for Kubernetes liveness probe"""
    return jsonify({"status": "healthy"}), 200

@app.route('/ready')
def readiness_check():
    """Readiness check endpoint - verifies dependencies"""
    try:
        # Check if session management is working
        test_redis = app.config['SESSION_REDIS']
        test_redis.ping()
        return jsonify({"status": "ready", "redis": "connected"}), 200
    except Exception as e:
        return jsonify({"status": "not_ready", "error": str(e)}), 503

# In-memory storage for user data (for demonstration purposes)
users = {}
# In-memory storage for user data (for demonstration purposes)
# ---------------------- USER SIGNUP ----------------------
@app.route('/register', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        if username in users:
            return render_template('register.html.j2', error="User already exists. Please login instead.")

        users[username] = {"password": password}
        session['username'] = username  # Log in the user after sign-up
        return redirect('http://localhost:85/videos')  # Redirect to videos after successful signup

    return render_template('register.html.j2')

# ---------------------- USER LOGIN ----------------------
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        user_info = users.get(username)
        if not user_info:
            return render_template('login.html.j2', error="User not found. Please register first.")

        if user_info['password'] == password:
            session['username'] = username
            return redirect('http://localhost:85/videos')  

        return render_template('login.html.j2', error="Invalid password. Please try again.")

    return render_template('login.html.j2')

@app.route('/logout')
def logout():
    session.pop('username', None)  # ✅ Remove user session
    return redirect('/login')

@app.route('/')
def home():
    return redirect('/register')  # ✅ Redirect to Sign-Up first

if __name__ == '__main__':
    app.run(debug=True, host="0.0.0.0", port=5000)
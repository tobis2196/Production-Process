from flask import Flask, request, session, redirect, render_template

app = Flask(__name__, static_folder="static", template_folder="templates")
app.secret_key = "super_secret_key"  # Change this in production!
app.config['SESSION_TYPE'] = 'filesystem'

# In-memory storage for user data (for demonstration purposes)
users = {}

# ---------------------- USER SIGNUP ----------------------
@app.route('/register', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        if username in users:
            return "User already exists", 400  # Prevent duplicate users

        users[username] = {"password": password}
        session['username'] = username  # Log in the user after sign-up
        return redirect('/login')  # Redirect to login page after sign-up

    return render_template('register.html.j2')

# ---------------------- USER LOGIN ----------------------
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        user_info = users.get(username)
        if not user_info:
            return redirect('/register')  # Redirect to sign-up if user doesn't exist

        if user_info['password'] == password:
            session['username'] = username
            return redirect('http://localhost:5002/videos')  

        return "Invalid credentials", 401  # Authentication failed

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
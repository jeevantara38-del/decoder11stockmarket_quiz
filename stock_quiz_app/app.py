import os
import sqlite3
import random
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "DECODER_SUPER_SECRET_KEY_2026"

DATABASE = os.path.join(app.root_path, "users.db")

def get_db():
    conn = sqlite3.connect(DATABASE, timeout=30.0)
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
    except Exception:
        pass
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with sqlite3.connect(DATABASE) as conn:
        cursor = conn.cursor()
        
        # Create users table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fullname TEXT NOT NULL,
            phone TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            upi_id TEXT DEFAULT NULL,
            payment_number TEXT DEFAULT NULL,
            role TEXT DEFAULT 'user'
        )
        """)
        
        # Create quiz_questions table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS quiz_questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            question TEXT NOT NULL,
            option1 TEXT NOT NULL,
            option2 TEXT NOT NULL,
            option3 TEXT NOT NULL,
            option4 TEXT NOT NULL,
            correct_answer INTEGER NOT NULL
        )
        """)
        
        # Create quiz_settings table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS quiz_settings (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            is_active INTEGER DEFAULT 0,
            time_limit INTEGER DEFAULT 300,
            prize_pool REAL DEFAULT 1000.00
        )
        """)
        
        # Ensure default row in settings exists
        cursor.execute("""
        INSERT OR IGNORE INTO quiz_settings (id, is_active, time_limit, prize_pool)
        VALUES (1, 0, 300, 1000.00)
        """)
        
        # Create quiz_attempts table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS quiz_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            score INTEGER NOT NULL,
            time_taken INTEGER NOT NULL,
            submitted_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
        """)
        
        # Create transactions table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            amount REAL NOT NULL,
            status TEXT DEFAULT 'Pending',
            date DATETIME DEFAULT CURRENT_TIMESTAMP,
            utr_id TEXT DEFAULT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
        """)
        
        # Seed default admin user if none exists
        cursor.execute("SELECT COUNT(*) FROM users WHERE role = 'admin'")
        if cursor.fetchone()[0] == 0:
            admin_pass = generate_password_hash("DECODER@2026")
            # Clear any conflicting standard user with phone 9999999999 first
            cursor.execute("DELETE FROM users WHERE phone = '9999999999'")
            cursor.execute(
                "INSERT INTO users (fullname, phone, password, role) VALUES ('Admin Console', '9999999999', ?, 'admin')",
                (admin_pass,)
            )

        # Seed Jeevan Kumar user if none exists
        cursor.execute("SELECT COUNT(*) FROM users WHERE phone = 'jeevan@gmail.com'")
        if cursor.fetchone()[0] == 0:
            user_pass = generate_password_hash("google_auth_dummy_pass")
            cursor.execute(
                "INSERT INTO users (fullname, phone, password, role) VALUES ('Jeevan Kumar', 'jeevan@gmail.com', ?, 'user')",
                (user_pass,)
            )

        # Seed Demo Trader user if none exists
        cursor.execute("SELECT COUNT(*) FROM users WHERE phone = 'demotrader@decoder.com'")
        if cursor.fetchone()[0] == 0:
            user_pass = generate_password_hash("google_auth_dummy_pass")
            cursor.execute(
                "INSERT INTO users (fullname, phone, password, role) VALUES ('Demo Trader', 'demotrader@decoder.com', ?, 'user')",
                (user_pass,)
            )
            
        conn.commit()

# Initialize DB when import happens
init_db()

# Decorators for auth check
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            flash("Please login to access this page.", "danger")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get("admin") or session.get("role") != "admin":
            flash("Admin access required.", "danger")
            return redirect(url_for("admin_login"))
        return f(*args, **kwargs)
    return decorated_function

# Standard Routes
@app.route("/")
def index():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))

@app.route("/register", methods=["GET", "POST"])
def register():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        fullname = request.form.get("fullname").strip()
        phone = request.form.get("phone").strip()
        password = request.form.get("password")
        
        if not fullname or not phone or not password:
            flash("All fields are required.", "danger")
            return redirect(url_for("register"))
            
        if len(fullname) < 2:
            flash("Full name must be at least 2 characters long.", "danger")
            return redirect(url_for("register"))
            
        if not phone.isdigit() or len(phone) != 10:
            flash("Please enter a valid 10-digit phone number.", "danger")
            return redirect(url_for("register"))
            
        hashed_password = generate_password_hash(password)
        
        try:
            db = get_db()
            cursor = db.cursor()
            cursor.execute(
                "INSERT INTO users (fullname, phone, password, role) VALUES (?, ?, ?, 'user')",
                (fullname, phone, hashed_password)
            )
            db.commit()
            
            # Log in automatically after registration
            cursor.execute("SELECT * FROM users WHERE phone = ?", (phone,))
            user = cursor.fetchone()
            session["user_id"] = user["id"]
            session["fullname"] = user["fullname"]
            session["phone"] = user["phone"]
            session["role"] = user["role"]
            
            flash("Account registered successfully! Welcome to DECODER.", "success")
            return redirect(url_for("dashboard"))
        except sqlite3.IntegrityError:
            flash("Phone number is already registered.", "danger")
            return redirect(url_for("register"))
            
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT fullname, phone, role FROM users WHERE role != 'admin' ORDER BY id DESC")
    users_list = cursor.fetchall()
    return render_template("register.html", users_list=users_list)

@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        phone = request.form.get("phone").strip()
        password = request.form.get("password")
        
        if not phone or not password:
            flash("Please enter both phone number and password.", "danger")
            return redirect(url_for("login"))
            
        db = get_db()
        cursor = db.cursor()
        cursor.execute("SELECT * FROM users WHERE phone = ?", (phone,))
        user = cursor.fetchone()
        
        if user and check_password_hash(user["password"], password):
            session["user_id"] = user["id"]
            session["fullname"] = user["fullname"]
            session["phone"] = user["phone"]
            session["role"] = user["role"]
            
            # Admin role handling helper
            if user["role"] == "admin":
                session["admin"] = True
                
            flash("Welcome back, " + user["fullname"] + "!", "success")
            return redirect(url_for("dashboard"))
        else:
            flash("Invalid phone number or password.", "danger")
            return redirect(url_for("login"))
            
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT fullname, phone, role FROM users WHERE role != 'admin' ORDER BY id DESC")
    users_list = cursor.fetchall()
    return render_template("login.html", users_list=users_list)

@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out successfully.", "success")
    return redirect(url_for("login"))

@app.route("/forgot_password", methods=["GET", "POST"])
def forgot_password():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
        
    if request.method == "POST":
        fullname = request.form.get("fullname").strip()
        phone = request.form.get("phone").strip()
        new_password = request.form.get("new_password")
        confirm_password = request.form.get("confirm_password")
        
        if not fullname or not phone or not new_password or not confirm_password:
            flash("All fields are required.", "danger")
            return redirect(url_for("forgot_password"))
            
        if new_password != confirm_password:
            flash("Passwords do not match.", "danger")
            return redirect(url_for("forgot_password"))
            
        db = get_db()
        cursor = db.cursor()
        
        # Verify if user exists with this fullname AND phone
        cursor.execute("SELECT * FROM users WHERE fullname = ? AND phone = ?", (fullname, phone))
        user = cursor.fetchone()
        
        if not user:
            flash("No account matches these details.", "danger")
            return redirect(url_for("forgot_password"))
            
        # Update password
        hashed_password = generate_password_hash(new_password)
        cursor.execute("UPDATE users SET password = ? WHERE id = ?", (hashed_password, user["id"]))
        db.commit()
        
        flash("Password reset successfully! Please log in with your new credentials.", "success")
        return redirect(url_for("login"))
        
    return render_template("forgot_password.html")

@app.context_processor
def inject_google_client_id():
    return {
        "google_client_id": os.environ.get("GOOGLE_CLIENT_ID", "YOUR_GOOGLE_CLIENT_ID.apps.googleusercontent.com")
    }

@app.route("/api/auth/google", methods=["POST"])
def api_auth_google():
    data = request.get_json() or {}
    credential = data.get("credential")
    
    email = None
    name = None
    
    if credential:
        # Verify Google JWT token using Google's tokeninfo endpoint
        import urllib.request
        import urllib.parse
        import json
        try:
            tokeninfo_url = f"https://oauth2.googleapis.com/tokeninfo?id_token={urllib.parse.quote(credential)}"
            req = urllib.request.Request(tokeninfo_url)
            with urllib.request.urlopen(req) as response:
                token_data = json.loads(response.read().decode())
                
            # Verify issuer
            if token_data.get("iss") not in ["accounts.google.com", "https://accounts.google.com"]:
                return jsonify({"success": False, "message": "Invalid token issuer."}), 400
                
            # Retrieve profile details
            email = token_data.get("email")
            name = token_data.get("name")
            
            if not email or not name:
                return jsonify({"success": False, "message": "Failed to retrieve Google profile information."}), 400
                
        except Exception as e:
            return jsonify({"success": False, "message": f"Token verification failed: {str(e)}"}), 400
    else:
        # Fallback to mock/demo sign-in details if credential is not provided
        email = data.get("email")
        name = data.get("name")
        
        if not email or not name:
            return jsonify({"success": False, "message": "Missing credentials."}), 400
            
    db = get_db()
    cursor = db.cursor()
    
    # Check if user with this email (stored in phone column) exists
    cursor.execute("SELECT * FROM users WHERE phone = ?", (email,))
    user = cursor.fetchone()
    
    if not user:
        # Create a new user for Google Sign-In
        hashed_password = generate_password_hash("google_auth_dummy_pass")
        try:
            cursor.execute(
                "INSERT INTO users (fullname, phone, password, role) VALUES (?, ?, ?, 'user')",
                (name, email, hashed_password)
            )
            db.commit()
            cursor.execute("SELECT * FROM users WHERE phone = ?", (email,))
            user = cursor.fetchone()
        except sqlite3.IntegrityError:
            return jsonify({"success": False, "message": "Registration failed."}), 400
            
    # Set user session
    session["user_id"] = user["id"]
    session["fullname"] = user["fullname"]
    session["phone"] = user["phone"]
    session["role"] = user["role"]
    
    if user["role"] == "admin":
        session["admin"] = True
        
    return jsonify({"success": True, "message": f"Welcome back, {user['fullname']}!"})

@app.route("/dashboard")
@login_required
def dashboard():
    db = get_db()
    cursor = db.cursor()
    
    # Get user profile info
    cursor.execute("SELECT * FROM users WHERE id = ?", (session["user_id"],))
    user_info = cursor.fetchone()
    
    # Get current quiz settings
    cursor.execute("SELECT * FROM quiz_settings WHERE id = 1")
    settings = cursor.fetchone()
    
    # Get user's attempts
    cursor.execute("""
        SELECT * FROM quiz_attempts
        WHERE user_id = ?
        ORDER BY submitted_at DESC
    """, (session["user_id"],))
    attempts = cursor.fetchall()
    
    # Check if user already attempted the active quiz (if active)
    has_attempted_active = False
    if settings and settings["is_active"] == 1:
        cursor.execute("""
            SELECT COUNT(*) as count FROM quiz_attempts
            WHERE user_id = ? AND datetime(submitted_at) >= datetime('now', '-1 day')
        """, (session["user_id"],))
        # Wait, a simple and strict approach is check if any attempts exist.
        # But if the admin starts and stops quiz, we check if they have taken the quiz during this active window.
        # To make it secure, we can check if they have any attempt. For simplicity, since there is only one active quiz at a time:
        cursor.execute("SELECT COUNT(*) as count FROM quiz_attempts WHERE user_id = ?", (session["user_id"],))
        has_attempted_active = cursor.fetchone()["count"] > 0
    
    # Get Leaderboard: best attempt per user, ordered by score DESC, time_taken ASC, submitted_at ASC
    cursor.execute("""
        SELECT u.id as user_id, u.fullname, u.phone, MAX(qa.score) as top_score, MIN(qa.time_taken) as best_time, qa.submitted_at
        FROM quiz_attempts qa
        JOIN users u ON qa.user_id = u.id
        WHERE u.role != 'admin'
        GROUP BY qa.user_id
        ORDER BY top_score DESC, best_time ASC, qa.submitted_at ASC
        LIMIT 10
    """)
    leaderboard = cursor.fetchall()
    
    # Get User's Reward/Transaction History
    cursor.execute("""
        SELECT * FROM transactions
        WHERE user_id = ?
        ORDER BY date DESC
    """, (session["user_id"],))
    transactions = cursor.fetchall()
    
    # Total earnings
    cursor.execute("""
        SELECT SUM(amount) as total FROM transactions
        WHERE user_id = ? AND status = 'Approved'
    """, (session["user_id"],))
    total_earnings = cursor.fetchone()["total"] or 0.0
    
    return render_template(
        "dashboard.html",
        user=user_info,
        settings=settings,
        attempts=attempts,
        has_attempted_active=has_attempted_active,
        leaderboard=leaderboard,
        transactions=transactions,
        total_earnings=total_earnings
    )

@app.route("/api/user/upi", methods=["POST"])
@login_required
def update_upi():
    upi_id = request.form.get("upi_id", "").strip()
    payment_number = request.form.get("payment_number", "").strip()
    
    if not upi_id and not payment_number:
        return jsonify({"success": False, "message": "At least one payment detail is required."}), 400
        
    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        "UPDATE users SET upi_id = ?, payment_number = ? WHERE id = ?",
        (upi_id if upi_id else None, payment_number if payment_number else None, session["user_id"])
    )
    db.commit()
    return jsonify({"success": True, "message": "Payment details updated successfully!"})

@app.route("/quiz")
@login_required
def quiz():
    db = get_db()
    cursor = db.cursor()
    
    # Check if quiz is active
    cursor.execute("SELECT * FROM quiz_settings WHERE id = 1")
    settings = cursor.fetchone()
    if not settings or settings["is_active"] == 0:
        flash("There is no active quiz right now.", "warning")
        return redirect(url_for("dashboard"))
        
    # Check if already attempted
    cursor.execute("SELECT COUNT(*) as count FROM quiz_attempts WHERE user_id = ?", (session["user_id"],))
    if cursor.fetchone()["count"] > 0:
        flash("You have already participated in this quiz.", "warning")
        return redirect(url_for("dashboard"))
        
    return render_template("quiz.html", settings=settings)

# JSON API for Quiz execution
import base64

def obfuscate_answer(ans):
    # Obfuscate answer (ans * 13 + 7), base64 encoded
    val_str = str(ans * 13 + 7).encode("utf-8")
    return base64.b64encode(val_str).decode("utf-8")

@app.route("/api/ping", methods=["GET"])
def api_ping():
    return jsonify({"status": "ok"})

@app.route("/api/quiz/start", methods=["POST"])
@login_required
def api_start_quiz():
    db = get_db()
    cursor = db.cursor()
    
    # Validate quiz active
    cursor.execute("SELECT * FROM quiz_settings WHERE id = 1")
    settings = cursor.fetchone()
    if not settings or settings["is_active"] == 0:
        return jsonify({"success": False, "message": "Quiz is not active."}), 400
        
    # Check if already attempted
    cursor.execute("SELECT COUNT(*) as count FROM quiz_attempts WHERE user_id = ?", (session["user_id"],))
    if cursor.fetchone()[0] > 0:
        return jsonify({"success": False, "message": "You have already attempted the quiz."}), 400
        
    # Load questions, randomize order
    cursor.execute("SELECT id, question, option1, option2, option3, option4, correct_answer FROM quiz_questions")
    questions = cursor.fetchall()
    
    if not questions:
        return jsonify({"success": False, "message": "No questions available in the database."}), 404
        
    # Format questions and randomize options
    formatted_questions = []
    for q in questions:
        options = [
            {"index": 1, "text": q["option1"]},
            {"index": 2, "text": q["option2"]},
            {"index": 3, "text": q["option3"]},
            {"index": 4, "text": q["option4"]}
        ]
        random.shuffle(options) # Randomize option sequence
        
        # Obfuscate correct answer
        correct_enc = obfuscate_answer(q["correct_answer"])
        
        formatted_questions.append({
            "id": q["id"],
            "question": q["question"],
            "options": options,
            "correct_enc": correct_enc
        })
        
    # Shuffle question order
    random.shuffle(formatted_questions)
    
    # Save quiz start time and question ordering in session for verification
    session["quiz_start_time"] = datetime.now().isoformat()
    session["quiz_questions_sent"] = [q["id"] for q in formatted_questions]
    
    return jsonify({
        "success": True,
        "quiz_id": settings["id"] if settings else 1,
        "questions": formatted_questions,
        "time_limit": settings["time_limit"]
    })

@app.route("/api/quiz/sync_answers", methods=["POST"])
@login_required
def api_sync_answers():
    data = request.get_json() or {}
    user_answers = data.get("answers", {})
    if "quiz_answers" not in session:
        session["quiz_answers"] = {}
    
    # Store answers string-keyed
    for k, v in user_answers.items():
        session["quiz_answers"][str(k)] = v
    session.modified = True
    return jsonify({"success": True})

@app.route("/api/quiz/submit", methods=["POST"])
@login_required
def api_submit_quiz():
    db = get_db()
    cursor = db.cursor()
    
    # Check duplicate submission again
    cursor.execute("SELECT COUNT(*) as count FROM quiz_attempts WHERE user_id = ?", (session["user_id"],))
    if cursor.fetchone()[0] > 0:
        return jsonify({"success": False, "message": "Duplicate submission detected."}), 400
        
    # Get answers from POST data
    user_answers = request.json.get("answers", {}) # Format: {"question_id": selected_option_index}
    if not user_answers:
        user_answers = session.get("quiz_answers", {})
    
    # Calculate time taken
    start_time_str = session.get("quiz_start_time")
    if start_time_str:
        start_time = datetime.fromisoformat(start_time_str)
        time_taken = int((datetime.now() - start_time).total_seconds())
    else:
        # Fallback for offline sync / page reload where session start_time is missing
        time_taken = request.json.get("time_taken")
        if time_taken is None:
            time_taken = 300
        else:
            try:
                time_taken = int(time_taken)
            except ValueError:
                time_taken = 300
    
    # Fetch quiz settings to check timer threshold
    cursor.execute("SELECT time_limit FROM quiz_settings WHERE id = 1")
    settings = cursor.fetchone()
    max_allowed_time = settings["time_limit"] + 60 # Allow 60 seconds buffer for offline syncs and network latency
    
    # Calculate Score
    score = 0
    sent_questions = session.get("quiz_questions_sent", [])
    if not sent_questions:
        # Fallback if session is lost: use keys from user answers
        sent_questions = [int(k) for k in user_answers.keys() if k.isdigit()]
        
    if not sent_questions:
        return jsonify({"success": False, "message": "No answers submitted or invalid session."}), 400
        
    # Fetch correct answers
    placeholders = ",".join("?" for _ in sent_questions)
    cursor.execute(f"SELECT id, correct_answer FROM quiz_questions WHERE id IN ({placeholders})", sent_questions)
    correct_answers_map = {row["id"]: row["correct_answer"] for row in cursor.fetchall()}
    
    for q_id_str, selected_index in user_answers.items():
        try:
            q_id = int(q_id_str)
        except ValueError:
            continue
            
        if q_id in correct_answers_map:
            # Check if selected index matches correct index
            if int(selected_index) == correct_answers_map[q_id]:
                score += 1
                
    # Check if client time taken is overly massive
    if time_taken > max_allowed_time:
        time_taken = max_allowed_time
    if time_taken < 1:
        time_taken = 1
        
    # Insert attempt
    cursor.execute(
        "INSERT INTO quiz_attempts (user_id, score, time_taken) VALUES (?, ?, ?)",
        (session["user_id"], score, time_taken)
    )
    db.commit()
    
    # Clear quiz session data
    session.pop("quiz_start_time", None)
    session.pop("quiz_questions_sent", None)
    session.pop("quiz_answers", None)
    
    return jsonify({
        "success": True,
        "score": score,
        "total": len(sent_questions),
        "time_taken": time_taken
    })


# SECRET ADMIN SYSTEM
@app.route("/decoder_admin_2026_secret", methods=["GET", "POST"])
def admin_login():
    if session.get("admin") and session.get("role") == "admin":
        return redirect(url_for("admin_dashboard"))
        
    if request.method == "POST":
        secret_key = request.form.get("secret_key")
        if secret_key == "DECODER@2026":
            db = get_db()
            cursor = db.cursor()
            cursor.execute("SELECT * FROM users WHERE role = 'admin' LIMIT 1")
            admin_user = cursor.fetchone()
            if admin_user:
                session["admin"] = True
                session["user_id"] = admin_user["id"]
                session["fullname"] = admin_user["fullname"]
                session["phone"] = admin_user["phone"]
                session["role"] = admin_user["role"]
                flash("Admin authenticated successfully.", "success")
                return redirect(url_for("admin_dashboard"))
            else:
                flash("Admin user not found in database.", "danger")
                return redirect(url_for("admin_login"))
        else:
            flash("Invalid Secret Key. Access Denied.", "danger")
            return redirect(url_for("admin_login"))
            
    return render_template("admin_login.html")


@app.route("/api/admin/users/create", methods=["POST"])
@admin_required
def api_admin_create_user():
    db = get_db()
    cursor = db.cursor()
    
    # Generate unique placeholder phone to avoid unique key crash
    temp_phone = str(random.randint(1100000000, 1999999999))
    while True:
        cursor.execute("SELECT COUNT(*) FROM users WHERE phone = ?", (temp_phone,))
        if cursor.fetchone()[0] == 0:
            break
        temp_phone = str(random.randint(1100000000, 1999999999))
        
    placeholder_pass = generate_password_hash("default_pass")
    
    try:
        cursor.execute(
            "INSERT INTO users (fullname, phone, password, role) VALUES (?, ?, ?, 'user')",
            ("New User", temp_phone, placeholder_pass)
        )
        db.commit()
        
        # Get the newly created user's ID
        new_id = cursor.lastrowid
        return jsonify({
            "success": True,
            "user": {
                "id": new_id,
                "fullname": "New User",
                "phone": temp_phone,
                "upi_id": "",
                "payment_number": "",
                "role": "user"
            }
        })
    except sqlite3.IntegrityError as e:
        return jsonify({"success": False, "message": f"Database insertion failed: {str(e)}"}), 400


@app.route("/api/admin/users/update", methods=["POST"])
@admin_required
def api_admin_update_user():
    data = request.get_json() or {}
    user_id = data.get("user_id")
    field = data.get("field")
    value = data.get("value", "").strip()
    
    if not user_id or not field:
        return jsonify({"success": False, "message": "Missing required fields."}), 400
        
    allowed_fields = ["fullname", "phone", "upi_id", "payment_number", "role"]
    if field not in allowed_fields:
        return jsonify({"success": False, "message": f"Modification of '{field}' is restricted."}), 400
        
    # Check phone validation
    if field == "phone":
        if not value:
            return jsonify({"success": False, "message": "Phone number/Email cannot be empty."}), 400
        if "@" not in value:
            if not value.isdigit() or len(value) != 10:
                return jsonify({"success": False, "message": "Please enter a valid 10-digit phone number."}), 400
        
    if field == "fullname":
        if not value:
            return jsonify({"success": False, "message": "Name cannot be empty."}), 400
        if len(value) < 2:
            return jsonify({"success": False, "message": "Name must be at least 2 characters long."}), 400
        
    db = get_db()
    cursor = db.cursor()
    
    # Check if changing admin role
    cursor.execute("SELECT role FROM users WHERE id = ?", (user_id,))
    target_user = cursor.fetchone()
    if not target_user:
        return jsonify({"success": False, "message": "User not found."}), 404
        
    # Prevent removing last admin role
    if field == "role" and target_user["role"] == "admin" and value != "admin":
        cursor.execute("SELECT COUNT(*) FROM users WHERE role = 'admin'")
        if cursor.fetchone()[0] <= 1:
            return jsonify({"success": False, "message": "Cannot demote the last remaining administrator."}), 400
            
    try:
        # UPI or Payment phone can be null if empty
        val_to_save = None if (field in ["upi_id", "payment_number"] and not value) else value
        cursor.execute(f"UPDATE users SET {field} = ? WHERE id = ?", (val_to_save, user_id))
        db.commit()
        return jsonify({"success": True})
    except sqlite3.IntegrityError:
        return jsonify({"success": False, "message": "Phone number/Email already registered to another user."}), 400


@app.route("/api/admin/users/delete/<int:user_id>", methods=["POST"])
@admin_required
def api_admin_delete_user(user_id):
    if user_id == session.get("user_id"):
        return jsonify({"success": False, "message": "You cannot delete your own logged-in admin account."}), 400
        
    db = get_db()
    cursor = db.cursor()
    
    # Prevent deleting last admin
    cursor.execute("SELECT role FROM users WHERE id = ?", (user_id,))
    target_user = cursor.fetchone()
    if target_user and target_user["role"] == "admin":
        cursor.execute("SELECT COUNT(*) FROM users WHERE role = 'admin'")
        if cursor.fetchone()[0] <= 1:
            return jsonify({"success": False, "message": "Cannot delete the last remaining administrator."}), 400
            
    # Delete associated records
    cursor.execute("DELETE FROM quiz_attempts WHERE user_id = ?", (user_id,))
    cursor.execute("DELETE FROM transactions WHERE user_id = ?", (user_id,))
    cursor.execute("DELETE FROM users WHERE id = ?", (user_id,))
    db.commit()
    
    return jsonify({"success": True})


@app.route("/api/admin/attempts/update", methods=["POST"])
@admin_required
def api_admin_update_attempt():
    data = request.get_json() or {}
    attempt_id = data.get("attempt_id")
    score = data.get("score")
    time_taken = data.get("time_taken")
    
    if attempt_id is None or score is None or time_taken is None:
        return jsonify({"success": False, "message": "Missing score, time, or attempt ID."}), 400
        
    try:
        score = int(score)
        time_taken = int(time_taken)
        if score < 0:
            return jsonify({"success": False, "message": "Score cannot be negative."}), 400
        if time_taken < 1:
            return jsonify({"success": False, "message": "Duration must be at least 1 second."}), 400
    except ValueError:
        return jsonify({"success": False, "message": "Score and duration must be integers."}), 400
        
    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        "UPDATE quiz_attempts SET score = ?, time_taken = ? WHERE id = ?",
        (score, time_taken, attempt_id)
    )
    db.commit()
    return jsonify({"success": True})


@app.route("/api/admin/attempts/delete/<int:attempt_id>", methods=["POST"])
@admin_required
def api_admin_delete_attempt(attempt_id):
    db = get_db()
    cursor = db.cursor()
    cursor.execute("DELETE FROM quiz_attempts WHERE id = ?", (attempt_id,))
    db.commit()
    return jsonify({"success": True})


@app.route("/admin")
@admin_required
def admin_dashboard():
    db = get_db()
    cursor = db.cursor()
    
    # Fetch quiz settings
    cursor.execute("SELECT * FROM quiz_settings WHERE id = 1")
    settings = cursor.fetchone()
    
    # Fetch all questions
    cursor.execute("SELECT * FROM quiz_questions ORDER BY id DESC")
    questions = cursor.fetchall()
    
    # Fetch all users
    cursor.execute("SELECT * FROM users ORDER BY id DESC")
    participants = cursor.fetchall()
    
    # Fetch scores/attempts sorted by best performers (leaderboard format)
    cursor.execute("""
        SELECT qa.id as attempt_id, u.id as user_id, u.fullname, u.phone, u.role as role, qa.score, qa.time_taken, qa.submitted_at
        FROM quiz_attempts qa
        JOIN users u ON qa.user_id = u.id
        ORDER BY qa.score DESC, qa.time_taken ASC, qa.submitted_at ASC
    """)
    attempts = cursor.fetchall()
    
    # Fetch transaction ledger
    cursor.execute("""
        SELECT t.id as transaction_id, u.fullname, u.phone, u.role as role, t.amount, t.status, t.date, t.utr_id
        FROM transactions t
        JOIN users u ON t.user_id = u.id
        ORDER BY t.date DESC
    """)
    transactions = cursor.fetchall()
    
    return render_template(
        "admin_dashboard.html",
        settings=settings,
        questions=questions,
        participants=participants,
        attempts=attempts,
        transactions=transactions
    )

@app.route("/admin/quiz/toggle", methods=["POST"])
@admin_required
def admin_toggle_quiz():
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT is_active FROM quiz_settings WHERE id = 1")
    current_status = cursor.fetchone()["is_active"]
    
    new_status = 1 if current_status == 0 else 0
    cursor.execute("UPDATE quiz_settings SET is_active = ? WHERE id = 1", (new_status,))
    
    # Optional: If stopping quiz, we could auto-calculate winners, but keeping it manual payout for flexibility
    db.commit()
    
    status_str = "started" if new_status == 1 else "stopped"
    flash(f"Quiz status updated. The quiz has been {status_str}!", "success")
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/quiz/settings", methods=["POST"])
@admin_required
def admin_update_settings():
    time_limit = request.form.get("time_limit", type=int)
    prize_pool = request.form.get("prize_pool", type=float)
    
    if not time_limit or time_limit < 10 or prize_pool is None or prize_pool < 0:
        flash("Invalid settings values. Timer must be at least 10s and Prize Pool must be positive.", "danger")
        return redirect(url_for("admin_dashboard"))
        
    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        "UPDATE quiz_settings SET time_limit = ?, prize_pool = ? WHERE id = 1",
        (time_limit, prize_pool)
    )
    db.commit()
    flash("Settings updated successfully.", "success")
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/questions/add", methods=["POST"])
@admin_required
def admin_add_question():
    question = request.form.get("question").strip()
    option1 = request.form.get("option1").strip()
    option2 = request.form.get("option2").strip()
    option3 = request.form.get("option3").strip()
    option4 = request.form.get("option4").strip()
    correct_answer = request.form.get("correct_answer", type=int)
    
    if not question or not option1 or not option2 or not option3 or not option4 or correct_answer not in [1, 2, 3, 4]:
        flash("All question fields are required, and correct answer must be between 1 and 4.", "danger")
        return redirect(url_for("admin_dashboard"))
        
    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        "INSERT INTO quiz_questions (question, option1, option2, option3, option4, correct_answer) VALUES (?, ?, ?, ?, ?, ?)",
        (question, option1, option2, option3, option4, correct_answer)
    )
    db.commit()
    flash("Question added successfully.", "success")
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/questions/import_json", methods=["POST"])
@admin_required
def admin_import_questions_json():
    json_data = request.form.get("questions_json", "").strip()
    if not json_data:
        flash("JSON input is empty.", "danger")
        return redirect(url_for("admin_dashboard"))
        
    try:
        import json
        questions_list = json.loads(json_data)
        if not isinstance(questions_list, list):
            flash("JSON must be an array of questions.", "danger")
            return redirect(url_for("admin_dashboard"))
            
        db = get_db()
        cursor = db.cursor()
        
        imported_count = 0
        for item in questions_list:
            question = item.get("question", "").strip()
            option1 = item.get("option1", "").strip()
            option2 = item.get("option2", "").strip()
            option3 = item.get("option3", "").strip()
            option4 = item.get("option4", "").strip()
            correct_answer = item.get("correct_answer")
            
            if not question or not option1 or not option2 or not option3 or not option4 or correct_answer is None:
                continue
                
            cursor.execute(
                "INSERT INTO quiz_questions (question, option1, option2, option3, option4, correct_answer) VALUES (?, ?, ?, ?, ?, ?)",
                (question, option1, option2, option3, option4, int(correct_answer))
            )
            imported_count += 1
            
        db.commit()
        flash(f"Successfully imported {imported_count} questions from JSON!", "success")
    except Exception as e:
        flash(f"Error parsing JSON: {str(e)}", "danger")
        
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/questions/edit/<int:q_id>", methods=["POST"])
@admin_required
def admin_edit_question(q_id):
    question = request.form.get("question").strip()
    option1 = request.form.get("option1").strip()
    option2 = request.form.get("option2").strip()
    option3 = request.form.get("option3").strip()
    option4 = request.form.get("option4").strip()
    correct_answer = request.form.get("correct_answer", type=int)
    
    if not question or not option1 or not option2 or not option3 or not option4 or correct_answer not in [1, 2, 3, 4]:
        flash("All question fields are required, and correct answer must be between 1 and 4.", "danger")
        return redirect(url_for("admin_dashboard"))
        
    db = get_db()
    cursor = db.cursor()
    cursor.execute("""
        UPDATE quiz_questions
        SET question = ?, option1 = ?, option2 = ?, option3 = ?, option4 = ?, correct_answer = ?
        WHERE id = ?
    """, (question, option1, option2, option3, option4, correct_answer, q_id))
    db.commit()
    flash("Question updated successfully.", "success")
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/questions/delete/<int:q_id>", methods=["POST"])
@admin_required
def admin_delete_question(q_id):
    db = get_db()
    cursor = db.cursor()
    cursor.execute("DELETE FROM quiz_questions WHERE id = ?", (q_id,))
    db.commit()
    flash("Question deleted successfully.", "success")
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/payout/create", methods=["POST"])
@admin_required
def admin_create_payout():
    user_id = request.form.get("user_id", type=int)
    amount = request.form.get("amount", type=float)
    
    if not user_id or not amount:
        flash("Invalid payout values.", "danger")
        return redirect(url_for("admin_dashboard"))
        
    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        "INSERT INTO transactions (user_id, amount, status) VALUES (?, ?, 'Pending')",
        (user_id, amount)
    )
    db.commit()
    flash("Payout created. Pending transaction logged.", "success")
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/payout/update/<int:t_id>", methods=["POST"])
@admin_required
def admin_update_payout(t_id):
    status = request.form.get("status")
    utr_id = request.form.get("utr_id", "").strip()
    
    if status not in ["Pending", "Approved", "Rejected"]:
        flash("Invalid status value.", "danger")
        return redirect(url_for("admin_dashboard"))
        
    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        "UPDATE transactions SET status = ?, utr_id = ? WHERE id = ?",
        (status, utr_id if utr_id else None, t_id)
    )
    db.commit()
    flash("Transaction ledger updated successfully.", "success")
    return redirect(url_for("admin_dashboard"))

# Helper for creating initial admin in code (e.g. if the user wants an admin login, they can login directly via secret key,
# but we also allow user registration. To create an admin account, they can do so in the DB or use the secret url)
@app.route("/admin/create_admin_account", methods=["POST"])
@admin_required
def create_admin_account():
    # Helper to convert an existing user to admin by phone number
    phone = request.form.get("phone", "").strip()
    if not phone:
        flash("Phone is required.", "danger")
        return redirect(url_for("admin_dashboard"))
        
    db = get_db()
    cursor = db.cursor()
    cursor.execute("UPDATE users SET role = 'admin' WHERE phone = ?", (phone,))
    db.commit()
    flash(f"User with phone {phone} has been promoted to Admin.", "success")
    return redirect(url_for("admin_dashboard"))
if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)

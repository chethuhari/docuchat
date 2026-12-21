"""
auth.py - User authentication Blueprint for DocuChat.

Handles:
- Sign up (with salted password hashing)
- Log in  (verifies hash and starts a signed session)
- Log out (clears the session)
- @login_required decorator to protect private pages and API endpoints
"""

import re
import sqlite3
from functools import wraps
from flask import (
    Blueprint,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from database import get_db

# Blueprint groups all auth routes together so app.py stays neat
auth_bp = Blueprint("auth", __name__)

# Simple regex to check basic email format like name@example.com
EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def login_required(view_func):
    """
    Decorator that blocks access if the user is not logged in.
    - For API routes (/api/...): returns JSON with HTTP 401.
    - For HTML pages: redirects to the login page.
    """
    @wraps(view_func)
    def wrapped_view(*args, **kwargs):
        if "user_id" not in session:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Authentication required. Please log in."}), 401
            flash("Please log in to continue.", "warning")
            return redirect(url_for("auth.login"))
        return view_func(*args, **kwargs)

    return wrapped_view


@auth_bp.route("/signup", methods=["GET", "POST"])
def signup():
    """Show the signup page (GET) or register a new user (POST)."""
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        # Validate user input on the server (never trust frontend alone)
        if not full_name or len(full_name) < 2:
            flash("Please enter your full name (at least 2 characters).", "error")
            return render_template("signup.html", full_name=full_name, email=email)

        if not EMAIL_REGEX.match(email):
            flash("Please enter a valid email address.", "error")
            return render_template("signup.html", full_name=full_name, email=email)

        if len(password) < 6:
            flash("Password must be at least 6 characters long.", "error")
            return render_template("signup.html", full_name=full_name, email=email)

        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return render_template("signup.html", full_name=full_name, email=email)

        # Hash the password before saving (adds a random salt automatically)
        password_hash = generate_password_hash(password)

        db = get_db()
        try:
            # Parameterized query (?) protects against SQL Injection
            db.execute(
                "INSERT INTO users (full_name, email, password_hash) VALUES (?, ?, ?)",
                (full_name, email, password_hash),
            )
            db.commit()
        except sqlite3.IntegrityError:
            # Triggered because email column has a UNIQUE constraint
            flash("An account with that email already exists. Please log in.", "error")
            return render_template("signup.html", full_name=full_name, email=email)

        flash("Account created successfully! Please log in.", "success")
        return redirect(url_for("auth.login"))

    return render_template("signup.html")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    """Show the login page (GET) or verify credentials and start session (POST)."""
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Please enter both email and password.", "error")
            return render_template("login.html", email=email)

        db = get_db()
        user = db.execute(
            "SELECT id, full_name, email, password_hash FROM users WHERE email = ?",
            (email,),
        ).fetchone()

        # Verify the typed password against the stored hash
        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Invalid email or password.", "error")
            return render_template("login.html", email=email)

        # Clear any old session data first, then store logged-in user info
        session.clear()
        session["user_id"] = user["id"]
        session["user_name"] = user["full_name"]

        flash(f"Welcome back, {user['full_name']}!", "success")
        return redirect(url_for("dashboard"))

    return render_template("login.html")


@auth_bp.route("/logout")
def logout():
    """Log the user out by clearing their session cookie."""
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("auth.login"))

# routes/auth.py
from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from models import User, db
from flask import session

# Google OAuth
from flask_dance.contrib.google import google

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


# ---------- Local Registration ----------
@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html")

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    name = request.form.get("name", "").strip()
    location = request.form.get("location", "").strip()

    if not email or not password:
        flash("Email and password are required.", "danger")
        return redirect(url_for("auth.register"))

    if User.query.filter_by(email=email).first():
        flash("Email is already registered.", "danger")
        return redirect(url_for("auth.register"))

    hashed_pw = generate_password_hash(password)
    user = User(name=name, location=location, email=email, password_hash=hashed_pw)
    db.session.add(user)
    db.session.commit()

    flash("Registration successful. Please log in.", "success")
    return redirect(url_for("auth.login"))


# ---------- Local Login ----------
@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    user = User.query.filter_by(email=email).first()

    if not user or not check_password_hash(user.password_hash, password):
        flash("Invalid email or password.", "danger")
        return redirect(url_for("auth.login"))

    login_user(user)
    # ✅ Reset cart when a new user logs in
    session.pop("cart", None)

    flash("Logged in successfully.", "success")
    return redirect(url_for("public.index"))

# ---------- Logout ----------
@auth_bp.route("/logout")
@login_required
def logout():
    logout_user()
    # ✅ Clear cart on logout too
    session.pop("cart", None)
    flash("You have been logged out.", "success")
    return redirect(url_for("public.index"))


# ---------- Google OAuth ----------
@auth_bp.route("/login/google")
def login_google():
    # Redirects to /login/google (Flask-Dance blueprint)
    return redirect(url_for("google.login"))


@auth_bp.route("/google/callback")
def google_callback():
    if not google.authorized:
        return redirect(url_for("google.login"))

    resp = google.get("/oauth2/v2/userinfo")
    if not resp.ok:
        flash("Google login failed.", "danger")
        return redirect(url_for("auth.login"))

    info = resp.json()
    email = info.get("email")
    name = info.get("name") or email.split("@")[0]

    if not email:
        flash("Google login did not return an email.", "danger")
        return redirect(url_for("auth.login"))

    # Create or get local user
    user = User.query.filter_by(email=email).first()
    if not user:
        user = User(name=name, location="Google", email=email)
        # Mark a dummy password (won’t be used for Google sign-in)
        user.password_hash = generate_password_hash("oauth")
        db.session.add(user)
        db.session.commit()

    login_user(user)
    flash("Logged in with Google!", "success")
    return redirect(url_for("public.index"))

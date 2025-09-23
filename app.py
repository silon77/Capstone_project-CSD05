# app.py
import os
from flask import Flask, session
from flask_login import LoginManager
from flask_dance.contrib.google import make_google_blueprint
from models import db, User
from config import Config

# Blueprints
from routes.public import public_bp
from routes.admin import admin_bp
from routes.auth import auth_bp


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    # --- Database ---
    db.init_app(app)
    from flask_migrate import Migrate
    migrate = Migrate(app, db)

    # --- Flask-Login ---
    login_manager = LoginManager()
    login_manager.login_view = "auth.login"   # where @login_required redirects
    login_manager.init_app(app)

    @login_manager.user_loader
    def load_user(user_id: str):
        try:
            return User.query.get(int(user_id))
        except Exception:
            return None

    # --- Google OAuth via Flask-Dance (STEP 3) ---
    # Ensure these environment vars are set:
    #   GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET
    # For local http testing, you may also: export OAUTHLIB_INSECURE_TRANSPORT=1
    google_bp = make_google_blueprint(
        client_id=os.environ.get("GOOGLE_CLIENT_ID"),
        client_secret=os.environ.get("GOOGLE_CLIENT_SECRET"),
        scope=["openid", "email", "profile"],
        # After Google authorizes, Flask-Dance forwards here:
        redirect_to="auth.google_callback",
    )
    # This mounts provider routes at:
    #   /login/google (start) and /login/google/authorized (internal callback)
    app.register_blueprint(google_bp, url_prefix="/login")

    # --- Your app blueprints ---
    app.register_blueprint(public_bp)                    # "/", "/shop", "/cart", ...
    app.register_blueprint(admin_bp, url_prefix="/admin")
    app.register_blueprint(auth_bp)                      # "/login", "/signup", "/logout", "/login/google", "/google/callback"

    # --- Optional: expose only 'current_admin' to templates.
    # Flask-Login already injects 'current_user' automatically.
    @app.context_processor
    def inject_flags():
        return dict(current_admin=session.get("admin"))

    # (Optional) simple error pages
    @app.errorhandler(404)
    def not_found(e):
        return ("Page not found", 404)

    @app.errorhandler(500)
    def server_error(e):
        return ("Something went wrong", 500)

    return app


app = create_app()

if __name__ == "__main__":
    # If you aren't using migrations yet, uncomment once to create tables:
    # with app.app_context():
    #     db.create_all()
    app.run(debug=True)

import config
from datetime import timedelta
from flask import Flask


def create_app(test_config=None):
    app = Flask(__name__, template_folder=str(config.BASE_DIR / "frontend" / "templates"),
                static_folder=str(config.BASE_DIR / "frontend" / "static"), static_url_path="/static")
    app.config.update(
        MAX_CONTENT_LENGTH=500 * 1024 * 1024,
        SECRET_KEY=config.SECRET_KEY,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=config.SESSION_COOKIE_SECURE,
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    )
    if test_config:
        app.config.update(test_config)

    from app.routes import bp
    app.register_blueprint(bp)
    return app

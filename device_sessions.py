
from datetime import timedelta
from flask import session


def register_device_sessions(app):
    app.config.update(
        PERMANENT_SESSION_LIFETIME=timedelta(days=30),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=True,
    )

    @app.after_request
    def remember_device(response):
        if session.get("username"):
            session.permanent = True
        return response

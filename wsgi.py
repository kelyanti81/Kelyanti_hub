
from app import app, connect_db, login_required
from profile_photos import register_profile_photos
from device_sessions import register_device_sessions

register_profile_photos(
    app,
    connect_db,
    login_required
)

register_device_sessions(app)

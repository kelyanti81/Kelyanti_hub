
from app import app, connect_db, login_required
from profile_photos import register_profile_photos

register_profile_photos(
    app,
    connect_db,
    login_required
)

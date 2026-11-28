
from app import app, connect_db, login_required
from profile_photos import register_profile_photos
from device_sessions import register_device_sessions

# Photos de profil
register_profile_photos(
    app,
    connect_db,
    login_required
)

# Connexion persistante sur chaque appareil
register_device_sessions(app)


from app import app, connect_db, login_required, admin_required
from profile_photos import register_profile_photos
from device_sessions import register_device_sessions
from activity_tracking import register_activity_tracking

# Photos de profil
register_profile_photos(
    app,
    connect_db,
    login_required
)

# Connexion persistante sur chaque appareil
register_device_sessions(app)

# Historique d'activité des membres
register_activity_tracking(
    app,
    connect_db,
    login_required,
    admin_required
)

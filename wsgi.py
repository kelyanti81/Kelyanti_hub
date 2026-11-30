
from app import app, connect_db, login_required, admin_required

from profile_photos import register_profile_photos
from device_sessions import register_device_sessions
from activity_tracking import register_activity_tracking
from member_customization import register_member_customization
from member_customization_ui import register_member_customization_ui


register_profile_photos(app, connect_db, login_required)

register_device_sessions(app)

register_activity_tracking(
    app,
    connect_db,
    login_required,
    admin_required
)

register_member_customization(
    app,
    connect_db,
    login_required,
    admin_required
)

register_member_customization_ui(app, connect_db)

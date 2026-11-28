
import json

from flask import (
    render_template, request, redirect, url_for,
    session, abort, flash
)


# Onglets pouvant être attribués aux membres.
AVAILABLE_TABS = {
    "dashboard": "Accueil",
    "minecraft": "Minecraft",
    "files": "Mes fichiers",
    "arduino": "Arduino",
    "account": "Mon compte",
    "settings": "Paramètres",
}

DEFAULT_PERMISSIONS = {
    key: True for key in AVAILABLE_TABS
}

ENDPOINT_TABS = {
    "dashboard": "dashboard",
    "minecraft": "minecraft",
    "files": "files",
    "arduino": "arduino",
    "account": "account",
    "settings": "settings",
    "minecraft_status_api": "minecraft",
    "minecraft_action_api": "minecraft",
    "dell_status_api": "minecraft",
}


def register_member_permissions(
    app,
    connect_db,
    login_required,
    admin_required
):
    # Ajoute la colonne sans supprimer les données existantes.
    with connect_db() as db:
        db.execute("""
            ALTER TABLE members
            ADD COLUMN IF NOT EXISTS permissions JSONB
            NOT NULL DEFAULT '{}'::jsonb
        """)

    def get_permissions(username):
        with connect_db() as db:
            row = db.execute("""
                SELECT permissions
                FROM members
                WHERE username=%s
            """, (username,)).fetchone()

        if not row:
            return dict(DEFAULT_PERMISSIONS)

        stored = row["permissions"] or {}
        if isinstance(stored, str):
            try:
                stored = json.loads(stored)
            except ValueError:
                stored = {}

        result = dict(DEFAULT_PERMISSIONS)

        if isinstance(stored, dict):
            for key in AVAILABLE_TABS:
                if key in stored:
                    result[key] = bool(stored[key])

        return result

    # Cache les onglets non autorisés dans les menus.
    @app.context_processor
    def permission_navigation():
        if not session.get("username"):
            return {}

        if session.get("role") == "admin":
            return {}

        permissions = get_permissions(session["username"])

        return {
            "navigation_items": [
                item for item in app.config.get(
                    "KELYANTI_NAVIGATION_ITEMS", []
                )
                if item.get("visible", True)
                and permissions.get(item["key"], False)
            ]
        }

    # Bloque également l'accès direct aux pages interdites.
    @app.before_request
    def check_member_tab_permission():
        if not session.get("username"):
            return

        if session.get("role") == "admin":
            return

        endpoint = request.endpoint
        tab = ENDPOINT_TABS.get(endpoint)

        if not tab:
            return

        permissions = get_permissions(session["username"])

        if not permissions.get(tab, False):
            abort(403)

    # Page de réglage des autorisations d'un membre.
    @app.route(
        "/members/<int:member_id>/permissions",
        methods=["GET", "POST"],
        endpoint="member_permissions"
    )
    @login_required
    @admin_required
    def member_permissions_page(member_id):
        with connect_db() as db:
            member = db.execute("""
                SELECT id, username, display_name, permissions
                FROM members
                WHERE id=%s
            """, (member_id,)).fetchone()

        if not member:
            abort(404)

        permissions = dict(DEFAULT_PERMISSIONS)
        stored = member["permissions"] or {}

        if isinstance(stored, str):
            try:
                stored = json.loads(stored)
            except ValueError:
                stored = {}

        if isinstance(stored, dict):
            for key in AVAILABLE_TABS:
                if key in stored:
                    permissions[key] = bool(stored[key])

        if request.method == "POST":
            updated = {}

            for key in AVAILABLE_TABS:
                updated[key] = request.form.get(
                    f"permission_{key}"
                ) == "on"

            # L'accueil reste toujours accessible.
            updated["dashboard"] = True

            with connect_db() as db:
                db.execute("""
                    UPDATE members
                    SET permissions=%s::jsonb
                    WHERE id=%s
                """, (json.dumps(updated), member_id))

            flash(
                "Les autorisations de ce membre ont été enregistrées.",
                "success"
            )

            return redirect(url_for("members"))

        return render_template(
            "member_permissions.html",
            member=member,
            permissions=permissions,
            available_tabs=AVAILABLE_TABS
        )

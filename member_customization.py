
import json
from flask import request, session, redirect, url_for, flash, abort, render_template


MINECRAFT_TABS = {
    "players": "Joueurs",
    "files": "Fichiers",
    "plugins": "Plugins",
    "backups": "Sauvegardes",
    "logs": "Logs",
    "config": "Configuration",
    "worlds": "Mondes",
    "performance": "Performances",
}

DEFAULT_MINECRAFT_PERMISSIONS = {
    key: True for key in MINECRAFT_TABS
}

DEFAULT_NAVIGATION = {
    "dashboard": "Accueil",
    "minecraft": "Minecraft",
    "files": "Mes fichiers",
    "arduino": "Arduino",
    "account": "Mon compte",
    "settings": "Paramètres",
    "members": "Gestion des membres",
}


def safe_json(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (ValueError, TypeError):
            return {}
    return value if isinstance(value, dict) else {}


def register_member_customization(app, connect_db, login_required, admin_required):

    # Ajout des colonnes sans supprimer les données existantes.
    with connect_db() as db:
        db.execute("""
            ALTER TABLE members
            ADD COLUMN IF NOT EXISTS last_login TIMESTAMPTZ
        """)
        db.execute("""
            ALTER TABLE members
            ADD COLUMN IF NOT EXISTS member_navigation JSONB
            NOT NULL DEFAULT '{}'::jsonb
        """)
        db.execute("""
            ALTER TABLE members
            ADD COLUMN IF NOT EXISTS minecraft_permissions JSONB
            NOT NULL DEFAULT '{}'::jsonb
        """)

    def get_global_navigation():
        with connect_db() as db:
            row = db.execute("""
                SELECT value FROM settings
                WHERE key='navigation_config'
            """).fetchone()

        try:
            config = json.loads(row["value"]) if row else []
        except (ValueError, TypeError):
            config = []

        result = {}

        for key, label in DEFAULT_NAVIGATION.items():
            item = next(
                (
                    entry for entry in config
                    if isinstance(entry, dict) and entry.get("key") == key
                ),
                {}
            )
            result[key] = {
                "label": str(item.get("label", label))[:32] or label,
                "visible": bool(item.get("visible", True))
            }

        return result

    def get_personal_navigation(username, is_admin):
        global_nav = get_global_navigation()

        if is_admin:
            with connect_db() as db:
                row = db.execute("""
                    SELECT value FROM settings
                    WHERE key='admin_member_navigation'
                """).fetchone()
            saved = safe_json(row["value"]) if row else {}
        else:
            with connect_db() as db:
                row = db.execute("""
                    SELECT member_navigation FROM members
                    WHERE username=%s
                """, (username,)).fetchone()
            saved = safe_json(row["member_navigation"]) if row else {}

        visible = saved.get("visible", {})
        order = saved.get("order", [])

        if not isinstance(visible, dict):
            visible = {}
        if not isinstance(order, list):
            order = []

        keys = list(DEFAULT_NAVIGATION.keys())
        ordered_keys = [key for key in order if key in keys]

        for key in keys:
            if key not in ordered_keys:
                ordered_keys.append(key)

        result = []

        for key in ordered_keys:
            config = global_nav[key]

            # L'administrateur conserve son accès à la gestion des membres.
            if key == "members" and not is_admin:
                continue

            if not config["visible"]:
                continue

            personal_visible = visible.get(key, True)

            if personal_visible:
                result.append({
                    "key": key,
                    "label": config["label"],
                    "icon": key,
                    "visible": True
                })

        return result

    def get_minecraft_permissions(username):
        with connect_db() as db:
            row = db.execute("""
                SELECT minecraft_permissions
                FROM members
                WHERE username=%s
            """, (username,)).fetchone()

        stored = safe_json(row["minecraft_permissions"]) if row else {}
        result = dict(DEFAULT_MINECRAFT_PERMISSIONS)

        for key in MINECRAFT_TABS:
            if key in stored:
                result[key] = bool(stored[key])

        return result

    @app.context_processor
    def inject_personal_navigation():
        username = session.get("username")
        if not username:
            return {}

        is_admin = session.get("role") == "admin"

        return {
            "navigation_items": get_personal_navigation(username, is_admin)
        }

    # Met à jour la date de dernière connexion uniquement au moment
    # d'une connexion réussie, et non à chaque actualisation.
    @app.after_request
    def record_last_login(response):
        if (
            request.path == "/login"
            and request.method == "POST"
            and response.status_code in (301, 302, 303)
            and session.get("username")
            and session.get("role") != "admin"
        ):
            with connect_db() as db:
                db.execute("""
                    UPDATE members
                    SET last_login=NOW()
                    WHERE username=%s
                """, (session["username"],))

        # Les mini-onglets Minecraft actuels sont des rubriques d'interface.
        # On masque ceux qui ne sont pas autorisés pour ce membre.
        if (
            request.path == "/minecraft"
            and request.method == "GET"
            and session.get("username")
            and session.get("role") != "admin"
            and response.status_code == 200
            and response.mimetype == "text/html"
        ):
            permissions = get_minecraft_permissions(session["username"])
            safe_permissions = json.dumps(permissions).replace("<", "\\u003c")

            script = """
<script>
(function () {
    const permissions = PERMISSIONS_DATA;
    document.querySelectorAll("[data-mc-tab]").forEach(function (button) {
        const allowed = permissions[button.dataset.mcTab] === true;
        button.hidden = !allowed;
        button.setAttribute("aria-hidden", allowed ? "false" : "true");
    });
})();
</script>
""".replace("PERMISSIONS_DATA", safe_permissions)

            html = response.get_data(as_text=True)
            if "</body>" in html:
                response.set_data(html.replace("</body>", script + "</body>"))

        return response

    # Page de personnalisation personnelle, accessible à tous les comptes.
    @app.route("/my-navigation", methods=["GET", "POST"], endpoint="my_navigation")
    @login_required
    def my_navigation():
        username = session["username"]
        is_admin = session.get("role") == "admin"
        global_nav = get_global_navigation()

        if is_admin:
            with connect_db() as db:
                row = db.execute("""
                    SELECT value FROM settings
                    WHERE key='admin_member_navigation'
                """).fetchone()
            saved = safe_json(row["value"]) if row else {}
        else:
            with connect_db() as db:
                row = db.execute("""
                    SELECT member_navigation FROM members
                    WHERE username=%s
                """, (username,)).fetchone()
            saved = safe_json(row["member_navigation"]) if row else {}

        saved_visible = saved.get("visible", {})
        saved_order = saved.get("order", [])

        if not isinstance(saved_visible, dict):
            saved_visible = {}
        if not isinstance(saved_order, list):
            saved_order = []

        if request.method == "POST":
            visible = {}
            positions = {}

            for key in DEFAULT_NAVIGATION:
                # La gestion des membres reste réservée à l'administrateur.
                if key == "members" and not is_admin:
                    continue

                visible[key] = request.form.get(f"visible_{key}") == "on"

                try:
                    positions[key] = int(request.form.get(f"order_{key}", "99"))
                except (ValueError, TypeError):
                    positions[key] = 99

            ordered = sorted(
                positions.keys(),
                key=lambda key: (positions[key], key)
            )

            payload = json.dumps({
                "visible": visible,
                "order": ordered
            })

            if is_admin:
                with connect_db() as db:
                    db.execute("""
                        INSERT INTO settings(key,value)
                        VALUES('admin_member_navigation',%s)
                        ON CONFLICT(key)
                        DO UPDATE SET value=EXCLUDED.value
                    """, (payload,))
            else:
                with connect_db() as db:
                    db.execute("""
                        UPDATE members
                        SET member_navigation=%s::jsonb
                        WHERE username=%s
                    """, (payload, username))

            flash("Tes onglets personnels ont été enregistrés.", "success")
            return redirect(url_for("my_navigation"))

        items = []

        for index, (key, label) in enumerate(DEFAULT_NAVIGATION.items(), start=1):
            if key == "members" and not is_admin:
                continue

            items.append({
                "key": key,
                "label": global_nav[key]["label"],
                "visible": saved_visible.get(key, True),
                "order": (
                    saved_order.index(key) + 1
                    if key in saved_order else index
                ),
                "globally_visible": global_nav[key]["visible"]
            })

        items.sort(key=lambda item: item["order"])

        return render_template(
            "my_navigation.html",
            items=items
        )

    # Page réservée à l'administrateur pour régler les sous-onglets Minecraft.
    @app.route(
        "/members/<int:member_id>/minecraft-permissions",
        methods=["GET", "POST"],
        endpoint="member_minecraft_permissions"
    )
    @login_required
    @admin_required
    def member_minecraft_permissions(member_id):
        with connect_db() as db:
            member = db.execute("""
                SELECT id, username, display_name, minecraft_permissions
                FROM members
                WHERE id=%s
            """, (member_id,)).fetchone()

        if not member:
            abort(404)

        stored = safe_json(member["minecraft_permissions"])
        permissions = dict(DEFAULT_MINECRAFT_PERMISSIONS)

        for key in MINECRAFT_TABS:
            if key in stored:
                permissions[key] = bool(stored[key])

        if request.method == "POST":
            updated = {
                key: request.form.get(f"mc_{key}") == "on"
                for key in MINECRAFT_TABS
            }

            with connect_db() as db:
                db.execute("""
                    UPDATE members
                    SET minecraft_permissions=%s::jsonb
                    WHERE id=%s
                """, (json.dumps(updated), member_id))

            flash("Les droits Minecraft ont été enregistrés.", "success")
            return redirect(url_for(
                "member_minecraft_permissions",
                member_id=member_id
            ))

        return render_template(
            "member_minecraft_permissions.html",
            member=member,
            minecraft_tabs=MINECRAFT_TABS,
            permissions=permissions
        )

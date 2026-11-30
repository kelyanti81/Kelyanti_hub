
def register_member_customization_ui(app, connect_db):

    @app.context_processor
    def inject_member_customization_ui():
        result = {}

        if not app.jinja_env or not __import__("flask").has_request_context():
            return result

        username = __import__("flask").session.get("username")

        if username:
            is_admin = __import__("flask").session.get("role") == "admin"

            result["my_navigation_link"] = True

            # Affiche la dernière connexion sur la page des membres.
            if is_admin and __import__("flask").request.endpoint == "members":
                with connect_db() as db:
                    rows = db.execute("""
                        SELECT username, last_login
                        FROM members
                    """).fetchall()

                result["last_login_by_username"] = {
                    row["username"]: row["last_login"]
                    for row in rows
                }

        return result

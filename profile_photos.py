
import io

from flask import (
    Blueprint, request, redirect, url_for, flash,
    abort, send_file, session
)

profile_photos = Blueprint("profile_photos", __name__)

MAX_SIZE = 3 * 1024 * 1024


def register_profile_photos(app, connect_db, login_required):

    with connect_db() as db:
        db.execute("""
            ALTER TABLE members
            ADD COLUMN IF NOT EXISTS profile_photo BYTEA
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS admin_profile_photo (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                photo BYTEA NOT NULL,
                mime TEXT NOT NULL
            )
        """)

    @profile_photos.get("/profile/photo/me")
    @login_required
    def my_photo():
        if session.get("role") == "admin":
            with connect_db() as db:
                row = db.execute("""
                    SELECT photo,mime
                    FROM admin_profile_photo
                    WHERE id=1
                """).fetchone()
        else:
            with connect_db() as db:
                row = db.execute("""
                    SELECT profile_photo AS photo,
                           'image/jpeg' AS mime
                    FROM members
                    WHERE username=%s
                """, (session["username"],)).fetchone()

        if not row or not row["photo"]:
            abort(404)

        return send_file(
            io.BytesIO(bytes(row["photo"])),
            mimetype=row["mime"],
            max_age=60
        )

    @profile_photos.get("/profile/photo/member/<int:member_id>")
    @login_required
    def member_photo(member_id):
        if session.get("role") != "admin":
            abort(403)

        with connect_db() as db:
            row = db.execute("""
                SELECT profile_photo
                FROM members
                WHERE id=%s
            """, (member_id,)).fetchone()

        if not row or not row["profile_photo"]:
            abort(404)

        return send_file(
            io.BytesIO(bytes(row["profile_photo"])),
            mimetype="image/jpeg",
            max_age=60
        )

    @profile_photos.post("/profile/photo/upload")
    @login_required
    def upload_photo():
        uploaded = request.files.get("photo")

        if not uploaded or not uploaded.filename:
            flash("Choisis une image.", "error")
            return redirect(url_for("settings"))

        data = uploaded.read(MAX_SIZE + 1)

        if len(data) > MAX_SIZE:
            flash("La photo doit faire 3 Mo maximum.", "error")
            return redirect(url_for("settings"))

        if data.startswith(b"\xff\xd8\xff"):
            mime = "image/jpeg"
        elif data.startswith(b"\x89PNG\r\n\x1a\n"):
            mime = "image/png"
        elif (
            len(data) >= 12
            and data[:4] == b"RIFF"
            and data[8:12] == b"WEBP"
        ):
            mime = "image/webp"
        else:
            flash(
                "Format non accepté. Utilise JPG, PNG ou WEBP.",
                "error"
            )
            return redirect(url_for("settings"))

        if session.get("role") == "admin":
            with connect_db() as db:
                db.execute("""
                    INSERT INTO admin_profile_photo(id,photo,mime)
                    VALUES(1,%s,%s)
                    ON CONFLICT(id)
                    DO UPDATE SET
                        photo=EXCLUDED.photo,
                        mime=EXCLUDED.mime
                """, (data, mime))
        else:
            with connect_db() as db:
                db.execute("""
                    UPDATE members
                    SET profile_photo=%s
                    WHERE username=%s
                """, (data, session["username"]))

        flash("Photo de profil enregistrée.", "success")
        return redirect(url_for("settings"))

    @profile_photos.post("/profile/photo/delete")
    @login_required
    def delete_photo():
        if session.get("role") == "admin":
            with connect_db() as db:
                db.execute("""
                    DELETE FROM admin_profile_photo
                    WHERE id=1
                """)
        else:
            with connect_db() as db:
                db.execute("""
                    UPDATE members
                    SET profile_photo=NULL
                    WHERE username=%s
                """, (session["username"],))

        flash("Photo de profil supprimée.", "success")
        return redirect(url_for("settings"))

    app.register_blueprint(profile_photos)

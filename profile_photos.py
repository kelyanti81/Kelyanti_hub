
import io

from flask import (
    Blueprint, render_template, request, redirect,
    url_for, flash, abort, send_file, session
)

from PIL import Image, UnidentifiedImageError


profile_bp = Blueprint("profile_photos", __name__)

MAX_UPLOAD_SIZE = 3 * 1024 * 1024
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


def register_profile_photos(app, connect_db, login_required):
    # Ajoute les colonnes sans supprimer les données existantes.
    with connect_db() as db:
        db.execute("""
            ALTER TABLE members
            ADD COLUMN IF NOT EXISTS profile_photo BYTEA
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS admin_profile_photo (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                photo BYTEA NOT NULL
            )
        """)

    @profile_bp.get("/profile/photo")
    @login_required
    def profile_photo():
        if session.get("role") == "admin":
            with connect_db() as db:
                row = db.execute(
                    "SELECT photo FROM admin_profile_photo WHERE id=1"
                ).fetchone()
        else:
            with connect_db() as db:
                row = db.execute("""
                    SELECT profile_photo AS photo
                    FROM members
                    WHERE username=%s
                """, (session["username"],)).fetchone()

        if not row or not row["photo"]:
            abort(404)

        return send_file(
            io.BytesIO(bytes(row["photo"])),
            mimetype="image/jpeg",
            max_age=300
        )

    @profile_bp.route(
        "/profile/photo/manage",
        methods=["GET", "POST"]
    )
    @login_required
    def manage_profile_photo():
        if request.method == "POST":
            if request.form.get("remove_photo") == "1":
                if session.get("role") == "admin":
                    with connect_db() as db:
                        db.execute(
                            "DELETE FROM admin_profile_photo WHERE id=1"
                        )
                else:
                    with connect_db() as db:
                        db.execute("""
                            UPDATE members
                            SET profile_photo=NULL
                            WHERE username=%s
                        """, (session["username"],))

                flash("Photo de profil supprimée.", "success")
                return redirect(url_for("profile_photos.manage_profile_photo"))

            uploaded = request.files.get("photo")

            if not uploaded or not uploaded.filename:
                flash("Choisis une image.", "error")
                return redirect(url_for("profile_photos.manage_profile_photo"))

            raw = uploaded.read(MAX_UPLOAD_SIZE + 1)

            if len(raw) > MAX_UPLOAD_SIZE:
                flash("L'image ne doit pas dépasser 3 Mo.", "error")
                return redirect(url_for("profile_photos.manage_profile_photo"))

            try:
                image = Image.open(io.BytesIO(raw))
                image.verify()

                image = Image.open(io.BytesIO(raw))
                if image.format not in ALLOWED_FORMATS:
                    raise ValueError("Format non autorisé.")

                image.thumbnail((600, 600))

                output = io.BytesIO()
                image.convert("RGB").save(
                    output,
                    format="JPEG",
                    quality=85,
                    optimize=True
                )
                photo_data = output.getvalue()

            except (UnidentifiedImageError, OSError, ValueError):
                flash(
                    "Image invalide. Utilise une photo JPG, PNG ou WEBP.",
                    "error"
                )
                return redirect(url_for("profile_photos.manage_profile_photo"))

            if session.get("role") == "admin":
                with connect_db() as db:
                    db.execute("""
                        INSERT INTO admin_profile_photo(id,photo)
                        VALUES(1,%s)
                        ON CONFLICT(id)
                        DO UPDATE SET photo=EXCLUDED.photo
                    """, (photo_data,))
            else:
                with connect_db() as db:
                    db.execute("""
                        UPDATE members
                        SET profile_photo=%s
                        WHERE username=%s
                    """, (photo_data, session["username"]))

            flash("Ta photo de profil a été enregistrée.", "success")
            return redirect(url_for("profile_photos.manage_profile_photo"))

        return render_template("profile_photo.html")

    @app.context_processor
    def inject_profile_photo():
        user = session.get("username")
        if not user:
            return {"profile_photo_url": None}

        if session.get("role") == "admin":
            with connect_db() as db:
                row = db.execute(
                    "SELECT photo FROM admin_profile_photo WHERE id=1"
                ).fetchone()
        else:
            with connect_db() as db:
                row = db.execute("""
                    SELECT profile_photo AS photo
                    FROM members WHERE username=%s
                """, (user,)).fetchone()

        return {
            "profile_photo_url": (
                url_for("profile_photos.profile_photo")
                if row and row["photo"] else None
            )
        }

    app.register_blueprint(profile_bp)

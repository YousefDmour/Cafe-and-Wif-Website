import hmac
import os
import secrets
import shutil
import sqlite3
from urllib.parse import urlparse

from flask import (
    Flask,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)


def _initialize_database(database_path, seed_path):
    os.makedirs(os.path.dirname(os.path.abspath(database_path)), exist_ok=True)
    if not os.path.exists(database_path):
        if not os.path.isfile(seed_path):
            raise FileNotFoundError(f"Cafe seed database not found: {seed_path}")
        shutil.copyfile(seed_path, database_path)

    connection = sqlite3.connect(database_path)
    try:
        columns = {
            row[1] for row in connection.execute("PRAGMA table_info(cafe)")
        }
        required_columns = {
            "id",
            "name",
            "map_url",
            "img_url",
            "location",
            "has_sockets",
            "has_toilet",
            "has_wifi",
            "can_take_calls",
            "seats",
            "coffee_price",
        }
        if not required_columns.issubset(columns):
            raise RuntimeError("The cafe database does not have the expected schema.")
    finally:
        connection.close()


def _safe_http_url(value):
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        DATABASE=os.path.join(app.instance_path, "cafes.db"),
        SEED_DATABASE=os.path.join(app.root_path, "data", "cafes_seed.db"),
        SECRET_KEY=os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32),
    )
    if test_config:
        app.config.update(test_config)

    os.makedirs(app.instance_path, exist_ok=True)
    database_path = app.config["DATABASE"]
    _initialize_database(database_path, app.config["SEED_DATABASE"])

    def get_db():
        if "db" not in g:
            g.db = sqlite3.connect(database_path)
            g.db.row_factory = sqlite3.Row
        return g.db

    @app.teardown_appcontext
    def close_db(_error=None):
        database = g.pop("db", None)
        if database is not None:
            database.close()

    @app.context_processor
    def inject_csrf_token():
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_urlsafe(32)
        return {"csrf_token": session["csrf_token"]}

    @app.before_request
    def protect_form_submissions():
        if request.method == "POST":
            expected = session.get("csrf_token", "")
            supplied = request.form.get("_csrf_token", "")
            if not expected or not hmac.compare_digest(expected, supplied):
                abort(400, description="Invalid or missing form token.")

    @app.get("/")
    def index():
        cafes = get_db().execute(
            "SELECT * FROM cafe ORDER BY name COLLATE NOCASE"
        ).fetchall()
        return render_template("index.html", cafes=cafes)

    @app.route("/cafes/new", methods=["GET", "POST"])
    def add_cafe():
        if request.method == "GET":
            return render_template("add_cafe.html", form={}, errors={})

        limits = {
            "name": 250,
            "map_url": 500,
            "img_url": 500,
            "location": 250,
            "seats": 250,
            "coffee_price": 250,
        }
        required_fields = {"name", "map_url", "location"}
        form = {
            field: request.form.get(field, "").strip()
            for field in limits
        }
        errors = {}
        for field, value in form.items():
            if field in required_fields and not value:
                errors[field] = "This field is required."
            elif len(value) > limits[field]:
                errors[field] = f"Please keep this under {limits[field]} characters."

        if form["map_url"] and not _safe_http_url(form["map_url"]):
            errors["map_url"] = "Enter a valid http or https URL."
        if form["img_url"] and not _safe_http_url(form["img_url"]):
            errors["img_url"] = "Enter a valid http or https image URL, or leave it blank."

        if errors:
            return render_template("add_cafe.html", form=form, errors=errors), 400

        database = get_db()
        try:
            database.execute(
                """
                INSERT INTO cafe (
                    name, map_url, img_url, location, has_sockets, has_toilet,
                    has_wifi, can_take_calls, seats, coffee_price
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    form["name"],
                    form["map_url"],
                    form["img_url"],
                    form["location"],
                    int(request.form.get("has_sockets") == "on"),
                    int(request.form.get("has_toilet") == "on"),
                    int(request.form.get("has_wifi") == "on"),
                    int(request.form.get("can_take_calls") == "on"),
                    form["seats"],
                    form["coffee_price"],
                ),
            )
            database.commit()
        except sqlite3.IntegrityError:
            database.rollback()
            errors["name"] = "A cafe with that name already exists."
            return render_template("add_cafe.html", form=form, errors=errors), 400

        flash(f"{form['name']} has been added.", "success")
        return redirect(url_for("index"))

    @app.get("/cafes/<int:cafe_id>/delete")
    def confirm_delete(cafe_id):
        cafe = get_db().execute(
            "SELECT * FROM cafe WHERE id = ?", (cafe_id,)
        ).fetchone()
        if cafe is None:
            abort(404)
        return render_template("confirm_delete.html", cafe=cafe)

    @app.post("/cafes/<int:cafe_id>/delete")
    def delete_cafe(cafe_id):
        database = get_db()
        cafe = database.execute(
            "SELECT name FROM cafe WHERE id = ?", (cafe_id,)
        ).fetchone()
        if cafe is None:
            abort(404)
        database.execute("DELETE FROM cafe WHERE id = ?", (cafe_id,))
        database.commit()
        flash(f"{cafe['name']} has been removed.", "success")
        return redirect(url_for("index"))

    return app


app = create_app()


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=int(os.environ.get("PORT", "5000")),
        debug=os.environ.get("FLASK_DEBUG") == "1",
    )

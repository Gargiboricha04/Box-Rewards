from contextlib import closing
import hashlib
import os
from pathlib import Path
import re
import secrets
import sqlite3
import time

from flask import (
    Flask, abort, flash, g, redirect, render_template, request, session, url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash


USERNAME = re.compile(r"[a-z0-9_]{3,24}")
POINTS_PER_BOX = 10


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY"),
        OWNER_PASSWORD=os.environ.get("OWNER_PASSWORD", ""),
        DATABASE=Path(app.instance_path) / "loyalty.sqlite",
        SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE") == "1",
        SESSION_COOKIE_SAMESITE="Lax",
        MAX_CONTENT_LENGTH=4096,
        MAX_FORM_MEMORY_SIZE=4096,
    )
    app.config.update(config or {})
    owner_password = app.config.pop("OWNER_PASSWORD")
    secret_key = app.config["SECRET_KEY"]
    if (not secret_key or len(secret_key) < 32 or secret_key.startswith("replace-")
            or not 12 <= len(owner_password) <= 128 or owner_password.startswith("replace-")):
        raise RuntimeError("Set a random SECRET_KEY (32+ characters) and a unique OWNER_PASSWORD (12–128 characters).")

    owner_hash = generate_password_hash(owner_password)
    database = app.config["DATABASE"]
    Path(database).parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database)) as db:
        db.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))

    def get_db():
        if "db" not in g:
            g.db = sqlite3.connect(database, isolation_level=None)
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys = ON")
        return g.db

    @app.teardown_appcontext
    def close_db(_error):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    def limited(scope, maximum):
        # shortcut: limits reset at the hour boundary, switch to sliding windows if traffic warrants it.
        db = get_db()
        window = int(time.time()) // 3600
        db.execute("DELETE FROM attempts WHERE window < ?", (window,))
        result = db.execute(
            """INSERT INTO attempts (scope, window, count) VALUES (?, ?, 1)
               ON CONFLICT (scope, window) DO UPDATE SET count = count + 1
               WHERE count < ?""",
            (scope, window, maximum),
        )
        return result.rowcount == 0

    @app.before_request
    def load_session():
        if request.endpoint == "static":
            return
        if request.method == "POST":
            expected = session.get("csrf", "")
            submitted = request.form.get("csrf", "")
            if not expected or not submitted.isascii() or not secrets.compare_digest(expected, submitted):
                abort(400)
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(24)
        g.owner = session.get("owner") is True
        customer_id = session.get("customer_id")
        g.customer = None
        if customer_id:
            g.customer = get_db().execute(
                "SELECT id, username, points FROM customers WHERE id = ?", (customer_id,),
            ).fetchone()

    @app.after_request
    def protect_response(response):
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; style-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
        )
        return response

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(413)
    @app.errorhandler(429)
    def error_page(error):
        messages = {
            400: "This form expired or could not be read. Go back and open it again.",
            403: "This page needs a different account.",
            404: "This page or record could not be found.",
            413: "The form was too large.",
            429: "Too many attempts. Try again after the current hour ends.",
        }
        return render_template("error.html", message=messages[error.code]), error.code

    @app.get("/")
    def home():
        if g.owner:
            return redirect(url_for("owner"))
        if g.customer:
            return redirect(url_for("account"))
        return redirect(url_for("login"))

    @app.route("/login", methods=["GET", "POST"])
    @app.route("/register", methods=["GET", "POST"], endpoint="register")
    def login():
        register = request.endpoint == "register"
        if g.owner or g.customer:
            return redirect(url_for("home"))
        if request.method == "GET":
            return render_template("login.html", register=register)

        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")
        if limited(f"auth:ip:{request.remote_addr}", 30):
            abort(429)
        if not USERNAME.fullmatch(username) or not 1 <= len(password) <= 128:
            flash("Check your username and password and try again.", "error")
            return render_template("login.html", register=register), 400

        db = get_db()
        if register:
            if username == "owner" or len(password) < 10:
                flash("Choose a customer username and a password with at least 10 characters.", "error")
                return render_template("login.html", register=True), 400
            result = db.execute(
                "INSERT INTO customers (username, password_hash) VALUES (?, ?) ON CONFLICT DO NOTHING",
                (username, generate_password_hash(password)),
            )
            if result.rowcount == 0:
                flash("That username is already taken.", "error")
                return render_template("login.html", register=True), 409
            session.clear()
            session["customer_id"] = result.lastrowid
            return redirect(url_for("account"))

        customer = db.execute(
            "SELECT id, password_hash FROM customers WHERE username = ?", (username,),
        ).fetchone()
        valid = check_password_hash(customer["password_hash"] if customer else owner_hash, password)
        if valid and (username == "owner" or customer):
            session.clear()
            if username == "owner":
                session["owner"] = True
            else:
                session["customer_id"] = customer["id"]
            return redirect(url_for("home"))
        flash("Username or password is incorrect.", "error")
        return render_template("login.html", register=False), 400

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("home"))

    @app.get("/account")
    def account():
        if not g.customer:
            abort(403)
        db = get_db()
        rewards = db.execute("SELECT * FROM rewards WHERE active = 1 ORDER BY cost, id").fetchall()
        history = db.execute(
            """SELECT * FROM redemptions WHERE customer_id = :customer AND fulfilled_at IS NULL
               UNION ALL
               SELECT * FROM (
                   SELECT * FROM redemptions WHERE customer_id = :customer AND fulfilled_at IS NOT NULL
                   ORDER BY id DESC LIMIT 30
               )
               ORDER BY id DESC""",
            {"customer": g.customer["id"]},
        ).fetchall()
        return render_template("account.html", rewards=rewards, history=history, points_per_box=POINTS_PER_BOX)

    @app.post("/claim")
    def claim():
        if not g.customer:
            abort(403)
        customer_id = g.customer["id"]
        if limited(f"claim:ip:{request.remote_addr}", 60) or limited(f"claim:user:{customer_id}", 20):
            abort(429)
        code = request.form.get("code", "").strip().replace("-", "").upper()
        claimed = False
        if re.fullmatch(r"[A-F0-9]{20}", code):
            db = get_db()
            db.execute("BEGIN IMMEDIATE")
            with db:
                result = db.execute(
                    """UPDATE codes SET claimed_by = ?, claimed_at = CURRENT_TIMESTAMP
                       WHERE digest = ? AND claimed_by IS NULL""",
                    (customer_id, hashlib.sha256(code.encode()).hexdigest()),
                )
                claimed = result.rowcount == 1
                if claimed:
                    db.execute("UPDATE customers SET points = points + ? WHERE id = ?", (POINTS_PER_BOX, customer_id))
        if claimed:
            flash(f"Box code accepted. You earned {POINTS_PER_BOX} points.", "success")
        else:
            flash("That code is invalid or has already been claimed.", "error")
        return redirect(url_for("account"))

    @app.post("/rewards/<int:reward_id>/redeem")
    def redeem(reward_id):
        if not g.customer:
            abort(403)
        db = get_db()
        customer_id = g.customer["id"]
        db.execute("BEGIN IMMEDIATE")
        with db:
            reward = db.execute("SELECT * FROM rewards WHERE id = ? AND active = 1", (reward_id,)).fetchone()
            if reward is None:
                flash("That reward is no longer available.", "error")
                return redirect(url_for("account"))
            if request.form.get("cost") != str(reward["cost"]) or request.form.get("name") != reward["name"]:
                flash("That reward has changed. Review it before redeeming.", "error")
                return redirect(url_for("account"))
            result = db.execute(
                "UPDATE customers SET points = points - ? WHERE id = ? AND points >= ?",
                (reward["cost"], customer_id, reward["cost"]),
            )
            if result.rowcount == 0:
                flash("You need more points for that reward.", "error")
                return redirect(url_for("account"))
            db.execute(
                "INSERT INTO redemptions (customer_id, reward_id, name, cost) VALUES (?, ?, ?, ?)",
                (customer_id, reward_id, reward["name"], reward["cost"]),
            )
        flash("Reward requested. Show your redemption number to the factory to collect it.", "success")
        return redirect(url_for("account"))

    @app.get("/owner")
    def owner():
        if not g.owner:
            abort(403)
        db = get_db()
        stats = db.execute(
            """SELECT (SELECT COUNT(*) FROM codes) AS issued,
                      (SELECT COUNT(*) FROM codes WHERE claimed_by IS NOT NULL) AS claimed,
                      (SELECT COUNT(*) FROM redemptions WHERE fulfilled_at IS NOT NULL) AS fulfilled"""
        ).fetchone()
        rewards = db.execute("SELECT * FROM rewards ORDER BY active DESC, id").fetchall()
        pending = db.execute(
            """SELECT redemptions.*, customers.username FROM redemptions
               JOIN customers ON customers.id = redemptions.customer_id
               WHERE fulfilled_at IS NULL ORDER BY redemptions.id"""
        ).fetchall()
        return render_template("owner.html", stats=stats, rewards=rewards, pending=pending)

    @app.post("/owner/codes")
    def issue_codes():
        if not g.owner:
            abort(403)
        quantity = request.form.get("quantity", "")
        if not re.fullmatch(r"[0-9]{1,3}", quantity) or not 1 <= int(quantity) <= 100:
            flash("Enter a batch size from 1 to 100.", "error")
            return redirect(url_for("owner"))
        db = get_db()
        codes = []
        db.execute("BEGIN IMMEDIATE")
        with db:
            while len(codes) < int(quantity):
                code = secrets.token_hex(10).upper()
                result = db.execute(
                    "INSERT INTO codes (digest) VALUES (?) ON CONFLICT DO NOTHING",
                    (hashlib.sha256(code.encode()).hexdigest(),),
                )
                if result.rowcount == 1:
                    codes.append("-".join(code[i:i + 5] for i in range(0, len(code), 5)))
        return render_template("codes.html", codes=codes)

    @app.post("/owner/rewards")
    @app.post("/owner/rewards/<int:reward_id>")
    def save_reward(reward_id=None):
        if not g.owner:
            abort(403)
        name = request.form.get("name", "").strip()
        cost = request.form.get("cost", "")
        if not 1 <= len(name) <= 80 or not name.isprintable() or not re.fullmatch(r"[1-9][0-9]{0,3}", cost):
            flash("Enter a reward name and a cost from 1 to 9,999 points.", "error")
            return redirect(url_for("owner"))
        db = get_db()
        active = int(request.form.get("active") == "1")
        if reward_id is None:
            db.execute("INSERT INTO rewards (name, cost, active) VALUES (?, ?, ?)", (name, int(cost), active))
        else:
            result = db.execute(
                "UPDATE rewards SET name = ?, cost = ?, active = ? WHERE id = ?",
                (name, int(cost), active, reward_id),
            )
            if result.rowcount == 0:
                abort(404)
        flash("Reward saved.", "success")
        return redirect(url_for("owner"))

    @app.post("/owner/redemptions/<int:redemption_id>/fulfill")
    def fulfill(redemption_id):
        if not g.owner:
            abort(403)
        result = get_db().execute(
            """UPDATE redemptions SET fulfilled_at = CURRENT_TIMESTAMP
               WHERE id = ? AND fulfilled_at IS NULL""",
            (redemption_id,),
        )
        if result.rowcount == 0:
            flash("This redemption is no longer pending.", "error")
        else:
            flash("Redemption marked as collected.", "success")
        return redirect(url_for("owner"))

    return app

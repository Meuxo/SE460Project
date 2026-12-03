import hmac
import os
import re
import secrets
import sqlite3
from datetime import date, datetime, timedelta
from functools import wraps
from pathlib import Path

from flask import (
    Flask,
    abort,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from database import CLASS_IMAGES, init_db


TIME_SLOTS = (
    "08:00 AM",
    "10:00 AM",
    "12:00 PM",
    "02:00 PM",
    "04:00 PM",
    "06:00 PM",
)
def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
        DATABASE=os.environ.get(
            "CAMPUS_GYM_DATABASE", str(Path(app.instance_path) / "campus_gym.sqlite")
        ),
        GYM_CAPACITY=120,
    )
    if test_config:
        app.config.update(test_config)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)

    init_db(app)

    @app.before_request
    def load_user_and_check_csrf():
        g.user = None
        user_id = session.get("user_id")
        if user_id:
            g.user = get_db().execute(
                "SELECT id, full_name, student_id, email, username, role "
                "FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            if g.user is None:
                session.clear()

        if request.method == "POST":
            submitted = request.form.get("csrf_token", "")
            expected = session.get("_csrf_token", "")
            if not expected or not hmac.compare_digest(submitted, expected):
                abort(400, description="Your form session expired. Refresh and try again.")

    @app.context_processor
    def inject_template_values():
        return {
            "current_user": g.get("user"),
            "current_year": date.today().year,
            "csrf_token": csrf_token,
        }

    def csrf_token():
        # Forms use the same session token; POSTs without it are rejected.
        if "_csrf_token" not in session:
            session["_csrf_token"] = secrets.token_urlsafe(32)
        return session["_csrf_token"]

    @app.teardown_appcontext
    def close_db(_error=None):
        connection = g.pop("db", None)
        if connection is not None:
            connection.close()

    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.user is None:
                flash("Please log in to continue.", "info")
                return redirect(url_for("login", next=request.path))
            return view(*args, **kwargs)

        return wrapped

    def roles_required(*roles):
        def decorator(view):
            @wraps(view)
            @login_required
            def wrapped(*args, **kwargs):
                if g.user["role"] not in roles:
                    flash("You do not have permission to access that page.", "error")
                    return redirect(url_for("route_dashboard"))
                return view(*args, **kwargs)

            return wrapped

        return decorator

    def occupancy():
        count = get_db().execute(
            "SELECT COUNT(*) AS total FROM gym_checkins WHERE checked_out_at IS NULL"
        ).fetchone()["total"]
        capacity = app.config["GYM_CAPACITY"]
        percent = min(100, round(count * 100 / capacity))
        return {"count": count, "capacity": capacity, "percent": percent}

    def active_facility_reservations(reservation_date):
        rows = get_db().execute(
            "SELECT facility_id, time_slot FROM reservations "
            "WHERE reservation_date = ? AND status = 'active'",
            (reservation_date,),
        ).fetchall()
        return {(row["facility_id"], row["time_slot"]) for row in rows}

    def valid_booking_date(raw_date):
        try:
            chosen = date.fromisoformat(raw_date)
        except (TypeError, ValueError):
            return None
        if chosen < date.today() or chosen > date.today() + timedelta(days=30):
            return None
        return chosen

    def dashboard(role=None):
        role_endpoint = {
            "student": "student_dashboard",
            "staff": "staff_dashboard",
            "admin": "admin_dashboard",
        }
        return redirect(url_for(role_endpoint[role or g.user["role"]]))

    @app.get("/")
    def index():
        db = get_db()
        classes = db.execute(
            "SELECT * FROM fitness_classes WHERE class_date >= ? "
            "ORDER BY class_date, start_time LIMIT 3",
            (date.today().isoformat(),),
        ).fetchall()
        return render_template(
            "index.html",
            facilities=db.execute(
                "SELECT * FROM facilities WHERE is_active = 1 ORDER BY id"
            ).fetchall(),
            classes=classes,
        )

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if g.user:
            return dashboard()
        if request.method == "POST":
            full_name = request.form.get("full_name", "").strip()
            student_id = request.form.get("student_id", "").strip()
            email = request.form.get("email", "").strip().lower()
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            confirm_password = request.form.get("confirm_password", "")

            errors = []
            if not 2 <= len(full_name) <= 100:
                errors.append("Enter your full name.")
            if not re.fullmatch(r"[A-Za-z0-9-]{4,24}", student_id):
                errors.append("Student ID must be 4–24 letters, numbers, or hyphens.")
            if not re.fullmatch(r"[^@\s]+@stcloudstate\.edu", email):
                errors.append("Use your @stcloudstate.edu university email.")
            if not re.fullmatch(r"[A-Za-z0-9_.-]{3,30}", username):
                errors.append("Username must be 3–30 letters, numbers, dots, dashes, or underscores.")
            if len(password) < 8:
                errors.append("Password must contain at least 8 characters.")
            if password != confirm_password:
                errors.append("The passwords do not match.")
            if request.form.get("waiver") != "accepted":
                errors.append("Please accept the digital recreation waiver.")

            db = get_db()
            duplicate = db.execute(
                "SELECT 1 FROM users WHERE username = ? COLLATE NOCASE "
                "OR email = ? COLLATE NOCASE OR student_id = ? COLLATE NOCASE",
                (username, email, student_id),
            ).fetchone()
            if duplicate:
                errors.append("That username, email, or student ID is already registered.")
            if errors:
                for message in errors:
                    flash(message, "error")
                return render_template("register.html")

            try:
                db.execute(
                    "INSERT INTO users (full_name, student_id, email, username, password_hash, role) "
                    "VALUES (?, ?, ?, ?, ?, 'student')",
                    (
                        full_name,
                        student_id,
                        email,
                        username,
                        generate_password_hash(password),
                    ),
                )
                db.commit()
            except sqlite3.IntegrityError:
                db.rollback()
                flash("That username, email, or student ID is already registered.", "error")
                return render_template("register.html")
            flash("Your student account is ready. Sign in to explore Campus Rec.", "success")
            return redirect(url_for("login"))
        return render_template("register.html")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if g.user:
            return dashboard()
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            user = get_db().execute(
                "SELECT * FROM users WHERE username = ? COLLATE NOCASE", (username,)
            ).fetchone()
            if user is None or not check_password_hash(user["password_hash"], password):
                flash("Username or password is incorrect.", "error")
                return render_template("login.html")
            session.clear()
            session["user_id"] = user["id"]
            flash("Welcome back, " + user["full_name"].split()[0] + "!", "success")
            return dashboard(user["role"])
        return render_template("login.html")

    @app.post("/logout")
    @login_required
    def logout():
        session.clear()
        flash("You have been signed out.", "info")
        return redirect(url_for("index"))

    @app.get("/dashboard")
    @login_required
    def route_dashboard():
        return dashboard()

    @app.get("/student")
    @roles_required("student")
    def student_dashboard():
        db = get_db()
        reservations = db.execute(
            "SELECT r.*, f.name AS facility_name FROM reservations r "
            "JOIN facilities f ON f.id = r.facility_id "
            "WHERE r.user_id = ? AND r.status = 'active' AND r.reservation_date >= ? "
            "ORDER BY r.reservation_date, r.time_slot LIMIT 3",
            (g.user["id"], date.today().isoformat()),
        ).fetchall()
        class_registrations = db.execute(
            "SELECT c.* FROM class_registrations cr "
            "JOIN fitness_classes c ON c.id = cr.class_id "
            "WHERE cr.user_id = ? AND c.class_date >= ? "
            "ORDER BY c.class_date, c.start_time LIMIT 3",
            (g.user["id"], date.today().isoformat()),
        ).fetchall()
        return render_template(
            "student_dashboard.html",
            occupancy=occupancy(),
            reservations=reservations,
            class_registrations=class_registrations,
        )

    @app.route("/facilities", methods=["GET", "POST"])
    @roles_required("student")
    def facilities():
        selected_date = request.values.get("date", (date.today() + timedelta(days=1)).isoformat())
        chosen = valid_booking_date(selected_date)
        if chosen is None:
            selected_date = (date.today() + timedelta(days=1)).isoformat()
            flash("Choose a date from today through the next 30 days.", "error")
        else:
            selected_date = chosen.isoformat()

        db = get_db()
        if request.method == "POST":
            selected_date = request.form.get("reservation_date", selected_date)
            chosen = valid_booking_date(selected_date)
            facility_id = request.form.get("facility_id", type=int)
            time_slot = request.form.get("time_slot", "")
            facility = db.execute(
                "SELECT id FROM facilities WHERE id = ? AND is_active = 1", (facility_id,)
            ).fetchone()
            if chosen is None or facility is None or time_slot not in TIME_SLOTS:
                flash("That facility, date, or time slot is not valid.", "error")
            else:
                try:
                    # The partial unique index prevents two active bookings for one slot.
                    db.execute("BEGIN IMMEDIATE")
                    db.execute(
                        "INSERT INTO reservations "
                        "(user_id, facility_id, reservation_date, time_slot, status) "
                        "VALUES (?, ?, ?, ?, 'active')",
                        (g.user["id"], facility_id, chosen.isoformat(), time_slot),
                    )
                    db.commit()
                    flash("Your facility time is reserved.", "success")
                except sqlite3.IntegrityError:
                    db.rollback()
                    flash("That facility time was just booked. Please choose another.", "error")
            return redirect(url_for("facilities", date=selected_date))

        reserved = active_facility_reservations(selected_date)
        facility_rows = db.execute(
            "SELECT * FROM facilities WHERE is_active = 1 ORDER BY id"
        ).fetchall()
        facility_cards = [
            {
                "facility": facility,
                "slots": [
                    {"time": slot, "available": (facility["id"], slot) not in reserved}
                    for slot in TIME_SLOTS
                ],
            }
            for facility in facility_rows
        ]
        return render_template(
            "facilities.html",
            facility_cards=facility_cards,
            selected_date=selected_date,
            min_date=date.today().isoformat(),
            max_date=(date.today() + timedelta(days=30)).isoformat(),
        )

    @app.get("/reservations")
    @roles_required("student")
    def my_reservations():
        reservations = get_db().execute(
            "SELECT r.*, f.name AS facility_name, f.image_url FROM reservations r "
            "JOIN facilities f ON f.id = r.facility_id WHERE r.user_id = ? "
            "ORDER BY r.reservation_date DESC, r.id DESC",
            (g.user["id"],),
        ).fetchall()
        return render_template("my_reservations.html", reservations=reservations)

    @app.post("/reservations/<int:reservation_id>/cancel")
    @roles_required("student")
    def cancel_reservation(reservation_id):
        cursor = get_db().execute(
            "UPDATE reservations SET status = 'cancelled' "
            "WHERE id = ? AND user_id = ? AND status = 'active'",
            (reservation_id, g.user["id"]),
        )
        get_db().commit()
        if cursor.rowcount:
            flash("Reservation cancelled.", "success")
        else:
            flash("Reservation not found or it is no longer active.", "error")
        return redirect(url_for("my_reservations"))

    @app.route("/classes", methods=["GET", "POST"])
    @roles_required("student")
    def classes():
        db = get_db()
        if request.method == "POST":
            class_id = request.form.get("class_id", type=int)
            db.execute("BEGIN IMMEDIATE")
            fitness_class = db.execute(
                "SELECT * FROM fitness_classes WHERE id = ? AND class_date >= ?",
                (class_id, date.today().isoformat()),
            ).fetchone()
            if fitness_class is None:
                flash("That class is no longer available.", "error")
            else:
                try:
                    # Check duplicate registration and available seats in one transaction.
                    existing = db.execute(
                        "SELECT 1 FROM class_registrations WHERE user_id = ? AND class_id = ?",
                        (g.user["id"], class_id),
                    ).fetchone()
                    count = db.execute(
                        "SELECT COUNT(*) AS total FROM class_registrations WHERE class_id = ?",
                        (class_id,),
                    ).fetchone()["total"]
                    if existing:
                        db.rollback()
                        flash("You are already registered for that class.", "info")
                    elif count >= fitness_class["max_capacity"]:
                        db.rollback()
                        flash("This class is full. Choose another session.", "error")
                    else:
                        db.execute(
                            "INSERT INTO class_registrations (user_id, class_id) VALUES (?, ?)",
                            (g.user["id"], class_id),
                        )
                        db.execute(
                            "DELETE FROM class_waitlist WHERE user_id = ? AND class_id = ?",
                            (g.user["id"], class_id),
                        )
                        db.commit()
                        flash("You’re on the roster. See you there!", "success")
                except sqlite3.IntegrityError:
                    db.rollback()
                    flash("You are already registered for that class.", "info")
            return redirect(url_for("classes"))

        class_rows = db.execute(
            "SELECT c.*, COUNT(cr.id) AS enrolled FROM fitness_classes c "
            "LEFT JOIN class_registrations cr ON cr.class_id = c.id "
            "WHERE c.class_date >= ? GROUP BY c.id ORDER BY c.class_date, c.start_time",
            (date.today().isoformat(),),
        ).fetchall()
        registered = {
            row["class_id"]
            for row in db.execute(
                "SELECT class_id FROM class_registrations WHERE user_id = ?",
                (g.user["id"],),
            ).fetchall()
        }
        waitlisted = {
            row["class_id"]: row["position"]
            for row in db.execute(
                "SELECT w.class_id, (SELECT COUNT(*) FROM class_waitlist w2 "
                "WHERE w2.class_id = w.class_id AND w2.id <= w.id) AS position "
                "FROM class_waitlist w WHERE w.user_id = ?",
                (g.user["id"],),
            ).fetchall()
        }
        return render_template(
            "classes.html", classes=class_rows, registered=registered, waitlisted=waitlisted
        )

    @app.post("/classes/<int:class_id>/waitlist")
    @roles_required("student")
    def join_waitlist(class_id):
        db = get_db()
        db.execute("BEGIN IMMEDIATE")
        fitness_class = db.execute(
            "SELECT c.max_capacity, COUNT(cr.id) AS enrolled FROM fitness_classes c "
            "LEFT JOIN class_registrations cr ON cr.class_id = c.id "
            "WHERE c.id = ? AND c.class_date >= ? GROUP BY c.id",
            (class_id, date.today().isoformat()),
        ).fetchone()
        if fitness_class is None:
            flash("That class is no longer available.", "error")
        elif fitness_class["enrolled"] < fitness_class["max_capacity"]:
            flash("There are still open spots, just register instead.", "info")
        else:
            try:
                db.execute(
                    "INSERT INTO class_waitlist (user_id, class_id) VALUES (?, ?)",
                    (g.user["id"], class_id),
                )
                db.commit()
                flash("You're on the waitlist. If a spot opens you'll be added automatically.", "success")
            except sqlite3.IntegrityError:
                db.rollback()
                flash("You are already on the waitlist for that class.", "info")
        return redirect(url_for("classes"))

    @app.post("/classes/<int:class_id>/waitlist/leave")
    @roles_required("student")
    def leave_waitlist(class_id):
        get_db().execute(
            "DELETE FROM class_waitlist WHERE user_id = ? AND class_id = ?",
            (g.user["id"], class_id),
        )
        get_db().commit()
        flash("You left the waitlist.", "info")
        return redirect(url_for("classes"))

    def fill_from_waitlist(db, class_id):
        # first person in line gets the open spot
        next_up = db.execute(
            "SELECT id, user_id FROM class_waitlist WHERE class_id = ? ORDER BY id LIMIT 1",
            (class_id,),
        ).fetchone()
        if next_up:
            db.execute(
                "INSERT OR IGNORE INTO class_registrations (user_id, class_id) VALUES (?, ?)",
                (next_up["user_id"], class_id),
            )
            db.execute("DELETE FROM class_waitlist WHERE id = ?", (next_up["id"],))
            return True
        return False

    @app.post("/classes/<int:class_id>/cancel")
    @roles_required("student")
    def cancel_class_registration(class_id):
        db = get_db()
        cursor = db.execute(
            "DELETE FROM class_registrations WHERE class_id = ? AND user_id = ?",
            (class_id, g.user["id"]),
        )
        if cursor.rowcount:
            fill_from_waitlist(db, class_id)
        db.commit()
        flash(
            "Class registration cancelled." if cursor.rowcount else "Registration not found.",
            "success" if cursor.rowcount else "error",
        )
        return redirect(url_for("classes"))

    @app.get("/staff")
    @roles_required("staff", "admin")
    def staff_dashboard():
        db = get_db()
        students = db.execute(
            "SELECT id, full_name, student_id, email FROM users "
            "WHERE role = 'student' ORDER BY full_name"
        ).fetchall()
        reservations = db.execute(
            "SELECT r.*, u.full_name, f.name AS facility_name FROM reservations r "
            "JOIN users u ON u.id = r.user_id JOIN facilities f ON f.id = r.facility_id "
            "ORDER BY r.reservation_date DESC, r.id DESC LIMIT 10"
        ).fetchall()
        registrations = db.execute(
            "SELECT c.class_name, c.class_date, c.start_time, u.full_name, u.student_id "
            "FROM class_registrations cr JOIN fitness_classes c ON c.id = cr.class_id "
            "JOIN users u ON u.id = cr.user_id "
            "ORDER BY c.class_date, c.start_time LIMIT 12"
        ).fetchall()
        active_checkins = db.execute(
            "SELECT gc.id, u.full_name, u.student_id, gc.checked_in_at "
            "FROM gym_checkins gc JOIN users u ON u.id = gc.user_id "
            "WHERE gc.checked_out_at IS NULL ORDER BY gc.checked_in_at DESC"
        ).fetchall()
        return render_template(
            "staff_dashboard.html",
            students=students,
            reservations=reservations,
            registrations=registrations,
            active_checkins=active_checkins,
            occupancy=occupancy(),
        )

    @app.route("/staff/classes", methods=["GET", "POST"])
    @roles_required("staff", "admin")
    def manage_classes():
        db = get_db()
        today = date.today().isoformat()
        if request.method == "POST":
            action = request.form.get("action")
            class_id = request.form.get("class_id", type=int)
            db.execute("BEGIN IMMEDIATE")
            try:
                save_schedule_change(db, action, class_id, today)
            except ValueError as error:
                db.rollback()
                flash(str(error), "error")
            else:
                db.commit()
                flash({"add": "Class added.", "edit": "Class updated.",
                       "cancel": "Class cancelled."}[action], "success")
            return redirect(url_for("manage_classes"))

        classes = db.execute(
            "SELECT * FROM fitness_classes WHERE class_date >= ?", (today,)
        ).fetchall()
        classes = sorted(classes, key=lambda row: (
            row["class_date"], datetime.strptime(row["start_time"], "%I:%M %p").time()
        ))
        return render_template("manage_classes.html", classes=classes, today=today,
                               time_inputs={row["id"]: datetime.strptime(
                                   row["start_time"], "%I:%M %p").strftime("%H:%M")
                                   for row in classes})

    def save_schedule_change(db, action, class_id, today):
        if action not in ("add", "edit", "cancel"):
            raise ValueError("Choose a valid schedule action.")
        if action != "add":
            current = db.execute(
                "SELECT * FROM fitness_classes WHERE id = ? AND class_date >= ?",
                (class_id, today),
            ).fetchone()
            if current is None:
                raise ValueError("This class is no longer on the schedule.")
        if action == "cancel":
            # Foreign keys remove both the roster and waitlist in this transaction.
            db.execute("DELETE FROM fitness_classes WHERE id = ?", (class_id,))
            return

        name = request.form.get("class_name", "").strip()
        instructor = request.form.get("instructor", "").strip()
        description = request.form.get("description", "").strip()
        if not name or not instructor:
            raise ValueError("Enter a class name and instructor.")
        try:
            class_date = date.fromisoformat(request.form.get("class_date", "")).isoformat()
            start = datetime.strptime(request.form.get("start_time", ""), "%H:%M")
        except ValueError:
            raise ValueError("Enter a valid date and start time.") from None
        if class_date < today:
            raise ValueError("Choose today or a future date.")
        duration = request.form.get("duration_minutes", type=int)
        capacity = request.form.get("max_capacity", type=int)
        if duration is None or not 15 <= duration <= 180:
            raise ValueError("Duration must be between 15 and 180 minutes.")
        if capacity is None or not 1 <= capacity <= 2**63 - 1:
            raise ValueError("Enter a valid positive capacity.")
        values = (name, instructor, class_date, start.strftime("%I:%M %p"),
                  duration, capacity, description)
        if action == "add":
            image = CLASS_IMAGES.get(name, CLASS_IMAGES["Cardio Fitness"])
            db.execute(
                "INSERT INTO fitness_classes (class_name, instructor, class_date, start_time, "
                "duration_minutes, max_capacity, description, image_url) VALUES (?,?,?,?,?,?,?,?)",
                (*values, image),
            )
            return

        enrolled = db.execute(
            "SELECT COUNT(*) FROM class_registrations WHERE class_id = ?", (class_id,)
        ).fetchone()[0]
        if capacity < enrolled:
            raise ValueError(f"Capacity must allow for the {enrolled} registered students.")
        db.execute(
            "UPDATE fitness_classes SET class_name=?, instructor=?, class_date=?, start_time=?, "
            "duration_minutes=?, max_capacity=?, description=? WHERE id=?", (*values, class_id),
        )
        while enrolled < capacity and fill_from_waitlist(db, class_id):
            enrolled = db.execute(
                "SELECT COUNT(*) FROM class_registrations WHERE class_id = ?", (class_id,)
            ).fetchone()[0]

    @app.post("/staff/check-in")
    @roles_required("staff", "admin")
    def staff_checkin():
        student_id = request.form.get("student_id", "").strip()
        action = request.form.get("action", "")
        db = get_db()
        student = db.execute(
            "SELECT id FROM users WHERE student_id = ? AND role = 'student'",
            (student_id,),
        ).fetchone()
        if student is None or action not in {"check_in", "check_out"}:
            flash("Enter a valid student ID and check-in action.", "error")
            return redirect(url_for("staff_dashboard"))
        if action == "check_in":
            try:
                db.execute("BEGIN IMMEDIATE")
                current_count = db.execute(
                    "SELECT COUNT(*) AS total FROM gym_checkins WHERE checked_out_at IS NULL"
                ).fetchone()["total"]
                if current_count >= app.config["GYM_CAPACITY"]:
                    db.rollback()
                    flash("The gym is at capacity. Check-in was not recorded.", "error")
                    return redirect(url_for("staff_dashboard"))
                db.execute(
                    "INSERT INTO gym_checkins (user_id, checked_in_at) VALUES (?, ?)",
                    (student["id"], datetime.now().isoformat(timespec="seconds")),
                )
                db.commit()
                flash("Student checked in.", "success")
            except sqlite3.IntegrityError:
                db.rollback()
                flash("That student is already checked in.", "info")
        else:
            cursor = db.execute(
                "UPDATE gym_checkins SET checked_out_at = ? "
                "WHERE user_id = ? AND checked_out_at IS NULL",
                (datetime.now().isoformat(timespec="seconds"), student["id"]),
            )
            db.commit()
            flash(
                "Student checked out." if cursor.rowcount else "That student is not currently checked in.",
                "success" if cursor.rowcount else "info",
            )
        return redirect(url_for("staff_dashboard"))

    @app.get("/admin")
    @roles_required("admin")
    def admin_dashboard():
        db = get_db()
        metrics = {
            "students": db.execute(
                "SELECT COUNT(*) AS n FROM users WHERE role = 'student'"
            ).fetchone()["n"],
            "reservations": db.execute(
                "SELECT COUNT(*) AS n FROM reservations WHERE status = 'active'"
            ).fetchone()["n"],
            "class_registrations": db.execute(
                "SELECT COUNT(*) AS n FROM class_registrations"
            ).fetchone()["n"],
        }
        users = db.execute(
            "SELECT id, full_name, student_id, email, username, role "
            "FROM users ORDER BY role, full_name"
        ).fetchall()
        facilities_rows = db.execute(
            "SELECT * FROM facilities ORDER BY name"
        ).fetchall()
        return render_template(
            "admin_dashboard.html",
            metrics=metrics,
            users=users,
            facilities=facilities_rows,
            occupancy=occupancy(),
        )

    @app.get("/admin/report")
    @roles_required("admin")
    def usage_report():
        db = get_db()
        days = request.args.get("days", 7, type=int)
        if days not in (7, 14, 30):
            days = 7
        since = (date.today() - timedelta(days=days - 1)).isoformat()

        daily = db.execute(
            "SELECT substr(checked_in_at, 1, 10) AS day, COUNT(*) AS visits "
            "FROM gym_checkins WHERE checked_in_at >= ? GROUP BY day ORDER BY day",
            (since,),
        ).fetchall()
        busy_hours = db.execute(
            "SELECT CAST(substr(checked_in_at, 12, 2) AS INTEGER) AS hour, COUNT(*) AS visits "
            "FROM gym_checkins WHERE checked_in_at >= ? "
            "GROUP BY hour ORDER BY visits DESC, hour LIMIT 5",
            (since,),
        ).fetchall()
        class_fill = db.execute(
            "SELECT c.class_name, c.class_date, c.max_capacity, "
            "(SELECT COUNT(*) FROM class_registrations cr WHERE cr.class_id = c.id) AS enrolled, "
            "(SELECT COUNT(*) FROM class_waitlist w WHERE w.class_id = c.id) AS waiting "
            "FROM fitness_classes c WHERE c.class_date >= ? ORDER BY c.class_date, c.start_time",
            (date.today().isoformat(),),
        ).fetchall()
        facility_use = db.execute(
            "SELECT f.name, COUNT(r.id) AS bookings FROM facilities f "
            "LEFT JOIN reservations r ON r.facility_id = f.id AND r.status = 'active' "
            "GROUP BY f.id ORDER BY bookings DESC, f.name"
        ).fetchall()

        total = sum(row["visits"] for row in daily)
        most = max((row["visits"] for row in daily), default=0)
        return render_template(
            "usage_report.html",
            days=days,
            daily=daily,
            most=most,
            total=total,
            average=round(total / days, 1),
            busy_hours=busy_hours,
            class_fill=class_fill,
            facility_use=facility_use,
        )

    @app.post("/admin/users/<int:user_id>/role")
    @roles_required("admin")
    def admin_update_role(user_id):
        role = request.form.get("role", "")
        if role not in {"student", "staff", "admin"}:
            flash("Choose a valid role.", "error")
        elif user_id == g.user["id"] and role != "admin":
            flash("You cannot remove your own administrator access.", "error")
        else:
            cursor = get_db().execute(
                "UPDATE users SET role = ? WHERE id = ?", (role, user_id)
            )
            get_db().commit()
            flash("User role updated." if cursor.rowcount else "User not found.", "success" if cursor.rowcount else "error")
        return redirect(url_for("admin_dashboard"))

    @app.post("/admin/facilities/<int:facility_id>/toggle")
    @roles_required("admin")
    def admin_toggle_facility(facility_id):
        db = get_db()
        facility = db.execute(
            "SELECT is_active FROM facilities WHERE id = ?", (facility_id,)
        ).fetchone()
        if facility is None:
            flash("Facility not found.", "error")
        else:
            db.execute(
                "UPDATE facilities SET is_active = ? WHERE id = ?",
                (0 if facility["is_active"] else 1, facility_id),
            )
            db.commit()
            flash("Facility availability updated.", "success")
        return redirect(url_for("admin_dashboard"))

    return app


def get_db():
    if "db" not in g:
        connection = sqlite3.connect(
            str(Path(current_app.config["DATABASE"])), timeout=10
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 10000")
        g.db = connection
    return g.db


app = create_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=os.environ.get("FLASK_DEBUG") == "1")

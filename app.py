import os
import io
import sqlite3
import secrets
from functools import wraps
from datetime import datetime

import qrcode
from flask import (
    Flask, render_template, request, redirect, url_for,
    flash, session, jsonify, send_file, abort
)
from werkzeug.security import generate_password_hash, check_password_hash

# =========================================================
# CONFIGURATION
# =========================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "campusvibe.db")

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
INITIAL_ADMIN_EMAIL = os.environ.get("INITIAL_ADMIN_EMAIL", "admin@campusvibe.com")
INITIAL_ADMIN_PASSWORD = os.environ.get("INITIAL_ADMIN_PASSWORD", "")

# =========================================================
# DATABASE HELPERS
# =========================================================

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def table_columns(conn, table):
    return {
        row["name"]
        for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
    }


def add_column_if_missing(conn, table, column, definition):
    if column not in table_columns(conn, table):
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def init_db():
        # RESET EXISTING ADMIN PASSWORD
    reset_password = os.environ.get("RESET_ADMIN_PASSWORD", "")

    if reset_password:
        conn.execute(
            """
            UPDATE users
            SET password = ?
            WHERE email = ? AND role = 'admin'
            """,
            (
                generate_password_hash(reset_password),
                INITIAL_ADMIN_EMAIL
            )
        )
    """Create new tables and safely add columns to an existing database."""
    conn = get_db()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT DEFAULT 'student'
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            category TEXT,
            description TEXT,
            event_date TEXT,
            event_time TEXT,
            venue TEXT,
            seats INTEGER DEFAULT 0
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS registrations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            event_id INTEGER,
            registration_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, event_id),
            FOREIGN KEY(user_id) REFERENCES users(id),
            FOREIGN KEY(event_id) REFERENCES events(id)
        )
    """)

    # Additive migrations: existing rows and tables are preserved.
    add_column_if_missing(conn, "events", "organizer_id", "INTEGER")
    add_column_if_missing(conn, "registrations", "status", "TEXT DEFAULT 'confirmed'")
    add_column_if_missing(conn, "registrations", "qr_token", "TEXT")

    conn.execute("""
        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            registration_id INTEGER UNIQUE,
            user_id INTEGER,
            event_id INTEGER,
            marked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(registration_id) REFERENCES registrations(id),
            FOREIGN KEY(user_id) REFERENCES users(id),
            FOREIGN KEY(event_id) REFERENCES events(id)
        )
    """)

    add_column_if_missing(conn, "attendance", "certificate_code", "TEXT")

    conn.execute("""
        CREATE TABLE IF NOT EXISTS wishlists (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            event_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, event_id),
            FOREIGN KEY(user_id) REFERENCES users(id),
            FOREIGN KEY(event_id) REFERENCES events(id)
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            event_id INTEGER NOT NULL,
            rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
            comment TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, event_id),
            FOREIGN KEY(user_id) REFERENCES users(id),
            FOREIGN KEY(event_id) REFERENCES events(id)
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS contact_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            subject TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            is_read INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    # Ensure old registrations receive a status and QR token.
    old_regs = conn.execute("""
        SELECT id FROM registrations
        WHERE qr_token IS NULL OR qr_token = ''
    """).fetchall()
    for row in old_regs:
        conn.execute(
            "UPDATE registrations SET qr_token = ?, status = COALESCE(status, 'confirmed') WHERE id = ?",
            (secrets.token_urlsafe(24), row["id"])
        )

    # Give previously issued attendance records a unique verification code.
    old_attendance = conn.execute(
        "SELECT id FROM attendance WHERE certificate_code IS NULL OR certificate_code = ''"
    ).fetchall()
    for row in old_attendance:
        conn.execute(
            "UPDATE attendance SET certificate_code = ? WHERE id = ?",
            ("CV-" + secrets.token_hex(6).upper(), row["id"])
        )

    # Create default admin only if it does not already exist.
    admin = conn.execute(
        "SELECT id FROM users WHERE email = ?",
        (INITIAL_ADMIN_EMAIL,)
    ).fetchone()
    if not admin and INITIAL_ADMIN_PASSWORD:
        conn.execute("""
            INSERT INTO users (name, email, password, role)
            VALUES (?, ?, ?, 'admin')
        """, (
            "Administrator",
            INITIAL_ADMIN_EMAIL,
            generate_password_hash(INITIAL_ADMIN_PASSWORD)
        ))
# RESET EXISTING ADMIN PASSWORD
reset_password = os.environ.get("RESET_ADMIN_PASSWORD", "")

if reset_password:
    conn.execute(
        """
        UPDATE users
        SET password = ?
        WHERE email = ? AND role = 'admin'
        """,
        (
            generate_password_hash(reset_password),
            INITIAL_ADMIN_EMAIL
        )
    )
    conn.commit()
    conn.close()


def notify_user(user_id, title, message):
    conn = get_db()
    conn.execute(
        "INSERT INTO notifications (user_id, title, message) VALUES (?, ?, ?)",
        (user_id, title, message)
    )
    conn.commit()
    conn.close()


# =========================================================
# ACCESS CONTROL
# =========================================================

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Please login first.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def role_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if "user_id" not in session:
                flash("Please login first.", "warning")
                return redirect(url_for("login"))
            if session.get("role") not in roles:
                flash("You are not authorized to access this page.", "danger")
                return redirect(url_for("home"))
            return view(*args, **kwargs)
        return wrapped
    return decorator


admin_required = role_required("admin")
student_required = role_required("student")


# =========================================================
# PUBLIC PAGES
# =========================================================

@app.route("/")
def home():
    return render_template("index.html")


@app.route("/about")
def about():
    return render_template("about.html")


@app.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        subject = request.form.get("subject", "").strip()
        message = request.form.get("message", "").strip()
        if not all((name, email, subject, message)):
            flash("Please complete all contact form fields.", "danger")
            return redirect(url_for("contact"))
        conn = get_db()
        conn.execute(
            "INSERT INTO contact_messages (name, email, subject, message) VALUES (?, ?, ?, ?)",
            (name, email, subject, message)
        )
        conn.commit()
        conn.close()
        flash("Your message has been sent successfully. Thank you!", "success")
        return redirect(url_for("contact"))
    return render_template("contact.html")


@app.route("/faq")
def faq():
    return render_template("faq.html")


@app.route("/events")
def events():
    conn = get_db()
    event_list = conn.execute("SELECT * FROM events ORDER BY id DESC").fetchall()
    conn.close()
    return render_template("events.html", events=event_list)


@app.route("/event/<int:event_id>")
def event_details(event_id):
    conn = get_db()
    event = conn.execute(
        "SELECT * FROM events WHERE id = ?", (event_id,)
    ).fetchone()
    conn.close()
    if not event:
        flash("Event not found.", "danger")
        return redirect(url_for("events"))
    return render_template("event_details.html", event=event)


# =========================================================
# STUDENT EXTRAS: WISHLIST, CALENDAR AND LEADERBOARD
# =========================================================

@app.route("/my-wishlist")
@login_required
@student_required
def my_wishlist():
    conn = get_db()
    saved_events = conn.execute("""
        SELECT events.* FROM wishlists
        JOIN events ON events.id = wishlists.event_id
        WHERE wishlists.user_id = ?
        ORDER BY events.event_date ASC, events.id DESC
    """, (session["user_id"],)).fetchall()
    conn.close()
    return render_template("my_wishlist.html", events=saved_events)


@app.route("/wishlist/toggle/<int:event_id>", methods=["POST"])
@login_required
@student_required
def toggle_wishlist(event_id):
    conn = get_db()
    event = conn.execute("SELECT id FROM events WHERE id = ?", (event_id,)).fetchone()
    if not event:
        conn.close()
        flash("Event not found.", "danger")
        return redirect(url_for("events"))
    saved = conn.execute(
        "SELECT id FROM wishlists WHERE user_id = ? AND event_id = ?",
        (session["user_id"], event_id)
    ).fetchone()
    if saved:
        conn.execute("DELETE FROM wishlists WHERE user_id = ? AND event_id = ?",
                      (session["user_id"], event_id))
        flash("Event removed from your wishlist.", "success")
    else:
        conn.execute("INSERT INTO wishlists (user_id, event_id) VALUES (?, ?)",
                      (session["user_id"], event_id))
        flash("Event saved to your wishlist.", "success")
    conn.commit()
    conn.close()
    return redirect(request.referrer or url_for("my_wishlist"))


@app.route("/event-calendar")
@login_required
@student_required
def event_calendar():
    conn = get_db()
    calendar_events = conn.execute("""
        SELECT * FROM events
        WHERE event_date IS NOT NULL AND event_date != ''
        ORDER BY event_date ASC, event_time ASC
    """).fetchall()
    conn.close()
    return render_template("event_calendar.html", events=calendar_events)


@app.route("/leaderboard")
@login_required
@student_required
def leaderboard():
    conn = get_db()
    leaders = conn.execute("""
        SELECT users.id, users.name,
               COUNT(DISTINCT attendance.id) AS attended_events,
               COUNT(DISTINCT registrations.id) AS registered_events,
               COUNT(DISTINCT attendance.id) AS points
        FROM users
        LEFT JOIN registrations ON registrations.user_id = users.id
        LEFT JOIN attendance ON attendance.user_id = users.id
        WHERE users.role = 'student'
        GROUP BY users.id
        ORDER BY points DESC, attended_events DESC, registered_events DESC, users.name ASC
        LIMIT 50
    """).fetchall()
    conn.close()
    return render_template("leaderboard.html", leaders=leaders)


# =========================================================
# LOGIN, REGISTER, LOGOUT
# =========================================================

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        conn = get_db()
        user = conn.execute(
            "SELECT * FROM users WHERE email = ?", (email,)
        ).fetchone()
        conn.close()

        if user and check_password_hash(user["password"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["name"] = user["name"]
            session["email"] = user["email"]
            session["role"] = user["role"]
            flash("Login successful!", "success")

            if user["role"] == "admin":
                return redirect(url_for("admin_dashboard"))
            if user["role"] == "student":
                return redirect(url_for("student_dashboard"))
            session.clear()
            flash("This account role is not supported.", "danger")
            return redirect(url_for("login"))

        flash("Invalid email or password.", "danger")

    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("login.html", auth_mode="register")

    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    if not name or not email or not password:
        flash("All fields are required.", "danger")
        return redirect(url_for("register"))
    if len(password) < 6:
        flash("Password must contain at least 6 characters.", "danger")
        return redirect(url_for("register"))

    conn = get_db()
    try:
        conn.execute("""
            INSERT INTO users (name, email, password, role)
            VALUES (?, ?, ?, 'student')
        """, (name, email, generate_password_hash(password)))
        conn.commit()
        flash("Account created successfully. Please login.", "success")
    except sqlite3.IntegrityError:
        flash("This email is already registered.", "danger")
        return redirect(url_for("register"))
    finally:
        conn.close()

    return redirect(url_for("login"))


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("home"))


# =========================================================
# STUDENT DASHBOARD AND PROFILE
# =========================================================

@app.route("/student-dashboard")
@login_required
@student_required
def student_dashboard():
    conn = get_db()
    user_id = session["user_id"]

    total_events = conn.execute("""
        SELECT COUNT(*) FROM registrations
        WHERE user_id = ? AND status = 'confirmed'
    """, (user_id,)).fetchone()[0]

    total_qr_passes = conn.execute("""
        SELECT COUNT(*) FROM registrations
        WHERE user_id = ? AND status = 'confirmed'
          AND qr_token IS NOT NULL
    """, (user_id,)).fetchone()[0]

    total_certificates = conn.execute(
        "SELECT COUNT(*) FROM attendance WHERE user_id = ?",
        (user_id,)
    ).fetchone()[0]

    upcoming_events = conn.execute("""
        SELECT * FROM events
        WHERE event_date >= date('now')
        ORDER BY event_date ASC
        LIMIT 3
    """).fetchall()

    conn.close()
    return render_template(
        "student_dashboard.html",
        total_events=total_events,
        total_qr_passes=total_qr_passes,
        total_certificates=total_certificates,
        upcoming_events=upcoming_events
    )


@app.route("/my-profile")
@login_required
def my_profile():
    conn = get_db()
    user = conn.execute(
        "SELECT * FROM users WHERE id = ?", (session["user_id"],)
    ).fetchone()
    conn.close()
    return render_template("my_profile.html", user=user)


# =========================================================
# EVENT REGISTRATION
# =========================================================

@app.route("/event/<int:event_id>/register", methods=["GET", "POST"])
@login_required
@student_required
def register_for_event(event_id):
    conn = get_db()
    event = conn.execute(
        "SELECT * FROM events WHERE id = ?", (event_id,)
    ).fetchone()

    if not event:
        conn.close()
        flash("Event not found.", "danger")
        return redirect(url_for("events"))

    existing = conn.execute("""
        SELECT id FROM registrations
        WHERE user_id = ? AND event_id = ?
    """, (session["user_id"], event_id)).fetchone()

    if existing:
        conn.close()
        flash("You are already registered for this event.", "warning")
        return redirect(url_for("my_registrations"))

    capacity = event["seats"] or 0
    if capacity > 0:
        booked = conn.execute("""
            SELECT COUNT(*) FROM registrations
            WHERE event_id = ? AND status = 'confirmed'
        """, (event_id,)).fetchone()[0]
        if booked >= capacity:
            conn.close()
            flash("Sorry, all seats for this event are booked.", "danger")
            return redirect(url_for("event_details", event_id=event_id))

    token = secrets.token_urlsafe(32)
    conn.execute("""
        INSERT INTO registrations (user_id, event_id, status, qr_token)
        VALUES (?, ?, 'confirmed', ?)
    """, (session["user_id"], event_id, token))
    conn.commit()
    conn.close()

    notify_user(
        session["user_id"],
        "Registration Successful",
        f"You have registered for {event['title']}."
    )
    flash("Event registration successful!", "success")
    return redirect(url_for("my_registrations"))


@app.route("/cancel-registration/<int:registration_id>", methods=["POST"])
@login_required
@student_required
def cancel_registration(registration_id):
    conn = get_db()
    registration = conn.execute("""
        SELECT * FROM registrations
        WHERE id = ? AND user_id = ?
    """, (registration_id, session["user_id"])).fetchone()

    if not registration:
        conn.close()
        flash("Registration not found.", "danger")
        return redirect(url_for("my_registrations"))

    conn.execute("DELETE FROM attendance WHERE registration_id = ?", (registration_id,))
    conn.execute("DELETE FROM registrations WHERE id = ?", (registration_id,))
    conn.commit()
    conn.close()
    flash("Registration cancelled.", "success")
    return redirect(url_for("my_registrations"))


@app.route("/my-registrations")
@login_required
@student_required
def my_registrations():
    conn = get_db()
    registrations = conn.execute("""
        SELECT registrations.id, events.title, events.event_date,
               events.event_time, events.venue,
               registrations.registration_date, registrations.status
        FROM registrations
        JOIN events ON events.id = registrations.event_id
        WHERE registrations.user_id = ?
        ORDER BY registrations.id DESC
    """, (session["user_id"],)).fetchall()
    conn.close()
    return render_template("my_registrations.html", registrations=registrations)


# =========================================================
# QR PASSES AND ATTENDANCE
# =========================================================

@app.route("/my-qr-pass")
@login_required
@student_required
def my_qr_pass():
    conn = get_db()
    registrations = conn.execute("""
        SELECT registrations.id, registrations.qr_token,
               events.title, events.event_date, events.event_time, events.venue
        FROM registrations
        JOIN events ON events.id = registrations.event_id
        WHERE registrations.user_id = ?
          AND registrations.status = 'confirmed'
        ORDER BY registrations.id DESC
    """, (session["user_id"],)).fetchall()
    conn.close()
    return render_template("my_qr_pass.html", registrations=registrations)


@app.route("/qr-code/<int:registration_id>")
@login_required
@student_required
def qr_code(registration_id):
    conn = get_db()
    registration = conn.execute("""
        SELECT qr_token FROM registrations
        WHERE id = ? AND user_id = ? AND status = 'confirmed'
    """, (registration_id, session["user_id"])).fetchone()
    conn.close()

    if not registration or not registration["qr_token"]:
        abort(404)

    image = qrcode.make(registration["qr_token"])
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    buffer.seek(0)
    return send_file(buffer, mimetype="image/png", download_name="campusvibe_qr.png")


@app.route("/scan-attendance")
@login_required
@admin_required
def scan_attendance_page():
    conn = get_db()
    event_list = conn.execute("SELECT * FROM events ORDER BY id DESC").fetchall()
    conn.close()
    return render_template("scan_attendance.html", my_events=event_list, events=event_list)


@app.route("/api/attendance/scan", methods=["POST"])
@login_required
@admin_required
def scan_attendance():
    data = request.get_json(silent=True) or {}
    qr_data = (data.get("qr_data") or "").strip()
    try:
        event_id = int(data.get("event_id"))
    except (TypeError, ValueError):
        return jsonify(success=False, message="Please select a valid event."), 400

    if not qr_data:
        return jsonify(success=False, message="QR data is missing."), 400

    conn = get_db()
    event = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    if not event:
        conn.close()
        return jsonify(success=False, message="Event not found."), 404

    registration = conn.execute("""
        SELECT * FROM registrations
        WHERE qr_token = ? AND event_id = ? AND status = 'confirmed'
    """, (qr_data, event_id)).fetchone()

    if not registration:
        conn.close()
        return jsonify(success=False, message="Invalid QR pass for this event."), 404

    already = conn.execute(
        "SELECT id FROM attendance WHERE registration_id = ?",
        (registration["id"],)
    ).fetchone()
    if already:
        conn.close()
        return jsonify(success=False, message="Attendance already marked."), 409

    certificate_code = "CV-" + secrets.token_hex(6).upper()
    conn.execute("""
        INSERT INTO attendance (registration_id, user_id, event_id, certificate_code)
        VALUES (?, ?, ?, ?)
    """, (registration["id"], registration["user_id"], event_id, certificate_code))
    conn.commit()
    conn.close()

    notify_user(
        registration["user_id"],
        "Attendance Confirmed",
        f"Your attendance for {event['title']} has been marked."
    )
    return jsonify(success=True, message="Attendance marked successfully.")


# =========================================================
# CERTIFICATES
# =========================================================

@app.route("/my-certificates")
@login_required
@student_required
def my_certificates():
    conn = get_db()
    certificates = conn.execute("""
        SELECT events.id AS event_id, events.title, events.event_date,
               attendance.marked_at
        FROM attendance
        JOIN events ON events.id = attendance.event_id
        WHERE attendance.user_id = ?
        ORDER BY attendance.marked_at DESC
    """, (session["user_id"],)).fetchall()
    conn.close()
    return render_template("my_certificates.html", certificates=certificates)


@app.route("/certificate/<int:event_id>")
@login_required
@student_required
def download_certificate(event_id):
    conn = get_db()
    record = conn.execute("""
        SELECT users.name, events.title, events.event_date, attendance.certificate_code
        FROM attendance
        JOIN users ON users.id = attendance.user_id
        JOIN events ON events.id = attendance.event_id
        WHERE attendance.user_id = ? AND attendance.event_id = ?
    """, (session["user_id"], event_id)).fetchone()
    conn.close()

    if not record:
        flash("Certificate is not available until your attendance is recorded.", "warning")
        return redirect(url_for("my_certificates"))

    try:
        from reportlab.pdfgen import canvas
    except ImportError:
        flash("Install reportlab to download certificates.", "danger")
        return redirect(url_for("my_certificates"))

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(842, 595))
    pdf.setTitle("CampusVibe Certificate")
    pdf.setFont("Helvetica-Bold", 28)
    pdf.drawCentredString(421, 465, "CERTIFICATE OF PARTICIPATION")
    pdf.setFont("Helvetica", 17)
    pdf.drawCentredString(421, 390, "This certificate is proudly presented to")
    pdf.setFont("Helvetica-Bold", 26)
    pdf.drawCentredString(421, 335, record["name"])
    pdf.setFont("Helvetica", 16)
    pdf.drawCentredString(421, 270, "For participating in")
    pdf.setFont("Helvetica-Bold", 21)
    pdf.drawCentredString(421, 230, record["title"])
    pdf.setFont("Helvetica", 12)
    pdf.drawCentredString(421, 150, "CampusVibe - Smart College Event Management")
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawCentredString(421, 112, f"Certificate ID: {record['certificate_code']}")
    pdf.setFont("Helvetica", 10)
    pdf.drawCentredString(421, 92, "Verify at: /verify-certificate")
    pdf.save()
    buffer.seek(0)
    return send_file(
        buffer, mimetype="application/pdf", as_attachment=True,
        download_name="CampusVibe_Certificate.pdf"
    )


@app.route("/verify-certificate", methods=["GET", "POST"])
def verify_certificate():
    certificate = None
    searched = False
    code = ""
    if request.method == "POST":
        searched = True
        code = request.form.get("certificate_code", "").strip().upper()
        conn = get_db()
        certificate = conn.execute("""
            SELECT attendance.certificate_code, users.name AS student_name,
                   events.title AS event_title, events.event_date,
                   attendance.marked_at
            FROM attendance
            JOIN users ON users.id = attendance.user_id
            JOIN events ON events.id = attendance.event_id
            WHERE UPPER(attendance.certificate_code) = ?
        """, (code,)).fetchone()
        conn.close()
    return render_template("verify_certificate.html", certificate=certificate,
                           searched=searched, code=code)


# =========================================================
# FEEDBACK
# =========================================================

@app.route("/feedback", methods=["GET", "POST"])
@login_required
@student_required
def feedback():
    conn = get_db()

    if request.method == "POST":
        try:
            event_id = int(request.form.get("event_id", ""))
            rating = int(request.form.get("rating", ""))
        except (TypeError, ValueError):
            conn.close()
            flash("Please select an event and rating.", "danger")
            return redirect(url_for("feedback"))

        comment = request.form.get("comment", "").strip()
        if rating < 1 or rating > 5:
            conn.close()
            flash("Rating must be between 1 and 5.", "danger")
            return redirect(url_for("feedback"))

        attended = conn.execute("""
            SELECT id FROM attendance
            WHERE user_id = ? AND event_id = ?
        """, (session["user_id"], event_id)).fetchone()

        if not attended:
            conn.close()
            flash("Feedback is available only after event attendance.", "warning")
            return redirect(url_for("feedback"))

        try:
            conn.execute("""
                INSERT INTO feedback (user_id, event_id, rating, comment)
                VALUES (?, ?, ?, ?)
            """, (session["user_id"], event_id, rating, comment))
            conn.commit()
            flash("Thank you! Your feedback has been submitted.", "success")
        except sqlite3.IntegrityError:
            flash("You have already submitted feedback for this event.", "warning")
        finally:
            conn.close()
        return redirect(url_for("feedback"))

    attended_events = conn.execute("""
        SELECT events.*
        FROM events
        JOIN attendance ON attendance.event_id = events.id
        WHERE attendance.user_id = ?
          AND events.id NOT IN (
              SELECT event_id FROM feedback WHERE user_id = ?
          )
        ORDER BY events.event_date DESC
    """, (session["user_id"], session["user_id"])).fetchall()
    conn.close()
    return render_template(
        "feedback.html",
        registered_events=attended_events,
        events=attended_events
    )


# =========================================================
# NOTIFICATIONS
# =========================================================

@app.route("/notifications")
@login_required
def notifications():
    conn = get_db()
    items = conn.execute("""
        SELECT * FROM notifications
        WHERE user_id = ?
        ORDER BY created_at DESC
    """, (session["user_id"],)).fetchall()
    conn.execute(
        "UPDATE notifications SET is_read = 1 WHERE user_id = ?",
        (session["user_id"],)
    )
    conn.commit()
    conn.close()
    return render_template("notifications.html", notifications=items, feedback_list=[])


# =========================================================
# ADMIN DASHBOARD AND MANAGEMENT
# =========================================================

@app.route("/admin-dashboard")
@login_required
@admin_required
def admin_dashboard():
    conn = get_db()
    total_students = conn.execute(
        "SELECT COUNT(*) FROM users WHERE role = 'student'"
    ).fetchone()[0]
    total_attendance = conn.execute("SELECT COUNT(*) FROM attendance").fetchone()[0]
    total_events = conn.execute(
        "SELECT COUNT(*) FROM events"
    ).fetchone()[0]
    total_registrations = conn.execute(
        "SELECT COUNT(*) FROM registrations"
    ).fetchone()[0]
    conn.close()
    return render_template(
        "admin_dashboard.html",
        total_students=total_students,
        total_events=total_events,
        total_registrations=total_registrations,
        total_attendance=total_attendance
    )


@app.route("/manage-students")
@login_required
@admin_required
def manage_students():
    conn = get_db()
    students = conn.execute("""
        SELECT * FROM users
        WHERE role = 'student'
        ORDER BY id DESC
    """).fetchall()
    conn.close()
    return render_template("manage_students.html", students=students)


@app.route("/manage-events")
@login_required
@admin_required
def manage_events():
    conn = get_db()
    event_list = conn.execute("SELECT * FROM events ORDER BY id DESC").fetchall()
    conn.close()
    return render_template("manage_events.html", events=event_list)


@app.route("/add-event", methods=["GET", "POST"])
@login_required
@admin_required
def add_event():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        category = request.form.get("category", "")
        description = request.form.get("description", "")
        event_date = request.form.get("event_date", "")
        event_time = request.form.get("event_time", "")
        venue = request.form.get("venue", "")
        try:
            seats = int(request.form.get("seats", 0))
        except (TypeError, ValueError):
            seats = 0

        if not title:
            flash("Event title is required.", "danger")
            return redirect(url_for("add_event"))

        conn = get_db()
        conn.execute("""
            INSERT INTO events
            (title, category, description, event_date, event_time, venue, seats)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (title, category, description, event_date, event_time, venue, seats))
        conn.commit()
        conn.close()
        flash("Event added successfully.", "success")
        return redirect(url_for("manage_events"))
    return render_template("add_event.html")


@app.route("/delete-event/<int:event_id>", methods=["POST"])
@login_required
@admin_required
def delete_event(event_id):
    conn = get_db()
    conn.execute("DELETE FROM feedback WHERE event_id = ?", (event_id,))
    conn.execute("DELETE FROM attendance WHERE event_id = ?", (event_id,))
    conn.execute("DELETE FROM registrations WHERE event_id = ?", (event_id,))
    conn.execute("DELETE FROM events WHERE id = ?", (event_id,))
    conn.commit()
    conn.close()
    flash("Event deleted successfully.", "success")
    return redirect(url_for("manage_events"))


@app.route("/manage-registrations")
@login_required
@admin_required
def manage_registrations():
    conn = get_db()
    registrations = conn.execute("""
        SELECT registrations.id,
               users.name AS student_name,
               users.email AS student_email,
               events.title AS event_title,
               registrations.registration_date,
               COALESCE(registrations.status, 'confirmed') AS status
        FROM registrations
        JOIN users ON users.id = registrations.user_id
        JOIN events ON events.id = registrations.event_id
        ORDER BY registrations.id DESC
    """).fetchall()
    confirmed_registrations = conn.execute("""
        SELECT COUNT(*) FROM registrations
        WHERE COALESCE(status, 'confirmed') = 'confirmed'
    """).fetchone()[0]
    pending_registrations = conn.execute(
        "SELECT COUNT(*) FROM registrations WHERE status = 'pending'"
    ).fetchone()[0]
    event_list = conn.execute("SELECT * FROM events ORDER BY id DESC").fetchall()
    conn.close()
    return render_template(
        "manage_registrations.html",
        registrations=registrations,
        confirmed_registrations=confirmed_registrations,
        pending_registrations=pending_registrations,
        events=event_list
    )


# =========================================================
# REPORTS AND EXPORT
# =========================================================

@app.route("/reports")
@login_required
@admin_required
def reports():
    conn = get_db()

    total_students = conn.execute(
        "SELECT COUNT(*) FROM users WHERE role = 'student'"
    ).fetchone()[0]
    total_events = conn.execute(
        "SELECT COUNT(*) FROM events"
    ).fetchone()[0]
    total_registrations = conn.execute(
        "SELECT COUNT(*) FROM registrations"
    ).fetchone()[0]
    total_attendance = conn.execute(
        "SELECT COUNT(*) FROM attendance"
    ).fetchone()[0]

    participation_rate = (
        round(total_attendance / total_registrations * 100, 2)
        if total_registrations else 0
    )

    # Twelve monthly values for the current year.
    monthly_rows = conn.execute("""
        SELECT CAST(strftime('%m', registration_date) AS INTEGER) AS month,
               COUNT(*) AS total
        FROM registrations
        WHERE strftime('%Y', registration_date) = strftime('%Y', 'now')
        GROUP BY strftime('%m', registration_date)
    """).fetchall()
    monthly_map = {row["month"]: row["total"] for row in monthly_rows}
    monthly_registrations = [monthly_map.get(month, 0) for month in range(1, 13)]

    category_rows = conn.execute("""
        SELECT COALESCE(category, 'Other') AS category, COUNT(*) AS total
        FROM events
        GROUP BY category
        ORDER BY total DESC
        LIMIT 6
    """).fetchall()
    category_counts = [row["total"] for row in category_rows]

    event_rows = conn.execute("""
        SELECT events.title, events.category,
               COUNT(registrations.id) AS registrations,
               COALESCE(events.seats, 0) AS capacity
        FROM events
        LEFT JOIN registrations
          ON registrations.event_id = events.id
         AND COALESCE(registrations.status, 'confirmed') = 'confirmed'
        GROUP BY events.id
        ORDER BY registrations DESC
    """).fetchall()

    event_performance = []
    for row in event_rows:
        capacity = row["capacity"] or 0
        percentage = round(row["registrations"] / capacity * 100, 2) if capacity else 0
        event_performance.append({
            "title": row["title"],
            "category": row["category"],
            "registrations": row["registrations"],
            "capacity": capacity,
            "percentage": percentage
        })

    conn.close()
    return render_template(
        "reports.html",
        total_students=total_students,
        total_events=total_events,
        total_registrations=total_registrations,
        participation_rate=participation_rate,
        monthly_registrations=monthly_registrations,
        category_counts=category_counts,
        event_performance=event_performance
    )


@app.route("/export-registrations")
@login_required
@admin_required
def export_registrations():
    try:
        from openpyxl import Workbook
    except ImportError:
        flash("Install openpyxl using pip install openpyxl.", "danger")
        return redirect(url_for("reports"))

    conn = get_db()
    rows = conn.execute("""
        SELECT users.name, users.email, events.title, events.event_date,
               registrations.registration_date, registrations.status
        FROM registrations
        JOIN users ON users.id = registrations.user_id
        JOIN events ON events.id = registrations.event_id
        ORDER BY registrations.id DESC
    """).fetchall()
    conn.close()

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Registrations"
    sheet.append([
        "Student Name", "Email", "Event", "Event Date",
        "Registration Date", "Status"
    ])
    for row in rows:
        sheet.append([
            row["name"], row["email"], row["title"], row["event_date"],
            row["registration_date"], row["status"] or "confirmed"
        ])

    output = io.BytesIO()
    workbook.save(output)
    output.seek(0)
    return send_file(
        output,
        as_attachment=True,
        download_name="CampusVibe_Registrations.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


# =========================================================
# ERROR HANDLERS AND STARTUP
# =========================================================

@app.errorhandler(404)
def not_found(error):
    return "Page not found.", 404


@app.errorhandler(403)
def forbidden(error):
    return "You are not authorized to access this page.", 403


# Initialize database when the application module loads (works with Flask/Render).
init_db()


if __name__ == "__main__":
    app.run(debug=True)

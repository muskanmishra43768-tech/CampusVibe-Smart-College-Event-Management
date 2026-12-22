import os
import io
import sqlite3
import secrets

from flask import Flask

app = Flask(__name__)

app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
def init_db():
    """Create tables, migrate existing database and initialize admin."""

    conn = get_db()

    try:
        # USERS
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                role TEXT DEFAULT 'student'
            )
        """)

        # EVENTS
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

        # REGISTRATIONS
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

        add_column_if_missing(conn, "events", "organizer_id", "INTEGER")
        add_column_if_missing(conn, "registrations", "status", "TEXT DEFAULT 'confirmed'")
        add_column_if_missing(conn, "registrations", "qr_token", "TEXT")

        # ATTENDANCE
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

        # WISHLISTS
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

        # FEEDBACK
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

        # CONTACT MESSAGES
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

        # NOTIFICATIONS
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

        # FIX OLD REGISTRATIONS
        old_regs = conn.execute("""
            SELECT id FROM registrations
            WHERE qr_token IS NULL OR qr_token = ''
        """).fetchall()

        for row in old_regs:
            conn.execute("""
                UPDATE registrations
                SET qr_token = ?,
                    status = COALESCE(status, 'confirmed')
                WHERE id = ?
            """, (secrets.token_urlsafe(24), row["id"]))

        # FIX OLD ATTENDANCE RECORDS
        old_attendance = conn.execute("""
            SELECT id FROM attendance
            WHERE certificate_code IS NULL OR certificate_code = ''
        """).fetchall()

        for row in old_attendance:
            conn.execute("""
                UPDATE attendance
                SET certificate_code = ?
                WHERE id = ?
            """, (
                "CV-" + secrets.token_hex(6).upper(),
                row["id"]
            ))

        # CREATE DEFAULT ADMIN IF NOT EXISTS
        admin = conn.execute(
            "SELECT id FROM users WHERE email = ? AND role = 'admin'",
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
        reset_password = os.environ.get("RESET_ADMIN_PASSWORD", "").strip()

        if reset_password:
            cursor = conn.execute("""
                UPDATE users
                SET password = ?
                WHERE email = ? AND role = 'admin'
            """, (
                generate_password_hash(reset_password),
                INITIAL_ADMIN_EMAIL
            ))

            if cursor.rowcount == 0:
                raise RuntimeError(
                    "Admin account not found. Check INITIAL_ADMIN_EMAIL."
                )

        conn.commit()

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()

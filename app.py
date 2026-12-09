import json
import os
import re
import secrets
import sqlite3
import time
import hashlib
import hmac
from datetime import timedelta
from functools import wraps
from io import BytesIO
from pathlib import Path

import pdfplumber
import requests
from dotenv import load_dotenv
from docx import Document
from flask import (
    Flask,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
from fpdf import FPDF
from werkzeug.security import check_password_hash, generate_password_hash


# ==========================================
# 1. APPLICATION CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=True)

app = Flask(__name__)


def load_or_create_secret_key():
    """Load a stable secret from .env or create a local private key file."""
    configured_key = os.getenv("FLASK_SECRET_KEY", "").strip()
    if configured_key:
        return configured_key

    key_file = BASE_DIR / ".flask_secret_key"
    try:
        if key_file.exists():
            key = key_file.read_text(encoding="utf-8").strip()
            if key:
                return key

        key = secrets.token_hex(32)
        key_file.write_text(key, encoding="utf-8")
        try:
            os.chmod(key_file, 0o600)
        except OSError:
            pass
        app.logger.warning(
            "FLASK_SECRET_KEY was not set in .env. A local key was created in .flask_secret_key."
        )
        return key
    except OSError as error:
        raise RuntimeError(
            "Could not create a Flask session secret. Add FLASK_SECRET_KEY to .env."
        ) from error


app.secret_key = load_or_create_secret_key()
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    # Keep False for localhost HTTP. Set True when deployed over HTTPS.
    SESSION_COOKIE_SECURE=os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    MAX_CONTENT_LENGTH=10 * 1024 * 1024,  # 10 MiB upload limit
)

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "openrouter/free").strip()
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

DATABASE_PATH = BASE_DIR / "mcq_history.db"

# ==========================================
# CSRF PROTECTION FOR AUTHENTICATION
# ==========================================

@app.context_processor
def inject_csrf_token():

    token = session.get("_csrf_token")

    if not token:

        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token

    return {
        "csrf_token": token
    }



@app.before_request
def protect_authentication_requests():

    protected_endpoints = (
        "login",
        "register",
        "logout",
        "update_profile",
        "change_password",
        "generate",
        "submit_attempt",
        "export_quiz",
    )

    if request.endpoint not in protected_endpoints:
        return None

    if request.method not in ("POST", "PUT", "PATCH", "DELETE"):
        return None

    expected_token = session.get("_csrf_token")
    submitted_token = request.headers.get("X-CSRF-Token", "")

    if (
        not expected_token
        or not submitted_token
        or not secrets.compare_digest(
            expected_token,
            submitted_token
        )
    ):

        return jsonify({
            "success": False,
            "error": "Invalid security token. Refresh the page and try again."
        }), 400

    return None



    if request.method not in ("POST", "PUT", "PATCH", "DELETE"):
        return None

    expected_token = session.get("_csrf_token")
    submitted_token = request.headers.get("X-CSRF-Token", "")

    if (
        not expected_token
        or not submitted_token
        or not secrets.compare_digest(
            expected_token,
            submitted_token
        )
    ):
        return jsonify({
            "success": False,
            "error": "Invalid security token. Refresh the page and try again."
        }), 400

    return None

    expected_token = session.get("_csrf_token")
    submitted_token = request.headers.get("X-CSRF-Token", "")

    if (
        not expected_token
        or not submitted_token
        or not secrets.compare_digest(
            expected_token,
            submitted_token
        )
    ):

        return jsonify({
            "success": False,
            "error": "Invalid security token. Refresh the page and try again."
        }), 400

    return None




# ==========================================
# SECURITY RESPONSE HEADERS
# ==========================================

@app.after_request
def add_security_headers(response):

    # Prevent MIME-type sniffing.
    response.headers["X-Content-Type-Options"] = "nosniff"

    # Prevent the application from being embedded in external frames.
    response.headers["X-Frame-Options"] = "DENY"

    # Control referrer information.
    response.headers["Referrer-Policy"] = (
        "strict-origin-when-cross-origin"
    )

    # Disable unnecessary browser capabilities.
    response.headers["Permissions-Policy"] = (
        "camera=(), microphone=(), geolocation=()"
    )

    # Content Security Policy.
    # Allows local JavaScript, CSS and same-origin API requests.
    # Inline styles are currently required by auth.html and profile.html.
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; "
        "font-src 'self'; "
        "connect-src 'self'; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "form-action 'self'; "
        "frame-ancestors 'none'"
    )

    # Prevent caching of sensitive account and API information.
    if (
        request.path.startswith("/api/")
        or request.path.startswith("/export/")
        or request.path == "/profile"
    ):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Pragma"] = "no-cache"

    return response


# ==========================================
# 2. SQLITE DATABASE CONFIGURATION
# ==========================================


def get_db_connection():
    connection = sqlite3.connect(DATABASE_PATH, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 30000")
    return connection

# ==========================================
# LOGIN RATE LIMITING DATABASE
# ==========================================

def init_database():
    """Create tables and safely add ownership columns to an existing database."""
    connection = get_db_connection()
    try:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS login_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ip_hash TEXT NOT NULL,
                identifier_hash TEXT NOT NULL,
                attempted_at REAL NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_login_attempts_ip
            ON login_attempts(ip_hash, attempted_at)
            """
        )
        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_login_attempts_identifier
            ON login_attempts(ip_hash, identifier_hash, attempted_at)
            """
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS quiz_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                question_count INTEGER NOT NULL,
                difficulty TEXT NOT NULL,
                topic TEXT,
                questions_json TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS quiz_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                quiz_id INTEGER NOT NULL,
                score INTEGER NOT NULL,
                total_questions INTEGER NOT NULL,
                percentage REAL NOT NULL,
                answers_json TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (quiz_id) REFERENCES quiz_history(id)
                    ON DELETE CASCADE
            )
            """
        )

        # Add user_id to pre-existing tables without deleting their data.
        for table in ("quiz_history", "quiz_attempts"):
            columns = {
                row["name"]
                for row in connection.execute(
                    f"PRAGMA table_info({table})"
                ).fetchall()
            }
            if "user_id" not in columns:
                connection.execute(
                    f"ALTER TABLE {table} ADD COLUMN user_id INTEGER REFERENCES users(id)"
                )

        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_quiz_history_user_id ON quiz_history(user_id)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_quiz_attempts_user_id ON quiz_attempts(user_id)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_quiz_attempts_quiz_id ON quiz_attempts(quiz_id)"
        )
        connection.commit()
    finally:
        connection.close()


init_database()


def get_current_user_id():
    """Return the ID stored in the current authenticated session, if present."""
    return session.get("user_id")


def account_required(view_function):
    """Require a valid, logged-in account for protected application routes."""
    @wraps(view_function)
    def wrapped(*args, **kwargs):
        user_id = get_current_user_id()

        # Never allow guest access, even before the first account is registered.
        if user_id is None:
            return jsonify({
                "success": False,
                "error": "Please log in to use this feature.",
                "login_required": True,
            }), 401

        connection = get_db_connection()
        try:
            user = connection.execute(
                "SELECT id FROM users WHERE id = ?", (user_id,)
            ).fetchone()
        finally:
            connection.close()

        if user is None:
            session.clear()
            return jsonify({
                "success": False,
                "error": "Your session is no longer valid. Please log in again.",
                "login_required": True,
            }), 401

        return view_function(*args, **kwargs)

    return wrapped


def public_questions(questions):
    """Return question text and options only; never expose correct answers."""
    return [
        {"question": item["question"], "options": item["options"]}
        for item in questions
    ]

# ==========================================
# LOGIN RATE LIMITING
# ==========================================

LOGIN_RATE_WINDOW = 15 * 60

MAX_LOGIN_ATTEMPTS_PER_ACCOUNT = 5

MAX_LOGIN_ATTEMPTS_PER_IP = 20


def hash_login_value(value):
    """Hash login identifiers and IP addresses before storing them."""

    return hmac.new(
        app.secret_key.encode("utf-8"),
        value.encode("utf-8"),
        hashlib.sha256
    ).hexdigest()


def get_login_retry_after(ip_hash, identifier_hash):
    """
    Check failed login attempts.

    Returns the remaining lockout time in seconds.
    Returns zero when login is allowed.
    """

    now = time.time()

    cutoff = now - LOGIN_RATE_WINDOW

    connection = get_db_connection()

    try:

        account_attempts = connection.execute(
            """
            SELECT COUNT(*) AS attempts,
                   MIN(attempted_at) AS oldest
            FROM login_attempts
            WHERE ip_hash = ?
              AND identifier_hash = ?
              AND attempted_at >= ?
            """,
            (ip_hash, identifier_hash, cutoff)
        ).fetchone()

        ip_attempts = connection.execute(
            """
            SELECT COUNT(*) AS attempts,
                   MIN(attempted_at) AS oldest
            FROM login_attempts
            WHERE ip_hash = ?
              AND attempted_at >= ?
            """,
            (ip_hash, cutoff)
        ).fetchone()

        retry_times = []

        if account_attempts["attempts"] >= MAX_LOGIN_ATTEMPTS_PER_ACCOUNT:

            retry_times.append(
                int(
                    account_attempts["oldest"]
                    + LOGIN_RATE_WINDOW
                    - now
                ) + 1
            )

        if ip_attempts["attempts"] >= MAX_LOGIN_ATTEMPTS_PER_IP:

            retry_times.append(
                int(
                    ip_attempts["oldest"]
                    + LOGIN_RATE_WINDOW
                    - now
                ) + 1
            )

        if retry_times:
            return max(1, max(retry_times))

        return 0

    finally:
        connection.close()


def record_failed_login(ip_hash, identifier_hash):
    """Record a failed login attempt."""

    now = time.time()

    connection = get_db_connection()

    try:

        connection.execute(
            """
            DELETE FROM login_attempts
            WHERE attempted_at < ?
            """,
            (now - LOGIN_RATE_WINDOW,)
        )

        connection.execute(
            """
            INSERT INTO login_attempts
                (ip_hash, identifier_hash, attempted_at)
            VALUES (?, ?, ?)
            """,
            (ip_hash, identifier_hash, now)
        )

        connection.commit()

    finally:
        connection.close()


def clear_login_failures(ip_hash, identifier_hash):
    """Clear failed attempts after successful authentication."""

    connection = get_db_connection()

    try:

        connection.execute(
            """
            DELETE FROM login_attempts
            WHERE ip_hash = ?
              AND identifier_hash = ?
            """,
            (ip_hash, identifier_hash)
        )

        connection.commit()

    finally:
        connection.close()

# ==========================================
# 3. AUTHENTICATION API
# ==========================================


def auth_input():
    """Accept JSON or form-encoded input for the login/register endpoints."""
    return request.get_json(silent=True) or request.form.to_dict()


@app.route("/api/register", methods=["POST"])
def register():
    if get_current_user_id() is not None:
        return jsonify({"success": False, "error": "You are already logged in."}), 409

    data = auth_input()
    username = str(data.get("username", "")).strip().lower()
    email = str(data.get("email", "")).strip().lower()
    password = data.get("password", "")

    if not re.fullmatch(r"[a-z0-9_-]{3,30}", username):
        return jsonify({
            "success": False,
            "error": "Username must be 3–30 characters and contain only letters, numbers, underscores or hyphens.",
        }), 400

    if len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        return jsonify({"success": False, "error": "Enter a valid email address."}), 400

    if not isinstance(password, str) or len(password) < 8 or len(password) > 128:
        return jsonify({"success": False, "error": "Password must be 8–128 characters long."}), 400

    connection = get_db_connection()
    try:
        existing_users = connection.execute(
            "SELECT COUNT(*) AS count FROM users"
        ).fetchone()["count"]

        try:
            cursor = connection.execute(
                """
                INSERT INTO users (username, email, password_hash)
                VALUES (?, ?, ?)
                """,
                (username, email, generate_password_hash(password)),
            )
        except sqlite3.IntegrityError:
            return jsonify({
                "success": False,
                "error": "That username or email address is already registered.",
            }), 409

        user_id = cursor.lastrowid

        # The first registered account adopts old local records that were
        # created before accounts existed. Later accounts cannot see them.
        if existing_users == 0:
            connection.execute(
                "UPDATE quiz_history SET user_id = ? WHERE user_id IS NULL",
                (user_id,),
            )
            connection.execute(
                """
                UPDATE quiz_attempts
                SET user_id = ?
                WHERE user_id IS NULL
                  AND quiz_id IN (
                      SELECT id FROM quiz_history WHERE user_id = ?
                  )
                """,
                (user_id, user_id),
            )

        connection.commit()

        session.clear()
        session["user_id"] = user_id
        session["username"] = username
        session.permanent = True

        return jsonify({
            "success": True,
            "message": "Account created successfully.",
            "user": {"id": user_id, "username": username, "email": email},
        }), 201
    finally:
        connection.close()



@app.route("/api/login", methods=["POST"])
def login():

    data = auth_input()

    identifier = str(
        data.get("identifier")
        or data.get("email")
        or data.get("username")
        or ""
    ).strip().lower()

    password = data.get("password", "")

    if (
        not identifier
        or len(identifier) > 254
        or not isinstance(password, str)
        or not password
        or len(password) > 128
    ):
        return jsonify({
            "success": False,
            "error": "Enter a valid username/email and password."
        }), 400

    # --------------------------------------
    # IDENTIFY LOGIN SOURCE
    # --------------------------------------

    client_ip = request.remote_addr or "unknown"

    ip_hash = hash_login_value(
        "ip:" + client_ip
    )

    identifier_hash = hash_login_value(
        "identifier:" + identifier
    )

    # --------------------------------------
    # CHECK RATE LIMIT
    # --------------------------------------

    retry_after = get_login_retry_after(
        ip_hash,
        identifier_hash
    )

    if retry_after > 0:

        response = jsonify({
            "success": False,
            "error": (
                "Too many failed login attempts. "
                "Please try again after 15 minutes."
            ),
            "rate_limited": True,
            "retry_after": retry_after
        })

        response.status_code = 429

        response.headers["Retry-After"] = str(retry_after)

        return response

    # --------------------------------------
    # VERIFY USER CREDENTIALS
    # --------------------------------------

    connection = get_db_connection()

    try:

        user = connection.execute(
            """
            SELECT id, username, email, password_hash
            FROM users
            WHERE LOWER(username) = ?
               OR LOWER(email) = ?
            """,
            (identifier, identifier)
        ).fetchone()

    finally:
        connection.close()

    # --------------------------------------
    # HANDLE INVALID LOGIN
    # --------------------------------------

    if (
        user is None
        or not check_password_hash(
            user["password_hash"],
            password
        )
    ):

        record_failed_login(
            ip_hash,
            identifier_hash
        )

        return jsonify({
            "success": False,
            "error": "Invalid username/email or password."
        }), 401

    # --------------------------------------
    # SUCCESSFUL LOGIN
    # --------------------------------------

    clear_login_failures(
        ip_hash,
        identifier_hash
    )

    session.clear()

    session["user_id"] = user["id"]

    session["username"] = user["username"]

    session.permanent = True

    return jsonify({
        "success": True,
        "message": "Login successful.",
        "user": {
            "id": user["id"],
            "username": user["username"],
            "email": user["email"],
        },
    })


@app.route("/api/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"success": True, "message": "Logged out successfully."})


@app.route("/api/me", methods=["GET"])
def current_profile():
    user_id = get_current_user_id()
    if user_id is None:
        return jsonify({"success": True, "authenticated": False, "user": None})

    connection = get_db_connection()
    try:
        user = connection.execute(
            "SELECT id, username, email, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        if user is None:
            session.clear()
            return jsonify({"success": True, "authenticated": False, "user": None})
        return jsonify({"success": True, "authenticated": True, "user": dict(user)})
    finally:
        connection.close()


# ==========================================
# 4. HOMEPAGE AND DOCUMENT TEXT EXTRACTION
# ==========================================

@app.route("/")
def home():
    # Show the login/register page to visitors and the application to logged-in users.
    if get_current_user_id() is None:
        return render_template("auth.html")
    return render_template("index.html")




def extract_text(file):
    file_bytes = file.read()
    filename = file.filename or ""

    if "." not in filename:
        raise ValueError("The uploaded file must have a PDF, DOCX or TXT extension.")

    extension = filename.rsplit(".", 1)[-1].lower()
    if extension == "pdf":
        with pdfplumber.open(BytesIO(file_bytes)) as pdf:
            text = "\n".join(page.extract_text() or "" for page in pdf.pages)
    elif extension == "docx":
        document = Document(BytesIO(file_bytes))
        paragraph_text = [paragraph.text for paragraph in document.paragraphs]
        table_text = [
            " ".join(cell.text for cell in row.cells)
            for table in document.tables
            for row in table.rows
        ]
        text = "\n".join(paragraph_text + table_text)
    elif extension == "txt":
        text = file_bytes.decode("utf-8-sig", errors="replace")
    else:
        raise ValueError("Unsupported document format. Use PDF, DOCX or TXT.")

    text = text.strip()
    if not text:
        raise ValueError(
            "No readable text was found in your document. "
            "Scanned/image-only PDFs may need OCR before they can be used."
        )
    return text

# ==========================================
# 3.1 UPDATE STUDENT PROFILE
# ==========================================

@app.route("/api/profile", methods=["PUT"])
@account_required
def update_profile():

    data = request.get_json(silent=True) or {}

    if not isinstance(data, dict):
        return jsonify({
            "success": False,
            "error": "Invalid profile information."
        }), 400

    username = data.get("username", "")
    email = data.get("email", "")

    if not isinstance(username, str) or not isinstance(email, str):
        return jsonify({
            "success": False,
            "error": "Username and email must be valid text."
        }), 400

    username = username.strip().lower()
    email = email.strip().lower()

    if not re.fullmatch(r"[a-z0-9_-]{3,30}", username):
        return jsonify({
            "success": False,
            "error": "Username must be 3-30 characters."
        }), 400

    if (
        len(email) > 254
        or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email)
    ):
        return jsonify({
            "success": False,
            "error": "Enter a valid email address."
        }), 400

    connection = get_db_connection()

    try:

        connection.execute(
            """
            UPDATE users
            SET username = ?, email = ?
            WHERE id = ?
            """,
            (
                username,
                email,
                get_current_user_id()
            )
        )

        connection.commit()

        session["username"] = username

        return jsonify({
            "success": True,
            "message": "Profile updated successfully.",
            "user": {
                "username": username,
                "email": email
            }
        })

    except sqlite3.IntegrityError:

        return jsonify({
            "success": False,
            "error": "Username or email is already registered."
        }), 409

    finally:
        connection.close()


# ==========================================
# 3.2 CHANGE STUDENT PASSWORD
# ==========================================

@app.route("/api/change-password", methods=["POST"])
@account_required
def change_password():

    data = request.get_json(silent=True) or {}

    if not isinstance(data, dict):
        return jsonify({
            "success": False,
            "error": "Invalid password information."
        }), 400

    current_password = data.get("current_password", "")
    new_password = data.get("new_password", "")

    if (
        not isinstance(current_password, str)
        or not isinstance(new_password, str)
    ):
        return jsonify({
            "success": False,
            "error": "Invalid password information."
        }), 400

    if not current_password:
        return jsonify({
            "success": False,
            "error": "Enter your current password."
        }), 400

    if len(new_password) < 8 or len(new_password) > 128:
        return jsonify({
            "success": False,
            "error": "New password must be 8-128 characters long."
        }), 400

    connection = get_db_connection()

    try:

        user = connection.execute(
            """
            SELECT password_hash
            FROM users
            WHERE id = ?
            """,
            (get_current_user_id(),)
        ).fetchone()

        if user is None:
            return jsonify({
                "success": False,
                "error": "Account not found."
            }), 404

        if not check_password_hash(
            user["password_hash"],
            current_password
        ):
            return jsonify({
                "success": False,
                "error": "Current password is incorrect."
            }), 401

        new_hash = generate_password_hash(new_password)

        connection.execute(
            """
            UPDATE users
            SET password_hash = ?
            WHERE id = ?
            """,
            (
                new_hash,
                get_current_user_id()
            )
        )

        connection.commit()

        return jsonify({
            "success": True,
            "message": "Password changed successfully."
        })

    finally:
        connection.close()


# ==========================================
# 3.3 STUDENT PROFILE PAGE
# ==========================================

@app.route("/profile")
def profile_page():

    user_id = get_current_user_id()

    if user_id is None:
        return redirect(url_for("home"))

    connection = get_db_connection()

    try:

        user = connection.execute(
            "SELECT id FROM users WHERE id = ?",
            (user_id,)
        ).fetchone()

    finally:
        connection.close()

    if user is None:
        session.clear()
        return redirect(url_for("home"))

    return render_template("profile.html")


# ==========================================
# 5. SMART DOCUMENT CHUNKING AND SELECTION
# ==========================================

DOCUMENT_CHUNK_SIZE = 3000
DOCUMENT_CHUNK_OVERLAP = 250
MAX_CONTEXT_CHARS = 20000


def split_document_into_chunks(text, chunk_size=DOCUMENT_CHUNK_SIZE, overlap=DOCUMENT_CHUNK_OVERLAP):
    """Split full extracted text into overlapping readable chunks."""
    if not isinstance(text, str) or not text.strip():
        return []
    if chunk_size <= 0 or overlap < 0 or overlap >= chunk_size:
        raise ValueError("Invalid document chunk settings.")

    chunks = []
    start = 0
    text_length = len(text)

    while start < text_length:
        end = min(start + chunk_size, text_length)
        if end < text_length:
            search_start = start + int(chunk_size * 0.65)
            boundaries = [
                text.rfind("\n", search_start, end),
                text.rfind(". ", search_start, end),
                text.rfind("? ", search_start, end),
                text.rfind("! ", search_start, end),
                text.rfind(" ", search_start, end),
            ]
            best_boundary = max(boundaries)
            if best_boundary > search_start:
                end = best_boundary + 1

        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= text_length:
            break
        start = max(start + 1, end - overlap)

    return chunks


def _topic_terms(topic):
    stop_words = {
        "the", "and", "for", "with", "from", "about", "into", "what",
        "when", "where", "which", "that", "this", "how", "why", "are",
        "was", "were", "is", "of", "in", "on", "to", "a", "an", "by",
    }
    return [
        word for word in re.findall(r"[a-z0-9]+", (topic or "").lower())
        if len(word) > 2 and word not in stop_words
    ]


def _spread_chunk_indices(total_chunks, slots):
    if total_chunks <= 0 or slots <= 0:
        return []
    if total_chunks <= slots:
        return list(range(total_chunks))
    if slots == 1:
        return [total_chunks // 2]
    indices = {
        round(position * (total_chunks - 1) / (slots - 1))
        for position in range(slots)
    }
    return sorted(indices)


def select_document_context(text, question_count, topic=None):
    chunks = split_document_into_chunks(text)
    if not chunks:
        raise ValueError("No readable document text is available.")

    context_budget = min(MAX_CONTEXT_CHARS, max(10000, question_count * 1000))
    total_chunks = len(chunks)
    total_chars = len(text)

    if total_chars <= context_budget:
        selected_indices = list(range(total_chunks))
        strategy = "full document (fits context budget)"
        topic_match_found = None
    else:
        chunk_step = DOCUMENT_CHUNK_SIZE - DOCUMENT_CHUNK_OVERLAP
        slots = max(1, context_budget // chunk_step)
        slots = min(slots, total_chunks)
        terms = _topic_terms(topic)
        topic_match_found = False if terms else None

        if terms:
            scored_chunks = []
            phrase = (topic or "").strip().lower()
            for index, chunk in enumerate(chunks):
                lowered = chunk.lower()
                score = sum(min(lowered.count(term), 4) for term in terms)
                if phrase and phrase in lowered:
                    score += 8
                if score > 0:
                    scored_chunks.append((score, index))

            if scored_chunks:
                topic_match_found = True
                selected_indices = [
                    index for _score, index in sorted(
                        scored_chunks, key=lambda item: (-item[0], item[1])
                    )[:slots]
                ]
                strategy = "topic-relevant sections"
            else:
                selected_indices = _spread_chunk_indices(total_chunks, slots)
                strategy = "even document sampling (no exact topic keyword match)"
        else:
            selected_indices = _spread_chunk_indices(total_chunks, slots)
            strategy = "even document sampling"

    selected_indices = sorted(set(selected_indices))
    parts = []
    remaining = context_budget

    for index in selected_indices:
        if remaining <= 0:
            break
        header = f"\n\n[DOCUMENT SECTION {index + 1} OF {total_chunks}]\n"
        available = remaining - len(header)
        if available <= 0:
            break
        excerpt = chunks[index][:available]
        if not excerpt.strip():
            continue
        part = header + excerpt
        parts.append(part)
        remaining -= len(part)

    context = "".join(parts).strip()
    if not context:
        raise ValueError("Could not select readable passages from the document.")

    stats = {
        "document_characters": total_chars,
        "total_chunks": total_chunks,
        "selected_chunks": len(parts),
        "context_characters": len(context),
        "strategy": strategy,
        "topic_match_found": topic_match_found,
    }
    return context, stats


# ==========================================
# 6. GENERATE MCQs USING OPENROUTER
# ==========================================


def generate_mcqs(text, count, difficulty, topic=None):
    if not OPENROUTER_API_KEY:
        raise RuntimeError("OpenRouter API key is missing. Check your .env file.")

    mcq_schema = {
        "type": "object",
        "properties": {
            "questions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "question": {"type": "string"},
                        "options": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                        "answer": {"type": "string"},
                        "explanation": {"type": "string"},
                    },
                    "required": ["question", "options", "answer", "explanation"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["questions"],
        "additionalProperties": False,
    }

    if topic:
        topic_instruction = (
            f"Focus primarily on the topic: {topic}. "
            "Generate questions only from relevant information in the supplied study material."
        )
    else:
        topic_instruction = "Cover important concepts across the supplied document."

    selected_context, context_stats = select_document_context(text, count, topic)
    print("Document selection:", context_stats)

    prompt = f"""
You are an expert educational question generator.
Read all supplied document sections and generate exactly {count} multiple-choice questions.
Difficulty: {difficulty}
TOPIC INSTRUCTION: {topic_instruction}

DOCUMENT COVERAGE INSTRUCTIONS:
- The supplied passages are selected from across the source document.
- Without a specific topic, distribute questions across the available sections.
- When a topic is specified, prioritize the sections most relevant to that topic.
- Do not create multiple questions testing the same fact.
- Use only facts supported by the supplied passages.

REQUIREMENTS:
1. Every question must have exactly four distinct options.
2. Only one option must be correct.
3. The answer must exactly match one of the four options.
4. Include a clear explanation for every answer.
5. Avoid duplicate questions.
6. Do not invent unsupported facts.
7. Maintain the requested difficulty level.

SELECTED STUDY MATERIAL:
{selected_context}
"""

    payload = {
        "model": OPENROUTER_MODEL,
        "temperature": 0.7,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You create accurate educational MCQs. "
                    "Follow the requested JSON schema exactly."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "mcq_quiz",
                "strict": True,
                "schema": mcq_schema,
            },
        },
    }

    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "http://localhost:5000",
        "X-Title": "AI MCQ Generator",
    }

    print("Sending document to OpenRouter...")
    request_started = time.perf_counter()
    try:
        response = requests.post(
            OPENROUTER_URL,
            headers=headers,
            json=payload,
            timeout=120,
        )
    except requests.Timeout as error:
        raise RuntimeError("OpenRouter request timed out. Please try again.") from error
    except requests.RequestException as error:
        raise RuntimeError(f"Network error while contacting OpenRouter: {error}") from error

    api_seconds = time.perf_counter() - request_started
    print("----------------------------------------")
    print(f"OpenRouter API time: {api_seconds:.2f} seconds")
    print(f"HTTP Status: {response.status_code}")
    print("----------------------------------------")

    if response.status_code >= 400:
        try:
            error_data = response.json()
            error_detail = error_data.get("error", {}).get(
                "message", response.text[:500]
            )
        except (ValueError, AttributeError):
            error_detail = response.text[:500]

        if response.status_code == 401:
            raise RuntimeError("OpenRouter rejected your API key. Check your .env file.")
        if response.status_code == 402:
            raise RuntimeError("OpenRouter requires credits or an eligible account for this request.")
        if response.status_code == 429:
            raise RuntimeError(f"OpenRouter rate limit reached: {error_detail}")
        if response.status_code in (502, 503, 504):
            raise RuntimeError(f"The selected AI provider is temporarily unavailable: {error_detail}")
        raise RuntimeError(f"OpenRouter error ({response.status_code}): {error_detail}")

    try:
        result = response.json()
        print("Actual model used:", result.get("model"))
        print("Token usage:", result.get("usage"))
        message_data = result["choices"][0]["message"]
        content = message_data.get("content")

        if isinstance(content, list):
            content = "\n".join(
                item.get("text", "")
                for item in content
                if isinstance(item, dict)
            )
        if not isinstance(content, str) or not content.strip():
            raise ValueError("AI returned an empty response.")
        quiz_data = json.loads(content)
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise RuntimeError(f"Could not process AI response: {error}") from error

    questions = quiz_data.get("questions", [])
    if not isinstance(questions, list) or len(questions) != count:
        received = len(questions) if isinstance(questions, list) else 0
        raise RuntimeError(f"Expected {count} questions, but received {received}.")

    for question in questions:
        if not isinstance(question, dict):
            raise RuntimeError("AI returned an invalid question item.")
        options = question.get("options", [])
        if not isinstance(options, list) or len(options) != 4 or len(set(options)) != 4:
            raise RuntimeError("AI generated invalid options. Please try again.")
        if question.get("answer") not in options:
            raise RuntimeError("AI generated an invalid answer. Please try again.")
        for field in ("question", "answer", "explanation"):
            if not isinstance(question.get(field), str) or not question[field].strip():
                raise RuntimeError("AI generated incomplete question data.")

    print("MCQs generated successfully!")
    return questions


# ==========================================
# 7. GENERATE AND SAVE A QUIZ
# ==========================================

@app.route("/generate", methods=["POST"])
@account_required
def generate():
    try:
        if "file" not in request.files:
            return jsonify({"error": "Please upload a document."}), 400

        file = request.files["file"]
        if not file or not file.filename:
            return jsonify({"error": "No file selected."}), 400

        extension = file.filename.rsplit(".", 1)[-1].lower()
        if extension not in ("pdf", "docx", "txt"):
            return jsonify({"error": "Only PDF, DOCX and TXT files are allowed."}), 400

        try:
            count = int(request.form.get("question_count", 10))
        except (TypeError, ValueError):
            return jsonify({"error": "Invalid question count."}), 400

        difficulty = request.form.get("difficulty", "medium").lower()
        topic = request.form.get("topic", "").strip()

        if count not in (5, 10, 15, 20):
            return jsonify({"error": "Invalid question count."}), 400
        if difficulty not in ("easy", "medium", "hard"):
            return jsonify({"error": "Invalid difficulty level."}), 400
        if len(topic) > 100:
            return jsonify({"error": "Topic must not exceed 100 characters."}), 400

        print("Extracting document text...")
        text = extract_text(file)
        questions = generate_mcqs(text, count, difficulty, topic)

        connection = get_db_connection()
        try:
            cursor = connection.execute(
                """
                INSERT INTO quiz_history
                    (filename, question_count, difficulty, topic, questions_json, user_id)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    file.filename,
                    count,
                    difficulty,
                    topic,
                    json.dumps(questions, ensure_ascii=False),
                    get_current_user_id(),
                ),
            )
            connection.commit()
            quiz_id = cursor.lastrowid
        finally:
            connection.close()

        return jsonify({
            "success": True,
            "quiz_id": quiz_id,
            "total_questions": len(questions),
            "questions": public_questions(questions),
        })

    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    except RuntimeError as error:
        app.logger.error("Generation error: %s", error)
        return jsonify({"error": str(error)}), 502
    except Exception:
        app.logger.exception("Unexpected MCQ generation error")
        return jsonify({
            "error": "An unexpected error occurred. Check the VS Code terminal."
        }), 500


# ==========================================
# 8. QUIZ HISTORY AND RETAKE API
# ==========================================

@app.route("/api/history", methods=["GET"])
@account_required
def get_quiz_history():
    user_id = get_current_user_id()
    connection = get_db_connection()
    try:
        rows = connection.execute(
            """
            SELECT id, filename, question_count, difficulty, topic, created_at
            FROM quiz_history
            WHERE user_id IS ?
            ORDER BY id DESC
            LIMIT 30
            """,
            (user_id,),
        ).fetchall()
        return jsonify({"success": True, "history": [dict(row) for row in rows]})
    finally:
        connection.close()


@app.route("/api/history/<int:quiz_id>", methods=["GET"])
@account_required
def get_saved_quiz(quiz_id):
    user_id = get_current_user_id()
    connection = get_db_connection()
    try:
        row = connection.execute(
            """
            SELECT id, filename, question_count, difficulty, topic,
                   questions_json, created_at
            FROM quiz_history
            WHERE id = ? AND user_id IS ?
            """,
            (quiz_id, user_id),
        ).fetchone()
        if row is None:
            return jsonify({"success": False, "error": "Quiz not found."}), 404
        questions = json.loads(row["questions_json"])
        return jsonify({
            "success": True,
            "quiz_id": row["id"],
            "filename": row["filename"],
            "question_count": row["question_count"],
            "difficulty": row["difficulty"],
            "topic": row["topic"],
            "created_at": row["created_at"],
            "questions": public_questions(questions),
        })
    except (ValueError, TypeError, json.JSONDecodeError):
        app.logger.exception("Could not read saved quiz %s", quiz_id)
        return jsonify({"success": False, "error": "Saved quiz data is invalid."}), 500
    finally:
        connection.close()


# ==========================================
# 9. SERVER-SIDE QUIZ SCORING
# ==========================================

@app.route("/api/attempts", methods=["POST"])
@account_required
def submit_attempt():
    data = request.get_json(silent=True) or {}
    try:
        quiz_id = int(data.get("quiz_id"))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid quiz ID."}), 400

    answers = data.get("answers")
    if not isinstance(answers, list):
        return jsonify({"error": "Invalid submitted answers."}), 400

    user_id = get_current_user_id()
    connection = get_db_connection()
    try:
        quiz = connection.execute(
            "SELECT questions_json FROM quiz_history WHERE id = ? AND user_id IS ?",
            (quiz_id, user_id),
        ).fetchone()
        if quiz is None:
            return jsonify({"error": "Quiz not found."}), 404

        questions = json.loads(quiz["questions_json"])
        if not questions:
            return jsonify({"error": "This quiz contains no questions."}), 400
        if len(answers) != len(questions):
            return jsonify({"error": "Please answer every question."}), 400

        score = 0
        results = []
        for question, selected_answer in zip(questions, answers):
            options = question["options"]
            correct_answer = question["answer"]
            if selected_answer is None:
                is_correct = False
            elif isinstance(selected_answer, str) and selected_answer in options:
                is_correct = selected_answer == correct_answer
            else:
                return jsonify({"error": "Invalid answer submitted."}), 400

            if is_correct:
                score += 1
            results.append({
                "question": question["question"],
                "selected_answer": selected_answer,
                "correct_answer": correct_answer,
                "is_correct": is_correct,
                "explanation": question["explanation"],
            })

        total_questions = len(questions)
        percentage = round((score / total_questions) * 100, 2)
        cursor = connection.execute(
            """
            INSERT INTO quiz_attempts
                (quiz_id, score, total_questions, percentage, answers_json, user_id)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                quiz_id,
                score,
                total_questions,
                percentage,
                json.dumps(answers, ensure_ascii=False),
                user_id,
            ),
        )
        connection.commit()
        return jsonify({
            "success": True,
            "attempt_id": cursor.lastrowid,
            "score": score,
            "total_questions": total_questions,
            "percentage": percentage,
            "results": results,
        })
    except (ValueError, TypeError, json.JSONDecodeError):
        app.logger.exception("Could not score quiz attempt")
        return jsonify({"error": "Stored quiz data is invalid."}), 500
    finally:
        connection.close()


# ==========================================
# 10. QUIZ ATTEMPT HISTORY
# ==========================================

@app.route("/api/attempts", methods=["GET"])
@account_required
def get_attempt_history():
    user_id = get_current_user_id()
    connection = get_db_connection()
    try:
        rows = connection.execute(
            """
            SELECT
                a.id, a.quiz_id, h.filename, h.topic,
                a.score, a.total_questions, a.percentage, a.created_at
            FROM quiz_attempts AS a
            JOIN quiz_history AS h ON a.quiz_id = h.id
            WHERE a.user_id IS ? AND h.user_id IS ?
            ORDER BY a.id DESC
            LIMIT 30
            """,
            (user_id, user_id),
        ).fetchall()
        return jsonify({"success": True, "attempts": [dict(row) for row in rows]})
    finally:
        connection.close()


# ==========================================
# 11. PERFORMANCE ANALYTICS API
# ==========================================

@app.route("/api/analytics", methods=["GET"])
@account_required
def get_quiz_analytics():
    user_id = get_current_user_id()
    connection = get_db_connection()
    try:
        stats = connection.execute(
            """
            SELECT
                COUNT(*) AS total_attempts,
                COALESCE(ROUND(AVG(percentage), 2), 0) AS average_percentage,
                COALESCE(MAX(percentage), 0) AS highest_percentage,
                COALESCE(SUM(score), 0) AS total_correct,
                COALESCE(SUM(total_questions), 0) AS total_questions,
                COUNT(DISTINCT quiz_id) AS unique_quizzes
            FROM quiz_attempts
            WHERE user_id IS ?
            """,
            (user_id,),
        ).fetchone()

        recent_attempts = connection.execute(
            """
            SELECT
                a.id, a.quiz_id, h.filename, h.topic,
                a.score, a.total_questions, a.percentage, a.created_at
            FROM quiz_attempts AS a
            JOIN quiz_history AS h ON a.quiz_id = h.id
            WHERE a.user_id IS ? AND h.user_id IS ?
            ORDER BY a.id DESC
            LIMIT 10
            """,
            (user_id, user_id),
        ).fetchall()

        return jsonify({
            "success": True,
            "summary": dict(stats),
            "recent_attempts": [dict(row) for row in recent_attempts],
        })
    except Exception:
        app.logger.exception("Analytics retrieval failed")
        return jsonify({"success": False, "error": "Unable to retrieve analytics."}), 500
    finally:
        connection.close()


# ==========================================
# 12. PDF AND TXT EXPORTS
# ==========================================


def validate_export_questions(questions):
    if not isinstance(questions, list) or not 1 <= len(questions) <= 20:
        raise ValueError("Invalid question list.")
    for question in questions:
        if not isinstance(question, dict):
            raise ValueError("Invalid question data.")
        options = question.get("options")
        answer = question.get("answer")
        if not isinstance(question.get("question"), str):
            raise ValueError("Invalid question text.")
        if not isinstance(options, list) or len(options) != 4:
            raise ValueError("Each question must contain four options.")
        if not all(isinstance(option, str) for option in options):
            raise ValueError("Invalid answer options.")
        if answer not in options:
            raise ValueError("Invalid correct answer.")
        if not isinstance(question.get("explanation"), str):
            raise ValueError("Invalid explanation.")
    return questions


def create_txt_content(questions, export_type):
    lines = ["AI MCQ GENERATOR", "=" * 50, ""]
    if export_type == "questions":
        lines.extend(["QUESTION PAPER", ""])
        for index, item in enumerate(questions, start=1):
            lines.append(f"Q{index}. {item['question']}")
            for option_index, option in enumerate(item["options"]):
                lines.append(f"{chr(65 + option_index)}. {option}")
            lines.append("")
    else:
        lines.extend(["ANSWER KEY", ""])
        for index, item in enumerate(questions, start=1):
            lines.append(f"Q{index}. {item['answer']}")
            lines.append(f"Explanation: {item['explanation']}")
            lines.append("")
    return "\n".join(lines)


def pdf_safe(value):
    return str(value).encode("latin-1", errors="replace").decode("latin-1")


def create_pdf_file(questions, export_type):
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_title("AI MCQ Generator")
    pdf.set_font("Arial", "B", 18)
    pdf.cell(0, 12, "AI MCQ GENERATOR", 0, 1, "C")
    pdf.ln(5)

    if export_type == "questions":
        pdf.set_font("Arial", "B", 15)
        pdf.cell(0, 10, "QUESTION PAPER", 0, 1)
        pdf.ln(3)
        for index, item in enumerate(questions, start=1):
            pdf.set_font("Arial", "B", 11)
            pdf.multi_cell(0, 8, pdf_safe(f"Q{index}. {item['question']}"))
            pdf.set_font("Arial", "", 10)
            for option_index, option in enumerate(item["options"]):
                pdf.multi_cell(0, 7, pdf_safe(f"{chr(65 + option_index)}. {option}"))
            pdf.ln(5)
    else:
        pdf.set_font("Arial", "B", 15)
        pdf.cell(0, 10, "ANSWER KEY", 0, 1)
        pdf.ln(3)
        for index, item in enumerate(questions, start=1):
            pdf.set_font("Arial", "B", 11)
            pdf.multi_cell(0, 8, pdf_safe(f"Q{index}. {item['answer']}"))
            pdf.set_font("Arial", "", 10)
            pdf.multi_cell(0, 7, pdf_safe(f"Explanation: {item['explanation']}"))
            pdf.ln(5)

    output = pdf.output(dest="S")
    if isinstance(output, str):
        output = output.encode("latin-1")
    else:
        output = bytes(output)
    return BytesIO(output)


@app.route("/export/<file_format>/<export_type>", methods=["POST"])
@account_required
def export_quiz(file_format, export_type):
    try:
        if file_format not in ("pdf", "txt"):
            return jsonify({"error": "Unsupported export format."}), 400
        if export_type not in ("questions", "answer-key"):
            return jsonify({"error": "Invalid export type."}), 400

        data = request.get_json(silent=True) or {}
        try:
            quiz_id = int(data.get("quiz_id"))
        except (TypeError, ValueError):
            return jsonify({"error": "Invalid quiz ID."}), 400

        connection = get_db_connection()
        try:
            row = connection.execute(
                "SELECT questions_json FROM quiz_history WHERE id = ? AND user_id IS ?",
                (quiz_id, get_current_user_id()),
            ).fetchone()
            if row is None:
                return jsonify({"error": "Quiz not found."}), 404
            questions = validate_export_questions(json.loads(row["questions_json"]))
        finally:
            connection.close()

        if file_format == "pdf":
            buffer = create_pdf_file(questions, export_type)
            return send_file(
                buffer,
                mimetype="application/pdf",
                as_attachment=True,
                download_name=f"{export_type}.pdf",
            )

        content = create_txt_content(questions, export_type)
        buffer = BytesIO(content.encode("utf-8-sig"))
        return send_file(
            buffer,
            mimetype="text/plain; charset=utf-8",
            as_attachment=True,
            download_name=f"{export_type}.txt",
        )
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    except Exception:
        app.logger.exception("Export failed")
        return jsonify({"error": "Could not generate the export file."}), 500


# ==========================================
# 13. FILE SIZE ERROR HANDLER
# ==========================================

@app.errorhandler(413)
def file_too_large(_error):
    return jsonify({"error": "File is too large. Maximum file size is 10 MB."}), 413



# ==========================================
# 14. RUN APPLICATION
# ==========================================

if __name__ == "__main__":

    debug_mode = (
        os.getenv("FLASK_DEBUG", "false").lower() == "true"
    )

    print("RUNNING APP FILE:", Path(__file__).resolve())
    print("REGISTERED FLASK ROUTES:")
    print(app.url_map)

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=debug_mode,
        use_reloader=False
    )

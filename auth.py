"""Registration and login helpers for SmartLearn users."""

import re
import sqlite3

from werkzeug.security import check_password_hash, generate_password_hash

try:
    # This import works when auth.py is imported as part of the backend package.
    from . import database
except ImportError:
    # This import works when running Python from inside the backend folder.
    import database


EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def _result(success, message, user=None):
    """Build a consistent response without including any password data."""
    response = {"success": success, "message": message}
    if user is not None:
        response["user"] = user
    return response


def register_user(name, email, password):
    """Create a user account and store only a password hash."""
    name = (name or "").strip()
    email = (email or "").strip().lower()

    if not name or not email or not password:
        return _result(False, "Name, email, and password are required.")

    if not EMAIL_PATTERN.fullmatch(email):
        return _result(False, "Please enter a valid email address.")

    if len(password) < 8:
        return _result(False, "Password must be at least 8 characters long.")

    connection = database.get_connection()
    try:
        # Check first so the common duplicate case gets a friendly message.
        existing_user = connection.execute(
            "SELECT user_id FROM Users WHERE email = ?", (email,)
        ).fetchone()
        if existing_user:
            return _result(False, "An account with this email already exists.")

        password_hash = generate_password_hash(password)
        cursor = connection.execute(
            "INSERT INTO Users (name, email, password_hash) VALUES (?, ?, ?)",
            (name, email, password_hash),
        )
        connection.commit()
        user = {"user_id": cursor.lastrowid, "name": name, "email": email}
        return _result(True, "Registration successful.", user)
    except sqlite3.IntegrityError:
        # Also handle a duplicate created by another request after our check.
        connection.rollback()
        return _result(False, "An account with this email already exists.")
    finally:
        connection.close()


def login_user(email, password):
    """Check login credentials and return safe user details on success."""
    email = (email or "").strip().lower()
    if not email or not password:
        return _result(False, "Email and password are required.")

    connection = database.get_connection()
    try:
        user_row = connection.execute(
            "SELECT user_id, name, email, password_hash FROM Users WHERE email = ?",
            (email,),
        ).fetchone()

        if user_row is None or not check_password_hash(
            user_row["password_hash"], password
        ):
            return _result(False, "Invalid email or password.")

        # Deliberately return only public account fields, never the stored hash.
        user = {
            "user_id": user_row["user_id"],
            "name": user_row["name"],
            "email": user_row["email"],
        }
        return _result(True, "Login successful.", user)
    finally:
        connection.close()


def delete_user_account(user_id, email, password):
    """Permanently remove one account and its quiz history after password check."""
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        return _result(False, "A valid user ID is required.")
    if not isinstance(email, str) or not isinstance(password, str) or not password:
        return _result(False, "Email and password are required to delete the account.")

    email = email.strip().lower()
    connection = database.get_connection()
    try:
        user_row = connection.execute(
            "SELECT email, password_hash FROM Users WHERE user_id = ?", (user_id,)
        ).fetchone()
        if (user_row is None or user_row["email"] != email
                or not check_password_hash(user_row["password_hash"], password)):
            return _result(False, "Account details could not be verified.")

        # Remove dependent records first; the question bank is not user data.
        connection.execute('DELETE FROM "Quiz Results" WHERE user_id = ?', (user_id,))
        connection.execute("DELETE FROM Users WHERE user_id = ?", (user_id,))
        connection.commit()
        return _result(True, "Account and quiz history permanently deleted.")
    except sqlite3.Error:
        connection.rollback()
        return _result(False, "Could not delete the account.")
    finally:
        connection.close()

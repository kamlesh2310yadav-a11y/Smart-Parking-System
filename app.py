import sqlite3
from flask import Flask, render_template, redirect, url_for
from flask import session, request, flash
from werkzeug.security import generate_password_hash, check_password_hash
import os
app = Flask(__name__)
app.secret_key = "smart_parking_secret_key"

DATABASE = "database.db"


# Database connection
def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


# Create database and parking slots
def create_database():

    conn = get_db()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS parking (
            id INTEGER PRIMARY KEY,
            status TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            mobile TEXT NOT NULL,
            password TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS booking_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            slot_id INTEGER NOT NULL,
            booking_time TEXT NOT NULL,
            action TEXT NOT NULL
        )
    """)

    # Add role column if it does not exist
    try:
        conn.execute("""
            ALTER TABLE users ADD COLUMN role TEXT DEFAULT 'user'
        """)
    except sqlite3.OperationalError:
        pass

    for i in range(1, 21):
        conn.execute(
            "INSERT OR IGNORE INTO parking (id, status) VALUES (?, ?)",
            (i, "Available")
        )

    conn.commit()
    conn.close()


# Home page
@app.route("/")
def home():

    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db()

    slots = conn.execute(
        "SELECT * FROM parking ORDER BY id"
    ).fetchall()

    total = len(slots)

    available = sum(
        1 for slot in slots
        if slot["status"] == "Available"
    )

    occupied = total - available

    conn.close()

    return render_template(
        "index.html",
        slots=slots,
        total=total,
        available=available,
        occupied=occupied,
        username=session.get("user_name")
    )


# User Registration
@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        name = request.form["name"]
        email = request.form["email"].strip().lower()
        admin_email = os.environ.get("ADMIN_EMAIL", "").strip().lower()

        if email == admin_email:
            role = "admin"
        else:
            role = "user"

        mobile = request.form["mobile"]
        password = request.form["password"]
        confirm_password = request.form["confirm_password"]

        if password != confirm_password:
            flash("Passwords do not match!")
            return redirect(url_for("register"))

        hashed_password = generate_password_hash(password)

        conn = get_db()

        try:
            conn.execute(
                """INSERT INTO users
                (name, email, mobile, password, role)
                VALUES (?, ?, ?, ?, ?)""",
                (name, email, mobile, hashed_password, role)
            )

            conn.commit()
            flash("Registration Successful! Please Login.")

        except sqlite3.IntegrityError:
            flash("Email already registered!")

        finally:
            conn.close()

        return redirect(url_for("login"))

    return render_template("register.html")
@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form["email"].strip()
        password = request.form["password"]

        conn = get_db()

        user = conn.execute(
            "SELECT * FROM users WHERE email = ?",
            (email,)
        ).fetchone()

        conn.close()

        if user and check_password_hash(user["password"], password):

            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            session["role"] = user["role"]

            flash("Login Successful!")

            if user["role"] == "admin":
                return redirect(url_for("admin_dashboard"))

            return redirect(url_for("home"))

        else:
            flash("Invalid Email or Password!")
            return redirect(url_for("login"))

    return render_template("login.html")
# Logout
@app.route("/logout")
def logout():

    session.clear()

    flash("You have been logged out!")

    return redirect(url_for("login"))


# Book or Release Parking Slot
@app.route("/book/<int:slot_id>")
def book_slot(slot_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db()

    slot = conn.execute(
        "SELECT * FROM parking WHERE id = ?",
        (slot_id,)
    ).fetchone()

    if slot is not None:

        if slot["status"] == "Available":
            new_status = "Occupied"
            action = "Booked"
        else:
            new_status = "Available"
            action = "Released"

        conn.execute(
            "UPDATE parking SET status = ? WHERE id = ?",
            (new_status, slot_id)
        )

        conn.execute(
            """INSERT INTO booking_history
            (user_id, slot_id, booking_time, action)
            VALUES (?, ?, datetime('now', 'localtime'), ?)""",
            (session["user_id"], slot_id, action)
        )

        conn.commit()

    conn.close()

    return redirect(url_for("home"))
# Admin Dashboard
@app.route("/admin")
def admin_dashboard():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "admin":
        flash("Access Denied! Admin Only.")
        return redirect(url_for("home"))

    conn = get_db()

    users = conn.execute(
        "SELECT id, name, email, mobile, role FROM users"
    ).fetchall()

    slots = conn.execute(
        "SELECT * FROM parking ORDER BY id"
    ).fetchall()
    history = conn.execute(
        """SELECT booking_history.*, users.name
           FROM booking_history
           JOIN users ON booking_history.user_id = users.id
           ORDER BY booking_history.id DESC"""
    ).fetchall()

    total_slots = len(slots)

    available_slots = sum(
        1 for slot in slots
        if slot["status"] == "Available"
    )

    occupied_slots = total_slots - available_slots

    occupancy = 0

    if total_slots > 0:
        occupancy = round((occupied_slots / total_slots) * 100, 2)

    conn.close()

    return render_template(
        "admin.html",
        users=users,
        slots=slots,
        history=history,
        total_users=len(users),
        total_bookings=len(history),
        total_slots=total_slots,
        available_slots=available_slots,
        occupied_slots=occupied_slots,
        occupancy=occupancy
    )




# Delete User
@app.route("/delete_user/<int:user_id>")
def delete_user(user_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "admin":
        flash("Access Denied!")
        return redirect(url_for("home"))

    conn = get_db()

    conn.execute(
        "DELETE FROM booking_history WHERE user_id = ?",
        (user_id,)
    )

    conn.execute(
        "DELETE FROM users WHERE id = ?",
        (user_id,)
    )

    conn.commit()
    conn.close()

    flash("User Deleted Successfully!")

    return redirect(url_for("admin_dashboard"))
# Admin Update Parking Slot
@app.route("/update_slot/<int:slot_id>/<status>")
def update_slot(slot_id, status):

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "admin":
        flash("Access Denied!")
        return redirect(url_for("home"))

    if status not in ["Available", "Occupied"]:
        return redirect(url_for("admin_dashboard"))

    conn = get_db()

    conn.execute(
        "UPDATE parking SET status = ? WHERE id = ?",
        (status, slot_id)
    )

    conn.commit()
    conn.close()

    flash("Parking Slot Updated Successfully!")

    return redirect(url_for("admin_dashboard"))
# Booking History
@app.route("/history")
def booking_history():

    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db()

    history = conn.execute(
        """SELECT * FROM booking_history
           WHERE user_id = ?
           ORDER BY id DESC""",
        (session["user_id"],)
    ).fetchall()

    conn.close()

    return render_template("history.html", history=history)


# Run Flask Application
# Run Flask Application

create_database()

if __name__ == "__main__":
    app.run(debug=True)
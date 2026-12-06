"""
Hotel Booking Website - Flask + SQLite
Run:  python app.py   then open http://127.0.0.1:5000
"""
import os
import sqlite3
from datetime import date, datetime

from flask import (Flask, flash, g, jsonify, redirect, render_template,
                   request, url_for)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "hotel.db")

app = Flask(__name__)
app.secret_key = "change-this-secret-key"


# ---------------------------------------------------------------- database
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DB_PATH)
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS rooms (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            room_type TEXT NOT NULL,
            price REAL NOT NULL,
            capacity INTEGER NOT NULL,
            description TEXT NOT NULL,
            amenities TEXT NOT NULL,
            emoji TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            room_id INTEGER NOT NULL,
            guest_name TEXT NOT NULL,
            email TEXT NOT NULL,
            phone TEXT NOT NULL,
            check_in TEXT NOT NULL,
            check_out TEXT NOT NULL,
            guests INTEGER NOT NULL,
            total_price REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'confirmed',
            created_at TEXT NOT NULL,
            FOREIGN KEY (room_id) REFERENCES rooms (id)
        );
        """
    )
    if db.execute("SELECT COUNT(*) FROM rooms").fetchone()[0] == 0:
        rooms = [
            ("Cozy Standard Room", "Standard", 1800, 2,
             "A warm, comfortable room perfect for a short city stay.",
             "Free WiFi,AC,TV,Breakfast", "🛏️"),
            ("Deluxe City View", "Deluxe", 3200, 3,
             "Spacious room with a stunning city view and a work desk.",
             "Free WiFi,AC,Smart TV,Mini Bar,Breakfast", "🌆"),
            ("Family Suite", "Suite", 5200, 5,
             "Two bedrooms and a living area, ideal for families.",
             "Free WiFi,AC,Smart TV,Kitchenette,Breakfast", "👨‍👩‍👧"),
            ("Executive Suite", "Suite", 7500, 3,
             "Premium suite with lounge, bathtub and private balcony.",
             "Free WiFi,AC,Bathtub,Balcony,Mini Bar,Breakfast", "👑"),
            ("Budget Single", "Standard", 1200, 1,
             "Simple and clean single room for solo travellers.",
             "Free WiFi,Fan,TV", "🎒"),
            ("Honeymoon Villa", "Villa", 9800, 2,
             "Private villa with a pool, candle-lit dinner and spa access.",
             "Private Pool,Free WiFi,AC,Spa,Breakfast,Dinner", "💖"),
        ]
        db.executemany(
            "INSERT INTO rooms (name, room_type, price, capacity, description, amenities, emoji) "
            "VALUES (?,?,?,?,?,?,?)",
            rooms,
        )
    db.commit()
    db.close()


# ---------------------------------------------------------------- helpers
def parse_date(value):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def is_available(db, room_id, check_in, check_out):
    """A room is free if no confirmed booking overlaps the requested dates."""
    row = db.execute(
        """SELECT COUNT(*) FROM bookings
           WHERE room_id = ? AND status = 'confirmed'
             AND check_in < ? AND check_out > ?""",
        (room_id, check_out.isoformat(), check_in.isoformat()),
    ).fetchone()
    return row[0] == 0


@app.template_filter("inr")
def inr(value):
    return "₹{:,.0f}".format(value)


@app.context_processor
def inject_globals():
    return {"today": date.today().isoformat(), "year": date.today().year}


# ---------------------------------------------------------------- routes
@app.route("/")
def index():
    db = get_db()
    featured = db.execute("SELECT * FROM rooms ORDER BY price DESC LIMIT 3").fetchall()
    return render_template("index.html", featured=featured)


@app.route("/rooms")
def rooms():
    db = get_db()
    check_in_s = request.args.get("check_in", "")
    check_out_s = request.args.get("check_out", "")
    guests = request.args.get("guests", type=int) or 1
    room_type = request.args.get("room_type", "")

    query = "SELECT * FROM rooms WHERE capacity >= ?"
    params = [guests]
    if room_type:
        query += " AND room_type = ?"
        params.append(room_type)
    query += " ORDER BY price"
    all_rooms = db.execute(query, params).fetchall()

    check_in, check_out = parse_date(check_in_s), parse_date(check_out_s)
    searched = False
    result = []
    if check_in and check_out:
        if check_in < date.today():
            flash("Check-in date cannot be in the past.", "error")
        elif check_out <= check_in:
            flash("Check-out must be after check-in.", "error")
        else:
            searched = True
            result = [r for r in all_rooms if is_available(db, r["id"], check_in, check_out)]
    if not searched:
        result = all_rooms

    nights = (check_out - check_in).days if searched else 0
    return render_template(
        "rooms.html", rooms=result, searched=searched, nights=nights,
        check_in=check_in_s, check_out=check_out_s, guests=guests, room_type=room_type,
    )


@app.route("/book/<int:room_id>", methods=["GET", "POST"])
def book(room_id):
    db = get_db()
    room = db.execute("SELECT * FROM rooms WHERE id = ?", (room_id,)).fetchone()
    if room is None:
        flash("Room not found.", "error")
        return redirect(url_for("rooms"))

    form = {
        "guest_name": request.form.get("guest_name", "").strip(),
        "email": request.form.get("email", "").strip(),
        "phone": request.form.get("phone", "").strip(),
        "check_in": request.form.get("check_in", request.args.get("check_in", "")),
        "check_out": request.form.get("check_out", request.args.get("check_out", "")),
        "guests": request.form.get("guests", request.args.get("guests", "1")),
    }

    if request.method == "POST":
        errors = []
        check_in, check_out = parse_date(form["check_in"]), parse_date(form["check_out"])
        try:
            guests = int(form["guests"])
        except ValueError:
            guests = 0

        if len(form["guest_name"]) < 2:
            errors.append("Please enter your full name.")
        if "@" not in form["email"] or "." not in form["email"]:
            errors.append("Please enter a valid email address.")
        if len(form["phone"]) < 7:
            errors.append("Please enter a valid phone number.")
        if not check_in or not check_out:
            errors.append("Please select valid check-in and check-out dates.")
        elif check_in < date.today():
            errors.append("Check-in date cannot be in the past.")
        elif check_out <= check_in:
            errors.append("Check-out must be after check-in.")
        if guests < 1 or guests > room["capacity"]:
            errors.append(f"This room allows 1 to {room['capacity']} guests.")

        if not errors and not is_available(db, room_id, check_in, check_out):
            errors.append("Sorry, this room is already booked for those dates.")

        if errors:
            for e in errors:
                flash(e, "error")
        else:
            nights = (check_out - check_in).days
            total = nights * room["price"]
            cur = db.execute(
                """INSERT INTO bookings
                   (room_id, guest_name, email, phone, check_in, check_out,
                    guests, total_price, status, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (room_id, form["guest_name"], form["email"], form["phone"],
                 check_in.isoformat(), check_out.isoformat(), guests, total,
                 "confirmed", datetime.now().isoformat(timespec="seconds")),
            )
            db.commit()
            return redirect(url_for("confirmation", booking_id=cur.lastrowid))

    return render_template("book.html", room=room, form=form)


@app.route("/confirmation/<int:booking_id>")
def confirmation(booking_id):
    db = get_db()
    booking = db.execute(
        """SELECT b.*, r.name AS room_name, r.emoji, r.room_type
           FROM bookings b JOIN rooms r ON r.id = b.room_id WHERE b.id = ?""",
        (booking_id,),
    ).fetchone()
    if booking is None:
        flash("Booking not found.", "error")
        return redirect(url_for("index"))
    nights = (parse_date(booking["check_out"]) - parse_date(booking["check_in"])).days
    return render_template("confirmation.html", b=booking, nights=nights)


@app.route("/my-bookings", methods=["GET", "POST"])
def my_bookings():
    db = get_db()
    email = (request.form.get("email") or request.args.get("email") or "").strip()
    bookings = []
    if email:
        bookings = db.execute(
            """SELECT b.*, r.name AS room_name, r.emoji
               FROM bookings b JOIN rooms r ON r.id = b.room_id
               WHERE LOWER(b.email) = LOWER(?) ORDER BY b.created_at DESC""",
            (email,),
        ).fetchall()
        if not bookings:
            flash("No bookings found for that email.", "error")
    return render_template("my_bookings.html", bookings=bookings, email=email)


@app.route("/cancel/<int:booking_id>", methods=["POST"])
def cancel(booking_id):
    db = get_db()
    email = request.form.get("email", "")
    db.execute(
        "UPDATE bookings SET status = 'cancelled' WHERE id = ? AND LOWER(email) = LOWER(?)",
        (booking_id, email),
    )
    db.commit()
    flash("Booking cancelled.", "success")
    return redirect(url_for("my_bookings", email=email))


@app.route("/admin")
def admin():
    db = get_db()
    bookings = db.execute(
        """SELECT b.*, r.name AS room_name FROM bookings b
           JOIN rooms r ON r.id = b.room_id ORDER BY b.created_at DESC"""
    ).fetchall()
    revenue = sum(b["total_price"] for b in bookings if b["status"] == "confirmed")
    return render_template("admin.html", bookings=bookings, revenue=revenue)


# ---------------------------------------------------------------- JSON API
@app.route("/api/rooms")
def api_rooms():
    db = get_db()
    return jsonify([dict(r) for r in db.execute("SELECT * FROM rooms").fetchall()])


@app.route("/api/availability/<int:room_id>")
def api_availability(room_id):
    check_in, check_out = parse_date(request.args.get("check_in")), parse_date(request.args.get("check_out"))
    if not check_in or not check_out or check_out <= check_in:
        return jsonify({"error": "Provide valid check_in and check_out (YYYY-MM-DD)"}), 400
    return jsonify({"room_id": room_id, "available": is_available(get_db(), room_id, check_in, check_out)})


if __name__ == "__main__":
    init_db()
    app.run(debug=True)

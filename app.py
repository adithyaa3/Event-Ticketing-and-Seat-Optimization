# app.py – FINAL BOOKMYSHOW CLONE (100% WORKING)
from flask import Flask, render_template, request, jsonify, session, redirect, url_for, flash
import oracledb
from config import DB_CONFIG
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'super_secret_key_change_in_production_123'

def get_conn():
    return oracledb.connect(**DB_CONFIG)

# ------------------- ROOT
@app.route('/')
def root():
    return redirect(url_for('login'))

# ------------------- LOGIN
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email'].strip()
        pwd = request.form['password']
        with get_conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT user_id, name, password, role FROM USERS WHERE email = :1", [email])
            row = cur.fetchone()
            if row and check_password_hash(row[2], pwd):
                session.update(user_id=row[0], user_name=row[1], role=row[3])
                flash(f"Welcome, {row[1]}!", "success")
                return redirect(url_for('categories'))
            flash("Invalid email or password", "danger")
    return render_template('login.html')

# ------------------- REGISTER
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['name'].strip()
        email = request.form['email'].strip().lower()
        pwd = generate_password_hash(request.form['password'])
        role = request.form.get('role', 'customer')
        with get_conn() as conn, conn.cursor() as cur:
            try:
                cur.execute("INSERT INTO USERS (user_id, name, email, password, role) VALUES (seq_user.NEXTVAL, :1,:2,:3,:4)",
                            [name, email, pwd, role])
                conn.commit()
                flash("Registered! Please login.", "success")
                return redirect(url_for('login'))
            except oracledb.IntegrityError:
                flash("Email already exists!", "danger")
    return render_template('register.html')

# ------------------- CATEGORIES
@app.route('/categories')
def categories():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT category_id, category_name FROM CATEGORY ORDER BY category_name")
        cats = cur.fetchall()
    return render_template('categories.html', categories=cats,
                           user_name=session['user_name'],
                           is_organizer=session['role']=='organizer')

# ------------------- EVENTS (WITH FORMATTED DATE)
@app.route('/events/<int:category_id>')
def events_by_category(category_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("""SELECT e.event_id, e.event_name, e.event_date,
                              v.venue_name, u.name, v.total_capacity,
                              (SELECT COUNT(*) FROM SEATS s WHERE s.venue_id=e.venue_id AND s.status='booked') booked
                       FROM EVENTS e
                       JOIN VENUE v ON e.venue_id = v.venue_id
                       JOIN EVENT_ORGANIZERS eo ON e.event_id = eo.event_id
                       JOIN USERS u ON eo.user_id = u.user_id
                       WHERE e.category_id = :1
                       ORDER BY e.event_date""", [category_id])
        events = cur.fetchall()

    # Format date in Python
    formatted = []
    for ev in events:
        pretty_date = ev[2].strftime('%d %b %Y, %I:%M %p') if ev[2] else 'TBD'
        formatted.append((ev[0], ev[1], pretty_date, ev[3], ev[4], ev[5], ev[6]))

    return render_template('events.html', events=formatted, category_id=category_id)

# ------------------- API: GET SEATS
@app.route('/api/seats/<int:event_id>')
def api_seats(event_id):
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("""SELECT s.seat_id, s.seat_number, s.status, s.price
                       FROM SEATS s JOIN EVENTS e ON s.venue_id = e.venue_id
                       WHERE e.event_id = :1 AND s.status = 'available'
                       ORDER BY s.seat_number""", [event_id])
        rows = cur.fetchall()
        cols = [c[0].lower() for c in cur.description]
        seats = [dict(zip(cols, r)) for r in rows]
    return jsonify(seats)

# ------------------- BOOK TICKET
@app.route('/api/book', methods=['POST'])
def book_ticket():
    if 'user_id' not in session:
        return jsonify(success=False, error='Login required'), 401

    data = request.get_json()
    event_id = data['event_id']
    seat_id = data['seat_id']
    method = data.get('payment_method', 'cash')

    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("SELECT seat_id, price, status FROM SEATS WHERE seat_id = :1 FOR UPDATE", [seat_id])
        seat = cur.fetchone()
        if not seat or seat[2] != 'available':
            return jsonify(success=False, error='Seat no longer available'), 400
        price = seat[1]

        cur.execute("""INSERT INTO BOOKINGS (booking_id, user_id, event_id, seat_id, booking_date)
                       VALUES (seq_booking.NEXTVAL, :1,:2,:3, SYSDATE)""",
                    [session['user_id'], event_id, seat_id])
        cur.execute("SELECT seq_booking.CURRVAL FROM DUAL")
        booking_id = cur.fetchone()[0]

        cur.execute("""INSERT INTO PAYMENT (payment_id, booking_id, payment_date, amount, status, method)
                       VALUES (seq_payment.NEXTVAL, :1, SYSDATE, :2, 'completed', :3)""",
                    [booking_id, price, method])

        conn.commit()
        return jsonify(success=True, booking_id=booking_id,
                       message=f'Booked! ₹{price} via {method.replace("_", " ").title()}')
    except Exception as e:
        conn.rollback()
        return jsonify(success=False, error=str(e)), 500
    finally:
        cur.close()
        conn.close()

# ------------------- SUCCESS
@app.route('/booking/success/<int:booking_id>')
def booking_success(booking_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("""SELECT b.booking_id, e.event_name, s.seat_number, p.amount, p.method, b.booking_date
                       FROM BOOKINGS b
                       JOIN EVENTS e ON b.event_id = e.event_id
                       JOIN SEATS s ON b.seat_id = s.seat_id
                       JOIN PAYMENT p ON b.booking_id = p.booking_id
                       WHERE b.booking_id = :1 AND b.user_id = :2""",
                    [booking_id, session['user_id']])
        booking = cur.fetchone()
    if not booking:
        flash("Booking not found", "danger")
        return redirect(url_for('categories'))
    return render_template('booking_success.html', booking=booking)

# ------------------- ORGANIZE
@app.route('/organize', methods=['GET', 'POST'])
def organize_event():
    if session.get('role') != 'organizer':
        return redirect(url_for('categories'))
    if request.method == 'POST':
        name = request.form['event_name']
        dt = request.form['event_date']
        ven = request.form['venue_id']
        cat = request.form['category_id']
        with get_conn() as conn, conn.cursor() as cur:
            try:
                cur.execute("""INSERT INTO EVENTS (event_id, event_name, event_date, venue_id, category_id)
                               VALUES (seq_event.NEXTVAL, :1, TO_DATE(:2,'YYYY-MM-DD"T"HH24:MI'), :3,:4)""",
                            [name, dt, ven, cat])
                cur.execute("SELECT seq_event.CURRVAL FROM DUAL")
                ev_id = cur.fetchone()[0]
                cur.execute("INSERT INTO EVENT_ORGANIZERS(event_id,user_id) VALUES(:1,:2)",
                            [ev_id, session['user_id']])
                conn.commit()
                flash("Event created!", "success")
                return redirect(url_for('categories'))
            except Exception as e:
                conn.rollback()
                flash(str(e), "danger")
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT venue_id, venue_name FROM VENUE")
        venues = cur.fetchall()
        cur.execute("SELECT category_id, category_name FROM CATEGORY")
        cats = cur.fetchall()
    return render_template('organize.html', venues=venues, categories=cats)

# ------------------- LOGOUT
@app.route('/logout')
def logout():
    session.clear()
    flash("Logged out", "info")
    return redirect(url_for('login'))

# ------------------- RUN
if __name__ == '__main__':
    print("STARTED → http://127.0.0.1:5000")
    app.run(debug=True, port=5000)
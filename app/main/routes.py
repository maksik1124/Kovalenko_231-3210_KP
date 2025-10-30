from flask import Blueprint, render_template, redirect, url_for, request, flash, send_file, abort, session
from flask_login import login_required, current_user
from ..extensions import db
from ..models import Film, Hall, Seance, Booking
from io import StringIO, BytesIO
import csv, io

main_bp = Blueprint("main", __name__)

@main_bp.route("/")
def index():
    films = Film.query.order_by(Film.title).all()
    upcoming = Seance.query.order_by(Seance.start_time).limit(10).all()
    return render_template("main/index.html", films=films, upcoming=upcoming)

@main_bp.route("/film/<int:film_id>")
def film_detail(film_id):
    film = Film.query.get_or_404(film_id)
    seances = Seance.query.filter_by(film_id=film.id).order_by(Seance.start_time).all()
    return render_template("main/film_detail.html", film=film, seances=seances)

@main_bp.route("/book/<int:seance_id>", methods=["GET", "POST"])
@login_required
def book(seance_id):
    seance = Seance.query.get_or_404(seance_id)
    hall = seance.hall
    busy = {(b.seat_row, b.seat_col) for b in seance.bookings}
    if request.method == "POST":
        seats = request.form.getlist("seats")  # values like "r-c"
        if not seats:
            flash("Выберите хотя бы одно место.", "warning")
            return redirect(url_for("main.book", seance_id=seance.id))
        # validate seats
        for s in seats:
            try:
                r, c = map(int, s.split("-"))
            except Exception:
                flash("Некорректный формат места.", "danger")
                return redirect(url_for("main.book", seance_id=seance.id))
            if (r, c) in busy or r < 1 or c < 1 or r > hall.rows or c > hall.cols:
                flash(f"Место {r}-{c} недоступно.", "danger")
                return redirect(url_for("main.book", seance_id=seance.id))
        # create all bookings atomically
        created = []
        for s in seats:
            r, c = map(int, s.split("-"))
            b = Booking(seance_id=seance.id, user_id=current_user.id, seat_row=r, seat_col=c, status="reserved")
            db.session.add(b)
            created.append(b)
        db.session.commit()
        # store cart in session
        session['cart_ids'] = [b.id for b in created]
        flash(f"Выбрано мест: {len(created)}. Подтвердите оплату.", "success")
        return redirect(url_for("main.pay_cart", seance_id=seance.id))
    return render_template("main/booking.html", seance=seance, hall=hall, busy=busy)

@main_bp.route("/pay_cart/<int:seance_id>", methods=["GET", "POST"])
@login_required
def pay_cart(seance_id):
    ids = session.get('cart_ids') or []
    if not ids:
        flash("Корзина пуста. Выберите места заново.", "warning")
        return redirect(url_for("main.book", seance_id=seance_id))
    seance = Seance.query.get_or_404(seance_id)
    items = Booking.query.filter(Booking.id.in_(ids), Booking.user_id == current_user.id).all()
    if request.method == "POST":
        for b in items:
            b.status = "Оплачен"
        db.session.commit()
        session.pop('cart_ids', None)
        flash("Оплата подтверждена. Бронирование завершено.", "success")
        return redirect(url_for("main.my_bookings"))
    total = sum(seance.price for _ in items)
    return render_template("main/pay_cart.html", seance=seance, items=items, total=total)

@main_bp.route("/me/bookings")
@login_required
def my_bookings():
    my = Booking.query.filter_by(user_id=current_user.id).order_by(Booking.created_at.desc()).all()
    return render_template("main/my_bookings.html", bookings=my)

@main_bp.route("/report.csv")
@login_required
def report_csv():
    # Доступ только администратору
    if not current_user.has_role('admin'):
        abort(403)
    output = StringIO()
    writer = csv.writer(output, delimiter=';')
    writer.writerow(["Фильм", "Количество бронирований"])
    rows = db.session.query(Film.title, db.func.count(Booking.id))\
        .join(Seance, Seance.film_id == Film.id)\
        .join(Booking, Booking.seance_id == Seance.id)\
        .group_by(Film.title).all()
    for title, cnt in rows:
        writer.writerow([title, cnt])
    data = output.getvalue().encode('cp1251', errors='replace')  # Excel-friendly
    return send_file(BytesIO(data), mimetype='text/csv; charset=windows-1251',
                     as_attachment=True, download_name="popular_films.csv")

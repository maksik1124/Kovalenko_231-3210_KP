
from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app, abort
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from ..extensions import db
from ..models import Film, Hall, Seance, Booking, User
import os, uuid, mimetypes

try:
    import requests
except Exception:
    requests = None

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

def _is_admin():
    try:
        return current_user.is_authenticated and any(getattr(r, "name", "").lower() == "admin" for r in getattr(current_user, "roles", []))
    except Exception:
        return False

@admin_bp.before_request
def check_admin():
    if not _is_admin():
        return abort(403)

ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
MAX_IMAGE_BYTES = 8 * 1024 * 1024

def _ensure_upload_folder():
    upload_root = current_app.config.get("UPLOAD_FOLDER") or os.path.join(current_app.root_path, "static", "img", "posters")
    os.makedirs(upload_root, exist_ok=True)
    return upload_root

def _guess_ext_from_content_type(ct: str) -> str:
    if not ct:
        return ""
    ext = mimetypes.guess_extension(ct.split(";")[0].strip()) or ""
    return ".jpg" if ext in ("", ".jpe") else ext

def _save_bytes_to_file(data: bytes, ext: str) -> str:
    upload_root = _ensure_upload_folder()
    if not ext or ext.lower() not in ALLOWED_IMAGE_EXTS:
        ext = ".jpg"
    fname = f"{uuid.uuid4().hex}{ext}"
    path = os.path.join(upload_root, fname)
    with open(path, "wb") as f:
        f.write(data)
    return f"img/posters/{fname}"

def save_uploaded_poster(file_storage):
    if not file_storage or not file_storage.filename:
        return None, "Файл обложки не выбран."
    filename = secure_filename(file_storage.filename)
    _, ext = os.path.splitext(filename)
    ext = ext.lower()
    if ext not in ALLOWED_IMAGE_EXTS:
        return None, "Недопустимый формат изображения. Разрешены: jpg, jpeg, png, gif, webp."
    data = file_storage.read()
    if not data:
        return None, "Пустой файл."
    if len(data) > MAX_IMAGE_BYTES:
        return None, "Слишком большой файл (макс. 8 МБ)."
    rel = _save_bytes_to_file(data, ext)
    return rel, None

def download_poster_from_url(url: str):
    if not url or not url.strip():
        return None, "Ссылка на изображение не указана."
    if requests is None:
        return None, "Библиотека requests не установлена. Добавьте 'requests>=2.31' в зависимости."
    try:
        resp = requests.get(url, stream=True, timeout=(5, 15))
    except Exception as e:
        return None, f"Не удалось скачать изображение: {e}"
    if resp.status_code != 200:
        return None, f"Ошибка загрузки: HTTP {resp.status_code}"
    content_type = resp.headers.get("Content-Type", "")
    if not content_type.startswith("image/"):
        return None, f"Недопустимый контент-тип: {content_type}"
    clen = resp.headers.get("Content-Length")
    if clen:
        try:
            clen = int(clen)
            if clen > MAX_IMAGE_BYTES:
                return None, "Файл слишком большой (более 8 МБ)."
        except Exception:
            pass
    chunks = []
    total = 0
    try:
        for chunk in resp.iter_content(8192):
            if not chunk:
                continue
            total += len(chunk)
            if total > MAX_IMAGE_BYTES:
                return None, "Файл слишком большой (более 8 МБ)."
            chunks.append(chunk)
    finally:
        resp.close()
    data = b"".join(chunks)
    ext = _guess_ext_from_content_type(content_type)
    rel = _save_bytes_to_file(data, ext)
    return rel, None

@admin_bp.route("/", methods=["GET"])
@login_required
def dashboard():
    films = Film.query.count()
    halls = Hall.query.count()
    seances = Seance.query.count()
    bookings = Booking.query.count()
    return render_template("admin/dashboard.html", films=films, halls=halls, seances=seances, bookings=bookings)

@admin_bp.route("/films", methods=["GET", "POST"])
@login_required
def films():
    q = request.args.get("q", "").strip()
    if request.method == "POST":
        title = request.form.get("title")
        description = request.form.get("description") or ""
        duration = int(request.form.get("duration") or 90)
        age = request.form.get("age_rating") or ""
        genre = request.form.get("genre") or ""
        poster_source = request.form.get("poster_source", "file")
        poster_file = request.files.get("poster_file")
        poster_url = request.form.get("poster_url", "").strip()

        film = Film(title=title, description=description, duration_min=duration, age_rating=age, genre=genre)

        poster_path, err = (None, None)
        if poster_source == "url" and poster_url:
            poster_path, err = download_poster_from_url(poster_url)
        elif poster_source == "file" and poster_file and poster_file.filename:
            poster_path, err = save_uploaded_poster(poster_file)
        elif poster_source == "none":
            poster_path = None
        else:
            if poster_file and poster_file.filename:
                poster_path, err = save_uploaded_poster(poster_file)

        if err:
            flash(err, "warning")
        if poster_path:
            film.poster_path = poster_path

        db.session.add(film)
        db.session.commit()
        flash("Фильм добавлен", "success")
        return redirect(url_for("admin.films"))

    items = Film.query
    if q:
        like = f"%{q}%"
        items = items.filter((Film.title.ilike(like)) | (Film.genre.ilike(like)) | (Film.age_rating.ilike(like)))
    items = items.order_by(Film.id.desc()).all()
    return render_template("admin/films.html", films=items, q=q)

@admin_bp.route("/films/<int:film_id>/edit", methods=["GET", "POST"])
@login_required
def film_edit(film_id):
    film = Film.query.get_or_404(film_id)
    if request.method == "POST":
        film.title = request.form.get("title") or film.title
        film.description = request.form.get("description") or film.description
        film.duration_min = int(request.form.get("duration") or film.duration_min)
        film.age_rating = request.form.get("age_rating") or film.age_rating
        film.genre = request.form.get("genre") or film.genre

        remove_poster = request.form.get("remove_poster") == "1"
        poster_source = request.form.get("poster_source", "keep")
        poster_file = request.files.get("poster_file")
        poster_url = request.form.get("poster_url", "").strip()

        new_path, err = (None, None)
        if poster_source == "url" and poster_url:
            new_path, err = download_poster_from_url(poster_url)
        elif poster_source == "file" and poster_file and poster_file.filename:
            new_path, err = save_uploaded_poster(poster_file)
        elif poster_source == "none":
            remove_poster = True

        if err:
            flash(err, "warning")

        if remove_poster or new_path:
            old_rel = film.poster_path
            if old_rel:
                try:
                    upload_root = _ensure_upload_folder()
                    old_abs = os.path.join(upload_root, os.path.basename(old_rel))
                    if os.path.exists(old_abs):
                        os.remove(old_abs)
                except Exception:
                    pass
            film.poster_path = None

        if new_path:
            film.poster_path = new_path

        db.session.commit()
        flash("Фильм обновлён", "success")
        return redirect(url_for("admin.films"))
    return render_template("admin/film_edit.html", film=film)

@admin_bp.route("/films/<int:film_id>/delete", methods=["POST"])
@login_required
def delete_film(film_id):
    film = Film.query.get_or_404(film_id)
    if film.poster_path:
        try:
            upload_root = _ensure_upload_folder()
            old_abs = os.path.join(upload_root, os.path.basename(film.poster_path))
            if os.path.exists(old_abs):
                os.remove(old_abs)
        except Exception:
            pass
    db.session.delete(film)
    db.session.commit()
    flash("Фильм удален", "info")
    return redirect(url_for("admin.films"))

@admin_bp.route("/halls", methods=["GET", "POST"], endpoint="halls")
@admin_bp.route("/halls/", methods=["GET", "POST"])
@login_required
def halls():
    if request.method == "POST":
        name = request.form.get("name")
        rows = int(request.form.get("rows") or 10)
        cols = int(request.form.get("cols") or 12)
        db.session.add(Hall(name=name, rows=rows, cols=cols))
        db.session.commit()
        flash("Зал сохранён", "success")
        return redirect(url_for("admin.halls"))
    items = Hall.query.order_by(Hall.id.desc()).all()
    return render_template("admin/halls.html", halls=items)

@admin_bp.route("/halls/<int:hall_id>/edit", methods=["GET", "POST"])
@login_required
def hall_edit(hall_id):
    hall = Hall.query.get_or_404(hall_id)
    if request.method == "POST":
        hall.name = request.form.get("name") or hall.name
        hall.rows = int(request.form.get("rows") or hall.rows)
        hall.cols = int(request.form.get("cols") or hall.cols)
        db.session.commit()
        flash("Зал обновлён", "success")
        return redirect(url_for("admin.halls"))
    return render_template("admin/hall_edit.html", hall=hall)

@admin_bp.route("/halls/<int:hall_id>/delete", methods=["POST"])
@login_required
def hall_delete(hall_id):
    hall = Hall.query.get_or_404(hall_id)
    db.session.delete(hall)
    db.session.commit()
    flash("Зал удалён", "info")
    return redirect(url_for("admin.halls"))

@admin_bp.route("/seances", methods=["GET", "POST"])
@login_required
def seances():
    q = request.args.get("q", "").strip()
    if request.method == "POST":
        film_id = int(request.form.get("film_id"))
        hall_id = int(request.form.get("hall_id"))
        start_time = request.form.get("start_time")
        price = int(request.form.get("price") or 300)
        from datetime import datetime
        start_dt = datetime.strptime(start_time, "%Y-%m-%dT%H:%M")
        db.session.add(Seance(film_id=film_id, hall_id=hall_id, start_time=start_dt, price=price))
        db.session.commit()
        flash("Сеанс добавлен", "success")
        return redirect(url_for("admin.seances"))
    items = Seance.query
    if q:
        like = f"%{q}%"
        items = items.join(Film).join(Hall).filter((Film.title.ilike(like)) | (Hall.name.ilike(like)))
    items = items.order_by(Seance.start_time.desc()).all()
    films = Film.query.all()
    halls = Hall.query.all()
    return render_template("admin/seances.html", seances=items, films=films, halls=halls, q=q)

@admin_bp.route("/seances/<int:seance_id>/edit", methods=["GET", "POST"])
@login_required
def seance_edit(seance_id):
    from datetime import datetime
    s = Seance.query.get_or_404(seance_id)
    if request.method == "POST":
        s.film_id = int(request.form.get("film_id") or s.film_id)
        s.hall_id = int(request.form.get("hall_id") or s.hall_id)
        start_time = request.form.get("start_time")
        if start_time:
            s.start_time = datetime.strptime(start_time, "%Y-%m-%dT%H:%M")
        s.price = int(request.form.get("price") or s.price)
        db.session.commit()
        flash("Сеанс обновлён", "success")
        return redirect(url_for("admin.seances"))
    films = Film.query.all()
    halls = Hall.query.all()
    return render_template("admin/seance_edit.html", s=s, films=films, halls=halls)

@admin_bp.route("/seances/<int:seance_id>/delete", methods=["POST"])
@login_required
def seance_delete(seance_id):
    s = Seance.query.get_or_404(seance_id)
    db.session.delete(s)
    db.session.commit()
    flash("Сеанс удалён", "info")
    return redirect(url_for("admin.seances"))

@admin_bp.route("/bookings")
@login_required
def bookings():
    q = request.args.get("q", "").strip()
    items = Booking.query.join(Seance).join(Film).join(Hall).join(User)
    if q:
        like = f"%{q}%"
        items = items.filter((Film.title.ilike(like)) | (Hall.name.ilike(like)) | (User.email.ilike(like)) | (Booking.status.ilike(like)))
    items = items.order_by(Booking.created_at.desc()).limit(500).all()
    return render_template("admin/bookings.html", bookings=items, q=q)

@admin_bp.route("/bookings/<int:booking_id>/delete", methods=["POST"])
@login_required
def bookings_delete(booking_id):
    b = Booking.query.get_or_404(booking_id)
    db.session.delete(b)
    db.session.commit()
    flash("Бронирование удалено.", "info")
    return redirect(url_for("admin.bookings"))

@admin_bp.route("/bookings/bulk-delete", methods=["POST"])
@login_required
def bookings_bulk_delete():
    ids = request.form.getlist("ids")
    id_list = []
    for s in ids:
        try:
            id_list.append(int(s))
        except Exception:
            pass
    if not id_list:
        flash("Не выбраны бронирования.", "warning")
        return redirect(url_for("admin.bookings"))
    deleted = Booking.query.filter(Booking.id.in_(id_list)).delete(synchronize_session=False)
    db.session.commit()
    flash(f"Удалено бронирований: {deleted}", "info")
    return redirect(url_for("admin.bookings"))

from functools import wraps

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import LoginManager, current_user, login_required, login_user, logout_user

from database import db
from models import User

bp = Blueprint("auth", __name__)

login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message = "Silakan login terlebih dahulu."
login_manager.login_message_category = "warning"


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


def role_required(*roles):
    """Batasi halaman berdasarkan peran. Contoh: @role_required("admin")"""

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not current_user.is_authenticated:
                return login_manager.unauthorized()
            if current_user.role not in roles:
                abort(403)
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def _tujuan_aman(url):
    """Terima parameter ?next= hanya jika berupa alamat di situs ini (cegah open redirect)."""
    if url and url.startswith("/") and not url.startswith("//") and "\\" not in url:
        return url
    return None


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("auth.beranda"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = User.query.filter_by(username=username).first()

        if user and user.check_password(password):
            login_user(user)
            flash(f"Selamat datang, {user.nama_tampil}!", "success")
            return redirect(_tujuan_aman(request.args.get("next")) or url_for("auth.beranda"))

        flash("Username atau password salah.", "danger")

    return render_template("auth/login.html")


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("Kamu sudah keluar.", "info")
    return redirect(url_for("auth.login"))


@bp.route("/beranda")
@login_required
def beranda():
    # Halaman sementara setelah login. Tujuan ini bisa diganti nanti
    # (misalnya admin ke dashboard, warga ke halaman iuran saya).
    return render_template("auth/beranda.html")

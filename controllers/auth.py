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

def _dashboard_sesuai_peran(user):
    if user.role == "admin":
        return redirect(url_for("publik.dashboard_admin"))
    if user.role == "warga":
        return redirect(url_for("publik.dashboard_warga"))
    return redirect(url_for("publik.dashboard_publik"))

@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return _dashboard_sesuai_peran(current_user)

    error = None
    username = ""

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = User.query.filter_by(username=username).first()

        if user and user.check_password(password):
            login_user(user)
            flash(f"Selamat datang, {user.nama_tampil}!", "success")
            
            tujuan = _tujuan_aman(request.args.get("next"))
            return redirect(tujuan) if tujuan else _dashboard_sesuai_peran(user)

        error = "Username atau password salah."

    return render_template("auth/login.html", error=error, username=username)


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("Kamu sudah keluar.", "info")
    return redirect(url_for("publik.dashboard_publik"))


@bp.route("/dashboard")
@login_required
def dashboard():
    return _dashboard_sesuai_peran(current_user)


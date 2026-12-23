"""Master data: warga + akun login warga, dan jenis iuran."""
import re

from flask import Blueprint, flash, redirect, render_template, request, url_for
from sqlalchemy.exc import IntegrityError

from controllers.auth import role_required
from database import db
from models import JenisIuran, User, Warga
from utils import ke_int

bp = Blueprint("master", __name__)

PER_HALAMAN = 20


# ---------------------------------------------------------------- WARGA
def _baca_form_warga():
    """Ambil & validasi isian form warga. Return (data, pesan_error)."""
    data = {
        "nama": request.form.get("nama", "").strip(),
        "no_rumah": request.form.get("no_rumah", "").strip(),
        "no_hp": request.form.get("no_hp", "").strip(),
        "status": request.form.get("status", "aktif"),
        "username": request.form.get("username", "").strip(),
        "password": request.form.get("password", ""),
    }
    if not data["nama"] or len(data["nama"]) > 100:
        return data, "Nama wajib diisi (maksimal 100 karakter)."
    if not data["no_rumah"] or len(data["no_rumah"]) > 20:
        return data, "Nomor rumah wajib diisi (maksimal 20 karakter)."
    if data["no_hp"] and not re.fullmatch(r"\+?[0-9 \-]{6,20}", data["no_hp"]):
        return data, "Nomor HP hanya boleh berisi angka (6-20 digit)."
    if data["status"] not in ("aktif", "nonaktif"):
        return data, "Status warga tidak valid."
    if data["username"]:
        if not re.fullmatch(r"[A-Za-z0-9_.]{3,50}", data["username"]):
            return data, "Username 3-50 karakter: huruf, angka, titik, atau garis bawah."
    if data["password"] and len(data["password"]) < 6:
        return data, "Password minimal 6 karakter."
    return data, None


def _username_dipakai(username, kecuali_user_id=None):
    q = User.query.filter(db.func.lower(User.username) == username.lower())
    if kecuali_user_id:
        q = q.filter(User.id != kecuali_user_id)
    return q.first() is not None


@bp.route("/admin/warga")
@role_required("admin")
def warga_list():
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    query = Warga.query
    if q:
        like = f"%{q}%"
        query = query.filter(db.or_(Warga.nama.ilike(like), Warga.no_rumah.ilike(like)))
    if status in ("aktif", "nonaktif"):
        query = query.filter_by(status=status)
    halaman = query.order_by(Warga.nama).paginate(
        page=request.args.get("page", 1, type=int), per_page=PER_HALAMAN, error_out=False
    )
    return render_template("master/warga_list.html", halaman=halaman, q=q, status=status)


@bp.route("/admin/warga/tambah", methods=["GET", "POST"])
@role_required("admin")
def warga_tambah():
    if request.method == "POST":
        data, error = _baca_form_warga()
        if not error and data["username"] and not data["password"]:
            error = "Password wajib diisi jika username akun diisi."
        if not error and data["username"] and _username_dipakai(data["username"]):
            error = "Username sudah dipakai warga lain."
        if error:
            flash(error, "danger")
            return render_template("master/warga_form.html", warga=None, form=data), 400

        warga = Warga(nama=data["nama"], no_rumah=data["no_rumah"],
                      no_hp=data["no_hp"] or None, status=data["status"])
        db.session.add(warga)
        if data["username"]:
            akun = User(username=data["username"], role="warga", warga=warga)
            akun.set_password(data["password"])
            db.session.add(akun)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("Gagal menyimpan: username sudah dipakai.", "danger")
            return render_template("master/warga_form.html", warga=None, form=data), 400
        flash("Warga berhasil ditambahkan.", "success")
        return redirect(url_for("master.warga_list"))

    return render_template("master/warga_form.html", warga=None, form={"status": "aktif"})


@bp.route("/admin/warga/<int:id>/edit", methods=["GET", "POST"])
@role_required("admin")
def warga_edit(id):
    warga = db.get_or_404(Warga, id)

    if request.method == "POST":
        data, error = _baca_form_warga()
        akun = warga.akun
        if not error:
            if akun:
                # username akun yang sudah ada tidak diubah lewat form ini
                data["username"] = akun.username
            elif data["username"] and not data["password"]:
                error = "Password wajib diisi untuk membuat akun baru."
            if not error and data["username"] and _username_dipakai(
                data["username"], akun.id if akun else None
            ):
                error = "Username sudah dipakai warga lain."
        if error:
            flash(error, "danger")
            return render_template("master/warga_form.html", warga=warga, form=data), 400

        warga.nama = data["nama"]
        warga.no_rumah = data["no_rumah"]
        warga.no_hp = data["no_hp"] or None
        warga.status = data["status"]
        if akun and data["password"]:
            akun.set_password(data["password"])
        elif not akun and data["username"]:
            baru = User(username=data["username"], role="warga", warga=warga)
            baru.set_password(data["password"])
            db.session.add(baru)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("Gagal menyimpan: username sudah dipakai.", "danger")
            return render_template("master/warga_form.html", warga=warga, form=data), 400
        flash("Data warga berhasil diperbarui.", "success")
        return redirect(url_for("master.warga_list"))

    form = {
        "nama": warga.nama, "no_rumah": warga.no_rumah, "no_hp": warga.no_hp or "",
        "status": warga.status, "username": warga.akun.username if warga.akun else "",
    }
    return render_template("master/warga_form.html", warga=warga, form=form)


@bp.route("/admin/warga/<int:id>/hapus", methods=["POST"])
@role_required("admin")
def warga_hapus(id):
    warga = db.get_or_404(Warga, id)
    if warga.iuran:
        flash("Warga ini punya riwayat iuran, jadi tidak bisa dihapus. "
              "Ubah statusnya menjadi nonaktif.", "warning")
        return redirect(url_for("master.warga_list"))
    if warga.akun:
        db.session.delete(warga.akun)
    db.session.delete(warga)
    db.session.commit()
    flash("Warga berhasil dihapus.", "success")
    return redirect(url_for("master.warga_list"))


# --------------------------------------------------------- JENIS IURAN
def _baca_form_jenis():
    data = {
        "nama": request.form.get("nama", "").strip(),
        "nominal": request.form.get("nominal", "").strip(),
        "periode": request.form.get("periode", ""),
        "wajib": request.form.get("wajib") == "1",
        "aktif": request.form.get("aktif") == "1",
    }
    nominal = ke_int(data["nominal"])
    if not data["nama"] or len(data["nama"]) > 100:
        return data, "Nama iuran wajib diisi (maksimal 100 karakter)."
    if nominal is None or nominal <= 0 or nominal > 100_000_000:
        return data, "Nominal harus berupa angka lebih dari 0."
    if data["periode"] not in ("bulanan", "insidental"):
        return data, "Periode iuran tidak valid."
    data["nominal"] = nominal
    return data, None


def _nama_jenis_dipakai(nama, kecuali_id=None):
    q = JenisIuran.query.filter(db.func.lower(JenisIuran.nama) == nama.lower())
    if kecuali_id:
        q = q.filter(JenisIuran.id != kecuali_id)
    return q.first() is not None


@bp.route("/admin/jenis-iuran")
@role_required("admin")
def jenis_list():
    daftar = JenisIuran.query.order_by(JenisIuran.aktif.desc(), JenisIuran.nama).all()
    return render_template("master/jenis_list.html", daftar=daftar)


@bp.route("/admin/jenis-iuran/tambah", methods=["GET", "POST"])
@role_required("admin")
def jenis_tambah():
    if request.method == "POST":
        data, error = _baca_form_jenis()
        if not error and _nama_jenis_dipakai(data["nama"]):
            error = "Nama jenis iuran sudah ada."
        if error:
            flash(error, "danger")
            return render_template("master/jenis_form.html", jenis=None, form=data), 400
        db.session.add(JenisIuran(**data))
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("Nama jenis iuran sudah ada.", "danger")
            return render_template("master/jenis_form.html", jenis=None, form=data), 400
        flash("Jenis iuran berhasil ditambahkan.", "success")
        return redirect(url_for("master.jenis_list"))

    return render_template("master/jenis_form.html", jenis=None,
                           form={"periode": "bulanan", "wajib": True, "aktif": True})


@bp.route("/admin/jenis-iuran/<int:id>/edit", methods=["GET", "POST"])
@role_required("admin")
def jenis_edit(id):
    jenis = db.get_or_404(JenisIuran, id)

    if request.method == "POST":
        data, error = _baca_form_jenis()
        if not error and _nama_jenis_dipakai(data["nama"], jenis.id):
            error = "Nama jenis iuran sudah ada."
        if error:
            flash(error, "danger")
            return render_template("master/jenis_form.html", jenis=jenis, form=data), 400
        for kolom, nilai in data.items():
            setattr(jenis, kolom, nilai)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("Nama jenis iuran sudah ada.", "danger")
            return render_template("master/jenis_form.html", jenis=jenis, form=data), 400
        flash("Jenis iuran berhasil diperbarui. Tagihan lama tidak ikut berubah.", "success")
        return redirect(url_for("master.jenis_list"))

    form = {"nama": jenis.nama, "nominal": jenis.nominal, "periode": jenis.periode,
            "wajib": jenis.wajib, "aktif": jenis.aktif}
    return render_template("master/jenis_form.html", jenis=jenis, form=form)


@bp.route("/admin/jenis-iuran/<int:id>/hapus", methods=["POST"])
@role_required("admin")
def jenis_hapus(id):
    jenis = db.get_or_404(JenisIuran, id)
    if jenis.iuran:
        flash("Jenis iuran ini sudah dipakai tagihan, jadi tidak bisa dihapus. "
              "Nonaktifkan saja lewat Edit.", "warning")
        return redirect(url_for("master.jenis_list"))
    db.session.delete(jenis)
    db.session.commit()
    flash("Jenis iuran berhasil dihapus.", "success")
    return redirect(url_for("master.jenis_list"))

import re
from flask import Blueprint, flash, redirect, render_template, request, url_for
from sqlalchemy.exc import IntegrityError

from controllers.auth import role_required
from database import db
from models import JenisIuran, User, Warga

bp = Blueprint("master", __name__, url_prefix="/master")

PERIODE = ("bulanan", "insidental")

def angka(teks):
    try :
        return int(teks)
    except (TypeError, ValueError):
        return 0

def baca_form_warga() :
    f = request.form
    data = {
        "nama" : f.get("nama", "").strip(),
        "no_rumah" : f.get("no_rumah", "").strip(),
        "no_hp" : f.get("no_hp", "").strip() or None,
        "status" : f.get("status", "aktif"),  
    }
    if not data["nama"] or not data["no_rumah"]:
        return data, "Nama dan nomor rumah wajib diisi"
    if len(data["nama"]) > 100 or len(data["no_rumah"]) > 20:
        return data, "Nama max 100 karakter, no rumah max 20 karakter"
    if data["no_hp"] and not re.fullmatch(r"[0-9+\- ]{6,20}", data["no_hp"]):
        return data, "Nomor HP hanya boleh angka (6-20 karakter)."
    if data["status"] not in ("aktif", "nonaktif"):
        return data, "Status tidak valid."
    return data, None


@bp.route("/warga")
@role_required("admin")
def warga_list():
    rows = Warga.query.order_by(Warga.no_rumah, Warga.nama).all()
    return render_template("master/warga.html", rows=rows)


@bp.route("/warga/tambah", methods=["GET", "POST"])
@role_required("admin")
def warga_tambah():
    if request.method == "POST":
        data, error = baca_form_warga()
        if error:
            flash(error, "danger")
            return render_template("master/warga_form.html", w=data, judul="Tambah warga")
        db.session.add(Warga(**data))
        db.session.commit()
        flash("Warga ditambahkan.", "success")
        return redirect(url_for("master.warga_list"))
    return render_template("master/warga_form.html", w={"status": "aktif"}, judul="Tambah warga")


@bp.route("/warga/<int:id>/ubah", methods=["GET", "POST"])
@role_required("admin")
def warga_ubah(id):
    warga = db.get_or_404(Warga, id)
    if request.method == "POST":
        data, error = baca_form_warga()
        if error:
            flash(error, "danger")
            return render_template("master/warga_form.html", w=data, judul="Ubah warga")
        for kolom, nilai in data.items():
            setattr(warga, kolom, nilai)
        db.session.commit()
        flash("Perubahan disimpan.", "success")
        return redirect(url_for("master.warga_list"))
    return render_template("master/warga_form.html", w=warga, judul="Ubah warga")


@bp.post("/warga/<int:id>/status")
@role_required("admin")
def warga_status(id):
    warga = db.get_or_404(Warga, id)
    warga.status = "nonaktif" if warga.status == "aktif" else "aktif"
    db.session.commit()
    flash(f"{warga.nama} sekarang {warga.status}.", "success")
    return redirect(url_for("master.warga_list"))


@bp.post("/warga/<int:id>/hapus")
@role_required("admin")
def warga_hapus(id):
    warga = db.get_or_404(Warga, id)
    akun = warga.akun
    if akun is not None and akun.role != "warga":
        flash("Warga ini terhubung ke akun non-warga, tidak bisa dihapus.", "danger")
        return redirect(url_for("master.warga_list"))
    try:
        if akun is not None:
            db.session.delete(akun)
        db.session.delete(warga)
        db.session.commit()
        flash("Warga dihapus.", "success")
    except IntegrityError:
        db.session.rollback()
        flash("Warga ini punya riwayat tagihan. Nonaktifkan saja, jangan dihapus.", "warning")
    return redirect(url_for("master.warga_list"))


@bp.route("/warga/<int:id>/akun", methods=["GET", "POST"])
@role_required("admin")
def warga_akun(id):
    """Satu halaman untuk buat akun (jika belum ada) atau ubah username / reset password (jika sudah ada)."""
    warga = db.get_or_404(Warga, id)
    akun = warga.akun
    if akun is not None and akun.role != "warga":
        flash("Akun ini bukan akun warga, tidak bisa diubah di sini.", "danger")
        return redirect(url_for("master.warga_list"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        error = None
        if not re.fullmatch(r"[A-Za-z0-9_.]{3,50}", username):
            error = "Username 3-50 karakter: huruf, angka, titik, atau garis bawah."
        elif (akun is None or password) and len(password) < 8:
            error = "Password minimal 8 karakter."
        if error:
            flash(error, "danger")
            return render_template("master/akun_form.html", warga=warga, akun=akun, username=username)

        if akun is None:
            akun = User(username=username, role="warga", warga=warga)
            db.session.add(akun)
        else:
            akun.username = username
        if password:
            akun.set_password(password)
        try:
            db.session.commit()
            flash("Akun disimpan.", "success")
            return redirect(url_for("master.warga_list"))
        except IntegrityError:
            db.session.rollback()
            flash("Username sudah dipakai orang lain.", "danger")
            return render_template("master/akun_form.html", warga=warga, akun=None if akun.id is None else akun, username=username)

    return render_template("master/akun_form.html", warga=warga, akun=akun, username=akun.username if akun else "")


@bp.post("/warga/<int:id>/akun/hapus")
@role_required("admin")
def warga_akun_hapus(id):
    warga = db.get_or_404(Warga, id)
    akun = warga.akun
    if akun is None or akun.role != "warga":
        flash("Warga ini tidak punya akun warga.", "warning")
    else:
        try:
            db.session.delete(akun)
            db.session.commit()
            flash("Akun dihapus.", "success")
        except IntegrityError:
            db.session.rollback()
            flash("Akun ini sudah tercatat di riwayat dan tidak bisa dihapus.", "warning")
    return redirect(url_for("master.warga_list"))


def baca_form_jenis():
    f = request.form
    data = {
        "nama": f.get("nama", "").strip(),
        "nominal": angka(f.get("nominal")),
        "periode": f.get("periode", "bulanan"),
        "wajib": f.get("wajib") == "on",
        "aktif": f.get("aktif") == "on",
    }
    if not data["nama"] or len(data["nama"]) > 100:
        return data, "Nama wajib diisi (maksimal 100 karakter)."
    if data["nominal"] <= 0:
        return data, "Nominal harus lebih dari 0."
    if data["periode"] not in PERIODE:
        return data, "Periode tidak valid."
    return data, None

@bp.route("/jenis")
@role_required("admin")
def jenis_list():
    rows = JenisIuran.query.order_by(JenisIuran.nama).all()
    return render_template("master/jenis.html", rows=rows)

@bp.route("/jenis/tambah", methods=["GET", "POST"])
@role_required("admin")
def jenis_tambah():
    if request.method == "POST":
        data, error = baca_form_jenis()
        if not error:
            db.session.add(JenisIuran(**data))
            try:
                db.session.commit()
                flash("Jenis iuran ditambahkan.", "success")
                return redirect(url_for("master.jenis_list"))
            except IntegrityError:
                db.session.rollback()
                error = "Nama jenis iuran itu sudah ada."
        flash(error, "danger")
        return render_template("master/jenis_form.html", j=data, judul="Tambah jenis iuran", periode=PERIODE)
    return render_template("master/jenis_form.html", j={"wajib": True, "aktif": True, "periode": "bulanan"},
                           judul="Tambah jenis iuran", periode=PERIODE)


@bp.route("/jenis/<int:id>/ubah", methods=["GET", "POST"])
@role_required("admin")
def jenis_ubah(id):
    jenis = db.get_or_404(JenisIuran, id)
    if request.method == "POST":
        data, error = baca_form_jenis()
        if not error:
            for kolom, nilai in data.items():
                setattr(jenis, kolom, nilai)
            try:
                db.session.commit()
                flash("Perubahan disimpan. Nominal baru berlaku untuk tagihan berikutnya.", "success")
                return redirect(url_for("master.jenis_list"))
            except IntegrityError:
                db.session.rollback()
                error = "Nama jenis iuran itu sudah ada."
        flash(error, "danger")
        return render_template("master/jenis_form.html", j=data, judul="Ubah jenis iuran", periode=PERIODE)
    return render_template("master/jenis_form.html", j=jenis, judul="Ubah jenis iuran", periode=PERIODE)


@bp.post("/jenis/<int:id>/aktif")
@role_required("admin")
def jenis_aktif(id):
    jenis = db.get_or_404(JenisIuran, id)
    jenis.aktif = not jenis.aktif
    db.session.commit()
    flash(f"{jenis.nama} {'diaktifkan' if jenis.aktif else 'dinonaktifkan'}.", "success")
    return redirect(url_for("master.jenis_list"))


@bp.post("/jenis/<int:id>/hapus")
@role_required("admin")
def jenis_hapus(id):
    jenis = db.get_or_404(JenisIuran, id)
    try:
        db.session.delete(jenis)
        db.session.commit()
        flash("Jenis iuran dihapus.", "success")
    except IntegrityError:
        db.session.rollback()
        flash("Jenis iuran ini sudah dipakai tagihan. Nonaktifkan saja.", "warning")
    return redirect(url_for("master.jenis_list"))

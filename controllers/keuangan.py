from datetime import date

from flask import (
    Blueprint, flash, redirect, render_template,
    request, url_for
)
from flask_login import current_user

from database import db
from models import TransaksiKas, Pengaturan
from controllers.auth import role_required


bp = Blueprint("keuangan", __name__)

# Kategori transaksi yang tersedia
KATEGORI_TRANSAKSI = [
    "Iuran Kas RT",
    "Keamanan",
    "Kebersihan",
    "Dana Sosial",
    "Lainnya"
]

# FUNGSI PERHITUNGAN SALDO
def hitung_saldo():
    total_masuk = db.session.query(
        db.func.coalesce(
            db.func.sum(TransaksiKas.jumlah), 0
        )
    ).filter_by(jenis="masuk").scalar()

    total_keluar = db.session.query(
        db.func.coalesce(
            db.func.sum(TransaksiKas.jumlah), 0
        )
    ).filter_by(jenis="keluar").scalar()

    saldo = total_masuk - total_keluar

    return {
        "total_masuk": total_masuk,
        "total_keluar": total_keluar,
        "saldo": saldo
    }

# DAFTAR TRANSAKSI
@bp.route("/admin/transaksi")
@role_required("admin")
def transaksi():
    daftar_transaksi = TransaksiKas.query.order_by(
        TransaksiKas.tanggal.desc(),
        TransaksiKas.id.desc()
    ).all()

    ringkasan = hitung_saldo()

    return render_template(
        "keuangan/transaksi.html",
        transaksi=daftar_transaksi,
        ringkasan=ringkasan
    )

# TAMBAH TRANSAKSI
@bp.route("/admin/transaksi/tambah", methods=["GET", "POST"])
@role_required("admin")
def tambah_transaksi():

    if request.method == "POST":
        tanggal_input = request.form.get("tanggal", "")
        jenis = request.form.get("jenis", "")
        kategori = request.form.get("kategori", "")
        keterangan = request.form.get("keterangan", "").strip()
        jumlah_input = request.form.get("jumlah", "")

        try:
            tanggal = date.fromisoformat(tanggal_input)
            jumlah = int(jumlah_input)

            if jumlah <= 0:
                raise ValueError

        except (ValueError, TypeError):
            flash("Tanggal atau nominal transaksi tidak valid.", "danger")
            return redirect(url_for("keuangan.tambah_transaksi"))

        if jenis not in ("masuk", "keluar"):
            flash("Jenis transaksi tidak valid.", "danger")
            return redirect(url_for("keuangan.tambah_transaksi"))

        if kategori not in KATEGORI_TRANSAKSI:
            flash("Kategori transaksi tidak valid.", "danger")
            return redirect(url_for("keuangan.tambah_transaksi"))

        if not keterangan:
            flash("Keterangan transaksi harus diisi.", "danger")
            return redirect(url_for("keuangan.tambah_transaksi"))

        data = TransaksiKas(
            tanggal=tanggal,
            jenis=jenis,
            kategori=kategori,
            keterangan=keterangan,
            jumlah=jumlah,
            pembayaran_id=None,
            dibuat_oleh=current_user.id
        )

        db.session.add(data)
        db.session.commit()

        flash("Transaksi berhasil ditambahkan.", "success")
        return redirect(url_for("keuangan.transaksi"))

    return render_template(
        "keuangan/form_transaksi.html",
        transaksi=None,
        kategori_transaksi=KATEGORI_TRANSAKSI
    )

# EDIT TRANSAKSI
@bp.route("/admin/transaksi/<int:id>/edit", methods=["GET", "POST"])
@role_required("admin")
def edit_transaksi(id):

    data = db.get_or_404(TransaksiKas, id)

    # Transaksi otomatis dari pembayaran tidak boleh diedit
    if data.pembayaran_id is not None:
        flash("Transaksi dari pembayaran warga tidak dapat diedit.", "warning")
        return redirect(url_for("keuangan.transaksi"))

    if request.method == "POST":
        tanggal_input = request.form.get("tanggal", "")
        jenis = request.form.get("jenis", "")
        kategori = request.form.get("kategori", "")
        keterangan = request.form.get("keterangan", "").strip()
        jumlah_input = request.form.get("jumlah", "")

        try:
            tanggal = date.fromisoformat(tanggal_input)
            jumlah = int(jumlah_input)

            if jumlah <= 0:
                raise ValueError

        except (ValueError, TypeError):
            flash("Tanggal atau nominal transaksi tidak valid.", "danger")
            return redirect(url_for("keuangan.edit_transaksi", id=id))

        if jenis not in ("masuk", "keluar"):
            flash("Jenis transaksi tidak valid.", "danger")
            return redirect(url_for("keuangan.edit_transaksi", id=id))

        if kategori not in KATEGORI_TRANSAKSI:
            flash("Kategori transaksi tidak valid.", "danger")
            return redirect(url_for("keuangan.edit_transaksi", id=id))

        if not keterangan:
            flash("Keterangan transaksi harus diisi.", "danger")
            return redirect(url_for("keuangan.edit_transaksi", id=id))

        data.tanggal = tanggal
        data.jenis = jenis
        data.kategori = kategori
        data.keterangan = keterangan
        data.jumlah = jumlah

        db.session.commit()

        flash("Transaksi berhasil diperbarui.", "success")
        return redirect(url_for("keuangan.transaksi"))

    return render_template(
        "keuangan/form_transaksi.html",
        transaksi=data,
        kategori_transaksi=KATEGORI_TRANSAKSI
    )

# HAPUS TRANSAKSI
@bp.route("/admin/transaksi/<int:id>/hapus", methods=["POST"])
@role_required("admin")
def hapus_transaksi(id):

    data = db.get_or_404(TransaksiKas, id)

    # Transaksi otomatis tidak boleh dihapus manual
    if data.pembayaran_id is not None:
        flash("Transaksi dari pembayaran warga tidak dapat dihapus.", "warning")
        return redirect(url_for("keuangan.transaksi"))

    db.session.delete(data)
    db.session.commit()

    flash("Transaksi berhasil dihapus.", "success")
    return redirect(url_for("keuangan.transaksi"))

# PENGATURAN RT
@bp.route("/admin/pengaturan", methods=["GET", "POST"])
@role_required("admin")
def pengaturan():

    data = Pengaturan.query.first()

    if data is None:
        data = Pengaturan(nama_rt="RT 01")
        db.session.add(data)
        db.session.commit()

    if request.method == "POST":
        nama_rt = request.form.get("nama_rt", "").strip()

        if not nama_rt:
            flash("Nama RT tidak boleh kosong.", "danger")
            return redirect(url_for("keuangan.pengaturan"))

        data.nama_rt = nama_rt
        data.nama_bendahara = request.form.get(
            "nama_bendahara", ""
        ).strip()

        data.nama_bank = request.form.get(
            "nama_bank", ""
        ).strip()

        data.no_rekening = request.form.get(
            "no_rekening", ""
        ).strip()

        data.catatan_pembayaran = request.form.get(
            "catatan_pembayaran", ""
        ).strip()

        db.session.commit()

        flash("Pengaturan berhasil disimpan.", "success")
        return redirect(url_for("keuangan.pengaturan"))

    return render_template(
        "keuangan/pengaturan.html",
        pengaturan=data
    )
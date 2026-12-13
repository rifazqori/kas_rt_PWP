import os
import uuid
from dashboard_bayar import HALAMAN
from datetime import date, datetime

from flask import (
    Blueprint,
    render_template_string,
    request,
    redirect,
    url_for,
    flash,
    send_from_directory,
    abort,
    current_app
)

from flask_login import current_user, login_required

from werkzeug.utils import secure_filename

from database import db
from models import (
    User,
    Warga,
    JenisIuran,
    Iuran,
    Pembayaran,
    TransaksiKas
)

from controllers.auth import role_required


# ==================================================
# BLUEPRINT
# ==================================================

bp = Blueprint("pembayaran", __name__)

UPLOAD_FOLDER = os.path.join(
    "uploads",
    "bukti_pembayaran"
)

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "pdf"}

MAX_FILE_SIZE = 3 * 1024 * 1024


# ==================================================
# TEMPLATE SEDERHANA
# Semua halaman pembayaran dibuat dalam file ini.
# ==================================================

def tampilkan_halaman(judul, isi, **data):
    return render_template_string(
        HALAMAN,
        judul=judul,
        isi=isi,
        **data
    )


# ==================================================
# FUNGSI BANTU
# ==================================================

def folder_upload():
    folder = os.path.join(
        current_app.root_path,
        UPLOAD_FOLDER
    )

    os.makedirs(folder, exist_ok=True)

    return folder


def format_rupiah(nominal):
    return "Rp {:,}".format(nominal).replace(",", ".")


def file_diizinkan(nama_file):
    return (
        "." in nama_file
        and nama_file.rsplit(".", 1)[1].lower()
        in ALLOWED_EXTENSIONS
    )


# ==================================================
# 1. WARGA MELIHAT TAGIHAN SENDIRI
# ==================================================

@bp.route("/warga/iuran")
@login_required
@role_required("warga")
def daftar_iuran():

    daftar = Iuran.query.filter_by(
        warga_id=current_user.warga_id
    ).order_by(
        Iuran.id.desc()
    ).all()

    return tampilkan_halaman(
        "Tagihan Saya",
        isi,
        daftar=daftar,
        format_rupiah=format_rupiah
    )


# ==================================================
# 2. WARGA KONFIRMASI PEMBAYARAN
# ==================================================

@bp.route("/warga/iuran/<int:id>/bayar", methods=["GET", "POST"])
@login_required
@role_required("warga")
def konfirmasi_bayar(id):

    iuran = Iuran.query.filter_by(
        id=id,
        warga_id=current_user.warga_id
    ).first_or_404()

    if iuran.status == "lunas":
        flash("Tagihan ini sudah lunas.", "warning")
        return redirect(url_for("pembayaran.daftar_iuran"))

    pembayaran_menunggu = Pembayaran.query.filter_by(
        iuran_id=iuran.id,
        status="menunggu"
    ).first()

    if pembayaran_menunggu:
        flash(
            "Pembayaran sedang menunggu verifikasi bendahara.",
            "warning"
        )
        return redirect(url_for("pembayaran.daftar_iuran"))

    if request.method == "POST":

        metode = request.form.get("metode", "transfer")

        if metode not in ("transfer", "tunai"):
            flash("Metode pembayaran tidak valid.", "danger")
            return redirect(request.url)

        file = request.files.get("bukti")

        if not file or file.filename == "":
            flash("Silakan unggah bukti pembayaran.", "danger")
            return redirect(request.url)

        if not file_diizinkan(file.filename):
            flash(
                "Format file harus JPG, JPEG, PNG, atau PDF.",
                "danger"
            )
            return redirect(request.url)

        file.seek(0, os.SEEK_END)
        ukuran = file.tell()
        file.seek(0)

        if ukuran > MAX_FILE_SIZE:
            flash("Ukuran bukti maksimal 3 MB.", "danger")
            return redirect(request.url)

        nama_asli = secure_filename(file.filename)
        ekstensi = nama_asli.rsplit(".", 1)[1].lower()

        nama_file = f"{uuid.uuid4().hex}.{ekstensi}"

        lokasi = os.path.join(folder_upload(), nama_file)

        try:
            file.save(lokasi)

            pembayaran = Pembayaran(
                iuran_id=iuran.id,
                jumlah=iuran.nominal,
                metode=metode,
                bukti=nama_file,
                status="menunggu"
            )

            db.session.add(pembayaran)
            db.session.commit()

            flash(
                "Konfirmasi pembayaran berhasil dikirim. "
                "Silakan tunggu verifikasi bendahara.",
                "success"
            )

            return redirect(
                url_for("pembayaran.riwayat_pembayaran")
            )

        except Exception:
            db.session.rollback()

            if os.path.exists(lokasi):
                os.remove(lokasi)

            current_app.logger.exception(
                "Gagal menyimpan konfirmasi pembayaran"
            )

            flash("Terjadi kesalahan saat menyimpan pembayaran.", "danger")
            return redirect(request.url)

    return tampilkan_halaman(
        "Konfirmasi Pembayaran",
        isi,
        iuran=iuran,
        format_rupiah=format_rupiah
    )

# ==================================================
# 3. WARGA MELIHAT RIWAYAT PEMBAYARAN
# ==================================================

@bp.route("/warga/pembayaran")
@login_required
@role_required("warga")
def riwayat_pembayaran():

    riwayat = (
        db.session.query(Pembayaran)
        .join(Iuran)
        .filter(Iuran.warga_id == current_user.warga_id)
        .order_by(Pembayaran.tanggal_kirim.desc())
        .all()
    )

    return tampilkan_halaman(
        "Riwayat Pembayaran",
        isi,
        riwayat=riwayat,
        format_rupiah=format_rupiah
    )

# ==================================================
# 4. ADMIN MEMBUAT TAGIHAN
# ==================================================

@bp.route("/admin/iuran/tambah", methods=["GET", "POST"])
@login_required
@role_required("admin")
def tambah_tagihan():

    warga = Warga.query.filter_by(
        status="aktif"
    ).order_by(Warga.nama).all()

    jenis_iuran = JenisIuran.query.filter_by(
        aktif=True
    ).order_by(JenisIuran.nama).all()

    if request.method == "POST":

        warga_id = request.form.get("warga_id", type=int)
        jenis_id = request.form.get("jenis_iuran_id", type=int)
        periode = request.form.get("periode", "").strip()

        warga_data = db.session.get(Warga, warga_id) if warga_id else None
        jenis = db.session.get(JenisIuran, jenis_id) if jenis_id else None

        if not warga_data or warga_data.status != "aktif":
            flash("Warga tidak ditemukan atau tidak aktif.", "danger")
            return redirect(request.url)

        if not jenis or not jenis.aktif:
            flash("Jenis iuran tidak ditemukan atau tidak aktif.", "danger")
            return redirect(request.url)

        if not periode or len(periode) > 20:
            flash("Periode tagihan tidak valid.", "danger")
            return redirect(request.url)

        sudah_ada = Iuran.query.filter_by(
            warga_id=warga_id,
            jenis_iuran_id=jenis_id,
            periode=periode
        ).first()

        if sudah_ada:
            flash("Tagihan untuk warga dan periode tersebut sudah ada.", "warning")
            return redirect(request.url)

        tagihan = Iuran(
            warga_id=warga_id,
            jenis_iuran_id=jenis_id,
            periode=periode,
            nominal=jenis.nominal,
            status="belum"
        )

        try:
            db.session.add(tagihan)
            db.session.commit()

            flash("Tagihan berhasil dibuat.", "success")
            return redirect(url_for("pembayaran.tambah_tagihan"))

        except Exception:
            db.session.rollback()
            current_app.logger.exception("Gagal membuat tagihan")
            flash("Gagal menyimpan tagihan.", "danger")

    return tampilkan_halaman(
        "Tambah Tagihan",
        isi,
        warga=warga,
        jenis_iuran=jenis_iuran,
        format_rupiah=format_rupiah
    )


# ==================================================
# 5. ADMIN MELIHAT PEMBAYARAN MENUNGGU
# ==================================================

@bp.route("/admin/pembayaran")
@login_required
@role_required("admin")
def daftar_verifikasi():

    daftar = Pembayaran.query.filter_by(
        status="menunggu"
    ).order_by(
        Pembayaran.tanggal_kirim.asc()
    ).all()

    return tampilkan_halaman(
        "Verifikasi Pembayaran",
        isi,
        daftar=daftar,
        format_rupiah=format_rupiah
    )


# ==================================================
# 6. ADMIN VERIFIKASI PEMBAYARAN
# ==================================================

@bp.route(
    "/admin/pembayaran/<int:id>/verifikasi",
    methods=["POST"]
)
@login_required
@role_required("admin")
def verifikasi_pembayaran(id):

    pembayaran = db.get_or_404(Pembayaran, id)

    if pembayaran.status != "menunggu":
        flash("Pembayaran ini sudah diverifikasi.", "warning")
        return redirect(url_for("pembayaran.daftar_verifikasi"))

    keputusan = request.form.get("keputusan")

    if keputusan not in ("diterima", "ditolak"):
        flash("Keputusan verifikasi tidak valid.", "danger")
        return redirect(url_for("pembayaran.daftar_verifikasi"))

    iuran = pembayaran.iuran

    try:

        if keputusan == "diterima":

            # Cegah satu tagihan dibayar dua kali
            if iuran.status == "lunas":
                flash("Tagihan sudah lunas.", "warning")
                return redirect(
                    url_for("pembayaran.daftar_verifikasi")
                )

            pembayaran.status = "diterima"
            iuran.status = "lunas"

            # Catat otomatis sebagai pemasukan kas
            transaksi = TransaksiKas(
                tanggal=date.today(),
                jenis="masuk",
                kategori=iuran.jenis.nama[:50],
                keterangan=(
                    f"Pembayaran {iuran.jenis.nama} - "
                    f"{iuran.warga.nama} - {iuran.periode}"
                )[:255],
                jumlah=pembayaran.jumlah,
                pembayaran_id=pembayaran.id,
                dibuat_oleh=current_user.id
            )

            db.session.add(transaksi)

        else:

            pembayaran.status = "ditolak"

            pembayaran.alasan_tolak = request.form.get(
                "alasan_tolak", ""
            ).strip() or "Bukti pembayaran tidak sesuai."

            # Tagihan tetap belum lunas
            iuran.status = "belum"

        pembayaran.tanggal_verifikasi = datetime.now()
        pembayaran.diverifikasi_oleh = current_user.id

        db.session.commit()

        if keputusan == "diterima":
            flash(
                "Pembayaran berhasil diterima dan pemasukan "
                "sudah dicatat ke kas RT.",
                "success"
            )
        else:
            flash(
                "Pembayaran ditolak. Warga dapat mengirim "
                "konfirmasi pembayaran kembali.",
                "warning"
            )

    except Exception:
        db.session.rollback()
        current_app.logger.exception("Gagal memverifikasi pembayaran")
        flash("Terjadi kesalahan saat verifikasi pembayaran.", "danger")

    return redirect(url_for("pembayaran.daftar_verifikasi"))


# ==================================================
# 7. ADMIN MELIHAT BUKTI PEMBAYARAN
# ==================================================

@bp.route("/admin/pembayaran/bukti/<int:id>")
@login_required
@role_required("admin")
def bukti_pembayaran(id):

    pembayaran = db.get_or_404(Pembayaran, id)

    if not pembayaran.bukti:
        abort(404)

    return send_from_directory(
        folder_upload(),
        pembayaran.bukti,
        as_attachment=False
    )

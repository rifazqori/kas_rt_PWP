import os
import uuid
from datetime import date, datetime

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)
from flask_login import current_user
from werkzeug.utils import secure_filename

from controllers.auth import role_required
from database import db
from models import Iuran, JenisIuran, Pembayaran, Pengaturan, TransaksiKas, Warga

bp = Blueprint("pembayaran", __name__)

UPLOAD_SUBFOLDER = os.path.join("uploads", "bukti_pembayaran")
ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "pdf"}
MAX_FILE_SIZE = 3 * 1024 * 1024  # 3 MB (selaras dengan MAX_CONTENT_LENGTH di config.py)

# Tanda awal isi file asli, supaya file berbahaya yang hanya diganti ekstensinya ditolak.
MAGIC_BYTES = {
    "jpg": (b"\xff\xd8\xff",),
    "jpeg": (b"\xff\xd8\xff",),
    "png": (b"\x89PNG\r\n\x1a\n",),
    "pdf": (b"%PDF-",),
}


# ==================================================
# FUNGSI BANTU
# ==================================================

def folder_upload():
    folder = os.path.join(current_app.root_path, UPLOAD_SUBFOLDER)
    os.makedirs(folder, exist_ok=True)
    return folder


def format_rupiah(nominal):
    return "Rp {:,}".format(nominal or 0).replace(",", ".")


@bp.app_template_filter("rupiah")
def _filter_rupiah(nominal):
    return format_rupiah(nominal)


@bp.app_context_processor
def _sediakan_helper_template():
    """Membuat `rupiah(...)` bisa dipanggil dari template mana pun."""
    return {"rupiah": format_rupiah}


def ekstensi_file(nama_file):
    if "." not in nama_file:
        return None
    ekstensi = nama_file.rsplit(".", 1)[1].lower()
    return ekstensi if ekstensi in ALLOWED_EXTENSIONS else None


def isi_file_sesuai(file, ekstensi):
    """Cek beberapa byte pertama file cocok dengan ekstensinya."""
    kepala = file.read(8)
    file.seek(0)
    return any(kepala.startswith(tanda) for tanda in MAGIC_BYTES[ekstensi])


def ukuran_file(file):
    file.seek(0, os.SEEK_END)
    ukuran = file.tell()
    file.seek(0)
    return ukuran


def validasi_bukti(file):
    """Kembalikan (ekstensi, pesan_error). Salah satunya selalu None."""
    if not file or file.filename == "":
        return None, "Silakan unggah bukti pembayaran."

    ekstensi = ekstensi_file(file.filename)
    if not ekstensi:
        return None, "Format file harus JPG, JPEG, PNG, atau PDF."

    if ukuran_file(file) > MAX_FILE_SIZE:
        return None, "Ukuran bukti maksimal 3 MB."

    if not isi_file_sesuai(file, ekstensi):
        return None, "Isi file tidak sesuai dengan formatnya."

    return ekstensi, None


# ==================================================
# 1. WARGA: LIHAT TAGIHAN SENDIRI
# ==================================================

@bp.route("/warga/iuran")
@role_required("warga")
def daftar_iuran():
    daftar = (
        Iuran.query.filter_by(warga_id=current_user.warga_id)
        .order_by(Iuran.id.desc())
        .all()
    )
    return render_template("pembayaran/tagihan_saya.html", daftar=daftar)


# ==================================================
# 2. WARGA: KONFIRMASI PEMBAYARAN
# ==================================================

@bp.route("/warga/iuran/<int:id>/bayar", methods=["GET", "POST"])
@role_required("warga")
def konfirmasi_bayar(id):
    iuran = Iuran.query.filter_by(id=id, warga_id=current_user.warga_id).first_or_404()

    if iuran.status == "lunas":
        flash("Tagihan ini sudah lunas.", "warning")
        return redirect(url_for("pembayaran.daftar_iuran"))

    if Pembayaran.query.filter_by(iuran_id=iuran.id, status="menunggu").first():
        flash("Pembayaran sedang menunggu verifikasi bendahara.", "warning")
        return redirect(url_for("pembayaran.daftar_iuran"))

    if request.method == "POST":
        metode = request.form.get("metode", "transfer")
        if metode not in ("transfer", "tunai"):
            flash("Metode pembayaran tidak valid.", "danger")
            return redirect(request.url)

        file = request.files.get("bukti")
        ekstensi, error = validasi_bukti(file)
        if error:
            flash(error, "danger")
            return redirect(request.url)

        nama_file = f"{uuid.uuid4().hex}.{ekstensi}"
        lokasi = os.path.join(folder_upload(), nama_file)

        try:
            file.save(lokasi)
            db.session.add(
                Pembayaran(
                    iuran_id=iuran.id,
                    jumlah=iuran.nominal,
                    metode=metode,
                    bukti=nama_file,
                    status="menunggu",
                )
            )
            db.session.commit()
        except Exception:
            db.session.rollback()
            if os.path.exists(lokasi):
                os.remove(lokasi)
            current_app.logger.exception("Gagal menyimpan konfirmasi pembayaran")
            flash("Terjadi kesalahan saat menyimpan pembayaran.", "danger")
            return redirect(request.url)

        flash("Konfirmasi pembayaran berhasil dikirim. Silakan tunggu verifikasi bendahara.", "success")
        return redirect(url_for("pembayaran.riwayat_pembayaran"))

    return render_template(
        "pembayaran/konfirmasi_bayar.html",
        iuran=iuran,
        pengaturan=Pengaturan.query.first(),
    )


# ==================================================
# 3. WARGA: RIWAYAT PEMBAYARAN
# ==================================================

@bp.route("/warga/pembayaran")
@role_required("warga")
def riwayat_pembayaran():
    riwayat = (
        Pembayaran.query.join(Iuran)
        .filter(Iuran.warga_id == current_user.warga_id)
        .order_by(Pembayaran.tanggal_kirim.desc())
        .all()
    )
    return render_template("pembayaran/riwayat.html", riwayat=riwayat)


# ==================================================
# 4. ADMIN: BUAT TAGIHAN
# ==================================================

@bp.route("/admin/iuran/tambah", methods=["GET", "POST"])
@role_required("admin")
def tambah_tagihan():
    warga = Warga.query.filter_by(status="aktif").order_by(Warga.nama).all()
    jenis_iuran = JenisIuran.query.filter_by(aktif=True).order_by(JenisIuran.nama).all()

    if request.method == "POST":
        warga_id = request.form.get("warga_id", type=int)
        jenis_id = request.form.get("jenis_iuran_id", type=int)
        periode = request.form.get("periode", "").strip()

        warga_data = db.session.get(Warga, warga_id) if warga_id else None
        jenis = db.session.get(JenisIuran, jenis_id) if jenis_id else None

        if not warga_data or warga_data.status != "aktif":
            error = "Warga tidak ditemukan atau tidak aktif."
        elif not jenis or not jenis.aktif:
            error = "Jenis iuran tidak ditemukan atau tidak aktif."
        elif not periode or len(periode) > 20:
            error = "Periode tagihan tidak valid (maksimal 20 karakter)."
        elif Iuran.query.filter_by(
            warga_id=warga_id, jenis_iuran_id=jenis_id, periode=periode
        ).first():
            error = "Tagihan untuk warga, jenis iuran, dan periode tersebut sudah ada."
        else:
            error = None

        if error:
            flash(error, "danger")
        else:
            try:
                db.session.add(
                    Iuran(
                        warga_id=warga_id,
                        jenis_iuran_id=jenis_id,
                        periode=periode,
                        nominal=jenis.nominal,
                        status="belum",
                    )
                )
                db.session.commit()
                flash("Tagihan berhasil dibuat.", "success")
                return redirect(url_for("pembayaran.tambah_tagihan"))
            except Exception:
                db.session.rollback()
                current_app.logger.exception("Gagal membuat tagihan")
                flash("Gagal menyimpan tagihan.", "danger")

    return render_template(
        "pembayaran/tambah_tagihan.html",
        warga=warga,
        jenis_iuran=jenis_iuran,
        form=request.form,
    )


# ==================================================
# 5. ADMIN: DAFTAR PEMBAYARAN MENUNGGU
# ==================================================

@bp.route("/admin/pembayaran")
@role_required("admin")
def daftar_verifikasi():
    daftar = (
        Pembayaran.query.filter_by(status="menunggu")
        .order_by(Pembayaran.tanggal_kirim.asc())
        .all()
    )
    return render_template("pembayaran/verifikasi.html", daftar=daftar)


# ==================================================
# 6. ADMIN: VERIFIKASI PEMBAYARAN
# ==================================================

@bp.route("/admin/pembayaran/<int:id>/verifikasi", methods=["POST"])
@role_required("admin")
def verifikasi_pembayaran(id):
    pembayaran = db.get_or_404(Pembayaran, id)
    kembali = redirect(url_for("pembayaran.daftar_verifikasi"))

    if pembayaran.status != "menunggu":
        flash("Pembayaran ini sudah diverifikasi.", "warning")
        return kembali

    keputusan = request.form.get("keputusan")
    if keputusan not in ("diterima", "ditolak"):
        flash("Keputusan verifikasi tidak valid.", "danger")
        return kembali

    iuran = pembayaran.iuran

    try:
        if keputusan == "diterima":
            if iuran.status == "lunas":
                flash("Tagihan sudah lunas.", "warning")
                return kembali

            pembayaran.status = "diterima"
            iuran.status = "lunas"

            # Otomatis tercatat sebagai pemasukan di buku kas
            db.session.add(
                TransaksiKas(
                    tanggal=date.today(),
                    jenis="masuk",
                    kategori=iuran.jenis.nama[:50],
                    keterangan=(
                        f"Pembayaran {iuran.jenis.nama} - {iuran.warga.nama} - {iuran.periode}"
                    )[:255],
                    jumlah=pembayaran.jumlah,
                    pembayaran_id=pembayaran.id,
                    dibuat_oleh=current_user.id,
                )
            )
        else:
            pembayaran.status = "ditolak"
            pembayaran.alasan_tolak = (
                request.form.get("alasan_tolak", "").strip() or "Bukti pembayaran tidak sesuai."
            )
            iuran.status = "belum"

        pembayaran.tanggal_verifikasi = datetime.now()
        pembayaran.diverifikasi_oleh = current_user.id
        db.session.commit()

        if keputusan == "diterima":
            flash("Pembayaran diterima dan pemasukan sudah dicatat ke kas RT.", "success")
        else:
            flash("Pembayaran ditolak. Warga dapat mengirim konfirmasi ulang.", "warning")

    except Exception:
        db.session.rollback()
        current_app.logger.exception("Gagal memverifikasi pembayaran")
        flash("Terjadi kesalahan saat verifikasi pembayaran.", "danger")

    return kembali


# ==================================================
# 7. LIHAT BUKTI PEMBAYARAN (admin: semua, warga: miliknya sendiri)
# ==================================================

@bp.route("/admin/pembayaran/bukti/<int:id>")
@role_required("admin", "warga")
def bukti_pembayaran(id):
    pembayaran = db.get_or_404(Pembayaran, id)
    if current_user.role == "warga" and pembayaran.iuran.warga_id != current_user.warga_id:
        abort(404)
    if not pembayaran.bukti:
        abort(404)
    return send_from_directory(folder_upload(), pembayaran.bukti, as_attachment=False)

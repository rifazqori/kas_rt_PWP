"""Tagihan iuran, konfirmasi bayar oleh warga, dan verifikasi oleh admin/bendahara."""
import os
import secrets

from flask import (
    Blueprint, abort, current_app, flash, redirect, render_template,
    request, send_from_directory, url_for,
)
from flask_login import current_user, login_required
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from controllers.auth import role_required
from controllers.keuangan import KATEGORI_TRANSAKSI
from database import db
from models import Iuran, JenisIuran, Pembayaran, Pengaturan, TransaksiKas, Warga
from utils import ke_int, nama_periode, parse_periode, periode_sekarang, sekarang

bp = Blueprint("pembayaran", __name__)

PER_HALAMAN = 20

# Jenis file bukti yang diterima: ekstensi -> awalan byte file (cegah file palsu)
TANDA_FILE = {
    "png": (b"\x89PNG",),
    "jpg": (b"\xff\xd8\xff",),
    "jpeg": (b"\xff\xd8\xff",),
    "pdf": (b"%PDF",),
}


def _simpan_bukti(berkas):
    """Simpan file bukti. Return (nama_file, pesan_error)."""
    if berkas is None or not berkas.filename:
        return None, None
    ekstensi = berkas.filename.rsplit(".", 1)[-1].lower() if "." in berkas.filename else ""
    if ekstensi not in TANDA_FILE:
        return None, "Bukti harus berupa file JPG, PNG, atau PDF."
    awal = berkas.stream.read(8)
    berkas.stream.seek(0)
    if not any(awal.startswith(t) for t in TANDA_FILE[ekstensi]):
        return None, "Isi file tidak sesuai dengan jenis filenya."
    nama = f"{secrets.token_hex(16)}.{ekstensi}"
    folder = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(folder, exist_ok=True)
    berkas.save(os.path.join(folder, nama))
    return nama, None


def _hapus_bukti(nama):
    if nama:
        try:
            os.remove(os.path.join(current_app.config["UPLOAD_FOLDER"], nama))
        except OSError:
            pass


def _kategori_kas(jenis):
    """Samakan nama jenis iuran dengan kategori di buku kas."""
    if jenis.nama == "Kas RT":
        return "Iuran Kas RT"
    return jenis.nama if jenis.nama in KATEGORI_TRANSAKSI else "Lainnya"


def _catat_lunas(pembayaran, admin_id):
    """Terima pembayaran: iuran jadi lunas + otomatis masuk buku kas (terkunci)."""
    iuran = pembayaran.iuran
    pembayaran.status = "diterima"
    pembayaran.alasan_tolak = None
    pembayaran.tanggal_verifikasi = sekarang()
    pembayaran.diverifikasi_oleh = admin_id
    iuran.status = "lunas"
    db.session.add(TransaksiKas(
        tanggal=sekarang().date(),
        jenis="masuk",
        kategori=_kategori_kas(iuran.jenis),
        keterangan=(f"Iuran {iuran.jenis.nama} {nama_periode(iuran.periode)} - "
                    f"{iuran.warga.nama} (No. {iuran.warga.no_rumah})")[:255],
        jumlah=pembayaran.jumlah,
        pembayaran=pembayaran,
        dibuat_oleh=admin_id,
    ))


def _pembayaran_terkunci(id):
    """Ambil pembayaran dengan kunci baris, supaya tidak diverifikasi dua kali bersamaan."""
    p = db.session.execute(
        select(Pembayaran).where(Pembayaran.id == id).with_for_update()
    ).scalar_one_or_none()
    if p is None:
        abort(404)
    return p


# ================================================================ ADMIN
@bp.route("/admin/tagihan")
@role_required("admin")
def tagihan_list():
    q = request.args.get("q", "").strip()
    periode = request.args.get("periode", "").strip()
    status = request.args.get("status", "")
    jenis_id = request.args.get("jenis", type=int)

    query = Iuran.query.join(Warga).join(JenisIuran)
    if q:
        query = query.filter(Warga.nama.ilike(f"%{q}%"))
    if periode:
        query = query.filter(Iuran.periode == periode)
    if status in ("belum", "menunggu", "lunas"):
        query = query.filter(Iuran.status == status)
    if jenis_id:
        query = query.filter(Iuran.jenis_iuran_id == jenis_id)

    halaman = query.order_by(Iuran.periode.desc(), Warga.nama, JenisIuran.nama).paginate(
        page=request.args.get("page", 1, type=int), per_page=PER_HALAMAN, error_out=False
    )
    return render_template(
        "pembayaran/tagihan_list.html", halaman=halaman, q=q, periode=periode,
        status=status, jenis_id=jenis_id,
        daftar_jenis=JenisIuran.query.order_by(JenisIuran.nama).all(),
    )


@bp.route("/admin/tagihan/buat")
@role_required("admin")
def tagihan_buat():
    return render_template(
        "pembayaran/tagihan_buat.html",
        periode_default=periode_sekarang(),
        jenis_bulanan=JenisIuran.query.filter_by(periode="bulanan", wajib=True, aktif=True).all(),
        jenis_insidental=JenisIuran.query.filter_by(aktif=True).order_by(JenisIuran.nama).all(),
        daftar_warga=Warga.query.filter_by(status="aktif").order_by(Warga.nama).all(),
    )


def _buat_tagihan(warga_list, jenis_list, periode, nominal_khusus=None):
    """Buat tagihan yang belum ada. Return jumlah tagihan baru."""
    sudah = {
        (w, j) for w, j in db.session.query(Iuran.warga_id, Iuran.jenis_iuran_id)
        .filter(Iuran.periode == periode)
    }
    baru = 0
    for w in warga_list:
        for j in jenis_list:
            if (w.id, j.id) in sudah:
                continue
            db.session.add(Iuran(warga_id=w.id, jenis_iuran_id=j.id, periode=periode,
                                 nominal=nominal_khusus or j.nominal, status="belum"))
            baru += 1
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return 0
    return baru


@bp.route("/admin/tagihan/generate-bulanan", methods=["POST"])
@role_required("admin")
def tagihan_generate_bulanan():
    periode = request.form.get("periode", "").strip()
    if not parse_periode(periode):
        flash("Periode tidak valid. Pilih bulan dan tahun yang benar.", "danger")
        return redirect(url_for("pembayaran.tagihan_buat"))
    jenis = JenisIuran.query.filter_by(periode="bulanan", wajib=True, aktif=True).all()
    warga = Warga.query.filter_by(status="aktif").all()
    baru = _buat_tagihan(warga, jenis, periode)
    if baru:
        flash(f"{baru} tagihan periode {nama_periode(periode)} berhasil dibuat.", "success")
    else:
        flash(f"Tidak ada tagihan baru: periode {nama_periode(periode)} sudah lengkap.", "info")
    return redirect(url_for("pembayaran.tagihan_list", periode=periode))


@bp.route("/admin/tagihan/tambah-insidental", methods=["POST"])
@role_required("admin")
def tagihan_tambah_insidental():
    jenis = db.session.get(JenisIuran, request.form.get("jenis_id", type=int) or 0)
    periode = request.form.get("periode", "").strip()
    nominal = ke_int(request.form.get("nominal") or (jenis.nominal if jenis else ""))
    warga_id = request.form.get("warga_id", "semua")

    if jenis is None or not jenis.aktif:
        flash("Pilih jenis iuran yang aktif.", "danger")
    elif not periode or len(periode) > 20:
        flash("Periode / keterangan wajib diisi (maksimal 20 karakter).", "danger")
    elif nominal is None or nominal <= 0 or nominal > 100_000_000:
        flash("Nominal harus berupa angka lebih dari 0.", "danger")
    else:
        if warga_id == "semua":
            warga = Warga.query.filter_by(status="aktif").all()
        else:
            w = db.session.get(Warga, ke_int(warga_id) or 0)
            warga = [w] if w else []
        if not warga:
            flash("Warga tidak ditemukan.", "danger")
        else:
            baru = _buat_tagihan(warga, [jenis], periode, nominal)
            flash(f"{baru} tagihan {jenis.nama} berhasil dibuat." if baru
                  else "Tidak ada tagihan baru (sudah ada untuk periode tersebut).",
                  "success" if baru else "info")
            return redirect(url_for("pembayaran.tagihan_list", periode=periode))
    return redirect(url_for("pembayaran.tagihan_buat"))


@bp.route("/admin/tagihan/<int:id>/nominal", methods=["POST"])
@role_required("admin")
def tagihan_ubah_nominal(id):
    iuran = db.get_or_404(Iuran, id)
    nominal = ke_int(request.form.get("nominal"))
    if iuran.status != "belum" or iuran.pembayaran:
        flash("Nominal hanya bisa diubah untuk tagihan yang belum ada pembayaran.", "warning")
    elif nominal is None or nominal <= 0 or nominal > 100_000_000:
        flash("Nominal harus berupa angka lebih dari 0.", "danger")
    else:
        iuran.nominal = nominal
        db.session.commit()
        flash("Nominal tagihan diperbarui.", "success")
    return redirect(request.referrer or url_for("pembayaran.tagihan_list"))


@bp.route("/admin/tagihan/<int:id>/hapus", methods=["POST"])
@role_required("admin")
def tagihan_hapus(id):
    iuran = db.get_or_404(Iuran, id)
    if iuran.pembayaran:
        flash("Tagihan yang sudah punya pembayaran tidak bisa dihapus.", "warning")
    else:
        db.session.delete(iuran)
        db.session.commit()
        flash("Tagihan dihapus.", "success")
    return redirect(request.referrer or url_for("pembayaran.tagihan_list"))


@bp.route("/admin/tagihan/<int:id>/lunas-tunai", methods=["POST"])
@role_required("admin")
def tagihan_lunas_tunai(id):
    """Warga bayar tunai langsung ke bendahara: admin langsung mencatat lunas."""
    iuran = db.session.execute(
        select(Iuran).where(Iuran.id == id).with_for_update()
    ).scalar_one_or_none()
    if iuran is None:
        abort(404)
    if iuran.status == "lunas":
        flash("Tagihan ini sudah lunas.", "info")
    elif iuran.status == "menunggu":
        flash("Warga sudah mengirim konfirmasi. Silakan verifikasi di menu Verifikasi Bayar.", "warning")
        return redirect(url_for("pembayaran.verifikasi"))
    else:
        p = Pembayaran(iuran=iuran, jumlah=iuran.nominal, metode="tunai",
                       status="menunggu", tanggal_kirim=sekarang())
        db.session.add(p)
        db.session.flush()
        _catat_lunas(p, current_user.id)
        db.session.commit()
        flash("Pembayaran tunai dicatat dan masuk ke buku kas.", "success")
    return redirect(request.referrer or url_for("pembayaran.tagihan_list"))


@bp.route("/admin/verifikasi")
@role_required("admin")
def verifikasi():
    antrean = (Pembayaran.query.filter_by(status="menunggu")
               .order_by(Pembayaran.tanggal_kirim).all())
    terbaru = (Pembayaran.query.filter(Pembayaran.status != "menunggu")
               .order_by(Pembayaran.tanggal_verifikasi.desc()).limit(10).all())
    return render_template("pembayaran/verifikasi.html", antrean=antrean, terbaru=terbaru)


@bp.route("/admin/verifikasi/<int:id>/terima", methods=["POST"])
@role_required("admin")
def verifikasi_terima(id):
    p = _pembayaran_terkunci(id)
    if p.status != "menunggu":
        flash("Pembayaran ini sudah diproses sebelumnya.", "warning")
    else:
        _catat_lunas(p, current_user.id)
        db.session.commit()
        flash("Pembayaran diterima dan dicatat ke buku kas.", "success")
    return redirect(url_for("pembayaran.verifikasi"))


@bp.route("/admin/verifikasi/<int:id>/tolak", methods=["POST"])
@role_required("admin")
def verifikasi_tolak(id):
    alasan = request.form.get("alasan", "").strip()
    p = _pembayaran_terkunci(id)
    if p.status != "menunggu":
        flash("Pembayaran ini sudah diproses sebelumnya.", "warning")
    elif not alasan:
        flash("Alasan penolakan wajib diisi supaya warga tahu apa yang harus diperbaiki.", "danger")
    else:
        p.status = "ditolak"
        p.alasan_tolak = alasan[:500]
        p.tanggal_verifikasi = sekarang()
        p.diverifikasi_oleh = current_user.id
        p.iuran.status = "belum"
        db.session.commit()
        flash("Pembayaran ditolak. Warga bisa mengirim ulang.", "success")
    return redirect(url_for("pembayaran.verifikasi"))


# ================================================================ WARGA
def _warga_saya():
    if not current_user.warga_id:
        abort(403)
    return current_user.warga


@bp.route("/warga/iuran")
@role_required("warga")
def iuran_saya():
    warga = _warga_saya()
    status = request.args.get("status", "")
    query = Iuran.query.filter_by(warga_id=warga.id)
    if status in ("belum", "menunggu", "lunas"):
        query = query.filter_by(status=status)
    halaman = query.join(JenisIuran).order_by(Iuran.periode.desc(), JenisIuran.nama).paginate(
        page=request.args.get("page", 1, type=int), per_page=PER_HALAMAN, error_out=False
    )
    return render_template("pembayaran/iuran_saya.html", halaman=halaman, status=status)


@bp.route("/warga/iuran/<int:id>/bayar", methods=["GET", "POST"])
@role_required("warga")
def bayar(id):
    warga = _warga_saya()
    iuran = db.get_or_404(Iuran, id)
    if iuran.warga_id != warga.id:
        abort(403)
    if iuran.status != "belum":
        flash("Tagihan ini tidak perlu dibayar lagi (sudah lunas atau sedang diverifikasi).", "info")
        return redirect(url_for("pembayaran.iuran_saya"))

    pengaturan = Pengaturan.query.first()

    if request.method == "POST":
        metode = request.form.get("metode", "")
        if metode not in ("transfer", "tunai"):
            flash("Pilih metode pembayaran.", "danger")
            return redirect(url_for("pembayaran.bayar", id=id))

        nama_file, error = _simpan_bukti(request.files.get("bukti"))
        if not error and metode == "transfer" and not nama_file:
            error = "Untuk transfer, bukti pembayaran wajib diunggah."
        if error:
            flash(error, "danger")
            return redirect(url_for("pembayaran.bayar", id=id))

        # kunci baris tagihan supaya klik ganda tidak membuat dua pembayaran
        terkunci = db.session.execute(
            select(Iuran).where(Iuran.id == id).with_for_update()
        ).scalar_one()
        if terkunci.status != "belum":
            _hapus_bukti(nama_file)
            db.session.rollback()
            flash("Tagihan ini sudah dikirim sebelumnya.", "info")
            return redirect(url_for("pembayaran.iuran_saya"))

        db.session.add(Pembayaran(
            iuran=terkunci, jumlah=terkunci.nominal, metode=metode, bukti=nama_file,
            status="menunggu", tanggal_kirim=sekarang(),
        ))
        terkunci.status = "menunggu"
        db.session.commit()
        flash("Konfirmasi pembayaran terkirim. Tunggu verifikasi bendahara.", "success")
        return redirect(url_for("pembayaran.riwayat"))

    return render_template("pembayaran/bayar.html", iuran=iuran, pengaturan=pengaturan)


@bp.route("/warga/riwayat")
@role_required("warga")
def riwayat():
    warga = _warga_saya()
    halaman = (Pembayaran.query.join(Iuran).filter(Iuran.warga_id == warga.id)
               .order_by(Pembayaran.tanggal_kirim.desc())
               .paginate(page=request.args.get("page", 1, type=int),
                         per_page=PER_HALAMAN, error_out=False))
    return render_template("pembayaran/riwayat.html", halaman=halaman)


# ============================================================ BUKTI BAYAR
@bp.route("/bukti/<int:id>")
@login_required
def bukti(id):
    """Bukti hanya boleh dilihat admin dan warga pemilik pembayaran."""
    p = db.get_or_404(Pembayaran, id)
    if current_user.role != "admin" and p.iuran.warga_id != current_user.warga_id:
        abort(403)
    if not p.bukti:
        abort(404)
    respons = send_from_directory(current_app.config["UPLOAD_FOLDER"], p.bukti)
    respons.headers["X-Content-Type-Options"] = "nosniff"
    respons.headers["Cache-Control"] = "private, no-store"
    return respons

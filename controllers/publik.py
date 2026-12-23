from datetime import date

from flask import Blueprint, render_template, request
from flask_login import current_user, login_required
from sqlalchemy import func

from controllers.auth import role_required
from controllers.keuangan import hitung_saldo
from database import db
from models import Iuran, JenisIuran, Pembayaran, Pengaturan, TransaksiKas, Warga
from utils import (
    BULAN_SINGKAT, geser_bulan, inisial, nama_periode, parse_periode, periode_sekarang,
    sekarang, tanggal_pendek,
)

publik_bp = Blueprint("publik", __name__)


def _get_info_rt(periode):
    """Profil RT dari tabel pengaturan + periode yang sedang ditampilkan."""
    pengaturan = Pengaturan.query.first()
    waktu = sekarang()
    return {
        "nama_rt": pengaturan.nama_rt if pengaturan else "RT 01",
        "periode": nama_periode(periode),
        "tahun": waktu.year,
        "terakhir_update": tanggal_pendek(waktu) + waktu.strftime(", %H:%M WIB"),
    }


def _rentang(periode):
    """Batas tanggal [awal, akhir) satu bulan, mis. '2026-12'."""
    tahun, bulan = parse_periode(periode)
    t2, b2 = geser_bulan(tahun, bulan, 1)
    return date(tahun, bulan, 1), date(t2, b2, 1)


def _total_kas(jenis, awal, akhir):
    return db.session.query(func.coalesce(func.sum(TransaksiKas.jumlah), 0)).filter(
        TransaksiKas.jenis == jenis, TransaksiKas.tanggal >= awal, TransaksiKas.tanggal < akhir
    ).scalar()


def _persen(bagian, total):
    return int(bagian * 100 // total) if total else 0


def _get_ringkasan_iuran(periode):
    """Realisasi per jenis iuran pada satu periode (terkumpul = tagihan berstatus lunas)."""
    baris = (
        db.session.query(
            JenisIuran.nama,
            func.coalesce(func.sum(Iuran.nominal), 0),
            func.coalesce(func.sum(db.case((Iuran.status == "lunas", Iuran.nominal), else_=0)), 0),
        )
        .join(Iuran, Iuran.jenis_iuran_id == JenisIuran.id)
        .filter(Iuran.periode == periode)
        .group_by(JenisIuran.nama)
        .order_by(JenisIuran.nama)
        .all()
    )
    return [
        {"nama": nama, "target": int(target), "terkumpul": int(terkumpul),
         "persen": _persen(terkumpul, target)}
        for nama, target, terkumpul in baris
    ]


def _partisipasi(periode):
    """Jumlah KK aktif yang semua iurannya pada periode ini sudah lunas."""
    total_warga = Warga.query.filter_by(status="aktif").count()
    belum_lunas = (
        db.session.query(Iuran.warga_id).filter(Iuran.periode == periode, Iuran.status != "lunas")
    )
    lunas = (
        db.session.query(func.count(func.distinct(Iuran.warga_id)))
        .join(Warga, Warga.id == Iuran.warga_id)
        .filter(Iuran.periode == periode, Warga.status == "aktif",
                Iuran.warga_id.notin_(belum_lunas))
        .scalar()
    )
    return lunas, total_warga


def _item_transaksi(t):
    return {
        "tanggal": tanggal_pendek(t.tanggal),
        "keterangan": t.keterangan or "-",
        "kategori": t.kategori or "-",
        "jenis": "pemasukan" if t.jenis == "masuk" else "pengeluaran",
        "nominal": t.jumlah,
    }


def _transaksi_terbaru(batas, awal=None, akhir=None):
    query = TransaksiKas.query
    if awal:
        query = query.filter(TransaksiKas.tanggal >= awal, TransaksiKas.tanggal < akhir)
    rows = query.order_by(TransaksiKas.tanggal.desc(), TransaksiKas.id.desc()).limit(batas).all()
    return [_item_transaksi(t) for t in rows]


def _arus_kas(periode, jumlah_bulan=6):
    """Pemasukan/pengeluaran per bulan, berakhir di `periode`. Tinggi batang dalam persen."""
    tahun, bulan = parse_periode(periode)
    data = []
    for selisih in range(-(jumlah_bulan - 1), 1):
        t, b = geser_bulan(tahun, bulan, selisih)
        awal, akhir = _rentang(f"{t}-{b:02d}")
        data.append({
            "bulan": BULAN_SINGKAT[b - 1],
            "masuk": int(_total_kas("masuk", awal, akhir)),
            "keluar": int(_total_kas("keluar", awal, akhir)),
        })
    tertinggi = max([d["masuk"] for d in data] + [d["keluar"] for d in data] + [1])
    for d in data:
        d["tinggi_masuk"] = max(2, d["masuk"] * 100 // tertinggi) if d["masuk"] else 0
        d["tinggi_keluar"] = max(2, d["keluar"] * 100 // tertinggi) if d["keluar"] else 0
    return data


def _periode_dipilih():
    pilihan = request.args.get("bulan", "")
    return pilihan if parse_periode(pilihan) else periode_sekarang()


def _daftar_bulan(periode, jumlah=12):
    tahun, bulan = parse_periode(periode)
    hasil = []
    for selisih in range(0, -jumlah, -1):
        t, b = geser_bulan(tahun, bulan, selisih)
        kode = f"{t}-{b:02d}"
        hasil.append((kode, nama_periode(kode)))
    return hasil


@publik_bp.route("/")
@publik_bp.route("/publik")
def dashboard_publik():
    periode = _periode_dipilih()
    awal, akhir = _rentang(periode)
    lunas, total_warga = _partisipasi(periode)

    ringkasan = {
        "saldo": hitung_saldo()["saldo"],
        "total_pemasukan": int(_total_kas("masuk", awal, akhir)),
        "total_pengeluaran": int(_total_kas("keluar", awal, akhir)),
        "warga_lunas": lunas,
        "total_warga": total_warga,
        "persen_lunas": _persen(lunas, total_warga),
    }
    return render_template(
        "publik/dashboard_publik.html",
        info_rt=_get_info_rt(periode),
        ringkasan=ringkasan,
        arus_kas_bulanan=_arus_kas(periode),
        ringkasan_iuran=_get_ringkasan_iuran(periode),
        transaksi_terbaru=_transaksi_terbaru(50, awal, akhir),
        periode=periode,
        daftar_bulan=_daftar_bulan(periode_sekarang()),
    )


@publik_bp.route("/dashboard/warga")
@login_required
@role_required("warga")
def dashboard_warga():
    periode = periode_sekarang()
    saya = current_user.warga

    ringkasan = {"total_belum_lunas": 0, "jumlah_belum_lunas": 0,
                 "menunggu_verifikasi": 0, "total_sudah_bayar": 0}
    tagihan_aktif, riwayat_pembayaran = [], []

    if saya:
        belum = Iuran.query.filter_by(warga_id=saya.id, status="belum")
        ringkasan["jumlah_belum_lunas"] = belum.count()
        ringkasan["total_belum_lunas"] = int(
            belum.with_entities(func.coalesce(func.sum(Iuran.nominal), 0)).scalar()
        )
        ringkasan["menunggu_verifikasi"] = Iuran.query.filter_by(
            warga_id=saya.id, status="menunggu").count()
        ringkasan["total_sudah_bayar"] = int(
            db.session.query(func.coalesce(func.sum(Pembayaran.jumlah), 0))
            .join(Iuran).filter(Iuran.warga_id == saya.id, Pembayaran.status == "diterima",
                                func.extract("year", Pembayaran.tanggal_verifikasi) == sekarang().year)
            .scalar()
        )

        # tagihan periode berjalan + semua yang belum lunas dari bulan lalu
        tagihan = (
            Iuran.query.join(JenisIuran)
            .filter(Iuran.warga_id == saya.id,
                    db.or_(Iuran.periode == periode, Iuran.status != "lunas"))
            .order_by(Iuran.periode.desc(), JenisIuran.nama).all()
        )
        tagihan_aktif = [
            {"id": i.id, "jenis": i.jenis.nama, "keterangan": nama_periode(i.periode),
             "nominal": i.nominal, "status": "belum_lunas" if i.status == "belum" else i.status}
            for i in tagihan
        ]

        riwayat = (Pembayaran.query.join(Iuran).filter(Iuran.warga_id == saya.id)
                   .order_by(Pembayaran.tanggal_kirim.desc()).limit(5).all())
        riwayat_pembayaran = [_item_riwayat(p) for p in riwayat]

    pengaturan = Pengaturan.query.first()
    rekening = {
        "bank": pengaturan.nama_bank if pengaturan and pengaturan.nama_bank else "-",
        "nomor": pengaturan.no_rekening if pengaturan and pengaturan.no_rekening else "-",
        "atas_nama": pengaturan.nama_bendahara if pengaturan and pengaturan.nama_bendahara else "-",
        "catatan": pengaturan.catatan_pembayaran if pengaturan else "",
    }
    warga = {
        "nama": current_user.nama_tampil,
        "inisial": inisial(current_user.nama_tampil),
        "alamat": f"No. {saya.no_rumah}" if saya else "-",
    }
    return render_template(
        "publik/dashboard_warga.html",
        info_rt=_get_info_rt(periode), warga=warga, ringkasan=ringkasan,
        tagihan_aktif=tagihan_aktif, rekening=rekening,
        riwayat_pembayaran=riwayat_pembayaran,
    )


def _item_riwayat(p):
    if p.status == "ditolak":
        catatan = p.alasan_tolak or "Ditolak bendahara"
    elif p.status == "diterima":
        catatan = "Terverifikasi oleh bendahara"
    else:
        catatan = "Menunggu verifikasi bendahara"
    return {
        "id": p.id,
        "tanggal": tanggal_pendek(p.tanggal_kirim),
        "periode": nama_periode(p.iuran.periode),
        "jenis": p.iuran.jenis.nama,
        "metode": p.metode.capitalize(),
        "nominal": p.jumlah,
        "status": p.status,
        "catatan": catatan,
        "ada_bukti": bool(p.bukti),
    }


@publik_bp.route("/dashboard/admin")
@login_required
@role_required("admin")
def dashboard_admin():
    periode = periode_sekarang()
    awal, akhir = _rentang(periode)
    lunas, total_warga = _partisipasi(periode)

    belum = Iuran.query.filter_by(status="belum")
    nama_admin = current_user.nama_tampil
    pengaturan = Pengaturan.query.first()

    ringkasan = {
        "saldo": hitung_saldo()["saldo"],
        "pemasukan_bulan_ini": int(_total_kas("masuk", awal, akhir)),
        "pengeluaran_bulan_ini": int(_total_kas("keluar", awal, akhir)),
        "menunggu_verifikasi": Pembayaran.query.filter_by(status="menunggu").count(),
        "total_tunggakan": int(belum.with_entities(func.coalesce(func.sum(Iuran.nominal), 0)).scalar()),
        "jumlah_warga_menunggak": belum.with_entities(func.count(func.distinct(Iuran.warga_id))).scalar(),
        "total_warga": total_warga,
        "warga_lunas": lunas,
    }

    antrean = (Pembayaran.query.filter_by(status="menunggu")
               .order_by(Pembayaran.tanggal_kirim).limit(8).all())
    antrean_verifikasi = [
        {"id": p.id, "nama_warga": p.iuran.warga.nama, "alamat": f"No. {p.iuran.warga.no_rumah}",
         "jenis_iuran": f"{p.iuran.jenis.nama} ({nama_periode(p.iuran.periode)})",
         "tanggal": tanggal_pendek(p.tanggal_kirim), "nominal": p.jumlah, "metode": p.metode}
        for p in antrean
    ]

    # tunggakan dikelompokkan per warga
    rows = (
        db.session.query(Warga, func.sum(Iuran.nominal), func.count(Iuran.id), func.min(Iuran.periode),
                         func.max(Iuran.periode))
        .join(Iuran, Iuran.warga_id == Warga.id).filter(Iuran.status == "belum")
        .group_by(Warga.id).order_by(func.sum(Iuran.nominal).desc()).limit(8).all()
    )
    daftar_tunggakan = []
    for w, total, jumlah, p_awal, p_akhir in rows:
        bulan = nama_periode(p_awal) if p_awal == p_akhir else f"{nama_periode(p_awal)} - {nama_periode(p_akhir)}"
        daftar_tunggakan.append({"nama": w.nama, "alamat": f"No. {w.no_rumah}",
                                 "bulan": bulan, "nominal": int(total)})

    admin = {
        "nama": nama_admin,
        "inisial": inisial(nama_admin),
        "jabatan": f"Bendahara {pengaturan.nama_rt}" if pengaturan else "Bendahara",
    }
    return render_template(
        "publik/dashboard_admin.html",
        info_rt=_get_info_rt(periode), admin=admin, ringkasan=ringkasan,
        antrean_verifikasi=antrean_verifikasi,
        ringkasan_iuran=_get_ringkasan_iuran(periode),
        daftar_tunggakan=daftar_tunggakan,
        transaksi_terbaru=_transaksi_terbaru(5),
    )

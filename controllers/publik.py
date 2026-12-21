from datetime import date, datetime

from flask import Blueprint, render_template
from flask_login import current_user, login_required
from sqlalchemy import func, case

from controllers.auth import role_required
from database import db
from models import (
    TransaksiKas,
    Pengaturan,
    Iuran,
    Pembayaran,
    Warga,
)

publik_bp = Blueprint("publik", __name__)


NAMA_BULAN = [
    "Januari", "Februari", "Maret", "April",
    "Mei", "Juni", "Juli", "Agustus",
    "September", "Oktober", "November", "Desember"
]


def _get_info_rt():
    data = Pengaturan.query.first()
    sekarang = datetime.now()

    return {
        "nama_rt": data.nama_rt if data else "RT",
        "wilayah": "",
        "periode": f"{NAMA_BULAN[sekarang.month - 1]} {sekarang.year}",
        "tahun": sekarang.year,
        "terakhir_update": sekarang.strftime("%d %b %Y, %H:%M WIB"),
    }


def _get_ringkasan_kas():
    total_masuk = (
        db.session.query(
            func.coalesce(func.sum(TransaksiKas.jumlah), 0)
        )
        .filter_by(jenis="masuk")
        .scalar()
    )

    total_keluar = (
        db.session.query(
            func.coalesce(func.sum(TransaksiKas.jumlah), 0)
        )
        .filter_by(jenis="keluar")
        .scalar()
    )

    saldo = total_masuk - total_keluar

    sekarang = date.today()

    masuk_bulan = (
        db.session.query(
            func.coalesce(func.sum(TransaksiKas.jumlah), 0)
        )
        .filter(
            TransaksiKas.jenis == "masuk",
            func.extract("month", TransaksiKas.tanggal) == sekarang.month,
            func.extract("year", TransaksiKas.tanggal) == sekarang.year,
        )
        .scalar()
    )

    keluar_bulan = (
        db.session.query(
            func.coalesce(func.sum(TransaksiKas.jumlah), 0)
        )
        .filter(
            TransaksiKas.jenis == "keluar",
            func.extract("month", TransaksiKas.tanggal) == sekarang.month,
            func.extract("year", TransaksiKas.tanggal) == sekarang.year,
        )
        .scalar()
    )

    total_warga = Warga.query.filter_by(status="aktif").count()

    periode = f"{NAMA_BULAN[sekarang.month - 1]} {sekarang.year}"

    warga_lunas_subquery = (
        db.session.query(Iuran.warga_id)
        .filter(Iuran.periode == periode)
        .group_by(Iuran.warga_id)
        .having(
            func.sum(
                case(
                    (Iuran.status != "lunas", 1),
                    else_=0
                )
            ) == 0
        )
        .subquery()
    )

    warga_lunas = (
        db.session.query(func.count())
        .select_from(warga_lunas_subquery)
        .scalar()
    ) or 0

    persen_lunas = (
        round(warga_lunas / total_warga * 100)
        if total_warga else 0
    )

    return {
        "saldo": saldo,
        "total_pemasukan": masuk_bulan,
        "total_pengeluaran": keluar_bulan,
        "warga_lunas": warga_lunas,
        "total_warga": total_warga,
        "persen_lunas": persen_lunas,
    }


def _get_arus_kas_bulanan():
    sekarang = date.today()
    hasil = []

    for mundur in range(5, -1, -1):
        bulan = sekarang.month - mundur
        tahun = sekarang.year

        while bulan <= 0:
            bulan += 12
            tahun -= 1

        masuk = (
            db.session.query(
                func.coalesce(func.sum(TransaksiKas.jumlah), 0)
            )
            .filter(
                TransaksiKas.jenis == "masuk",
                func.extract("month", TransaksiKas.tanggal) == bulan,
                func.extract("year", TransaksiKas.tanggal) == tahun,
            )
            .scalar()
        )

        keluar = (
            db.session.query(
                func.coalesce(func.sum(TransaksiKas.jumlah), 0)
            )
            .filter(
                TransaksiKas.jenis == "keluar",
                func.extract("month", TransaksiKas.tanggal) == bulan,
                func.extract("year", TransaksiKas.tanggal) == tahun,
            )
            .scalar()
        )

        hasil.append({
            "bulan": NAMA_BULAN[bulan - 1][:3],
            "masuk": masuk,
            "keluar": keluar,
            "tinggi_masuk": 0,
            "tinggi_keluar": 0,
        })

    nilai_tertinggi = max(
        [item["masuk"] for item in hasil]
        + [item["keluar"] for item in hasil]
        + [1]
    )

    for item in hasil:
        item["tinggi_masuk"] = round(
            item["masuk"] / nilai_tertinggi * 100
        )
        item["tinggi_keluar"] = round(
            item["keluar"] / nilai_tertinggi * 100
        )

    return hasil


def _get_ringkasan_iuran():
    sekarang = date.today()
    periode = f"{NAMA_BULAN[sekarang.month - 1]} {sekarang.year}"

    daftar = (
        db.session.query(
            Iuran.jenis_iuran_id,
            func.sum(Iuran.nominal).label("target"),
            func.sum(
                case(
                    (Iuran.status == "lunas", Iuran.nominal),
                    else_=0
                )
            ).label("terkumpul"),
        )
        .filter(Iuran.periode == periode)
        .group_by(Iuran.jenis_iuran_id)
        .all()
    )

    from models import JenisIuran

    hasil = []

    for item in daftar:
        jenis = db.session.get(JenisIuran, item.jenis_iuran_id)

        target = item.target or 0
        terkumpul = item.terkumpul or 0

        persen = round(terkumpul / target * 100) if target else 0

        hasil.append({
            "nama": jenis.nama if jenis else "Lainnya",
            "terkumpul": terkumpul,
            "target": target,
            "persen": persen,
        })

    return hasil


def _get_transaksi_terbaru():
    sekarang = date.today()

    daftar = (
        TransaksiKas.query
        .filter(
            func.extract("month", TransaksiKas.tanggal) == sekarang.month,
            func.extract("year", TransaksiKas.tanggal) == sekarang.year,
        )
        .order_by(
            TransaksiKas.tanggal.desc(),
            TransaksiKas.id.desc()
        )
        .limit(20)
        .all()
    )

    hasil = []

    for trx in daftar:
        hasil.append({
            "tanggal": trx.tanggal.strftime("%d %b %Y"),
            "keterangan": trx.keterangan or "-",
            "kategori": trx.kategori or "-",
            "jenis": (
                "pemasukan" if trx.jenis == "masuk"
                else "pengeluaran"
            ),
            "nominal": trx.jumlah,
        })

    return hasil


@publik_bp.route("/")
@publik_bp.route("/publik")
def dashboard_publik():
    info_rt = _get_info_rt()
    ringkasan = _get_ringkasan_kas()

    return render_template(
        "publik/dashboard_publik.html",
        info_rt=info_rt,
        ringkasan=ringkasan,
        arus_kas_bulanan=_get_arus_kas_bulanan(),
        ringkasan_iuran=_get_ringkasan_iuran(),
        transaksi_terbaru=_get_transaksi_terbaru(),
    )


def _format_tanggal(nilai):
    """12 Des 2026 (bulan disingkat dalam bahasa Indonesia)."""
    return f"{nilai.day:02d} {NAMA_BULAN[nilai.month - 1][:3]} {nilai.year}"


def _alamat(warga):
    return f"No. {warga.no_rumah}"


@publik_bp.route("/dashboard/warga")
@login_required
@role_required("warga")
def dashboard_warga():
    info_rt = _get_info_rt()
    warga_db = current_user.warga
    warga = {
        "nama": warga_db.nama if warga_db else current_user.username,
        "inisial": current_user.nama_tampil[:1].upper(),
        "alamat": _alamat(warga_db) if warga_db else "-",
    }
    warga_id = current_user.warga_id

    # Tagihan yang belum lunas (semua periode) + tagihan periode berjalan
    semua_iuran = (
        Iuran.query.filter_by(warga_id=warga_id).order_by(Iuran.id.desc()).all()
        if warga_id else []
    )
    tagihan_aktif = []
    for iuran in semua_iuran:
        if iuran.status == "lunas" and iuran.periode != info_rt["periode"]:
            continue
        sedang_menunggu = any(p.status == "menunggu" for p in iuran.pembayaran)
        if iuran.status == "lunas":
            status = "lunas"
        elif sedang_menunggu:
            status = "menunggu"
        else:
            status = "belum_lunas"
        tagihan_aktif.append({
            "id": iuran.id,
            "jenis": iuran.jenis.nama,
            "keterangan": f"Periode {iuran.periode}",
            "nominal": iuran.nominal,
            "status": status,
        })

    belum = [i for i in semua_iuran if i.status != "lunas"]
    pembayaran_saya = (
        Pembayaran.query.join(Iuran)
        .filter(Iuran.warga_id == warga_id)
        .order_by(Pembayaran.tanggal_kirim.desc())
        .all()
        if warga_id else []
    )
    ringkasan = {
        "total_belum_lunas": sum(i.nominal for i in belum),
        "jumlah_belum_lunas": len(belum),
        "menunggu_verifikasi": sum(1 for p in pembayaran_saya if p.status == "menunggu"),
        "total_sudah_bayar": sum(
            p.jumlah for p in pembayaran_saya
            if p.status == "diterima" and p.tanggal_kirim.year == info_rt["tahun"]
        ),
    }

    pengaturan = Pengaturan.query.first()
    rekening = {
        "bank": (pengaturan.nama_bank if pengaturan else None) or "-",
        "nomor": (pengaturan.no_rekening if pengaturan else None) or "-",
        "atas_nama": (pengaturan.nama_bendahara if pengaturan else None) or "-",
        "catatan": pengaturan.catatan_pembayaran if pengaturan else "",
    }

    catatan_default = {
        "menunggu": "Menunggu verifikasi bendahara",
        "diterima": "Terverifikasi oleh bendahara",
    }
    riwayat_pembayaran = [
        {
            "id": p.id,
            "tanggal": _format_tanggal(p.tanggal_kirim),
            "periode": p.iuran.periode,
            "jenis": p.iuran.jenis.nama,
            "metode": p.metode.capitalize(),
            "nominal": p.jumlah,
            "status": p.status,
            "catatan": p.alasan_tolak or catatan_default.get(p.status, "-"),
            "ada_bukti": bool(p.bukti),
        }
        for p in pembayaran_saya[:5]
    ]

    return render_template(
        "publik/dashboard_warga.html",
        info_rt=info_rt,
        warga=warga,
        ringkasan=ringkasan,
        tagihan_aktif=tagihan_aktif,
        rekening=rekening,
        riwayat_pembayaran=riwayat_pembayaran,
    )


@publik_bp.route("/dashboard/admin")
@login_required
@role_required("admin")
def dashboard_admin():
    info_rt = _get_info_rt()
    kas = _get_ringkasan_kas()

    # Antrean verifikasi: data asli dari tabel pembayaran
    menunggu = (
        Pembayaran.query.filter_by(status="menunggu")
        .order_by(Pembayaran.tanggal_kirim.asc())
    )
    antrean_verifikasi = [
        {
            "id": p.id,
            "nama_warga": p.iuran.warga.nama,
            "alamat": _alamat(p.iuran.warga),
            "jenis_iuran": f"{p.iuran.jenis.nama} ({p.iuran.periode})",
            "tanggal": _format_tanggal(p.tanggal_kirim),
            "nominal": p.jumlah,
        }
        for p in menunggu.limit(5).all()
    ]

    # Tunggakan: seluruh tagihan berstatus belum, dikelompokkan per warga
    tunggakan = {}
    belum = (
        Iuran.query.join(Warga)
        .filter(Iuran.status == "belum", Warga.status == "aktif")
        .order_by(Iuran.id)
        .all()
    )
    for iuran in belum:
        item = tunggakan.setdefault(iuran.warga_id, {
            "nama": iuran.warga.nama,
            "alamat": _alamat(iuran.warga),
            "periode": [],
            "nominal": 0,
        })
        if iuran.periode not in item["periode"]:
            item["periode"].append(iuran.periode)
        item["nominal"] += iuran.nominal

    daftar_tunggakan = sorted(tunggakan.values(), key=lambda t: t["nominal"], reverse=True)
    for t in daftar_tunggakan:
        t["bulan"] = ", ".join(t.pop("periode"))

    ringkasan = {
        "saldo": kas["saldo"],
        "pemasukan_bulan_ini": kas["total_pemasukan"],
        "pengeluaran_bulan_ini": kas["total_pengeluaran"],
        "menunggu_verifikasi": menunggu.count(),
        "total_tunggakan": sum(t["nominal"] for t in daftar_tunggakan),
        "jumlah_warga_menunggak": len(daftar_tunggakan),
        "total_warga": kas["total_warga"],
        "warga_lunas": kas["warga_lunas"],
    }

    return render_template(
        "publik/dashboard_admin.html",
        info_rt=info_rt,
        ringkasan=ringkasan,
        antrean_verifikasi=antrean_verifikasi,
        ringkasan_iuran=_get_ringkasan_iuran(),
        daftar_tunggakan=daftar_tunggakan[:5],
        transaksi_terbaru=_get_transaksi_terbaru()[:5],
    )

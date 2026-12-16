from datetime import date, datetime

from flask import Blueprint, render_template
from flask_login import login_required
from sqlalchemy import func, case

from controllers.auth import role_required
from database import db
from models import (
    TransaksiKas,
    Pengaturan,
    Iuran,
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


def _get_info_rt():
    """Data profil RT (sementara statis; nantinya diambil dari tabel pengaturan)."""
    return {
        "nama_rt": "RT 04 / RW 07",
        "wilayah": "Kel. Sukamaju, Kec. Cibeunying",
        "periode": "Desember 2026",
        "tahun": 2026,
        "terakhir_update": "10 Des 2026, 13:00 WIB",
    }


def _get_ringkasan_iuran():
    """Realisasi per jenis iuran (sementara statis; nantinya agregasi dari models)."""
    return [
        {"nama": "Kas RT", "terkumpul": 2100000, "target": 2500000, "persen": 84},
        {"nama": "Keamanan", "terkumpul": 1680000, "target": 2000000, "persen": 84},
        {"nama": "Kebersihan", "terkumpul": 1260000, "target": 1500000, "persen": 84},
        {"nama": "Dana Sosial", "terkumpul": 800000, "target": 1000000, "persen": 80},
    ]


def _get_transaksi_terbaru():
    """Daftar transaksi kas terbaru (sementara statis; nantinya dari tabel transaksi)."""
    return [
        {
            "tanggal": "10 Des 2026",
            "keterangan": "Iuran Bulanan — Bpk. Ahmad Fauzi (Blok A No. 04)",
            "kategori": "Kas RT & Iuran",
            "jenis": "pemasukan",
            "nominal": 140000,
        },
        {
            "tanggal": "09 Des 2026",
            "keterangan": "Honor Petugas Keamanan Malam (2 Orang)",
            "kategori": "Keamanan",
            "jenis": "pengeluaran",
            "nominal": 1200000,
        },
        {
            "tanggal": "08 Des 2026",
            "keterangan": "Iuran Bulanan — Ibu Siti Rahma (Blok C No. 09)",
            "kategori": "Kas RT & Iuran",
            "jenis": "pemasukan",
            "nominal": 140000,
        },
        {
            "tanggal": "06 Des 2026",
            "keterangan": "Retribusi Pengangkutan Sampah Bulanan",
            "kategori": "Kebersihan",
            "jenis": "pengeluaran",
            "nominal": 750000,
        },
        {
            "tanggal": "04 Des 2026",
            "keterangan": "Santunan Warga Sakit (Blok D No. 02)",
            "kategori": "Dana Sosial",
            "jenis": "pengeluaran",
            "nominal": 350000,
        },
        {
            "tanggal": "02 Des 2026",
            "keterangan": "Iuran Bulanan — Bpk. Hendra Wijaya (Blok B No. 05)",
            "kategori": "Kas RT & Iuran",
            "jenis": "pemasukan",
            "nominal": 140000,
        },
    ]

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


@publik_bp.route("/dashboard/warga")
@login_required
@role_required("warga")
def dashboard_warga():
    info_rt = _get_info_rt()
    warga = {
        "nama": "Budi Santoso",
        "inisial": "BS",
        "alamat": "Blok B No. 12",
    }
    ringkasan = {
        "total_belum_lunas": 70000,
        "jumlah_belum_lunas": 2,
        "menunggu_verifikasi": 1,
        "total_sudah_bayar": 1540000,
    }
    tagihan_aktif = [
        {
            "jenis": "Kas RT",
            "keterangan": "Iuran rutin kas operasional RT",
            "nominal": 50000,
            "status": "lunas",
        },
        {
            "jenis": "Keamanan",
            "keterangan": "Iuran ronda & petugas keamanan",
            "nominal": 40000,
            "status": "belum_lunas",
        },
        {
            "jenis": "Kebersihan",
            "keterangan": "Iuran pengangkutan sampah lingkungan",
            "nominal": 30000,
            "status": "belum_lunas",
        },
        {
            "jenis": "Dana Sosial",
            "keterangan": "Dana santunan & kegiatan sosial warga",
            "nominal": 20000,
            "status": "menunggu",
        },
    ]
    rekening = {
        "bank": "Bank BCA",
        "nomor": "1234 5678 90",
        "atas_nama": "Bendahara RT 04 (Rina Kartika)",
    }
    riwayat_pembayaran = [
        {
            "tanggal": "09 Des 2026",
            "periode": "Desember 2026",
            "jenis": "Dana Sosial",
            "metode": "Transfer BCA",
            "nominal": 20000,
            "status": "menunggu",
            "catatan": "Menunggu verifikasi bendahara",
        },
        {
            "tanggal": "03 Des 2026",
            "periode": "Desember 2026",
            "jenis": "Kas RT",
            "metode": "Transfer BCA",
            "nominal": 50000,
            "status": "diterima",
            "catatan": "Terverifikasi oleh bendahara",
        },
        {
            "tanggal": "05 Nov 2026",
            "periode": "November 2026",
            "jenis": "Paket Iuran Bulanan (4 Jenis)",
            "metode": "Tunai ke Bendahara",
            "nominal": 140000,
            "status": "diterima",
            "catatan": "Lunas tepat waktu",
        },
        {
            "tanggal": "02 Okt 2026",
            "periode": "Oktober 2026",
            "jenis": "Kebersihan",
            "metode": "Transfer BCA",
            "nominal": 30000,
            "status": "ditolak",
            "catatan": "Foto bukti buram, mohon unggah ulang",
        },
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
    admin = {
        "nama": "Rina Kartika",
        "inisial": "RK",
        "jabatan": "Bendahara RT 04",
    }
    ringkasan = {
        "saldo": 14850000,
        "pemasukan_bulan_ini": 5840000,
        "pengeluaran_bulan_ini": 2300000,
        "menunggu_verifikasi": 3,
        "total_tunggakan": 1120000,
        "jumlah_warga_menunggak": 8,
        "total_warga": 50,
        "warga_lunas": 42,
    }
    antrean_verifikasi = [
        {
            "nama_warga": "Budi Santoso",
            "alamat": "Blok B No. 12",
            "jenis_iuran": "Dana Sosial",
            "tanggal": "09 Des 2026",
            "nominal": 20000,
        },
        {
            "nama_warga": "Dewi Lestari",
            "alamat": "Blok A No. 08",
            "jenis_iuran": "Paket Iuran Bulanan",
            "tanggal": "09 Des 2026",
            "nominal": 140000,
        },
        {
            "nama_warga": "Agus Pratama",
            "alamat": "Blok C No. 03",
            "jenis_iuran": "Kas RT & Keamanan",
            "tanggal": "08 Des 2026",
            "nominal": 90000,
        },
    ]
    daftar_tunggakan = [
        {"nama": "Dedi Kurniawan", "alamat": "Blok D No. 07", "bulan": "Nov - Des 2026", "nominal": 280000},
        {"nama": "Yuni Astuti", "alamat": "Blok B No. 03", "bulan": "Des 2026", "nominal": 140000},
        {"nama": "Eko Saputra", "alamat": "Blok C No. 11", "bulan": "Des 2026", "nominal": 140000},
        {"nama": "Hadi Susanto", "alamat": "Blok A No. 15", "bulan": "Des 2026", "nominal": 140000},
    ]
    return render_template(
        "publik/dashboard_admin.html",
        info_rt=info_rt,
        admin=admin,
        ringkasan=ringkasan,
        antrean_verifikasi=antrean_verifikasi,
        ringkasan_iuran=_get_ringkasan_iuran(),
        daftar_tunggakan=daftar_tunggakan,
        transaksi_terbaru=_get_transaksi_terbaru()[:5],
    )

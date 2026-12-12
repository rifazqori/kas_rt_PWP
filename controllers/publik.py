from flask import Blueprint, render_template

publik_bp = Blueprint("publik", __name__)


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


# =====================================================================
# 1. DASHBOARD PUBLIK (TANPA LOGIN)
# =====================================================================
@publik_bp.route("/")
@publik_bp.route("/publik")
def dashboard_publik():
    info_rt = _get_info_rt()
    ringkasan = {
        "saldo": 14850000,
        "total_pemasukan": 5840000,
        "total_pengeluaran": 2300000,
        "warga_lunas": 42,
        "total_warga": 50,
        "persen_lunas": 84,
    }
    arus_kas_bulanan = [
        {"bulan": "Jul", "masuk": 5200000, "keluar": 2900000, "tinggi_masuk": 78, "tinggi_keluar": 44},
        {"bulan": "Agu", "masuk": 6100000, "keluar": 4800000, "tinggi_masuk": 92, "tinggi_keluar": 72},
        {"bulan": "Sep", "masuk": 5400000, "keluar": 2600000, "tinggi_masuk": 81, "tinggi_keluar": 39},
        {"bulan": "Okt", "masuk": 5650000, "keluar": 3100000, "tinggi_masuk": 85, "tinggi_keluar": 47},
        {"bulan": "Nov", "masuk": 5900000, "keluar": 2750000, "tinggi_masuk": 89, "tinggi_keluar": 41},
        {"bulan": "Des", "masuk": 5840000, "keluar": 2300000, "tinggi_masuk": 88, "tinggi_keluar": 35},
    ]
    return render_template(
        "publik/dashboard_publik.html",
        info_rt=info_rt,
        ringkasan=ringkasan,
        arus_kas_bulanan=arus_kas_bulanan,
        ringkasan_iuran=_get_ringkasan_iuran(),
        transaksi_terbaru=_get_transaksi_terbaru(),
    )


# =====================================================================
# 2. DASHBOARD WARGA (LOGIN)
# Catatan: Tambahkan @login_required & @role_required("warga")
#          setelah controllers/auth.py selesai diimplementasikan.
# =====================================================================
@publik_bp.route("/dashboard/warga")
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


# =====================================================================
# 3. DASHBOARD ADMIN / BENDAHARA (LOGIN)
# Catatan: Tambahkan @login_required & @role_required("admin")
#          setelah controllers/auth.py selesai diimplementasikan.
# =====================================================================
@publik_bp.route("/dashboard/admin")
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

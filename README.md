Kas RT Digital

Aplikasi web pengelolaan kas dan iuran RT berbasis Flask. (studi kasus: pengurus RT yang masih mencatat iuran secara manual).

Warga bisa melihat transparansi kas dan mengonfirmasi pembayaran iuran. Bendahara (admin) mengelola data, memverifikasi pembayaran, dan mencatat pemasukan/pengeluaran.

Fitur

*Publik (tanpa login)
Transparansi kas: saldo, total pemasukan/pengeluaran, transaksi terbaru
Laporan bulanan dan cetak

*Warga (login)
Lihat tagihan dan status iuran sendiri
Konfirmasi pembayaran + upload bukti (bayar langsung ke bendahara)
Riwayat pembayaran (menunggu / diterima / ditolak)
 
*Admin / Bendahara (login)
Dashboard: saldo, tunggakan, pembayaran menunggu verifikasi
CRUD warga, akun warga, jenis iuran, iuran, dan transaksi kas
Verifikasi pembayaran (terima / tolak)
Pengaturan: nama RT, info rekening bendahara

Jenis iuran: Kas RT, Keamanan, Kebersihan, Dana Sosial. Admin bisa menambah jenis iuran sendiri.


Struktur Folder
kas_rt_PWP/
├── app.py               # buat app, daftarkan controller, jalankan server
├── config.py            # konfigurasi: baca .env (database, secret key)
├── database.py          # db = SQLAlchemy(), pembuatan tabel + data awal
├── models.py            # semua tabel (perubahan lewat Orang 1)
├── controllers/         # satu file per orang
│   ├── auth.py          # Orang 1: login, logout, role_required
│   ├── master.py        # Orang 2: warga + jenis iuran
│   ├── pembayaran.py    # Orang 3: tagihan, konfirmasi, verifikasi
│   ├── keuangan.py      # Orang 4: transaksi + pengaturan
│   └── publik.py        # Orang 5: dashboard, transparansi, laporan
├── templates/           # satu folder per modul + base.html
├── static/              # css, js, img
├── uploads/             # bukti bayar (isi tidak di-commit)
├── .env.example         # contoh konfigurasi (salin jadi .env)
├── requirements.txt
└── README.md

Cara Menjalankan (Windows)
bat
git clone https://github.com/USERNAME-PEMILIK-REPO/kas_rt_PWP.git
cd kas_rt_PWP
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt

Sebelum jalanin:

Buat database: CREATE DATABASE kas_rt;
Buka file .env, ganti GANTI_PASSWORD dengan password PostgreSQL masing2.
Jalankan aplikasi dengan python app.py. Tabel dan data awal (admin, jenis iuran) dibuat otomatis saat pertama kali dijalankan.
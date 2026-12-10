from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

db = SQLAlchemy()


def init_db(app):
    db.init_app(app)
    with app.app_context():
        try:
            db.session.execute(text("SELECT 1"))
        except OperationalError as e:
            raise SystemExit(
                "Gagal konek ke database.\n"
                "Cek: (1) DB_PASSWORD di file .env, (2) PostgreSQL sedang berjalan, "
                "(3) database 'kas_rt' sudah dibuat.\n\n" + str(e.orig)
            )

        import models 

        db.create_all()
        seed_data()
        print("Database terhubung.")


def seed_data():
    """Data awal. Hanya dibuat jika tabel users masih kosong, jadi aman dijalankan berulang."""
    from models import JenisIuran, Pengaturan, User, Warga

    if User.query.first() is not None:
        return

    admin = User(username="admin", role="admin")
    admin.set_password("admin123")
    db.session.add(admin)

    db.session.add(
        Pengaturan(
            nama_rt="RT 01 / RW 01",
            nama_bendahara="Bendahara RT",
            nama_bank="BCA",
            no_rekening="1234567890",
            catatan_pembayaran="Transfer ke rekening bendahara, lalu konfirmasi dan unggah bukti di halaman iuran.",
        )
    )

    jenis_iuran = [
        ("Kas RT", 20000, "bulanan", True),
        ("Keamanan", 50000, "bulanan", True),
        ("Kebersihan", 25000, "bulanan", True),
        ("Dana Sosial", 10000, "bulanan", True),
        ("Perbaikan Pos Ronda", 50000, "insidental", False),
    ]
    for nama, nominal, periode, wajib in jenis_iuran:
        db.session.add(JenisIuran(nama=nama, nominal=nominal, periode=periode, wajib=wajib))

    warga_contoh = [
        ("Budi Santoso", "1", "081234560001", "budi"),
        ("Siti Aminah", "2", "081234560002", "siti"),
        ("Agus Pratama", "3", "081234560003", "agus"),
        ("Dewi Lestari", "4", "081234560004", "dewi"),
        ("Rina Wulandari", "5", "081234560005", "rina"),
    ]
    for nama, no_rumah, no_hp, username in warga_contoh:
        warga = Warga(nama=nama, no_rumah=no_rumah, no_hp=no_hp)
        akun = User(username=username, role="warga", warga=warga)
        akun.set_password("warga123")
        db.session.add_all([warga, akun])

    db.session.commit()
    print("Data awal dibuat (admin/admin123, warga: budi, siti, agus, dewi, rina / warga123).")

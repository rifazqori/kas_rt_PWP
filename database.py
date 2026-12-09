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

        import models  # noqa: F401  (supaya semua tabel di models.py terdaftar)

        db.create_all()
        print("Database terhubung.")
import importlib

from flask import Flask, render_template

from config import Config
from database import init_db

# Setiap file di controllers/ yang punya variabel `bp` (sebuah Blueprint)
# otomatis didaftarkan di bawah, jadi tidak perlu mengedit app.py lagi.
CONTROLLERS = ["auth", "master", "pembayaran", "keuangan", "publik"]


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    init_db(app)

    from controllers.auth import login_manager

    login_manager.init_app(app)

    for nama in CONTROLLERS:
        modul = importlib.import_module(f"controllers.{nama}")
        if hasattr(modul, "bp"):
            app.register_blueprint(modul.bp)

    @app.errorhandler(403)
    def akses_ditolak(error):
        return render_template("403.html"), 403

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)

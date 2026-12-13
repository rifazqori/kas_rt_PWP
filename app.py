import importlib

from flask import Flask, flash, redirect, render_template, request
from flask_login import current_user

from config import Config
from database import init_db

CONTROLLERS = ["auth", "master", "pembayaran", "keuangan", "publik"]


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    init_db(app)

    from controllers.auth import login_manager
    login_manager.init_app(app)

    for nama in CONTROLLERS:
        modul = importlib.import_module(f"controllers.{nama}")

        if nama == "publik":
            app.register_blueprint(modul.publik_bp)
        elif hasattr(modul, "bp"):
            app.register_blueprint(modul.bp)

    @app.context_processor
    def data_layout():
        """Angka kecil untuk badge di sidebar (jumlah menunggu verifikasi / tagihan belum dibayar)."""
        from models import Iuran, Pembayaran
        if not current_user.is_authenticated:
            return {}
        if current_user.role == "admin":
            jumlah = Pembayaran.query.filter_by(status="menunggu").count()
            return {"badge_menu": jumlah}
        if current_user.warga_id:
            jumlah = Iuran.query.filter_by(warga_id=current_user.warga_id, status="belum").count()
            return {"badge_menu": jumlah}
        return {}

    @app.errorhandler(403)
    def akses_ditolak(error):
        return render_template("403.html"), 403

    @app.errorhandler(413)
    def file_terlalu_besar(error):
        flash("Ukuran file terlalu besar (maksimal 3 MB).", "danger")
        return redirect(request.referrer or "/")

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)

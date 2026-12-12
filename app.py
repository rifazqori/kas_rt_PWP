import importlib

from flask import Flask, render_template

from config import Config
from controllers.publik import publik_bp
from database import init_db

# Setiap file di controllers/ yang punya variabel `bp` (sebuah Blueprint)
# otomatis didaftarkan di bawah, jadi tidak perlu mengedit app.py lagi.
CONTROLLERS = ["auth", "master", "pembayaran", "keuangan", "publik"]


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    init_db(app)
    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)

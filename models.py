
from datetime import date, datetime

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from database import db


class Warga(db.Model):
    __tablename__ = "warga"

    id = db.Column(db.Integer, primary_key=True)
    nama = db.Column(db.String(100), nullable=False)
    no_rumah = db.Column(db.String(20), nullable=False)
    no_hp = db.Column(db.String(20))
    status = db.Column(db.String(10), nullable=False, default="aktif")  

    akun = db.relationship("User", back_populates="warga", uselist=False)
    iuran = db.relationship("Iuran", back_populates="warga")


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(10), nullable=False, default="warga")  
    warga_id = db.Column(db.Integer, db.ForeignKey("warga.id"), unique=True)  

    warga = db.relationship("Warga", back_populates="akun")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def nama_tampil(self):
        return self.warga.nama if self.warga else self.username


class JenisIuran(db.Model):
    __tablename__ = "jenis_iuran"

    id = db.Column(db.Integer, primary_key=True)
    nama = db.Column(db.String(100), unique=True, nullable=False)
    nominal = db.Column(db.Integer, nullable=False) 
    periode = db.Column(db.String(12), nullable=False, default="bulanan")  
    wajib = db.Column(db.Boolean, nullable=False, default=True)  
    aktif = db.Column(db.Boolean, nullable=False, default=True)

    iuran = db.relationship("Iuran", back_populates="jenis")


class Iuran(db.Model):
    """Tagihan: satu warga + satu jenis iuran + satu periode."""

    __tablename__ = "iuran"
    __table_args__ = (
        db.UniqueConstraint("warga_id", "jenis_iuran_id", "periode", name="uq_iuran_warga_jenis_periode"),
    )

    id = db.Column(db.Integer, primary_key=True)
    warga_id = db.Column(db.Integer, db.ForeignKey("warga.id"), nullable=False)
    jenis_iuran_id = db.Column(db.Integer, db.ForeignKey("jenis_iuran.id"), nullable=False)
    periode = db.Column(db.String(20), nullable=False)
    nominal = db.Column(db.Integer, nullable=False)  
    status = db.Column(db.String(10), nullable=False, default="belum") 

    warga = db.relationship("Warga", back_populates="iuran")
    jenis = db.relationship("JenisIuran", back_populates="iuran")
    pembayaran = db.relationship("Pembayaran", back_populates="iuran")


class Pembayaran(db.Model):
    """Konfirmasi bayar dari warga, diverifikasi oleh admin."""

    __tablename__ = "pembayaran"

    id = db.Column(db.Integer, primary_key=True)
    iuran_id = db.Column(db.Integer, db.ForeignKey("iuran.id"), nullable=False)
    jumlah = db.Column(db.Integer, nullable=False)
    metode = db.Column(db.String(10), nullable=False, default="transfer") 
    bukti = db.Column(db.String(255)) 
    status = db.Column(db.String(10), nullable=False, default="menunggu")
    alasan_tolak = db.Column(db.Text)
    tanggal_kirim = db.Column(db.DateTime, nullable=False, default=datetime.now)
    tanggal_verifikasi = db.Column(db.DateTime)
    diverifikasi_oleh = db.Column(db.Integer, db.ForeignKey("users.id"))

    iuran = db.relationship("Iuran", back_populates="pembayaran")
    verifikator = db.relationship("User", foreign_keys=[diverifikasi_oleh])
    transaksi = db.relationship("TransaksiKas", back_populates="pembayaran", uselist=False)


class TransaksiKas(db.Model):
    """Buku kas. Saldo = total 'masuk' dikurangi total 'keluar' dari tabel ini."""

    __tablename__ = "transaksi_kas"

    id = db.Column(db.Integer, primary_key=True)
    tanggal = db.Column(db.Date, nullable=False, default=date.today)
    jenis = db.Column(db.String(6), nullable=False) 
    kategori = db.Column(db.String(50))
    keterangan = db.Column(db.String(255))
    jumlah = db.Column(db.Integer, nullable=False)
    pembayaran_id = db.Column(db.Integer, db.ForeignKey("pembayaran.id"), unique=True) 
    dibuat_oleh = db.Column(db.Integer, db.ForeignKey("users.id"))

    pembayaran = db.relationship("Pembayaran", back_populates="transaksi")
    pembuat = db.relationship("User", foreign_keys=[dibuat_oleh])


class Pengaturan(db.Model):
    """Hanya satu baris."""

    __tablename__ = "pengaturan"

    id = db.Column(db.Integer, primary_key=True)
    nama_rt = db.Column(db.String(100), nullable=False, default="RT 01")
    nama_bendahara = db.Column(db.String(100))
    nama_bank = db.Column(db.String(50))
    no_rekening = db.Column(db.String(50))
    catatan_pembayaran = db.Column(db.Text)


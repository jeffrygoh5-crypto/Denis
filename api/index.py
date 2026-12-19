"""
Template Flask Login -> Dashboard
Deploy: Vercel | Database: Supabase (PostgreSQL)
"""
import os
from datetime import datetime, timedelta, timezone

from flask import Flask, redirect, render_template, request, session, url_for
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.pool import NullPool
from werkzeug.security import check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "ganti-secret-key-ini")

# ===================== KONEKSI DATABASE (tidak diubah) =====================
# DATABASE_URL diambil dari Environment Variable (Vercel / file .env lokal).
# Gunakan connection string "Transaction pooler" Supabase (port 6543).
db_url = os.environ.get("DATABASE_URL", "sqlite:///local.db")
# Paksa pakai driver psycopg (versi 3) supaya cocok dengan requirements.txt
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql+psycopg://", 1)
elif db_url.startswith("postgresql://"):
    db_url = db_url.replace("postgresql://", "postgresql+psycopg://", 1)

app.config["SQLALCHEMY_DATABASE_URI"] = db_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
# NullPool: tidak menahan koneksi, cocok untuk serverless (Vercel)
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"poolclass": NullPool}

db = SQLAlchemy(app)
# ===========================================================================


class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    nama = db.Column(db.String(120))
    # Prompt 3: kolom ini sudah ada di tabel Supabase
    created_at = db.Column(db.DateTime, default=db.func.now())


# ---------- Bantuan tanggal (Prompt 5b: tampilkan dalam WIB) ----------
# Offset tetap +7 karena Indonesia tidak memakai DST; tidak perlu paket tzdata di Windows.
WIB = timezone(timedelta(hours=7), "WIB")
HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
         "Agustus", "September", "Oktober", "November", "Desember"]


def ke_wib(dt):
    """Supabase menyimpan waktu dalam UTC; nilai tanpa zona dianggap UTC lalu diubah ke WIB."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(WIB)


def tanggal_singkat(d):
    return f"{d.day} {BULAN[d.month - 1][:3]}"


# ------------------------------- Routes -------------------------------
@app.route("/")
def index():
    return redirect(url_for("dashboard" if "user_id" in session else "login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password_hash, password):
            session.clear()
            session["user_id"] = user.id
            session["username"] = user.username
            session["nama"] = user.nama or user.username
            return redirect(url_for("dashboard"))
        error = "Username atau password salah."
    return render_template("login.html", error=error)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect(url_for("login"))

    sekarang = datetime.now(WIB)
    hari_ini = sekarang.date()
    tujuh_hari = [hari_ini - timedelta(days=i) for i in range(6, -1, -1)]

    # shortcut: semua created_at diambil lalu dihitung di Python — cukup untuk ratusan user;
    # pindahkan ke GROUP BY di SQL bila user sudah ribuan.
    tgl_daftar = [ke_wib(c).date() for (c,) in db.session.query(User.created_at).all() if c]

    # Prompt 3: kartu statistik
    total_user = User.query.count()
    user_hari_ini = tgl_daftar.count(hari_ini)
    user_7_hari = sum(1 for t in tgl_daftar if t >= tujuh_hari[0])

    # Prompt 4: data grafik garis & donut
    grafik_garis = {
        "labels": [tanggal_singkat(t) for t in tujuh_hari],
        "data": [tgl_daftar.count(t) for t in tujuh_hari],
    }
    grafik_donut = {
        "labels": ["User baru (7 hari)", "User lama"],
        "data": [user_7_hari, total_user - user_7_hari],
    }

    # Tugas 3 (visualisasi baru): jumlah pendaftar per hari dalam seminggu
    per_hari = [sum(1 for t in tgl_daftar if t.weekday() == i) for i in range(7)]
    grafik_batang = {"labels": HARI, "data": per_hari}
    hari_teramai = HARI[per_hari.index(max(per_hari))] if any(per_hari) else None

    # Prompt 5: tabel 5 user terbaru
    terbaru = (User.query
               .order_by(User.created_at.desc().nullslast(), User.id.desc())
               .limit(5).all())
    user_terbaru = []
    for u in terbaru:
        nama_tampil = u.nama or u.username
        waktu = ke_wib(u.created_at) if u.created_at else None
        user_terbaru.append({
            "nama": nama_tampil,
            "inisial": nama_tampil[:1].upper(),
            "username": u.username,
            "tanggal": f"{tanggal_singkat(waktu)} {waktu.year}, {waktu:%H:%M} WIB" if waktu else "-",
        })

    return render_template(
        "dashboard.html",
        nama=session.get("nama", ""),
        tanggal_hari_ini=f"{HARI[hari_ini.weekday()]}, {hari_ini.day} {BULAN[hari_ini.month - 1]} {hari_ini.year}",
        total_user=total_user,
        user_hari_ini=user_hari_ini,
        user_7_hari=user_7_hari,
        grafik_garis=grafik_garis,
        grafik_donut=grafik_donut,
        grafik_batang=grafik_batang,
        hari_teramai=hari_teramai,
        user_terbaru=user_terbaru,
    )


if __name__ == "__main__":
    app.run(debug=True)

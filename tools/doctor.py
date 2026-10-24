"""VDS teşhis raporunun Python tarafı. Hiçbir gizli değeri yazdırmaz (yalnızca VAR/BOŞ).
Çalıştırma (repo kökünde): .venv\\Scripts\\python.exe -m tools.doctor"""
import os, sys, importlib, traceback, warnings
from importlib import metadata
warnings.filterwarnings("ignore")
from datetime import datetime

# 24 Ekim 2026: LMS/mail/model bağlantıları kaldırıldı; yalnızca web uygulamasının ihtiyaç duyduğu anahtarlar.
KEYS = ["APP_PASSWORD", "DATABASE_URL", "HOST", "PORT"]


def section(t):
    print(f"--- {t}")


def main():
    section("Python")
    print("sürüm:", sys.version.split()[0], "| yürütülebilir:", sys.executable)
    from app import db as appdb  # .env burada yüklenir
    section(".env anahtarları (değerler gösterilmez)")
    print(".env dosyası:", "VAR" if os.path.exists(os.path.join(os.getcwd(), ".env")) else "YOK")
    for k in KEYS:
        print(f"  {k:20} {'VAR' if os.environ.get(k) else 'BOŞ'}")
    url = appdb.DATABASE_URL
    print("  DB türü:", url.split(":", 1)[0], "| host:", url.split("@")[-1].split("/")[0] if "@" in url else "(yerel dosya)")

    section("Paketler")
    for mod, dist in (("flask", "flask"), ("sqlalchemy", "SQLAlchemy"), ("psycopg", "psycopg"), ("waitress", "waitress"), ("dotenv", "python-dotenv"),
                      ("tzdata", "tzdata")):
        try:
            importlib.import_module(mod)
            try: ver = metadata.version(dist)
            except Exception: ver = "ok"
            print(f"  {mod:12} {ver}")
        except Exception as e:
            print(f"  {mod:12} YOK ({type(e).__name__})")

    section("Veritabanı")
    try:
        from app.models import Week, Block, Attendance
        appdb.init_db(); s = appdb.SessionLocal()
        for M in (Week, Block, Attendance):
            print(f"  {M.__tablename__:14} {s.query(M).count()}")
    except Exception as e:
        print("  DB HATA:", type(e).__name__, str(e)[:400])

    print("  rapor zamanı:", datetime.now().strftime("%Y-%m-%d %H:%M"))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()

"""VDS teşhis raporunun Python tarafı. Hiçbir gizli değeri yazdırmaz (yalnızca VAR/BOŞ).
Çalıştırma (repo kökünde): .venv\\Scripts\\python.exe -m tools.doctor"""
import os, sys, importlib, traceback, warnings
from importlib import metadata
warnings.filterwarnings("ignore")
from datetime import datetime

KEYS = ["APP_PASSWORD", "DATABASE_URL", "MOODLE_BASE", "MOODLE_USER", "MOODLE_PASS", "MOODLE_SESSION", "GEMINI_API_KEY", "LLM_PROVIDER", "ANTHROPIC_API_KEY",
        "MS_CLIENT_ID", "MS_TENANT", "MSAL_CACHE", "EXPLAINER_DIR", "HOST", "PORT", "SYNC_INTERVAL_MIN"]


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
    try:
        from worker import llm
        p = llm.provider()
        print("  model sağlayıcı:", p or "YOK", "| anahtar:", "VAR" if llm.enabled() else "YOK",
              "| modeller:", f"{llm._gemini_model('big')} / {llm._gemini_model('small')}" if p == "gemini" else "(Claude: worker/llm.py)" if p else "-")
    except Exception as e:
        print("  llm modülü:", type(e).__name__, str(e)[:200])
    url = appdb.DATABASE_URL
    print("  DB türü:", url.split(":", 1)[0], "| host:", url.split("@")[-1].split("/")[0] if "@" in url else "(yerel dosya)")

    section("Paketler")
    for mod, dist in (("flask", "flask"), ("sqlalchemy", "SQLAlchemy"), ("psycopg", "psycopg"), ("waitress", "waitress"), ("dotenv", "python-dotenv"),
                      ("requests", "requests"), ("bs4", "beautifulsoup4"), ("pypdf", "pypdf"), ("fpdf", "fpdf2"), ("anthropic", "anthropic"), ("msal", "msal")):
        try:
            importlib.import_module(mod)
            try: ver = metadata.version(dist)
            except Exception: ver = "ok"
            print(f"  {mod:12} {ver}")
        except Exception as e:
            print(f"  {mod:12} YOK ({type(e).__name__})")

    section("Veritabanı")
    try:
        from app.models import Week, Block, LmsItem, Assignment, Mail, Note, SyncLog, Attendance
        appdb.init_db(); s = appdb.SessionLocal()
        for M in (Week, Block, LmsItem, Assignment, Mail, Note, Attendance):
            print(f"  {M.__tablename__:14} {s.query(M).count()}")
        print("  konu anlatımı üretilmiş:", s.query(LmsItem).filter(LmsItem.explainer_path != None).count(),
              "| bekleyen:", s.query(LmsItem).filter(LmsItem.explainer_md == None, LmsItem.modtype == "resource").count())
        section("Son 12 senkron (worker)")
        for r in s.query(SyncLog).order_by(SyncLog.at.desc()).limit(12).all():
            print(f"  {r.at:%Y-%m-%d %H:%M} UTC  {r.source:10} {'OK ' if r.ok else 'HATA'}  {(r.message or '')[:220]}")
    except Exception as e:
        print("  DB HATA:", type(e).__name__, str(e)[:400])

    section("Dosyalar")
    try:
        from worker import explain
        print("  PDF fontu:", explain._font_path() or "BULUNAMADI (PDF'ler .md olarak kaydedilir)")
        print("  explainer klasörü:", explain.OUT_DIR, "| var:", os.path.isdir(explain.OUT_DIR))
    except Exception as e:
        print("  explain modülü:", type(e).__name__, str(e)[:200])
    cache = os.environ.get("MSAL_CACHE", "")
    print("  Outlook token cache:", "VAR" if cache and os.path.exists(cache) else "YOK (python -m worker.outlook login gerekli)")
    print("  rapor zamanı:", datetime.now().strftime("%Y-%m-%d %H:%M"))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()

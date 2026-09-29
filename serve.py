"""Windows'ta web sunucusu: gunicorn Windows'ta çalışmaz, yerine waitress (saf Python WSGI sunucusu) kullanılır.
Çalıştırma: python serve.py  (HOST/PORT .env'den; varsayılan 127.0.0.1:8000 — dışarıya Caddy açar)."""
import os
from app.db import init_db  # .env burada yüklenir
from waitress import serve
from wsgi import app

if __name__ == "__main__":
    init_db()
    serve(app, host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "8000")), threads=8)

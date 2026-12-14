import os
from app.db import init_db
from waitress import serve
from wsgi import app

if __name__ == "__main__":
    init_db()
    serve(app, host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "8000")), threads=8)


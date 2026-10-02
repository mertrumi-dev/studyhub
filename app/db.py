import os
try:  # Windows/yerel çalıştırma: .env dosyasını ortam değişkenlerine yükle (Docker'da env_file zaten yapıyor)
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
except ImportError:
    pass
from sqlalchemy import create_engine, event, inspect, String
from sqlalchemy.orm import sessionmaker, scoped_session, Session
from .models import Base

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///studyhub.db")
# psycopg 3 sürücüsü: postgresql+psycopg://user:pass@db:5432/studyhub
engine = create_engine(DATABASE_URL, future=True, pool_pre_ping=True)


@event.listens_for(Session, "before_flush")
def _fit_strings(session, ctx, instances):
    """PostgreSQL VARCHAR(n) sınırını aşan metni reddeder (SQLite sessizce kabul eder).
    LMS/mail'den gelen uzun bir başlık tüm turu çökertmesin diye yazmadan önce sınıra kırp."""
    for obj in list(session.new) + list(session.dirty):
        for attr in inspect(obj).mapper.column_attrs:
            n = getattr(attr.columns[0].type, "length", None) if isinstance(attr.columns[0].type, String) else None
            v = getattr(obj, attr.key, None)
            if n and isinstance(v, str) and len(v) > n:
                setattr(obj, attr.key, v[:n])


SessionLocal = scoped_session(sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True))


def init_db():
    Base.metadata.create_all(engine)

import os
try:  # Windows/yerel çalıştırma: .env dosyasını ortam değişkenlerine yükle (Docker'da env_file zaten yapıyor)
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
except ImportError:
    pass
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, scoped_session
from .models import Base

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///studyhub.db")
# psycopg 3 sürücüsü: postgresql+psycopg://user:pass@db:5432/studyhub
engine = create_engine(DATABASE_URL, future=True, pool_pre_ping=True)
SessionLocal = scoped_session(sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True))


def init_db():
    Base.metadata.create_all(engine)

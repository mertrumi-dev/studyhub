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
def _clean_strings(session, ctx, instances):
    """PostgreSQL'in reddettiği metinleri yazmadan önce düzelt (SQLite ikisini de sessizce kabul eder):
    - NUL (\\x00) karakteri: pypdf bazı PDF'lerden çıkarır; text alanında yasak.
    - VARCHAR(n) sınırını aşan metin: sınıra kırpılır.
    Tek bir bozuk kayıt (LMS dosyası, mail) bütün turu geri aldırmasın diye merkezi tek yer burası."""
    for obj in list(session.new) + list(session.dirty):
        for attr in inspect(obj).mapper.column_attrs:
            typ = attr.columns[0].type
            if not isinstance(typ, String):        # Text de String'in alt sınıfı
                continue
            v = getattr(obj, attr.key, None)
            if not isinstance(v, str):
                continue
            w = v.replace("\x00", "") if "\x00" in v else v
            if typ.length and len(w) > typ.length:
                w = w[:typ.length]
            if w is not v:
                setattr(obj, attr.key, w)


SessionLocal = scoped_session(sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True))


def init_db():
    Base.metadata.create_all(engine)
    _add_missing_columns()


def _add_missing_columns():
    """create_all yalnızca eksik TABLOLARI açar; var olan tabloya sonradan eklenen sütunu eklemez.
    Modelde olup veritabanında olmayan sütunları boş (NULL) olarak ekler. Silme/değiştirme yapmaz."""
    insp = inspect(engine)
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name not in have and col.nullable:
                    conn.exec_driver_sql(f'ALTER TABLE {table.name} ADD COLUMN {col.name} {col.type.compile(engine.dialect)}')

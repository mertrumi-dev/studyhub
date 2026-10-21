"""SQLAlchemy modelleri. Tek kullanıcı (Kaan) — kullanıcı tablosu yok."""
from datetime import datetime, date, timezone
from sqlalchemy import (Column, Integer, String, Text, Boolean, Date, DateTime, ForeignKey, JSON, UniqueConstraint)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


def utcnow():
    """Şu anki UTC zamanı, saat dilimi bilgisi olmadan (naive). Tablolardaki DateTime sütunları böyle saklanıyor.
    datetime.utcnow() aynı değeri verir ama Python 3.12'de kullanımdan kalkıyor (DeprecationWarning)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Course(Base):
    __tablename__ = "courses"
    id = Column(Integer, primary_key=True)
    code = Column(String(16), unique=True, nullable=False)     # CS1001
    name = Column(String(200), nullable=False)
    lms_id = Column(Integer)                                   # Moodle course id
    instructor = Column(String(120))
    grading = Column(String(200))
    syllabus = Column(JSON)                                    # {uni_week: topic}


class ClassSlot(Base):
    """Haftalık ders programındaki sabit bir slot (her hafta tekrar eder)."""
    __tablename__ = "class_slots"
    id = Column(Integer, primary_key=True)
    course_code = Column(String(16), ForeignKey("courses.code"), nullable=False)
    weekday = Column(Integer, nullable=False)                  # 0=Pazartesi
    start = Column(String(5), nullable=False)
    end = Column(String(5), nullable=False)
    room = Column(String(120))
    biweekly = Column(Boolean, default=False)                  # lab
    active = Column(Boolean, default=True)


class Attendance(Base):
    """Belirli bir tarihte bir slota katıldım mı + o güne ait not."""
    __tablename__ = "attendance"
    id = Column(Integer, primary_key=True)
    slot_id = Column(Integer, ForeignKey("class_slots.id"), nullable=False)
    on_date = Column(Date, nullable=False)
    attended = Column(Boolean)
    note = Column(Text)
    __table_args__ = (UniqueConstraint("slot_id", "on_date"),)


class Week(Base):
    __tablename__ = "weeks"
    n = Column(Integer, primary_key=True)
    title = Column(String(300))
    dates = Column(String(80))
    start = Column(Date)
    template = Column(String(30))
    month = Column(Integer)
    semester = Column(String(10))
    badge = Column(String(200))
    plain = Column(Text)
    goal = Column(Text)
    why = Column(Text)
    topics = Column(JSON)
    resources = Column(JSON)
    practice = Column(JSON)
    counts = Column(JSON)
    assignment = Column(Text)
    project = Column(Text)
    uni = Column(Text)
    gate = Column(JSON)
    lab_week = Column(Boolean, default=False)                  # Fizik I Lab (Pzt, PHYL1001) bu hafta var mı
    lab2_week = Column(Boolean, default=False)                 # Fizik II Lab (Per, PHYL1002) bu hafta var mı — iki lab dönüşümlü
    kind = Column(String(10), default="content")               # content | camp (vize/final kampı: bootcamp durur)


class Block(Base):
    """Bir günün tek bloğu (bootcamp / üniversite çalışması / review / tatil)."""
    __tablename__ = "blocks"
    id = Column(Integer, primary_key=True)
    week_n = Column(Integer, ForeignKey("weeks.n"), nullable=False)
    on_date = Column(Date, nullable=False)
    weekday = Column(Integer)
    kind = Column(String(16))                                  # bootcamp | uni_study | review | holiday
    time = Column(String(16))                                  # gün içi sıra ("01", "02"…): seed'in blok anahtarı
    clock = Column(String(5))                                  # planın önerdiği başlangıç saati "HH:MM"
    clock_user = Column(String(5))                             # Kaan'ın değiştirdiği saat (varsa bu geçerli)
    minutes = Column(Integer)
    role = Column(String(16))
    text = Column(Text)
    steps = Column(JSON)
    links = Column(JSON)
    how = Column(JSON)
    lab_note = Column(Text)
    summary = Column(Text)                                     # modelin ürettiği konu özeti (bootcamp dersleri için)
    done = Column(Boolean, default=False)
    done_at = Column(DateTime)
    note = Column(Text)


class GateCheck(Base):
    __tablename__ = "gate_checks"
    id = Column(Integer, primary_key=True)
    week_n = Column(Integer, ForeignKey("weeks.n"))
    idx = Column(Integer)
    checked = Column(Boolean, default=False)
    __table_args__ = (UniqueConstraint("week_n", "idx"),)


class Review(Base):
    __tablename__ = "reviews"
    week_n = Column(Integer, ForeignKey("weeks.n"), primary_key=True)
    hours = Column(String(10))
    problems = Column(String(10))
    hard = Column(Text)
    cannot = Column(Text)
    errors = Column(Text)
    gate = Column(String(10))
    scores = Column(JSON)                                      # {concept:1..5, coding:.., debugging:.., problem:.., consistency:..}
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)


class LmsItem(Base):
    """LMS'te bir kursa eklenmiş her şey (kaynak, ödev, forum, quiz...)."""
    __tablename__ = "lms_items"
    id = Column(Integer, primary_key=True)
    course_code = Column(String(16), ForeignKey("courses.code"))
    cmid = Column(Integer, unique=True)                        # Moodle course-module id
    modtype = Column(String(30))                               # resource, assign, quiz, forum, url, page, folder
    name = Column(String(300))
    url = Column(String(500))
    file_name = Column(String(300))
    file_url = Column(String(600))
    mime = Column(String(120))
    size = Column(Integer)
    section = Column(String(120))
    first_seen = Column(DateTime, default=utcnow)
    text = Column(Text)                                        # çıkarılmış metin (özet için)
    summary = Column(Text)                                     # modelin özeti
    lecture_date = Column(Date)                                # hangi derse ait (tahmin)
    seen = Column(Boolean, default=False)                      # kullanıcı gördü
    explainer_md = Column(Text)                                # modelin ürettiği konu anlatımı (Markdown); "" = üretilemedi
    explainer_path = Column(String(400))                       # PDF dosya yolu (EXPLAINER_DIR altında)
    quiz_status = Column(String(10))                           # sorular: NULL = üretilmedi, "ok" = hazır, "none" = üretilemedi (metin yok)


class Question(Base):
    """Pekiştirme sorusu (Sorular sekmesi). İki kaynak:
    - lms_item_id: hocanın PDF'inden modelin ürettiği 15 soru (üniversite materyali: model çağrısı serbest).
    - week_n: bootcamp haftasının planından (konular + Mastery Gate) türetilen soru; MODEL YOK (bootcamp AI-free), cevabı resmi kaynakta."""
    __tablename__ = "questions"
    id = Column(Integer, primary_key=True)
    lms_item_id = Column(Integer, ForeignKey("lms_items.id"))
    week_n = Column(Integer, ForeignKey("weeks.n"))
    course_code = Column(String(16))
    idx = Column(Integer)                                      # sıra (1..15)
    kind = Column(String(10))                                  # recall | mcq | problem | explain (bootcamp)
    topic = Column(String(200))
    question = Column(Text)
    choices = Column(JSON)                                     # mcq: 4 şık
    answer = Column(Text)                                      # mcq: doğru şıkkın sırası ("0".."3"); diğerleri: örnek cevap
    explanation = Column(Text)                                 # neden doğru (1–3 cümle)
    user_answer = Column(Text)
    result = Column(Boolean)                                   # True bildim / False bilemedim / NULL cevaplanmadı
    answered_at = Column(DateTime)
    created_at = Column(DateTime, default=utcnow)


class Assignment(Base):
    """Ödev/quiz/sınav teslim tarihleri (LMS takvim + assign modülleri + mailden çıkarılanlar)."""
    __tablename__ = "assignments"
    id = Column(Integer, primary_key=True)
    course_code = Column(String(16), ForeignKey("courses.code"))
    source = Column(String(20))                                # lms_calendar | lms_assign | mail | manual
    source_key = Column(String(300), unique=True)
    title = Column(String(300))
    due = Column(DateTime)
    url = Column(String(500))
    description = Column(Text)
    status = Column(String(16), default="open")                # open | done | ignored
    created_at = Column(DateTime, default=utcnow)
    details = Column(Text)                                     # ödevin ne istediği (dosya/mail/LMS sayfasından; çözüm değil). NULL = henüz işlenmedi, "" = kaynak yok


class Mail(Base):
    __tablename__ = "mails"
    id = Column(Integer, primary_key=True)
    graph_id = Column(String(300), unique=True)
    received = Column(DateTime)
    sender = Column(String(300))
    subject = Column(String(500))
    preview = Column(Text)
    body_text = Column(Text)
    importance = Column(String(10))                            # modelin kararı: high | normal | low
    category = Column(String(30))                              # exam | assignment | schedule | admin | other
    summary = Column(Text)
    action = Column(Text)                                      # "yapılacak" varsa
    action_due = Column(DateTime)
    read = Column(Boolean, default=False)
    # Vize kampı (21 Ekim 2026, Kaan: "Outlook'a baksın, ders midterm konularını söyleyen varsa ona göre"): sınav duyurusu olan
    # mailden çıkarılan ders / sınav türü / tarih / konular. scope_checked: mail bu açıdan incelendi (bir daha modele sorulmaz).
    scope_checked = Column(Boolean)
    exam_course = Column(String(16))
    exam_kind = Column(String(16))                             # vize | quiz | final | other
    exam_at = Column(DateTime)
    exam_topics = Column(Text)                                 # JSON liste: ["Limits", "Derivative rules", ...]
    exam_note = Column(Text)                                   # yer, süre, izin verilenler (hesap makinesi vb.)


class Note(Base):
    """Önemli notlar sekmesi: sistemin ürettiği + kullanıcının yazdığı."""
    __tablename__ = "notes"
    id = Column(Integer, primary_key=True)
    created_at = Column(DateTime, default=utcnow)
    kind = Column(String(20))                                  # system | user
    course_code = Column(String(16))
    title = Column(String(300))
    body = Column(Text)
    pinned = Column(Boolean, default=False)
    ref_type = Column(String(20))                              # lms_item | mail | block
    ref_id = Column(Integer)


class Setting(Base):
    __tablename__ = "settings"
    key = Column(String(60), primary_key=True)
    value = Column(Text)


class SyncLog(Base):
    __tablename__ = "sync_log"
    id = Column(Integer, primary_key=True)
    at = Column(DateTime, default=utcnow)
    source = Column(String(20))
    ok = Column(Boolean)
    message = Column(Text)

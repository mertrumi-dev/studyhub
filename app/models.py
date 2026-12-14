from datetime import datetime, date, timezone
from sqlalchemy import (Column, Integer, String, Text, Boolean, Date, DateTime, ForeignKey, JSON, UniqueConstraint)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()

def utcnow():
        return datetime.now(timezone.utc).replace(tzinfo=None)

class Course(Base):
    __tablename__ = "courses"
    id = Column(Integer, primary_key=True)
    code = Column(String(16), unique=True, nullable=False)
    name = Column(String(200), nullable=False)
    lms_id = Column(Integer)
    instructor = Column(String(120))
    grading = Column(String(200))
    syllabus = Column(JSON)

class ClassSlot(Base):
        __tablename__ = "class_slots"
    id = Column(Integer, primary_key=True)
    course_code = Column(String(16), ForeignKey("courses.code"), nullable=False)
    weekday = Column(Integer, nullable=False)
    start = Column(String(5), nullable=False)
    end = Column(String(5), nullable=False)
    room = Column(String(120))
    biweekly = Column(Boolean, default=False)
    active = Column(Boolean, default=True)

class Attendance(Base):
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
    lab_week = Column(Boolean, default=False)
    lab2_week = Column(Boolean, default=False)
    kind = Column(String(10), default="content")

class Block(Base):
        __tablename__ = "blocks"
    id = Column(Integer, primary_key=True)
    week_n = Column(Integer, ForeignKey("weeks.n"), nullable=False)
    on_date = Column(Date, nullable=False)
    weekday = Column(Integer)
    kind = Column(String(16))
    time = Column(String(16))
    clock = Column(String(5))
    clock_user = Column(String(5))
    minutes = Column(Integer)
    role = Column(String(16))
    text = Column(Text)
    steps = Column(JSON)
    links = Column(JSON)
    how = Column(JSON)
    lab_note = Column(Text)
    summary = Column(Text)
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
    scores = Column(JSON)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

class LmsItem(Base):
        __tablename__ = "lms_items"
    id = Column(Integer, primary_key=True)
    course_code = Column(String(16), ForeignKey("courses.code"))
    cmid = Column(Integer, unique=True)
    modtype = Column(String(30))
    name = Column(String(300))
    url = Column(String(500))
    file_name = Column(String(300))
    file_url = Column(String(600))
    mime = Column(String(120))
    size = Column(Integer)
    section = Column(String(120))
    first_seen = Column(DateTime, default=utcnow)
    text = Column(Text)
    summary = Column(Text)
    lecture_date = Column(Date)
    seen = Column(Boolean, default=False)
    explainer_md = Column(Text)
    explainer_path = Column(String(400))
    quiz_status = Column(String(10))

class Question(Base):
        __tablename__ = "questions"
    id = Column(Integer, primary_key=True)
    lms_item_id = Column(Integer, ForeignKey("lms_items.id"))
    week_n = Column(Integer, ForeignKey("weeks.n"))
    course_code = Column(String(16))
    idx = Column(Integer)
    kind = Column(String(10))
    topic = Column(String(200))
    question = Column(Text)
    choices = Column(JSON)
    answer = Column(Text)
    explanation = Column(Text)
    user_answer = Column(Text)
    result = Column(Boolean)
    answered_at = Column(DateTime)
    created_at = Column(DateTime, default=utcnow)

class Assignment(Base):
        __tablename__ = "assignments"
    id = Column(Integer, primary_key=True)
    course_code = Column(String(16), ForeignKey("courses.code"))
    source = Column(String(20))
    source_key = Column(String(300), unique=True)
    title = Column(String(300))
    due = Column(DateTime)
    url = Column(String(500))
    description = Column(Text)
    status = Column(String(16), default="open")
    created_at = Column(DateTime, default=utcnow)
    details = Column(Text)

class Mail(Base):
    __tablename__ = "mails"
    id = Column(Integer, primary_key=True)
    graph_id = Column(String(300), unique=True)
    received = Column(DateTime)
    sender = Column(String(300))
    subject = Column(String(500))
    preview = Column(Text)
    body_text = Column(Text)
    importance = Column(String(10))
    category = Column(String(30))
    summary = Column(Text)
    action = Column(Text)
    action_due = Column(DateTime)
    read = Column(Boolean, default=False)

    scope_checked = Column(Boolean)
    exam_course = Column(String(16))
    exam_kind = Column(String(16))
    exam_at = Column(DateTime)
    exam_topics = Column(Text)
    exam_note = Column(Text)

class Note(Base):
        __tablename__ = "notes"
    id = Column(Integer, primary_key=True)
    created_at = Column(DateTime, default=utcnow)
    kind = Column(String(20))
    course_code = Column(String(16))
    title = Column(String(300))
    body = Column(Text)
    pinned = Column(Boolean, default=False)
    ref_type = Column(String(20))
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


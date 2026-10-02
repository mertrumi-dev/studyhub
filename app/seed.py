"""data/ klasöründeki JSON'ları veritabanına yükler. Tekrar çalıştırmak güvenlidir:
kullanıcı verisi (done, attendance, review, notlar) korunur; plan metinleri güncellenir."""
import json, os
from datetime import date
from .db import SessionLocal, init_db
from .models import Course, ClassSlot, Week, Block, Setting

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


def seed():
    init_db()
    s = SessionLocal()
    uni = json.load(open(os.path.join(DATA, "university.json"), encoding="utf-8"))
    weeks = json.load(open(os.path.join(DATA, "weeks.json"), encoding="utf-8"))

    for c in uni["courses"]:
        row = s.get(Course, None) if False else s.query(Course).filter_by(code=c["code"]).one_or_none()
        if not row:
            row = Course(code=c["code"]); s.add(row)
        row.name = c["name"]; row.lms_id = c.get("lms_id"); row.instructor = c.get("instructor"); row.grading = c.get("grading")
        row.syllabus = uni["syllabus"].get(c["code"])
    s.flush()

    if s.query(ClassSlot).count() == 0:
        for sl in uni["schedule"]:
            s.add(ClassSlot(course_code=sl["code"], weekday=sl["day"], start=sl["start"], end=sl["end"], room=sl.get("room"), biweekly=sl.get("biweekly", False)))

    for w in weeks:
        row = s.get(Week, w["n"])
        if not row:
            row = Week(n=w["n"]); s.add(row)
            row.lab_week = bool(w.get("lab_default"))
            # autoflush kapalı ve Week↔Block arasında relationship yok: SQLAlchemy insert sırasını bilmez.
            # PostgreSQL foreign key'i denetler (SQLite denetlemez), bu yüzden haftayı bloklardan önce yaz.
            s.flush()
        row.kind = w.get("kind", "content")
        for k in ("title", "dates", "template", "month", "semester", "badge", "plain", "goal", "why", "topics", "resources", "practice", "counts", "assignment", "project", "uni", "gate"):
            setattr(row, k, w[k])
        row.start = date.fromisoformat(w["start"])
        existing = {(b.on_date.isoformat(), b.time, b.kind): b for b in s.query(Block).filter_by(week_n=w["n"]).all()}
        for b in w["blocks"]:
            key = (b["date"], b["time"], b["kind"])
            row_b = existing.get(key)
            if not row_b:
                row_b = Block(week_n=w["n"], on_date=date.fromisoformat(b["date"]), time=b["time"], kind=b["kind"]); s.add(row_b)
            row_b.weekday = b["day"]; row_b.minutes = b["minutes"]; row_b.role = b.get("role", "")
            row_b.text = b["text"]; row_b.steps = b["steps"]; row_b.links = b["links"]; row_b.how = b["how"]; row_b.lab_note = b.get("lab_note")

    for k, v in (("semester_start", uni["semester_start"]), ("lab_start", uni["lab_start"]), ("calendar", json.dumps(uni["calendar"])), ("glossary", json.dumps(uni["glossary"], ensure_ascii=False)),
                 ("camps", json.dumps(uni.get("camps", []))), ("videos", json.dumps(uni.get("videos", {}), ensure_ascii=False)), ("video_map", json.dumps(uni.get("video_map", {}), ensure_ascii=False)), ("program_end", uni.get("program_end", ""))):
        st = s.get(Setting, k)
        if not st:
            s.add(Setting(key=k, value=v))
        else:
            st.value = v
    s.commit(); s.close()
    print("seed ok:", len(weeks), "weeks")


if __name__ == "__main__":
    seed()

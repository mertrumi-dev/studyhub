import json, os, re
from datetime import date
from .db import SessionLocal, init_db
from .models import Course, ClassSlot, Week, Block, Setting

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")

def _has_user_data(b):
    return bool(b.done or (b.note or "").strip() or b.clock_user)

def _norm(text):
        return re.sub(r"Telafi \d+/\d+", "Telafi", text or "").strip()

def seed(today=None):
    today = today or date.today()
    init_db()
    s = SessionLocal()
    uni = json.load(open(os.path.join(DATA, "university.json"), encoding="utf-8"))
    weeks = json.load(open(os.path.join(DATA, "weeks.json"), encoding="utf-8"))

    for c in uni["courses"]:
        row = s.get(Course, None) if False else s.query(Course).filter_by(code=c["code"]).one_or_none()
        if not row:
            row = Course(code=c["code"])
            s.add(row)
        row.name = c["name"]
        row.lms_id = c.get("lms_id")
        row.instructor = c.get("instructor")
        row.grading = c.get("grading")
        row.syllabus = uni["syllabus"].get(c["code"])
    s.flush()

    if s.query(ClassSlot).count() == 0:
        for sl in uni["schedule"]:
            s.add(ClassSlot(course_code=sl["code"], weekday=sl["day"], start=sl["start"], end=sl["end"], room=sl.get("room"), biweekly=sl.get("biweekly", False)))

    removed = kept = 0

    plan_start = date.fromisoformat(uni.get("plan_start") or min(w["start"] for w in weeks))

    version = uni.get("plan_version")
    st_ver = s.get(Setting, "plan_version")
    reset = bool(version) and (st_ver is None or st_ver.value != version)

    carry = uni.get("reset_progress") != version
    for w in weeks:
        row = s.get(Week, w["n"])
        if not row:
            row = Week(n=w["n"])
            s.add(row)
            row.lab_week = bool(w.get("lab_default"))
            row.lab2_week = bool(w.get("lab2_default"))

            s.flush()
        row.kind = w.get("kind", "content")
        for k in ("title", "dates", "template", "month", "semester", "badge", "plain", "goal", "why", "topics", "resources", "practice", "counts", "assignment", "project", "uni", "gate"):
            setattr(row, k, w[k])
        new_start = date.fromisoformat(w["start"])
        if reset or (row.start and row.start != new_start):
            row.lab_week = bool(w.get("lab_default"))
            row.lab2_week = bool(w.get("lab2_default"))
        row.start = new_start

        rows = [r for r in s.query(Block).filter_by(week_n=w["n"]).all() if not str(r.time or "").startswith("a")]

        keep = lambda r: carry or (r.week_n > 100 and r.on_date >= plan_start)
        user = {_norm(r.text): r for r in rows if _has_user_data(r) and keep(r)} if reset else {}
        existing = {(r.on_date.isoformat(), r.time, r.kind): r for r in rows if not (reset and _has_user_data(r))}
        used = set()
        for b in w["blocks"]:
            key = (b["date"], b["time"], b["kind"])
            row_b = user.pop(_norm(b["text"]), None)
            if row_b:
                row_b.on_date = date.fromisoformat(b["date"])
                row_b.time = b["time"]
            else:
                row_b = existing.pop(key, None)
            if not row_b:
                if rows and not reset and date.fromisoformat(b["date"]) < today:
                    continue
                row_b = Block(week_n=w["n"], on_date=date.fromisoformat(b["date"]), time=b["time"], kind=b["kind"])
                s.add(row_b)
            used.add(id(row_b))
            row_b.weekday = b["day"]
            row_b.minutes = b["minutes"]
            row_b.role = b.get("role", "")
            row_b.clock = b.get("clock") or None
            row_b.text = b["text"]
            row_b.steps = b["steps"]
            row_b.links = b["links"]
            row_b.how = b["how"]
            row_b.lab_note = b.get("lab_note")
        for old in rows:
            if id(old) in used or (not reset and plan_start <= old.on_date < today):
                continue
            if _has_user_data(old) and keep(old):
                kept += 1
                if reset and not str(old.time).startswith("k"):
                    old.time = f"k{old.id}"
            else:
                s.delete(old)
                removed += 1

    for k, v in (("semester_start", uni["semester_start"]), ("lab_start", uni["lab_start"]), ("calendar", json.dumps(uni["calendar"])), ("glossary", json.dumps(uni["glossary"], ensure_ascii=False)),
                 ("camps", json.dumps(uni.get("camps", []))), ("videos", json.dumps(uni.get("videos", {}), ensure_ascii=False)), ("video_map", json.dumps(uni.get("video_map", {}), ensure_ascii=False)), ("program_end", uni.get("program_end", "")),
                 ("plan_start", plan_start.isoformat()), ("plan_version", version or "")):
        st = s.get(Setting, k)
        if not st:
            s.add(Setting(key=k, value=v))
        else:
            st.value = v
    s.commit()
    s.close()
    print("seed ok:", len(weeks), "weeks", "| plan baştan kuruldu: " + version if reset else "",
          f"| plandan çıkan blok: {removed} silindi, {kept} korundu (bitti/notlu)" if removed or kept else "")

if __name__ == "__main__":
    seed()


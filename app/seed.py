"""data/ klasöründeki JSON'ları veritabanına yükler. Tekrar çalıştırmak güvenlidir:
kullanıcı verisi (done, attendance, review, notlar) korunur; plan metinleri güncellenir.

Plan değişince (blok saatleri kayınca) geçmiş günler olduğu gibi kalır, bugünden itibaren yeni plan geçerli olur:
- bugünden önceki bir günde yeni saatli blok eklenmez (o haftanın blokları zaten varsa),
- bugün ve sonrasında planda artık olmayan bloklar silinir; ama "bitti" işaretli ya da notlu olan blok silinmez,
- planın ilk gününden önceki bloklar (plan ileri kaydırıldıysa) geçmişte olsalar da aynı kuralla silinir,
- university.json'daki plan_version değiştiyse plan baştan kurulur: geçmiş günler de yeni plana göre yazılır (bitti/notlu bloklar hariç)."""
import json, os, re
from datetime import date
from .db import SessionLocal, init_db
from .models import Course, ClassSlot, Week, Block, Setting, GateCheck, Review, Question

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


def _has_user_data(b):
    return bool(b.done or (b.note or "").strip() or b.clock_user)


def _norm(text):
    """Görev kimliği: "Telafi 4/43" ile "Telafi 2/61" aynı ders olabilir; numara karşılaştırmaya girmez."""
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
            row = Course(code=c["code"]); s.add(row)
        row.name = c["name"]; row.lms_id = c.get("lms_id"); row.instructor = c.get("instructor"); row.grading = c.get("grading")
        row.syllabus = uni["syllabus"].get(c["code"])
    s.flush()

    if s.query(ClassSlot).count() == 0:
        for sl in uni["schedule"]:
            s.add(ClassSlot(course_code=sl["code"], weekday=sl["day"], start=sl["start"], end=sl["end"], room=sl.get("room"), biweekly=sl.get("biweekly", False)))

    removed = kept = 0
    # Planın ilk günü: bundan önceki bloklar plan dışıdır (ör. plan 5 Ekim'den 6 Ekim'e kaydırıldı); geçmişte kalsalar da silinir.
    plan_start = date.fromisoformat(uni.get("plan_start") or min(w["start"] for w in weeks))
    # Plan sürümü değiştiyse (plan baştan kuruldu): geçmiş günler de dondurulmaz, yeni plana göre yeniden yazılır;
    # lab haftaları varsayılana döner. Kullanıcı verisi olan (bitti/notlu) bloklar yine silinmez.
    version = uni.get("plan_version")
    st_ver = s.get(Setting, "plan_version")
    reset = bool(version) and (st_ver is None or st_ver.value != version)
    # İlerleme yalnızca "reset_progress" ile işaretlenmiş plan sürümüne geçerken sıfırlanır; sonraki sürümlerde yine taşınır.
    carry = uni.get("reset_progress") != version
    for w in weeks:
        row = s.get(Week, w["n"])
        if not row:
            row = Week(n=w["n"]); s.add(row)
            row.lab_week = bool(w.get("lab_default")); row.lab2_week = bool(w.get("lab2_default"))
            # autoflush kapalı ve Week↔Block arasında relationship yok: SQLAlchemy insert sırasını bilmez.
            # PostgreSQL foreign key'i denetler (SQLite denetlemez), bu yüzden haftayı bloklardan önce yaz.
            s.flush()
        row.kind = w.get("kind", "content")
        for k in ("title", "dates", "template", "month", "semester", "badge", "plain", "goal", "why", "topics", "resources", "practice", "counts", "assignment", "project", "uni", "gate"):
            setattr(row, k, w[k])
        new_start = date.fromisoformat(w["start"])
        if reset or (row.start and row.start != new_start):
            row.lab_week = bool(w.get("lab_default"))           # hafta başka tarihe kaydı: eski lab seçimi o tarihe aitti
            row.lab2_week = bool(w.get("lab2_default"))
        row.start = new_start
        # "a<id>" anahtarlı bloklar plandan değil, "Katılmadım" işaretinden gelen telafiler (app.auto_catchup): seed dokunmaz.
        rows = [r for r in s.query(Block).filter_by(week_n=w["n"]).all() if not str(r.time or "").startswith("a")]
        # Plan baştan kurulunca (reset) görevlerin sırası/numarası değişebilir. Bitti/notlu/saati değişmiş bir blok, aynı göreve
        # (numarası hariç aynı metin) taşınır; başka bir görevin üzerine asla yazılmaz (yoksa "bitti" işareti yanlış göreve geçer).
        # Yeni planda karşılığı olmayan böyle bloklar silinmez; anahtarı "k<id>" yapılır ki sonraki seed'lerde plan bloğuyla çakışmasın.
        # carry False (21 Ekim 2026, Kaan: "sistemi tamamen sıfırla", "bootcamp'i sıfırla"): plan sıfırdan başlar; plan
        # başlangıcından önceki bitti/notlu bloklar yeni göreve taşınmaz ve silinir (yoksa Hafta 1'de eski "bitti" görünürdü).
        # Kamp başladıktan sonra işaretlenen kamp görevleri korunur; eski plandan gelen bootcamp/telafi ilerlemesi sıfırlanır.
        keep = lambda r: carry or (r.week_n > 100 and r.on_date >= plan_start)     # yalnızca kamp haftalarında, plan başladıktan sonra
        user = {_norm(r.text): r for r in rows if _has_user_data(r) and keep(r)} if reset else {}
        existing = {(r.on_date.isoformat(), r.time, r.kind): r for r in rows if not (reset and _has_user_data(r))}
        used = set()
        for b in w["blocks"]:
            key = (b["date"], b["time"], b["kind"])
            row_b = user.pop(_norm(b["text"]), None)
            if row_b:
                row_b.on_date = date.fromisoformat(b["date"]); row_b.time = b["time"]
            else:
                row_b = existing.pop(key, None)
            if not row_b:
                if rows and not reset and date.fromisoformat(b["date"]) < today:
                    continue                                   # geçmiş gün: eski plan tarihte kalsın
                row_b = Block(week_n=w["n"], on_date=date.fromisoformat(b["date"]), time=b["time"], kind=b["kind"]); s.add(row_b)
            used.add(id(row_b))
            row_b.weekday = b["day"]; row_b.minutes = b["minutes"]; row_b.role = b.get("role", ""); row_b.clock = b.get("clock") or None
            row_b.text = b["text"]; row_b.steps = b["steps"]; row_b.links = b["links"]; row_b.how = b["how"]; row_b.lab_note = b.get("lab_note")
        for old in rows:
            if id(old) in used or (not reset and plan_start <= old.on_date < today):
                continue
            if _has_user_data(old) and keep(old):
                kept += 1                                      # kullanıcı verisi var (bitti/not/saat): silme, anahtarını ayır
                if reset and not str(old.time).startswith("k"):
                    old.time = f"k{old.id}"
            else:
                s.delete(old); removed += 1

    # Planda artık olmayan haftalar (6 Kasım 2026: plan 9 Kasım'da bootcamp Hafta 1 ile başlıyor, vize kampı haftaları 104–106
    # plandan çıktı). Kalsalar Hafta sekmesinde ve ileri/geri gezinmede eski kamp görünürdü. İlerleme taşınıyorsa (carry)
    # bitti/notlu bloğu olan hafta korunur; sıfırlamada hepsi silinir. Block/GateCheck/Review/Question önce silinir (PostgreSQL FK).
    plan_ns = {w["n"] for w in weeks}
    dropped = 0
    for row in s.query(Week).filter(~Week.n.in_(plan_ns)).all():
        if carry and any(_has_user_data(b) for b in s.query(Block).filter_by(week_n=row.n)):
            continue
        for M in (Block, GateCheck, Review, Question):
            s.query(M).filter_by(week_n=row.n).delete(synchronize_session=False)
        s.delete(row); dropped += 1
    s.flush()

    for k, v in (("semester_start", uni["semester_start"]), ("lab_start", uni["lab_start"]), ("calendar", json.dumps(uni["calendar"])), ("glossary", json.dumps(uni["glossary"], ensure_ascii=False)),
                 ("camps", json.dumps(uni.get("camps", []))), ("videos", json.dumps(uni.get("videos", {}), ensure_ascii=False)), ("video_map", json.dumps(uni.get("video_map", {}), ensure_ascii=False)), ("program_end", uni.get("program_end", "")),
                 ("plan_start", plan_start.isoformat()), ("plan_version", version or "")):
        st = s.get(Setting, k)
        if not st:
            s.add(Setting(key=k, value=v))
        else:
            st.value = v
    s.commit(); s.close()
    print("seed ok:", len(weeks), "weeks", "| plan baştan kuruldu: " + version if reset else "",
          f"| plandan çıkan blok: {removed} silindi, {kept} korundu (bitti/notlu)" if removed or kept else "",
          f"| plandan çıkan hafta: {dropped} silindi" if dropped else "")


if __name__ == "__main__":
    seed()

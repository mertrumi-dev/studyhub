import os, json, re
from datetime import date, datetime, timedelta
from functools import wraps
from flask import Flask, jsonify, request, send_from_directory, Response
from sqlalchemy import func
from .db import SessionLocal, init_db
from .models import (Course, ClassSlot, Attendance, Week, Block, GateCheck, Review, LmsItem, Assignment, Mail, Note, Setting, SyncLog, Question, utcnow)

DAYNAMES = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
AYLAR = ["", "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]


def _ai():
    """Model anahtarı var mı (Gemini ya da Claude; seçim worker/llm.py'de)."""
    from worker import llm
    return llm.enabled()


def create_app():
    app = Flask(__name__, static_folder="static", static_url_path="/static")
    init_db()
    password = os.environ.get("APP_PASSWORD", "")

    def auth_required(f):
        @wraps(f)
        def w(*a, **k):
            if password:
                auth = request.authorization
                if not auth or auth.password != password:
                    return Response("Giriş gerekli", 401, {"WWW-Authenticate": 'Basic realm="studyhub"'})
            return f(*a, **k)
        return w

    @app.teardown_appcontext
    def remove_session(exc=None):
        SessionLocal.remove()

    # ---------- yardımcılar ----------
    def setting(s, key, default=None):
        st = s.get(Setting, key)
        return st.value if st else default

    def _details(raw):
        """Assignment.details JSON metni → sözlük (bozuk/boşsa None)."""
        try:
            return json.loads(raw) if raw else None
        except ValueError:
            return None

    def uni_week_of(s, d):
        start = date.fromisoformat(setting(s, "semester_start", "2026-09-14"))
        return (d - start).days // 7 + 1

    def week_of(s, d):
        return s.query(Week).filter(Week.start <= d).order_by(Week.start.desc()).first()

    # İki lab dönüşümlü (iki haftada bir): hangi lab hangi hafta bayrağına bağlı.
    LAB_FLAG = {"PHYL1001": "lab_week", "PHYL1002": "lab2_week"}

    def lab_on(w, code):
        return bool(w and getattr(w, LAB_FLAG.get(code, "lab_week")))

    def ser_block(b):
        return dict(id=b.id, week_n=b.week_n, date=b.on_date.isoformat(), weekday=b.weekday, kind=b.kind, time=b.time, clock=b.clock, clock_user=b.clock_user,
                    start=b.clock_user or b.clock or "", minutes=b.minutes, role=b.role, text=b.text,
                    steps=b.steps or [], links=b.links or [], how=b.how or [], lab_note=b.lab_note, summary=b.summary, done=bool(b.done), note=b.note)

    def ser_item(i):
        return dict(id=i.id, course=i.course_code, cmid=i.cmid, modtype=i.modtype, name=i.name, url=i.url, file_name=i.file_name, file_url=i.file_url, mime=i.mime,
                    section=i.section, first_seen=i.first_seen.isoformat() if i.first_seen else None, summary=i.summary, lecture_date=i.lecture_date.isoformat() if i.lecture_date else None, seen=bool(i.seen),
                    explainer=bool(i.explainer_path), explainer_url=(f"/api/lms/{i.id}/explainer" if i.explainer_path else None),
                    quiz=i.quiz_status, quizable=quiz_ok(i))

    def quiz_ok(i):
        from worker.quiz import eligible
        return eligible(i)

    def ser_q(q):
        return dict(id=q.id, idx=q.idx, kind=q.kind, topic=q.topic, question=q.question, choices=q.choices, answer=q.answer, explanation=q.explanation,
                    user_answer=q.user_answer, result=q.result)

    def q_stats(rows):
        """[(result, ...)] → toplam / cevaplanan / doğru."""
        return dict(total=len(rows), answered=sum(1 for r in rows if r is not None), correct=sum(1 for r in rows if r is True))

    # Ders çalışması bloğunun metninde geçen derslerin LMS'teki son dosyaları (özet / konu anlatımı) bloğa bağlanır.
    COURSE_PATTERNS = [("MATH1001", r"Matematik I\b"), ("PHYS1001", r"Fizik I\b"), ("PHYS1002", r"Fizik II\b"),
                       ("CS1001", r"CS 1001"), ("CS1011", r"CS 1011|Etik"), ("ENEN1001", r"İngilizce")]

    def materials_for(s, text, cache, per_course=2):
        out = []
        for code, pat in COURSE_PATTERNS:
            if not re.search(pat, text or ""):
                continue
            if code not in cache:
                q = (s.query(LmsItem).filter(LmsItem.course_code == code, (LmsItem.summary != None) | (LmsItem.explainer_path != None))
                     .order_by(LmsItem.first_seen.desc()).limit(per_course).all())
                cache[code] = [ser_item(i) for i in q]
            out += cache[code]
        return out

    def topic_overrides(s):
        """Derste gerçekte işlenen konu (Kaan ders kartından düzeltir): {"CS1001": {"4": "Chapter 4: while"}}. Syllabus'tan önce gelir."""
        try:
            return json.loads(setting(s, "topic_override", "{}") or "{}")
        except ValueError:
            return {}

    def pick_items(s, code, uw, topic, n=3):
        """Ders kartındaki LMS dosyaları: önce bu haftaya/bölüme ait olanlar (adında ya da bölüm başlığında "Week 4", "Hafta 4",
        konu "Chapter 4" ise "Chapter 4"/"Ch4" geçen), sonra en yeniler. Eski haftanın slaytı en üste çıkmasın."""
        pats = [rf"\b(week|hafta)\s*0?{uw}\b", rf"\b0?{uw}\.?\s*(hafta|week)\b"]
        m = re.search(r"chapter\s*(\d+)", topic or "", re.I)
        if m:
            pats.append(rf"\b(chapter|ch\.?|bölüm)\s*0?{m.group(1)}\b")
        rx = re.compile("|".join(pats), re.I)
        q = s.query(LmsItem).filter_by(course_code=code).order_by(LmsItem.first_seen.desc()).limit(40).all()
        return sorted(q, key=lambda i: 0 if rx.search(f"{i.name or ''} {i.section or ''}") else 1)[:n]   # sorted kararlı: eşitlerde yenilik sırası korunur

    def exam_scopes(s):
        """{ders kodu: [duyuru, ...]}: mailden çıkarılan sınav tarihi/konuları (worker exam_scope_pending), en yeni önce, ders başına en çok 3."""
        out = {}
        for m in s.query(Mail).filter(Mail.exam_course != None).order_by(Mail.received.desc()).limit(60).all():
            lst = out.setdefault(m.exam_course, [])
            if len(lst) >= 3:
                continue
            try:
                topics = json.loads(m.exam_topics or "[]")
            except ValueError:
                topics = []
            lst.append(dict(kind=m.exam_kind, at=m.exam_at.isoformat() if m.exam_at else None, topics=topics, note=m.exam_note,
                            subject=m.subject, sender=m.sender, received=m.received.isoformat() if m.received else None))
        return out

    def camp_course(text):
        """Kamp görevinin dersi: metin ders adıyla başlar ("Fizik I — konu 2/6 (üni W3): ...")."""
        head = (text or "")[:40]
        return next((code for code, pat in COURSE_PATTERNS if re.match(pat, head)), None)

    # Kaan (8 Ekim): "katılmadığım dersleri otomatik olarak telafiye alsın, katıldıklarıma karışmasın".
    # Ders kartında "Katılmadım" → o ders saati için bir Telafi görevi (role=catchup, anahtarı "a<yoklama id>"); dersin
    # gününe yazılır, bitmezse ertesi günlerde "önceki günden kalan telafi" olarak Bugün'ün başına gelir. "Katıldım"a ya da
    # boşa dönülürse, bitmemiş/notsuz görev silinir. Lablar telafi edilmez. Planın telafi kuyruğunun kapsadığı günlerde
    # (planlı son telafi gününe kadar) ders zaten kuyrukta olduğu için ikinci görev açılmaz.
    def auto_catchup(s, att):
        key = f"a{att.id}"
        b = s.query(Block).filter_by(on_date=att.on_date, time=key).one_or_none()
        if att.attended is not False:
            if b and not (b.done or (b.note or "").strip() or b.clock_user):
                s.delete(b); return "removed"
            return None
        if b:
            return "exists"
        sl = s.get(ClassSlot, att.slot_id)
        if not sl or sl.biweekly:
            return None
        last = s.query(func.max(Block.on_date)).filter(Block.role.in_(("catchup", "camp")), ~Block.time.like("a%")).scalar()
        if last and att.on_date <= last:
            return "planned"
        w = week_of(s, att.on_date)
        if not w:
            return None
        c = s.query(Course).filter_by(code=sl.course_code).one_or_none()
        name = c.name if c else sl.course_code
        uw = uni_week_of(s, att.on_date)
        topic = topic_overrides(s).get(sl.course_code, {}).get(str(uw)) or ((c.syllabus or {}).get(str(uw)) if c else None)
        try:
            vids = json.loads(setting(s, "video_map", "{}") or "{}").get(sl.course_code, {}).get(str(uw), [])[:2]
        except ValueError:
            vids = []
        head = f"Telafi — {name}, üni W{uw}: {att.on_date.day} {AYLAR[att.on_date.month]} {DAYNAMES[att.on_date.weekday()]} {sl.start} dersi (katılmadın)."
        steps = [head, f"Konu: {topic}." if topic else "Konu: LMS'te o haftanın bölümündeki dosyalara ve duyurulara bak.",
                 "LMS'teki o haftanın dosyasını/slaytını oku" + (", videoyu izle" if vids else "") + "; örnekleri kapatıp kendin çöz (kod dersiyse bakmadan yazıp çalıştır).",
                 "Bitti sayılır: konuyu 5 maddede bakmadan anlatabiliyorsun. Anlamadığın yeri bir sonraki derste sor; derste ödev/duyuru verildiyse bir arkadaşına sor."]
        s.add(Block(week_n=w.n, on_date=att.on_date, weekday=att.on_date.weekday(), kind="uni_study", time=key, minutes=60, role="catchup",
                    text=" ".join(steps), steps=steps, links=[[t, u, ""] for t, u in vids], how=[]))
        return "added"

    def day_payload(s, d):
        wd = d.weekday()
        uw = uni_week_of(s, d)
        wk = week_of(s, d)
        holiday = s.query(Block.id).filter_by(on_date=d, kind="holiday").first() is not None   # resmi tatil: ders/lab yok
        slots = [] if holiday else s.query(ClassSlot).filter_by(weekday=wd, active=True).order_by(ClassSlot.start).all()
        classes = []
        overrides = topic_overrides(s)
        for sl in slots:
            if sl.biweekly and not lab_on(wk, sl.course_code):
                continue
            c = s.query(Course).filter_by(code=sl.course_code).one_or_none()
            att = s.query(Attendance).filter_by(slot_id=sl.id, on_date=d).one_or_none()
            syl = (c.syllabus or {}).get(str(uw)) if c and c.syllabus else None
            topic = overrides.get(sl.course_code, {}).get(str(uw)) or syl
            items = [ser_item(i) for i in pick_items(s, sl.course_code, uw, topic)] if c else []
            classes.append(dict(slot_id=sl.id, code=sl.course_code, name=c.name if c else sl.course_code, start=sl.start, end=sl.end, room=sl.room, biweekly=sl.biweekly,
                                attended=None if not att else att.attended, note=att.note if att else None, uni_week=uw, topic=topic, topic_edited=topic != syl, latest=items))
        blocks = [ser_block(b) for b in s.query(Block).filter_by(on_date=d).order_by(Block.time).all()]
        # Önce telafi (Kaan, 8 Ekim): geçmiş günlerden kalan bitmemiş telafiler bugünün başına gelir; telafi kuyruğu
        # bitmeden günlük tekrar/hazırlık (rolü boş okul çalışması) gösterilmez. Yalnızca bugün için; geçmiş günler olduğu gibi.
        held = 0
        if d == date.today():
            try:
                first_day = date.fromisoformat(setting(s, "plan_start", "") or "")     # plan sıfırlandıysa eski kalanlar gelmez
            except ValueError:
                first_day = None
            # Vize kampı (21 Ekim): kamp görevleri de (role "camp") aynı şekilde; ders sırası bozulmasın diye kalan görev önce gelir.
            late = [ser_block(b) for b in s.query(Block).filter(Block.role.in_(("catchup", "camp")), Block.on_date >= (first_day or d), Block.on_date < d, Block.done.isnot(True))
                    .order_by(Block.on_date, Block.time).all()]
            for b in late:
                b["overdue"] = True; b["start"] = b["clock_user"] or ""      # başka günün saati bugün geçerli değil: Kaan saat verir
            if late:
                keep = [b for b in blocks if not (b["kind"] == "uni_study" and not b["role"])]
                held = len(blocks) - len(keep)
                blocks = late + keep
        blocks.sort(key=lambda b: (b["start"] or "", b["time"] or ""))      # saate göre; saatsizler (kalan telafiler) en üstte
        cache = {}; scopes = None; overrides = topic_overrides(s)
        for b in blocks:
            code = camp_course(b["text"]) if b["role"] == "camp" else None
            if code:
                # Kamp görevi: o dersin o haftasına ait LMS dosyaları (konu anlatımı PDF'i, özet, sorular) + mailde duyurulan sınav kapsamı
                m = re.search(r"üni W(\d+)", b["text"])
                c = s.query(Course).filter_by(code=code).one_or_none()
                uwk = int(m.group(1)) if m else None
                topic = overrides.get(code, {}).get(str(uwk)) or ((c.syllabus or {}).get(str(uwk)) if c and uwk else None)
                b["course"] = code
                b["materials"] = [ser_item(i) for i in pick_items(s, code, uwk, topic)] if uwk else materials_for(s, b["text"], cache)
                scopes = exam_scopes(s) if scopes is None else scopes
                b["exam_scope"] = scopes.get(code, [])
            elif b["kind"] == "uni_study":
                b["materials"] = materials_for(s, b["text"], cache)
        w = wk
        lab_today = [c["code"] for c in classes if c["biweekly"]]
        labs_week = [n for code, n in (("PHYL1001", "Fizik I Lab (Pzt)"), ("PHYL1002", "Fizik II Lab (Per)")) if lab_on(w, code)]
        first = setting(s, "plan_start", None) or (lambda m: m.isoformat() if m else None)(s.query(func.min(Week.start)).scalar())
        return dict(date=d.isoformat(), dayname=DAYNAMES[wd], plan_start=first, uni_week=uw, lab_week=bool(labs_week), labs_week=labs_week, lab_today=lab_today, week_n=w.n if w else None, week_title=w.title if w else None, classes=classes, blocks=blocks, held=held)

    # ---------- sağlık kontrolü (şifresiz; yalnızca sayılar, gizli bilgi yok) ----------
    @app.get("/healthz")
    def healthz():
        s = SessionLocal()
        try:
            weeks = s.query(func.count(Week.n)).scalar()
            last = s.query(SyncLog).order_by(SyncLog.at.desc()).first()
            return jsonify(ok=True, db=True, weeks=weeks, last_sync=(last.at.isoformat() + "Z") if last else None,
                           last_sync_ok=(bool(last.ok) if last else None))
        except Exception as e:
            return jsonify(ok=False, db=False, error=type(e).__name__), 503

    # ---------- statik ----------
    @app.get("/")
    @auth_required
    def index():
        return send_from_directory(app.static_folder, "index.html")

    # ---------- gün / hafta ----------
    @app.get("/api/day")
    @auth_required
    def api_day():
        s = SessionLocal()
        d = date.fromisoformat(request.args.get("date")) if request.args.get("date") else date.today()
        return jsonify(day_payload(s, d))

    @app.get("/api/week")
    @auth_required
    def api_week():
        s = SessionLocal()
        if request.args.get("n"):
            w = s.get(Week, int(request.args["n"]))
        else:
            w = week_of(s, date.fromisoformat(request.args.get("date")) if request.args.get("date") else date.today()) or s.get(Week, 1)
        if not w:
            return jsonify({"error": "week not found"}), 404
        days = []
        start = w.start
        for i in range(7):
            days.append(day_payload(s, start + timedelta(days=i)))
        gates = {g.idx: g.checked for g in s.query(GateCheck).filter_by(week_n=w.n).all()}
        rv = s.get(Review, w.n)
        review = None if not rv else dict(hours=rv.hours, problems=rv.problems, hard=rv.hard, cannot=rv.cannot, errors=rv.errors, gate=rv.gate, scores=rv.scores or {})
        return jsonify(dict(n=w.n, title=w.title, dates=w.dates, start=w.start.isoformat(), badge=w.badge, month=w.month, plain=w.plain, goal=w.goal, why=w.why,
                            topics=w.topics, resources=w.resources, practice=w.practice, counts=w.counts, assignment=w.assignment, project=w.project, uni=w.uni,
                            gate=[dict(idx=i, text=g, checked=bool(gates.get(i))) for i, g in enumerate(w.gate or [])], lab_week=bool(w.lab_week), lab2_week=bool(w.lab2_week), review=review, days=days,
                            kind=w.kind or "content", prev_n=(lambda p: p.n if p else None)(s.query(Week).filter(Week.start < w.start).order_by(Week.start.desc()).first()),
                            next_n=(lambda p: p.n if p else None)(s.query(Week).filter(Week.start > w.start).order_by(Week.start.asc()).first()),
                            total=s.query(Week).count()))

    @app.get("/api/weeks")
    @auth_required
    def api_weeks():
        """Yıl haritası için hafif liste: her takvim haftasının türü ve başlangıcı."""
        s = SessionLocal()
        return jsonify([dict(n=w.n, kind=w.kind or "content", semester=w.semester, start=w.start.isoformat(), title=w.title, dates=w.dates)
                        for w in s.query(Week).order_by(Week.start).all()])

    @app.post("/api/week/<int:n>/lab")
    @auth_required
    def api_week_lab(n):
        s = SessionLocal(); w = s.get(Week, n); j = request.json or {}
        for k in ("lab_week", "lab2_week"):
            if k in j:
                setattr(w, k, bool(j[k]))
        s.commit()
        return jsonify(ok=True)

    @app.post("/api/block/<int:bid>")
    @auth_required
    def api_block(bid):
        s = SessionLocal(); b = s.get(Block, bid); j = request.json or {}
        if not b:
            s.close(); return jsonify(error="blok yok"), 404
        if "done" in j:
            b.done = bool(j["done"]); b.done_at = utcnow() if b.done else None
        if "note" in j:
            b.note = j["note"]
        if "clock" in j:                                        # Kaan görevin saatini değiştirir; "" → planın saatine dön
            c = (j["clock"] or "").strip()
            if c and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", c):
                s.close(); return jsonify(error="saat HH:MM olmalı"), 400
            b.clock_user = c or None
        s.commit(); return jsonify(ser_block(b))

    @app.post("/api/topic")
    @auth_required
    def api_topic():
        """Ders kartında "Bu hafta işlenen konu"yu düzelt: {"code": "CS1001", "week": 4, "topic": "Chapter 4: while"} ("" → syllabus'a dön)."""
        s = SessionLocal(); j = request.json or {}
        code, week, topic = str(j.get("code") or ""), str(int(j.get("week") or 0)), (j.get("topic") or "").strip()[:200]
        if not code or week == "0":
            return jsonify(error="code ve week gerekli"), 400
        ov = topic_overrides(s)
        if topic:
            ov.setdefault(code, {})[week] = topic
        else:
            ov.get(code, {}).pop(week, None)
        st = s.get(Setting, "topic_override")
        if st:
            st.value = json.dumps(ov, ensure_ascii=False)
        else:
            s.add(Setting(key="topic_override", value=json.dumps(ov, ensure_ascii=False)))
        s.commit(); return jsonify(ok=True)

    @app.post("/api/attendance")
    @auth_required
    def api_attendance():
        s = SessionLocal(); j = request.json
        d = date.fromisoformat(j["date"])
        att = s.query(Attendance).filter_by(slot_id=j["slot_id"], on_date=d).one_or_none()
        if not att:
            att = Attendance(slot_id=j["slot_id"], on_date=d); s.add(att)
        if "attended" in j: att.attended = j["attended"]
        if "note" in j: att.note = j["note"]
        s.flush()
        catchup = auto_catchup(s, att) if "attended" in j else None
        s.commit(); return jsonify(ok=True, catchup=catchup)

    @app.post("/api/gate")
    @auth_required
    def api_gate():
        s = SessionLocal(); j = request.json
        g = s.query(GateCheck).filter_by(week_n=j["week_n"], idx=j["idx"]).one_or_none()
        if not g:
            g = GateCheck(week_n=j["week_n"], idx=j["idx"]); s.add(g)
        g.checked = bool(j["checked"]); s.commit(); return jsonify(ok=True)

    @app.post("/api/review/<int:n>")
    @auth_required
    def api_review(n):
        s = SessionLocal(); j = request.json or {}
        rv = s.get(Review, n)
        if not rv:
            rv = Review(week_n=n); s.add(rv)
        for k in ("hours", "problems", "hard", "cannot", "errors", "gate", "scores"):
            if k in j: setattr(rv, k, j[k])
        s.commit(); return jsonify(ok=True)

    @app.get("/api/reviews")
    @auth_required
    def api_reviews():
        s = SessionLocal()
        out = []
        for rv in s.query(Review).order_by(Review.week_n).all():
            w = s.get(Week, rv.week_n)
            done = s.query(func.count(Block.id)).filter(Block.week_n == rv.week_n, Block.kind == "bootcamp", Block.done == True).scalar()
            total = s.query(func.count(Block.id)).filter(Block.week_n == rv.week_n, Block.kind == "bootcamp").scalar()
            out.append(dict(week_n=rv.week_n, title=w.title if w else "", dates=w.dates if w else "", hours=rv.hours, problems=rv.problems, hard=rv.hard, cannot=rv.cannot, errors=rv.errors, gate=rv.gate, scores=rv.scores or {}, blocks_done=done, blocks_total=total))
        return jsonify(out)

    # ---------- ödevler ----------
    @app.get("/api/assignments")
    @auth_required
    def api_assignments():
        s = SessionLocal()
        q = s.query(Assignment).order_by(Assignment.due.asc().nullslast() if hasattr(Assignment.due.asc(), 'nullslast') else Assignment.due.asc())
        return jsonify([dict(id=a.id, course=a.course_code, source=a.source, title=a.title, due=a.due.isoformat() if a.due else None, url=a.url, description=a.description, status=a.status, details=_details(a.details)) for a in q.all()])

    @app.post("/api/assignments")
    @auth_required
    def api_assignment_add():
        s = SessionLocal(); j = request.json
        title = (j.get("title") or "").strip()
        if not title:
            return jsonify(error="başlık gerekli"), 400
        # "Ders yok" seçilince arayüz "" gönderir; foreign key için boş kod yerine NULL yaz (PostgreSQL "" kodunu reddeder).
        a = Assignment(course_code=j.get("course") or None, source="manual", source_key=f"manual:{utcnow().timestamp()}", title=title, due=datetime.fromisoformat(j["due"]) if j.get("due") else None, description=j.get("description"))
        s.add(a); s.commit(); return jsonify(id=a.id)

    @app.post("/api/assignments/<int:aid>")
    @auth_required
    def api_assignment_status(aid):
        s = SessionLocal(); a = s.get(Assignment, aid); j = request.json or {}
        if a is None:
            return jsonify(error="yok"), 404
        if j.get("status") in ("open", "done", "ignored"):
            a.status = j["status"]
        if "due" in j:                                           # teslim tarihi elle girilebilir ("" → tarihi sil)
            a.due = datetime.fromisoformat(j["due"]) if j["due"] else None
        s.commit(); return jsonify(ok=True)

    # ---------- LMS / mail / notlar ----------
    @app.get("/api/lms")
    @auth_required
    def api_lms():
        s = SessionLocal()
        q = s.query(LmsItem).order_by(LmsItem.first_seen.desc())
        if request.args.get("course"): q = q.filter_by(course_code=request.args["course"])
        return jsonify([ser_item(i) for i in q.limit(int(request.args.get("limit", 100))).all()])

    @app.get("/api/lms/<int:iid>/explainer")
    @auth_required
    def api_lms_explainer(iid):
        """Hoca materyalinden üretilen konu anlatımı (PDF; PDF üretilemediyse Markdown)."""
        s = SessionLocal(); i = s.get(LmsItem, iid)
        if not i or not i.explainer_path or not os.path.exists(i.explainer_path):
            return jsonify({"error": "explainer yok"}), 404
        from flask import send_file
        return send_file(i.explainer_path, as_attachment=False, download_name=f"{i.course_code}_{(i.name or 'konu')[:40]}.{i.explainer_path.rsplit('.',1)[-1]}")

    @app.post("/api/lms/<int:iid>/seen")
    @auth_required
    def api_lms_seen(iid):
        s = SessionLocal(); i = s.get(LmsItem, iid); i.seen = True; s.commit(); return jsonify(ok=True)

    # ---------- Sorular (pekiştirme) ----------
    @app.get("/api/questions")
    @auth_required
    def api_questions():
        """Sorular sekmesinin listesi: derslere göre hoca dosyaları (soru durumu + puan) ve başlamış bootcamp haftaları."""
        s = SessionLocal()
        res = {}
        for lid, wn, r in s.query(Question.lms_item_id, Question.week_n, Question.result).all():
            res.setdefault(("i", lid) if lid else ("w", wn), []).append(r)
        courses = []
        for c in s.query(Course).order_by(Course.code).all():
            items = [i for i in s.query(LmsItem).filter_by(course_code=c.code, modtype="resource").order_by(LmsItem.first_seen.desc()).all() if quiz_ok(i)]
            if items:
                courses.append(dict(code=c.code, name=c.name, items=[dict(id=i.id, name=i.name, url=i.url, quiz=i.quiz_status, first_seen=i.first_seen.isoformat() if i.first_seen else None,
                                                                            **q_stats(res.get(("i", i.id), []))) for i in items]))
        weeks = [dict(n=w.n, title=w.title, dates=w.dates, **q_stats(res.get(("w", w.n), [])))
                 for w in s.query(Week).filter(Week.start <= date.today(), Week.kind == "content").order_by(Week.start).all()]
        return jsonify(courses=courses, weeks=weeks, ai=_ai())

    @app.get("/api/questions/item/<int:iid>")
    @auth_required
    def api_questions_item(iid):
        s = SessionLocal(); i = s.get(LmsItem, iid)
        if not i:
            return jsonify(error="dosya yok"), 404
        qs = s.query(Question).filter_by(lms_item_id=iid).order_by(Question.idx).all()
        return jsonify(item=ser_item(i), questions=[ser_q(q) for q in qs], ai=_ai())

    @app.post("/api/questions/item/<int:iid>/generate")
    @auth_required
    def api_questions_generate(iid):
        """Soruları hemen üret (worker'ı beklemeden; model ~1 dk sürer). Zaten varsa olduğu gibi döner."""
        from worker import quiz, moodle, llm
        s = SessionLocal(); i = s.get(LmsItem, iid)
        if not i:
            return jsonify(error="dosya yok"), 404
        if not _ai():
            return jsonify(error="model anahtarı yok (GEMINI_API_KEY); soru üretilemez"), 503
        if not quiz.eligible(i):
            return jsonify(error="Bu bir ödev/sınav dosyası; notlu iş olduğu için soru-cevap üretilmez"), 400
        i.quiz_status = None                                # "üretilemedi" daha önce yazıldıysa yeniden dene
        try:
            quiz.generate_for_item(s, i, lambda url: moodle.shared().download(url, int(os.environ.get("MAX_FILE_MB", "40")) * 1_000_000))
        except llm.RateLimited:
            s.rollback(); return jsonify(error="modelin dakikalık/günlük ücretsiz sınırı doldu; biraz sonra yeniden dene"), 429
        except Exception as e:
            s.rollback(); return jsonify(error=f"model hatası: {type(e).__name__}"), 502
        return api_questions_item(iid)

    @app.get("/api/questions/week/<int:n>")
    @auth_required
    def api_questions_week(n):
        """Bootcamp haftasının soruları (plandan, modelsiz; ilk açılışta oluşur)."""
        from worker import quiz
        s = SessionLocal(); w = s.get(Week, n)
        if not w:
            return jsonify(error="hafta yok"), 404
        quiz.ensure_week(s, n)
        qs = s.query(Question).filter_by(week_n=n).order_by(Question.idx).all()
        return jsonify(week=dict(n=w.n, title=w.title, dates=w.dates, resources=w.resources or []), questions=[ser_q(q) for q in qs])

    @app.post("/api/question/<int:qid>")
    @auth_required
    def api_question(qid):
        """Cevap kaydet: {"user_answer": "...", "result": true|false|null}. mcq'da doğruluk sunucuda hesaplanır."""
        s = SessionLocal(); q = s.get(Question, qid); j = request.json or {}
        if not q:
            return jsonify(error="soru yok"), 404
        if "user_answer" in j:
            q.user_answer = (str(j["user_answer"]) if j["user_answer"] is not None else None)
            if q.kind == "mcq" and q.user_answer is not None:
                q.result = q.user_answer == q.answer
        if "result" in j and q.kind != "mcq":
            q.result = None if j["result"] is None else bool(j["result"])
        q.answered_at = utcnow() if q.result is not None else None
        s.commit(); return jsonify(ser_q(q))

    @app.post("/api/questions/reset")
    @auth_required
    def api_questions_reset():
        """Baştan çöz (tekrar için): {"item": id} ya da {"week": n} → cevaplar silinir, sorular kalır."""
        s = SessionLocal(); j = request.json or {}
        q = s.query(Question)
        if j.get("item"):
            q = q.filter_by(lms_item_id=int(j["item"]))
        elif j.get("week"):
            q = q.filter_by(week_n=int(j["week"]))
        else:
            return jsonify(error="item ya da week gerekli"), 400
        q.update({Question.user_answer: None, Question.result: None, Question.answered_at: None}); s.commit()
        return jsonify(ok=True)

    @app.get("/api/mails")
    @auth_required
    def api_mails():
        s = SessionLocal()
        q = s.query(Mail).order_by(Mail.received.desc()).limit(int(request.args.get("limit", 100))).all()
        return jsonify([dict(id=m.id, received=m.received.isoformat() if m.received else None, sender=m.sender, subject=m.subject, preview=m.preview, importance=m.importance, category=m.category, summary=m.summary, action=m.action, action_due=m.action_due.isoformat() if m.action_due else None, read=bool(m.read)) for m in q])

    @app.post("/api/mails/<int:mid>/read")
    @auth_required
    def api_mail_read(mid):
        s = SessionLocal(); m = s.get(Mail, mid); m.read = True; s.commit(); return jsonify(ok=True)

    @app.get("/api/notes")
    @auth_required
    def api_notes():
        s = SessionLocal()
        q = s.query(Note).order_by(Note.pinned.desc(), Note.created_at.desc()).limit(200).all()
        return jsonify([dict(id=n.id, created_at=n.created_at.isoformat(), kind=n.kind, course=n.course_code, title=n.title, body=n.body, pinned=bool(n.pinned), ref_type=n.ref_type, ref_id=n.ref_id) for n in q])

    @app.post("/api/notes")
    @auth_required
    def api_note_add():
        s = SessionLocal(); j = request.json
        n = Note(kind="user", course_code=j.get("course"), title=j.get("title", "Not"), body=j.get("body", ""), pinned=bool(j.get("pinned")))
        s.add(n); s.commit(); return jsonify(id=n.id)

    @app.post("/api/notes/<int:nid>")
    @auth_required
    def api_note_update(nid):
        s = SessionLocal(); n = s.get(Note, nid); j = request.json or {}
        if j.get("delete"):
            s.delete(n); s.commit(); return jsonify(ok=True)
        for k in ("title", "body", "pinned"):
            if k in j: setattr(n, k, j[k])
        s.commit(); return jsonify(ok=True)

    @app.get("/api/status")
    @auth_required
    def api_status():
        s = SessionLocal()
        out = {}
        for src in ("lms", "outlook", "summarize"):
            last = s.query(SyncLog).filter_by(source=src).order_by(SyncLog.at.desc()).first()
            out[src] = None if not last else dict(at=last.at.isoformat(), ok=last.ok, message=last.message)
        out["unseen_lms"] = s.query(func.count(LmsItem.id)).filter(LmsItem.seen == False).scalar()
        out["unread_important"] = s.query(func.count(Mail.id)).filter(Mail.read == False, Mail.importance == "high").scalar()
        out["open_assignments"] = s.query(func.count(Assignment.id)).filter(Assignment.status == "open").scalar()
        out["glossary"] = json.loads(setting(s, "glossary", "[]"))
        out["calendar"] = json.loads(setting(s, "calendar", "{}"))
        return jsonify(out)

    @app.get("/api/courses")
    @auth_required
    def api_courses():
        s = SessionLocal()
        return jsonify([dict(code=c.code, name=c.name, lms_id=c.lms_id, instructor=c.instructor, grading=c.grading, syllabus=c.syllabus) for c in s.query(Course).order_by(Course.code).all()])

    return app

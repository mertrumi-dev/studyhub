"""Worker: LMS + Outlook senkronu ve özetler. `python -m worker.run once` tek tur, `python -m worker.run` döngü."""
import os, sys, time, logging, re, json
from datetime import datetime, date, timedelta
from app.db import SessionLocal, init_db
from app.models import Course, LmsItem, Assignment, Mail, Note, SyncLog, Block, Week, Setting, utcnow
from . import moodle, extract, summarize, outlook, imapmail, explain, quiz, llm

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("worker")
INTERVAL = int(os.environ.get("SYNC_INTERVAL_MIN", "15")) * 60          # tur aralığı (Outlook, özetler)
LMS_INTERVAL = int(os.environ.get("LMS_INTERVAL_MIN", "60")) * 60      # LMS taraması daha seyrek: okul sunucusunu yormamak için
LMS_QUIET = (0, 7)                                                     # bu saatler arasında (İstanbul) LMS taranmaz
MAX_FILE = int(os.environ.get("MAX_FILE_MB", "40")) * 1_000_000

# Ödev tanıma (6 Ekim 2026). Bazı hocalar ödevi Moodle "assign" modülü yerine dosya olarak koyuyor
# (ör. PHYS1002 "Chapter 23 ... | Homework" bir resource). Adı ödev gibi olan dosya/linkler de ödevdir.
HOMEWORK = re.compile(r"homework|ödev|odev|problem\s*set|\bhw\s*\d*\b|assignment", re.I)
NOT_HOMEWORK = re.compile(r"attendance|yoklama", re.I)        # yoklama "assign" modülü olarak açılıyor; ödev değil
HW_MODTYPES = ("resource", "url", "page", "folder")
# Mailden yalnızca gerçek ödev/sınav işi ödeve dönüşür; hesap güvenliği vb. sistem mailleri hiç sınıflandırılmaz.
MAIL_TASK_CATEGORIES = ("assignment", "exam")
SYSTEM_SENDERS = re.compile(r"@(accounts\.)?google\.com$|@googlemail\.com$|@youtube\.com$|@microsoft(online)?\.com$|@accountprotection\.microsoft\.com$", re.I)


def _log(s, source, ok, msg):
    s.add(SyncLog(source=source, ok=ok, message=(msg or "")[:2000])); s.commit()


def _note(s, course, title, body, ref_type=None, ref_id=None, pinned=False):
    s.add(Note(kind="system", course_code=course, title=title[:300], body=body, ref_type=ref_type, ref_id=ref_id, pinned=pinned))


# ---------------- LMS ----------------
def _ai_enabled():
    return llm.enabled()                    # Gemini ya da Claude anahtarı var mı (worker/llm.py)


def sync_lms(s):
    m = moodle.shared()
    before = m.requests
    courses = {c.lms_id: c for c in s.query(Course).filter(Course.lms_id != None).all()}
    new_items = 0
    for lms_id, course in courses.items():
        try:
            items = m.course_items(lms_id)
        except Exception as e:
            log.warning("kurs %s taranamadı: %s", lms_id, e); continue
        for it in items:
            if it["modtype"] in ("label",):
                continue
            row = s.query(LmsItem).filter_by(cmid=it["cmid"]).one_or_none()
            if row:
                continue
            row = LmsItem(course_code=course.code, cmid=it["cmid"], modtype=it["modtype"], name=it["name"], url=it["url"], section=it["section"])
            s.add(row); s.flush(); new_items += 1
            if it["modtype"] == "resource":
                try:
                    f = m.fetch_resource(it["cmid"], MAX_FILE); row.file_url, row.file_name, row.mime, row.size = f["file_url"], f["file_name"], f["mime"], min(f["size"], 2**31 - 1)
                    if f["data"]:
                        row.text = extract.extract(f["data"], f["mime"], f["file_name"])[:60000]
                except Exception as e:
                    log.warning("dosya alınamadı %s: %s", it["name"], e)
            elif it["modtype"] in ("assign", "quiz") and not NOT_HOMEWORK.search(it["name"]):
                due = None
                try:
                    due = m.assignment_due(it["cmid"]) if it["modtype"] == "assign" else None
                except Exception:
                    pass
                key = f"lms_assign:{it['cmid']}"
                if not s.query(Assignment).filter_by(source_key=key).one_or_none():
                    s.add(Assignment(course_code=course.code, source="lms_assign", source_key=key, title=f"{it['modtype'].upper()}: {it['name']}", url=it["url"], description=(f"Teslim: {due}" if due else None), due=_parse_due(due)))
            title = f"LMS'e yeni: {course.code} — {it['name']}"
            _note(s, course.code, title, f"{it['modtype']} · bölüm: {it['section']}\n{it['url']}", ref_type="lms_item", ref_id=row.id)
            row.lecture_date = _guess_lecture_date(course, s)
        s.commit()
    # takvim (yaklaşan olaylar)
    try:
        for ev in m.calendar_upcoming():
            key = f"lms_calendar:{ev['title']}|{ev['when']}"
            if not s.query(Assignment).filter_by(source_key=key).one_or_none():
                cc = _match_course(s, ev.get("course", ""))
                s.add(Assignment(course_code=cc, source="lms_calendar", source_key=key, title=ev["title"], url=ev.get("url"), description=ev.get("when"), due=_parse_due(ev.get("when"))))
        s.commit()
    except Exception as e:
        log.warning("takvim alınamadı: %s", e)
    log.info("LMS: %d istek bu turda", m.requests - before)
    return new_items


def _match_course(s, text):
    t = (text or "").upper().replace(" ", "")
    for c in s.query(Course).all():
        if c.code.replace(" ", "") in t:
            return c.code
    return None


def _guess_lecture_date(course, s):
    """Materyalin ait olduğu ders günü: bugünden itibaren o dersin bir sonraki slotu."""
    from app.models import ClassSlot
    today = date.today()
    slots = s.query(ClassSlot).filter_by(course_code=course.code, active=True).all()
    for i in range(0, 8):
        d = today + timedelta(days=i)
        if any(sl.weekday == d.weekday() for sl in slots):
            return d
    return None


_TR_MONTHS = {"ocak": 1, "şubat": 2, "mart": 3, "nisan": 4, "mayıs": 5, "haziran": 6, "temmuz": 7, "ağustos": 8, "eylül": 9, "ekim": 10, "kasım": 11, "aralık": 12,
              "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12}


def _parse_due(txt):
    if not txt:
        return None
    t = txt.lower()
    m = re.search(r"(\d{1,2})\s+([a-zçğıöşü]+)\s+(\d{4})(?:[, ]+(\d{1,2}):(\d{2}))?", t)
    if m and m.group(2) in _TR_MONTHS:
        try:
            return datetime(int(m.group(3)), _TR_MONTHS[m.group(2)], int(m.group(1)), int(m.group(4) or 23), int(m.group(5) or 59))
        except ValueError:
            return None
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})(?:[ t](\d{1,2}):(\d{2}))?", t)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4) or 23), int(m.group(5) or 59))
        except ValueError:
            return None
    return None


# ---------------- Özetler ----------------
def summarize_pending(s, limit=6):
    if not _ai_enabled():
        return 0  # anahtar yokken hiçbir şeyi "özetlendi" diye işaretleme; anahtar eklenince hepsi işlenir
    n = 0
    for it in s.query(LmsItem).filter(LmsItem.summary == None, LmsItem.text != None).limit(limit).all():
        c = s.query(Course).filter_by(code=it.course_code).one_or_none()
        try:
            summ = summarize.summarize_material(c.name if c else it.course_code, it.name, it.text)
        except Exception as e:
            log.warning("özet hatası: %s", e); break
        if summ:
            it.summary = summ; n += 1
        else:
            it.summary = ""  # metin yok/kısa: tekrar deneme
        s.commit()
    # bootcamp blokları: ders içeren bloklar için konu özeti (bir kez)
    for b in s.query(Block).filter(Block.kind == "bootcamp", Block.summary == None).filter(Block.on_date <= date.today() + timedelta(days=14)).limit(limit).all():
        if not re.search(r"Lecture|Week \d|video|Reading|Chapter|Ch\.", b.text or ""):
            b.summary = ""; s.commit(); continue
        w = s.get(Week, b.week_n)
        try:
            summ = summarize.summarize_bootcamp_topic(w.title, b.text, w.topics)
        except Exception as e:
            log.warning("blok özeti hatası: %s", e); break
        b.summary = summ or ""; s.commit(); n += 1
    return n


def describe_pending(s, limit=4):
    """Açık ödevler için "ne isteniyor" açıklaması (Assignment.details, JSON). Kaynak: ödev dosyası (LMS), LMS ödev sayfası
    ya da mail. Her ödev bir kez işlenir; LMS'e en çok ödev başına 1 istek. Model çözüm vermez, yalnızca ne istendiğini anlatır."""
    if not _ai_enabled():
        return 0
    import json
    n = 0; m = None
    for a in s.query(Assignment).filter(Assignment.details == None, Assignment.status == "open").order_by(Assignment.id.desc()).limit(limit).all():
        text, images = "", None
        try:
            if a.source == "lms_homework":
                it = s.query(LmsItem).filter_by(cmid=int(a.source_key.split(":")[1])).one_or_none()
                text = (it.text or "") if it else ""
                fn = (it.file_name or "").lower() if it else ""
                if len(text.strip()) < 200 and it and it.file_url and fn.endswith((".pdf", ".pptx")):   # taranmış PDF: sayfa görselleri
                    m = m or moodle.shared()
                    data = m.download(it.file_url, MAX_FILE)
                    imgs = (explain.images_from_pptx(data) if fn.endswith(".pptx") else explain.images_from_pdf(data)) if data else []
                    images = explain._image_blocks(imgs) or None
            elif a.source == "lms_assign":
                m = m or moodle.shared()
                text = m.assignment_intro(int(a.source_key.split(":")[1]))
            elif a.source == "mail":
                mail = s.query(Mail).filter_by(graph_id=a.source_key[len("mail:"):]).one_or_none()
                text = f"Konu: {mail.subject}\nGönderen: {mail.sender}\n\n{mail.body_text or ''}" if mail else ""
        except Exception as e:
            log.warning("ödev kaynağı alınamadı %s: %s", a.title, e)
            a.details = ""; s.commit(); continue                # LMS'i her turda yeniden yoklamamak için bir daha denenmez
        if len(text.strip()) < 40 and not images:
            a.details = ""; s.commit(); continue
        c = s.query(Course).filter_by(code=a.course_code).one_or_none() if a.course_code else None
        try:
            d = summarize.describe_assignment(c.name if c else (a.course_code or ""), a.title, text, images)
        except Exception as e:
            log.warning("ödev açıklaması hatası: %s", e); break
        if not d or not d.get("what"):
            a.details = ""; s.commit(); continue
        if not a.due and d.get("due"):
            a.due = _parse_due(d["due"])
        a.details = json.dumps({k: d.get(k) or ("" if k not in ("parts", "topics") else []) for k in ("what", "parts", "topics", "deliver", "prep")}, ensure_ascii=False)
        s.commit(); n += 1
    return n


# ---------------- Konu anlatımı PDF'leri ----------------
def explain_pending(s, limit=4):
    """LMS'e yeni düşen her hoca dosyası için Türkçe konu anlatımı (Markdown + PDF). Metin yoksa slayt görselleri modele verilir."""
    if not _ai_enabled():
        return 0  # anahtar yokken LMS'ten dosya indirme ve işaretleme yapma
    n = 0; m = None
    q = s.query(LmsItem).filter(LmsItem.explainer_md == None, LmsItem.modtype == "resource").order_by(LmsItem.first_seen.desc()).limit(limit).all()
    for it in q:
        c = s.query(Course).filter_by(code=it.course_code).one_or_none()
        fn = (it.file_name or "").lower()
        data = None
        if not (it.text and len(it.text.strip()) >= 200) and fn.endswith((".pptx", ".pdf")) and it.file_url:
            try:
                m = m or moodle.shared()
                data = m.download(it.file_url, MAX_FILE)
            except Exception as e:
                log.warning("explain: dosya indirilemedi %s: %s", it.name, e)
        try:
            md = explain.explain(c.name if c else it.course_code, it.name, it.text, data=data, file_name=it.file_name or "")
        except Exception as e:
            log.warning("explain hatası %s: %s", it.name, e); break
        if not md:
            it.explainer_md = ""; s.commit(); continue                  # yeniden üretimde başarısızsa eski PDF (explainer_path) kalır
        again = bool(it.explainer_path)
        it.explainer_md = md
        it.explainer_path = explain.save_pdf(it.cmid, md, f"{it.course_code} · {it.name}")
        s.commit(); n += 1
        if again:
            continue                                                    # yenilenen anlatım için tekrar not düşme (Notlar dolmasın)
        _note(s, it.course_code, f"Konu anlatımı hazır: {it.course_code} — {it.name}", f"Hocanın dosyasından üretilen Türkçe konu anlatımı (PDF): /api/lms/{it.id}/explainer\n{it.url}", ref_type="lms_item", ref_id=it.id)
        s.commit()
    return n


# ---------------- Pekiştirme soruları ----------------
def quiz_pending(s, limit=3):
    """Her hoca dosyası için 15 soru (Sorular sekmesi). En yeni dosyalar önce; konu anlatımından sonra çalışır, böylece metni
    olmayan slaytlarda anlatım kaynak olarak kullanılır ve LMS'ten yeniden indirme gerekmez. Panelden "Soruları üret" de aynı işi yapar."""
    if not _ai_enabled():
        return 0
    n = 0; box = {}
    def download(url):
        box["m"] = box.get("m") or moodle.shared()
        return box["m"].download(url, MAX_FILE)
    q = (s.query(LmsItem).filter(LmsItem.quiz_status == None, LmsItem.modtype == "resource", LmsItem.explainer_md != None)
         .order_by(LmsItem.first_seen.desc()).limit(limit).all())
    for it in q:
        try:
            n += quiz.generate_for_item(s, it, download)
        except Exception as e:
            s.rollback(); log.warning("soru üretme hatası %s: %s", it.name, e); break
    return n


# ---------------- Outlook ----------------
def sync_outlook(s):
    """İki kaynak: Graph (okul izin verirse) ve plan B olarak Gmail'e yönlendirilmiş kutu (IMAP)."""
    known = lambda key: s.query(Mail.id).filter_by(graph_id=key).first() is not None
    mails = outlook.fetch_recent(40)
    try:
        mails += imapmail.fetch_recent(40, known=known)
    except Exception as e:
        log.warning("IMAP okunamadı: %s", e)
        if not mails:
            raise                                      # tek kaynak buysa hata sync_log'a düşsün
    n = 0; limited = False
    for m in mails:
        if s.query(Mail).filter_by(graph_id=m["graph_id"]).one_or_none():
            continue
        row = Mail(graph_id=m["graph_id"], received=m["received"], sender=m["sender"], subject=m["subject"], preview=m["preview"], body_text=(m["body"] or "")[:20000], importance="normal")
        s.add(row); s.flush(); n += 1
        if not limited:
            limited = not _classify(s, row)          # model sınırı dolduysa kalan mailler kaydedilir, sınıflandırma sonraki tura kalır
    s.commit()
    return n


def _classify(s, row):
    """Maili sınıflandırır, önemliyse not ve (ödev/sınavsa) ödev kaydı açar. False: model sınırı doldu, mail
    sınıflandırılmadan kaldı (category boş) ve classify_pending sonra yeniden dener."""
    if SYSTEM_SENDERS.search(row.sender or ""):
        cls = {"importance": "low", "category": "admin"}      # Google/Microsoft hesap bildirimleri: modele sorma, öne çıkarma
    else:
        try:
            cls = summarize.classify_mail(row.sender, row.subject, row.body_text)
        except llm.RateLimited as e:
            log.warning("mail sınıflandırma ertelendi: %s", e); return False
        except Exception as e:
            log.warning("mail sınıflandırma: %s", e); cls = {}
        if cls is None and _ai_enabled():
            cls = {}                                          # model cevabı okunamadı: bir daha deneme
        elif cls is None:
            return True                                       # anahtar yok: anahtar gelince classify_pending sınıflandırır
    row.importance = cls.get("importance", "normal"); row.category = cls.get("category", "other"); row.summary = cls.get("summary"); row.action = cls.get("action") or None
    if cls.get("action_due"):
        row.action_due = _parse_due(cls["action_due"])
    body = row.body_text or ""
    if row.importance == "high":
        _note(s, _match_course(s, (row.subject or "") + " " + body[:500]), f"Önemli mail: {row.subject}", f"{row.sender} · {row.received:%d.%m %H:%M}\n{row.summary or row.preview}\n{('Yapılacak: ' + row.action) if row.action else ''}", ref_type="mail", ref_id=row.id, pinned=True)
        if row.action and row.category in MAIL_TASK_CATEGORIES:
            key = f"mail:{row.graph_id}"
            if not s.query(Assignment).filter_by(source_key=key).one_or_none():
                s.add(Assignment(course_code=_match_course(s, row.subject or ""), source="mail", source_key=key, title=row.action[:300], due=row.action_due, description=row.subject))
    s.flush()
    return True


def classify_pending(s, limit=10):
    """Sınır dolduğu için (ya da anahtar yokken) sınıflandırılmadan kaydedilmiş mailler (category boş), en yeni önce."""
    if not _ai_enabled():
        return 0
    n = 0
    for row in s.query(Mail).filter(Mail.category == None).order_by(Mail.received.desc()).limit(limit).all():
        if not _classify(s, row):
            break
        s.commit(); n += 1
    s.commit()
    return n


# Vize kampı (Kaan, 21 Ekim 2026): "Outlook'a baksın, ders midterm konularını söyleyen varsa ona göre". Sınav kelimesi geçen
# mailler modele bir kez sorulur; ders + tarih + konular maile yazılır, sabit not açılır. Bugün ekranı kamp görevinde gösterir.
EXAM_WORDS = re.compile(r"vize|midterm|mid-term|ara\s*s[ıi]nav|s[ıi]nav|exam|quiz|kapsam|konular[ıi]?\b|topics", re.I)
EXAM_MAX_AGE = timedelta(days=75)


def exam_scope_pending(s, limit=6):
    """Sınıflandırılmış ama sınav açısından bakılmamış mailler (en yeni önce). Sınav kelimesi geçmeyen ya da eski mail modele gitmez."""
    if not _ai_enabled():
        return 0
    courses = [(c.code, c.name) for c in s.query(Course).order_by(Course.code).all() if not c.code.startswith("PHYL")]
    codes = {c for c, _ in courses}
    n = asked = 0
    rows = s.query(Mail).filter(Mail.scope_checked == None, Mail.category != None).order_by(Mail.received.desc()).limit(80).all()
    for row in rows:
        text = f"{row.subject or ''}\n{(row.body_text or '')[:6000]}"
        old = row.received and row.received < utcnow() - EXAM_MAX_AGE
        if old or SYSTEM_SENDERS.search(row.sender or "") or not EXAM_WORDS.search(text):
            row.scope_checked = True; continue
        if asked >= limit:
            break
        try:
            res = summarize.exam_scope(row.sender, row.subject, row.body_text, courses); asked += 1
        except llm.RateLimited as e:
            log.warning("sınav kapsamı ertelendi: %s", e); break
        except Exception as e:
            log.warning("sınav kapsamı: %s", e); res = {}
        row.scope_checked = True
        res = res or {}
        topics = [str(t).strip()[:200] for t in (res.get("topics") or []) if str(t).strip()][:25]
        course = res.get("course") if res.get("course") in codes else _match_course(s, row.subject or "")
        when = _parse_due(res["date"]) if res.get("date") else None
        if res.get("is_exam") and course in codes and (topics or when):
            row.exam_course = course; row.exam_kind = (res.get("kind") or "other")[:16]; row.exam_at = when
            row.exam_topics = json.dumps(topics, ensure_ascii=False); row.exam_note = (res.get("note") or None)
            kind = {"vize": "Vize", "quiz": "Quiz", "final": "Final"}.get(row.exam_kind, "Sınav")
            body = (f"{row.sender} · {row.received:%d.%m %H:%M} · {row.subject}\n" + (f"Tarih: {when:%d.%m.%Y %H:%M}\n" if when else "")
                    + (("Konular: " + "; ".join(topics) + "\n") if topics else "") + (row.exam_note or ""))
            _note(s, course, f"{kind} duyurusu — {course}", body, ref_type="mail", ref_id=row.id, pinned=True); n += 1
        s.commit()
    s.commit()
    return n


def tidy_assignments(s):
    """Ağ isteği yok, yalnızca veritabanı. (1) Adı ödev olan LMS dosya/linklerinden ödev kaydı açar (eski kayıtlar dahil).
    (2) Yanlışlıkla ödev sanılmış açık kayıtları kaldırır: yoklama modülleri, sistem mailleri, ödev/sınav olmayan mailler.
    Kullanıcının dokunduğu (yapıldı / yok sayıldı) kayıtlara dokunmaz."""
    added = 0
    for it in s.query(LmsItem).filter(LmsItem.modtype.in_(HW_MODTYPES)).all():
        if not HOMEWORK.search(it.name or ""):
            continue
        key = f"lms_hw:{it.cmid}"
        if s.query(Assignment.id).filter_by(source_key=key).first():
            continue
        title = it.name if len(it.name or "") > 12 else f"{it.name} — {it.section}"   # "Homework" tek başına bir şey anlatmıyor
        s.add(Assignment(course_code=it.course_code, source="lms_homework", source_key=key, title=title[:300], url=it.url,
                         description="LMS'te teslim tarihi yok; hocanın verdiği tarihi buraya gir."))
        added += 1
    removed = 0
    for a in s.query(Assignment).filter(Assignment.status == "open", Assignment.source.in_(("lms_assign", "mail"))).all():
        bad = False
        if a.source == "lms_assign":
            bad = bool(NOT_HOMEWORK.search(a.title or ""))
        else:
            m = s.query(Mail).filter_by(graph_id=a.source_key[len("mail:"):]).one_or_none()
            bad = m is None or bool(SYSTEM_SENDERS.search(m.sender or "")) or m.category not in MAIL_TASK_CATEGORIES
            if m is not None and SYSTEM_SENDERS.search(m.sender or ""):
                m.importance = "low"
                s.query(Note).filter_by(ref_type="mail", ref_id=m.id).update({"pinned": False})
        if bad:
            s.delete(a); removed += 1
    s.commit()
    if removed:
        log.info("ödev listesinden %d yanlış kayıt kaldırıldı", removed)
    return added


def _reset_ai_markers(s):
    """Eski sürüm anahtar yokken boş özet ("") yazıyordu; anahtar ilk kez görülünce bunları bir kez yeniden kuyruğa al."""
    if not _ai_enabled() or s.get(Setting, "ai_reset_done"):
        return
    s.query(LmsItem).filter(LmsItem.summary == "").update({LmsItem.summary: None})
    s.query(LmsItem).filter(LmsItem.explainer_md == "").update({LmsItem.explainer_md: None})
    s.query(Block).filter(Block.summary == "").update({Block.summary: None})
    s.add(Setting(key="ai_reset_done", value=utcnow().isoformat())); s.commit()


def _explain_version_reset(s):
    """Konu anlatımı komutu (explain.VERSION) değişince bütün anlatımları bir kez yeniden kuyruğa al. Eski PDF, yenisi
    üretilene kadar açılmaya devam eder (explainer_path silinmez). explain_pending en yeni dosyalardan başlar, tur başına 4 dosya."""
    if not _ai_enabled():
        return
    st = s.get(Setting, "explain_version")
    if st and st.value == explain.VERSION:
        return
    k = s.query(LmsItem).filter(LmsItem.modtype == "resource").update({LmsItem.explainer_md: None})
    if st:
        st.value = explain.VERSION
    else:
        s.add(Setting(key="explain_version", value=explain.VERSION))
    s.commit()
    log.info("konu anlatımı v%s: %d dosya yeniden üretilecek", explain.VERSION, k)


def _lms_due(s, now_tr):
    if LMS_QUIET[0] <= now_tr.hour < LMS_QUIET[1]:
        return False
    last = s.query(SyncLog).filter_by(source="lms").order_by(SyncLog.at.desc()).first()
    return not last or (utcnow() - last.at).total_seconds() >= LMS_INTERVAL - 60


def once(lms=True):
    init_db(); s = SessionLocal()
    _reset_ai_markers(s)
    _explain_version_reset(s)
    steps = [("outlook", sync_outlook), ("classify", classify_pending), ("exam_scope", exam_scope_pending), ("assignments", tidy_assignments), ("describe", describe_pending), ("summarize", summarize_pending), ("explain", explain_pending), ("quiz", quiz_pending)]
    if lms:
        steps.insert(0, ("lms", sync_lms))
    for name, fn in steps:
        try:
            r = fn(s); _log(s, name, True, f"{r} yeni")
            log.info("%s: %s", name, r)
        except Exception as e:
            s.rollback(); _log(s, name, False, str(e)); log.exception("%s hata", name)
    s.close()


def loop():
    from zoneinfo import ZoneInfo
    tz = ZoneInfo("Europe/Istanbul")
    while True:
        init_db(); s = SessionLocal()
        try:
            lms = _lms_due(s, datetime.now(tz))
        finally:
            s.close()
        once(lms=lms)
        time.sleep(INTERVAL)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "once":
        once()
    else:
        loop()

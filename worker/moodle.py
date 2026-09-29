"""Moodle (lms.antalya.edu.tr) tarayıcı. Web servisleri kapalı olduğu için HTML tarar.
Giriş: MOODLE_USER/MOODLE_PASS (standart Moodle formu) veya MOODLE_SESSION (tarayıcıdan kopyalanan MoodleSession çerezi)."""
import os, re, logging, html as htmlmod
from datetime import datetime, date
from urllib.parse import urljoin, urlparse, parse_qs
import requests
from bs4 import BeautifulSoup

log = logging.getLogger("moodle")
BASE = os.environ.get("MOODLE_BASE", "https://lms.antalya.edu.tr").rstrip("/")
UA = {"User-Agent": "Mozilla/5.0 (studyhub worker)"}


class Moodle:
    def __init__(self):
        self.s = requests.Session(); self.s.headers.update(UA)
        self.s.verify = os.environ.get("MOODLE_VERIFY_SSL", "1") != "0"
        self.sesskey = None

    # ---------- oturum ----------
    def login(self):
        cookie = os.environ.get("MOODLE_SESSION")
        if cookie:
            self.s.cookies.set("MoodleSession", cookie, domain=urlparse(BASE).hostname)
            if self._check():
                return True
            log.warning("MoodleSession çerezi geçersiz; kullanıcı adı/şifre denenecek")
        user, pw = os.environ.get("MOODLE_USER"), os.environ.get("MOODLE_PASS")
        if not (user and pw):
            raise RuntimeError("MOODLE_USER/MOODLE_PASS veya MOODLE_SESSION gerekli")
        r = self.s.get(f"{BASE}/login/index.php", timeout=30)
        soup = BeautifulSoup(r.text, "html.parser")
        tok = soup.find("input", {"name": "logintoken"})
        data = {"username": user, "password": pw, "logintoken": tok["value"] if tok else "", "anchor": ""}
        r = self.s.post(f"{BASE}/login/index.php", data=data, timeout=30, allow_redirects=True)
        if not self._check():
            raise RuntimeError("Moodle girişi başarısız (SSO olabilir; MOODLE_SESSION çerezi kullan)")
        return True

    def _check(self):
        r = self.s.get(f"{BASE}/my/", timeout=30)
        m = re.search(r'"sesskey":"([^"]+)"', r.text)
        if m and "login/index.php" not in r.url:
            self.sesskey = m.group(1); return True
        return False

    # ---------- kurslar ----------
    def courses(self):
        r = self.s.post(f"{BASE}/lib/ajax/service.php?sesskey={self.sesskey}&info=core_course_get_enrolled_courses_by_timeline_classification",
                        json=[{"index": 0, "methodname": "core_course_get_enrolled_courses_by_timeline_classification", "args": {"offset": 0, "limit": 0, "classification": "all", "sort": "fullname"}}], timeout=30)
        j = r.json()[0]
        if j.get("error"):
            raise RuntimeError(j.get("exception", {}).get("message"))
        return [dict(id=c["id"], name=c["fullname"], short=c["shortname"]) for c in j["data"]["courses"]]

    def course_items(self, course_id):
        """Kurs sayfasındaki tüm aktiviteleri döndürür (cmid, modtype, name, url, section)."""
        r = self.s.get(f"{BASE}/course/view.php?id={course_id}", timeout=60)
        soup = BeautifulSoup(r.text, "html.parser")
        out = []
        for sec in soup.select("li.section, .course-section"):
            sname_el = sec.select_one(".sectionname, h3")
            sname = sname_el.get_text(" ", strip=True) if sname_el else ""
            for a in sec.select(".activity"):
                modtype = next((c[8:] for c in a.get("class", []) if c.startswith("modtype_")), "")
                name_el = a.select_one(".instancename, .activityname")
                name = name_el.get_text(" ", strip=True) if name_el else a.get_text(" ", strip=True)[:120]
                name = re.sub(r"\s+(Dosya|Forum|URL|Klasör|Sayfa|Ödev|Sınav|Kaynak|File|Assignment|Quiz|Page|Folder)$", "", name)
                link = a.select_one("a")
                href = link["href"] if link and link.has_attr("href") else ""
                cmid = None
                m = re.search(r"id=(\d+)", href)
                if m: cmid = int(m.group(1))
                if not cmid:
                    m = re.search(r"module-(\d+)", " ".join(a.get("id", "") for _ in [0]) or a.get("id", ""))
                    if m: cmid = int(m.group(1))
                if cmid:
                    out.append(dict(cmid=cmid, modtype=modtype, name=name, url=href, section=sname))
        return out

    def resolve_file(self, cmid):
        """mod/resource için gerçek dosya URL'si, adı, mime ve boyutu."""
        r = self.s.get(f"{BASE}/mod/resource/view.php?id={cmid}&redirect=1", timeout=60, stream=True, allow_redirects=True)
        url = r.url
        name = htmlmod.unescape(url.split("/")[-1].split("?")[0])
        from urllib.parse import unquote
        name = unquote(name)
        mime = r.headers.get("content-type", "").split(";")[0]
        size = int(r.headers.get("content-length") or 0)
        r.close()
        return dict(file_url=url, file_name=name, mime=mime, size=size)

    def download(self, url, max_bytes=60_000_000):
        r = self.s.get(url, timeout=120, stream=True)
        buf = bytearray()
        for chunk in r.iter_content(1 << 16):
            buf.extend(chunk)
            if len(buf) > max_bytes:
                break
        return bytes(buf)

    def assignment_due(self, cmid):
        """mod/assign sayfasından teslim tarihi (varsa)."""
        r = self.s.get(f"{BASE}/mod/assign/view.php?id={cmid}", timeout=60)
        soup = BeautifulSoup(r.text, "html.parser")
        txt = soup.get_text(" ", strip=True)
        m = re.search(r"(Due date|Teslim tarihi|Son teslim tarihi)\s*:?\s*([^\n]{6,60}?)(?:\s{2,}|Time remaining|Kalan süre|$)", txt)
        return m.group(2).strip() if m else None

    def calendar_upcoming(self):
        """Yaklaşan takvim olayları (ödev/quiz teslimleri) — /calendar/view.php?view=upcoming."""
        r = self.s.get(f"{BASE}/calendar/view.php?view=upcoming", timeout=60)
        soup = BeautifulSoup(r.text, "html.parser")
        events = []
        for ev in soup.select("[data-region='event-item'], .event"):
            title_el = ev.select_one("h3, .name, [data-region='event-name']")
            when_el = ev.select_one(".date, [data-region='event-date'], .row .col-11")
            link = ev.select_one("a[href*='view.php']")
            course_el = ev.select_one(".course, [data-region='event-course']")
            if title_el:
                events.append(dict(title=title_el.get_text(" ", strip=True), when=when_el.get_text(" ", strip=True) if when_el else "",
                                   url=link["href"] if link else "", course=course_el.get_text(" ", strip=True) if course_el else ""))
        return events

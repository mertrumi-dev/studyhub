"""Plan B mail kaynağı: okul Outlook'u mailleri bir Gmail'e yönlendirir, worker o kutuyu IMAP ile okur.
(Okul tenant'ı Graph için "admin approval" istiyor; yönlendirme kuralı ise çalışıyor.)

Kurulum: ayrı bir Gmail hesabı + 2 adımlı doğrulama + uygulama şifresi → .env'de IMAP_USER / IMAP_PASS.
Kutu salt-okunur açılır (mailler "okundu" olmaz). Gmail yönlendirilen mailleri Spam'e atabildiği için Spam klasörü de okunur.
Verimlilik: önce yalnızca Message-ID başlıkları alınır, veritabanında olan mailin gövdesi indirilmez."""
import os, re, imaplib, hashlib, logging
from datetime import datetime, timezone, timedelta
from email import policy
from email.parser import BytesParser
from email.utils import parsedate_to_datetime, parseaddr
log = logging.getLogger("imapmail")

HOST = os.environ.get("IMAP_HOST") or "imap.gmail.com"
USER = os.environ.get("IMAP_USER")
PASS = (os.environ.get("IMAP_PASS") or "").replace(" ", "")   # Google uygulama şifresini boşluklu gösterir
DAYS = int(os.environ.get("IMAP_DAYS") or "14")          # bu kadar gün geriye bakılır


def enabled():
    return bool(USER and PASS)


def _folders(conn):
    """INBOX + Spam klasörü. Spam'in adı Gmail diline göre değişir; IMAP'te \\Junk bayrağıyla bulunur."""
    out = ["INBOX"]
    typ, data = conn.list()
    for line in data or []:
        if not isinstance(line, bytes):
            continue
        m = re.match(rb'\((?P<flags>[^)]*)\) "(?P<sep>[^"]*)" (?P<name>.+)$', line)
        if m and b"\\Junk" in m.group("flags"):
            name = m.group("name").decode("utf-8", "replace")
            out.append(name if name.startswith('"') else f'"{name}"')
    return out


def _pairs(data):
    """imaplib FETCH yanıtı: [(b'5 (UID 12 BODY[...] {n}', b'içerik'), b')', ...] → [(uid, içerik)]."""
    out = []
    for part in data or []:
        if isinstance(part, tuple) and len(part) == 2:
            m = re.search(rb"UID (\d+)", part[0])
            if m:
                out.append((m.group(1).decode(), part[1]))
    return out


def _msg_id(raw_headers):
    m = re.search(rb"^Message-ID:\s*(.+?)\s*$", raw_headers or b"", re.I | re.M)
    return m.group(1).decode("utf-8", "replace").strip() if m else None


def _key(msg_id, msg):
    """Mail.graph_id alanına yazılan benzersiz anahtar (Graph id'leriyle karışmasın diye 'imap:' önekli)."""
    if not msg_id:   # Message-ID yoksa başlıklardan sabit bir parmak izi
        msg_id = hashlib.sha1(f"{msg.get('Date')}|{msg.get('From')}|{msg.get('Subject')}".encode()).hexdigest()
    return ("imap:" + msg_id)[:300]


def _text(msg):
    part = msg.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    try:
        body = part.get_content()
    except Exception:
        body = (part.get_payload(decode=True) or b"").decode("utf-8", "replace")
    if part.get_content_type() == "text/html":
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(body, "html.parser")
        for tag in soup.find_all(["br", "p", "div", "tr", "li", "h1", "h2", "h3"]):
            tag.append("\n")                             # satır sonları blok etiketlerde; <b> gibi satır içiler metni bölmesin
        body = soup.get_text()
    return re.sub(r"\n\s*\n\s*\n+", "\n\n", body).strip()


def parse(raw, msg_id=None):
    """Ham mail (bytes) → sync_outlook'un beklediği sözlük. Zamanlar saat dilimsiz UTC."""
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    try:
        received = parsedate_to_datetime(msg.get("Date")).astimezone(timezone.utc).replace(tzinfo=None)
    except Exception:
        received = datetime.now(timezone.utc).replace(tzinfo=None)
    body = _text(msg)
    return dict(graph_id=_key(msg_id or (msg.get("Message-ID") or "").strip() or None, msg), received=received,
                sender=parseaddr(str(msg.get("From") or ""))[1] or str(msg.get("From") or ""), subject=str(msg.get("Subject") or ""),
                preview=re.sub(r"\s+", " ", body)[:255], body=body)


def fetch_recent(limit=40, known=lambda key: False, conn_factory=None):
    """Son DAYS gündeki maillerden veritabanında olmayanları döndürür (en çok `limit` tane, klasör başına).
    known(key) → True ise o mailin gövdesi hiç indirilmez."""
    if not enabled():
        return []
    conn = (conn_factory or (lambda: imaplib.IMAP4_SSL(HOST, 993, timeout=60)))()
    out = []
    try:
        conn.login(USER, PASS)
        since = (datetime.now(timezone.utc) - timedelta(days=DAYS)).strftime("%d-%b-%Y")
        for folder in _folders(conn):
            typ, _ = conn.select(folder, readonly=True)
            if typ != "OK":
                log.warning("klasör açılamadı: %s", folder); continue
            typ, data = conn.uid("SEARCH", None, "SINCE", since)
            uids = (data[0] or b"").split()[-limit:] if typ == "OK" and data else []
            if not uids:
                continue
            typ, data = conn.uid("FETCH", b",".join(uids).decode(), "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID)])")
            for uid, hdr in _pairs(data):
                mid = _msg_id(hdr)
                if mid and known(_key(mid, None)):
                    continue
                typ, body = conn.uid("FETCH", uid, "(BODY.PEEK[])")
                for _, raw in _pairs(body):
                    try:
                        m = parse(raw, mid)
                    except Exception as e:
                        log.warning("mail ayrıştırılamadı (uid %s): %s", uid, e); continue
                    if not known(m["graph_id"]) and all(m["graph_id"] != o["graph_id"] for o in out):
                        out.append(m)
    finally:
        try:
            conn.logout()
        except Exception:
            pass
    return out

import os, re, imaplib, hashlib, logging
from datetime import datetime, timezone, timedelta
from email import policy
from email.parser import BytesParser
from email.utils import parsedate_to_datetime, parseaddr
log = logging.getLogger("imapmail")

HOST = os.environ.get("IMAP_HOST") or "imap.gmail.com"
USER = os.environ.get("IMAP_USER")
PASS = (os.environ.get("IMAP_PASS") or "").replace(" ", "")
DAYS = int(os.environ.get("IMAP_DAYS") or "14")

def enabled():
    return bool(USER and PASS)

def _folders(conn):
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
        if not msg_id:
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
            tag.append("\n")
        body = soup.get_text()
    return re.sub(r"\n\s*\n\s*\n+", "\n\n", body).strip()

def parse(raw, msg_id=None):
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
                log.warning("klasör açılamadı: %s", folder)
                continue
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
                        log.warning("mail ayrıştırılamadı (uid %s): %s", uid, e)
                        continue
                    if not known(m["graph_id"]) and all(m["graph_id"] != o["graph_id"] for o in out):
                        out.append(m)
    finally:
        try:
            conn.logout()
        except Exception:
            pass
    return out


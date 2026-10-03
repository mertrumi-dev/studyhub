"""Outlook / Microsoft Graph. İlk kurulum: Azure'da 'Mobile and desktop' uygulaması kaydı, delegated izin Mail.Read (+ offline_access),
'Allow public client flows' = Yes. Sonra `python -m worker.outlook login` ile device-code akışı; token cache dosyaya yazılır (MSAL_CACHE)."""
import os, sys, json, logging
from datetime import datetime
import requests
log = logging.getLogger("outlook")

CLIENT_ID = os.environ.get("MS_CLIENT_ID")
TENANT = os.environ.get("MS_TENANT", "common")
CACHE = os.environ.get("MSAL_CACHE", "/data/msal_cache.json")
SCOPES = ["Mail.Read"]


def _app():
    import msal
    cache = msal.SerializableTokenCache()
    if os.path.exists(CACHE):
        cache.deserialize(open(CACHE).read())
    app = msal.PublicClientApplication(CLIENT_ID, authority=f"https://login.microsoftonline.com/{TENANT}", token_cache=cache)
    return app, cache


def _save(cache):
    if cache.has_state_changed:
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        open(CACHE, "w").write(cache.serialize())


def token():
    if not CLIENT_ID:
        return None
    app, cache = _app()
    accts = app.get_accounts()
    res = app.acquire_token_silent(SCOPES, account=accts[0]) if accts else None
    _save(cache)
    return res.get("access_token") if res else None


def device_login():
    if not CLIENT_ID:
        sys.exit("MS_CLIENT_ID boş: önce Azure'da uygulama kaydı yapıp .env'e yaz (README → Outlook).")
    app, cache = _app()
    flow = app.initiate_device_flow(scopes=SCOPES)
    if "user_code" not in flow:                        # Microsoft kod yerine hata döndürdü: sebebi göster
        sys.exit(f"Giriş başlatılamadı: {flow.get('error')} | {flow.get('error_description')}")
    print(flow["message"])  # kullanıcı tarayıcıda kodu girer
    res = app.acquire_token_by_device_flow(flow)
    _save(cache)
    if "access_token" in res:
        print("Giriş başarılı; token cache kaydedildi:", CACHE)
    else:
        print("Hata:", res.get("error_description"))


def fetch_recent(limit=40):
    """Son mailleri döndürür (Graph). Token yoksa []."""
    tok = token()
    if not tok:
        return []
    r = requests.get("https://graph.microsoft.com/v1.0/me/messages",
                     params={"$top": limit, "$orderby": "receivedDateTime desc", "$select": "id,receivedDateTime,from,subject,bodyPreview,body,importance"},
                     headers={"Authorization": f"Bearer {tok}", "Prefer": 'outlook.body-content-type="text"'}, timeout=60)
    r.raise_for_status()
    out = []
    # received: saat dilimsiz UTC (diğer tüm zaman alanları gibi; arayüz sonuna "Z" ekleyip yerel saate çevirir)
    for m in r.json().get("value", []):
        out.append(dict(graph_id=m["id"], received=datetime.fromisoformat(m["receivedDateTime"].replace("Z", "+00:00")).replace(tzinfo=None),
                        sender=(m.get("from") or {}).get("emailAddress", {}).get("address", ""), subject=m.get("subject", ""),
                        preview=m.get("bodyPreview", ""), body=(m.get("body") or {}).get("content", "")))
    return out


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "login":
        device_login()
    else:
        for m in fetch_recent(5):
            print(m["received"], m["sender"], m["subject"])

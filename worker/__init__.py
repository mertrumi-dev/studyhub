import os
try:  # worker tek başına çalıştırılınca da .env yüklensin (ör. python -m worker.outlook login)
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
except ImportError:
    pass

# HTTPS sertifikalarını işletim sisteminin deposuyla doğrula (certifi yerine).
# lms.antalya.edu.tr eksik/yanlış ara sertifika zinciri gönderiyor; certifi zinciri tamamlayamaz,
# Windows ise eksik ara sertifikayı (AIA) kendisi indirir. Doğrulama kapanmaz, yalnızca kaynağı değişir.
try:
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

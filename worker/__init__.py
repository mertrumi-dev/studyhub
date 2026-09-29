import os
try:  # worker tek başına çalıştırılınca da .env yüklensin (ör. python -m worker.outlook login)
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
except ImportError:
    pass

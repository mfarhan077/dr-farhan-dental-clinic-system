import os, sys
os.environ.setdefault("DB_PATH", "/tmp/clinic.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from main import app  # noqa: F401  (Vercel serves this ASGI app)

import os, sys
from urllib.parse import parse_qs

os.environ.setdefault("DB_PATH", "/tmp/clinic.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from main import app as _app  # noqa: E402


async def app(scope, receive, send):
    """Vercel rewrites every request to /api/index.py?path=<original>.

    Restore the original path so FastAPI routing sees /, /chat, etc.
    """
    if scope.get("type") == "http":
        qs = parse_qs(scope.get("query_string", b"").decode())
        original = qs.pop("path", [None])[0]
        if original is not None:
            scope = dict(scope)
            scope["path"] = "/" + original.lstrip("/")
            scope["raw_path"] = scope["path"].encode()
            from urllib.parse import urlencode

            scope["query_string"] = urlencode(qs, doseq=True).encode()
    await _app(scope, receive, send)

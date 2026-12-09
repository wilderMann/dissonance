"""App (single-user mode) whose start-up warm-up waits until the test creates SONG_DIR/.go (at most 60 s): the API
answers {"starting": true} until then. Started by run.py for test_startup.py (env SONG_DIR, PORT)."""
import os
import sys
import threading
import time
from pathlib import Path

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
os.environ.pop("OIDC_ISSUER", None)
import app  # noqa: E402

app.SONG_DIR, app._db = Path(os.environ["SONG_DIR"]), None
app.READY.clear()


def slow_warm_up():
    for _ in range(600):
        if (app.SONG_DIR / ".go").exists():
            break
        time.sleep(0.1)
    app.warm_up()


threading.Thread(target=slow_warm_up, daemon=True).start()
app.serve(int(os.environ["PORT"]), "127.0.0.1")

"""Run the browser tests: each test gets a fresh app (copy of fixtures/songs) on a free port.

usage: python3 tests/browser/run.py [name-filter ...] [--width 390] [--jobs N] [-v]
Needs Firefox. Screenshots/PDFs go to tests/browser/out/ (git-ignored).
Runs several tests at once (--jobs, default: half the CPU cores, at most 6; --jobs 1 = one after the other). Every
run has its own app, port, song folder and Firefox profile, so they don't see each other.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
from browser import free_port  # noqa: E402

# test file, window widths, server kind
TESTS = [
    ("test_play.py", [390, 1400], "app"),
    ("test_books_history_print.py", [390, 1400], "app"),
    ("test_booklet.py", [390, 1400], "app"),
    ("test_chord_diagrams.py", [390, 1400], "app"),
    ("test_chords_once.py", [390, 1400], "app"),
    ("test_chords_once.py", [1400], "login"),
    ("test_editor_whitespace.py", [390, 1400], "app"),
    ("test_editor_tools.py", [390, 1400], "app"),
    ("test_import.py", [1400], "app"),
    ("test_pwa_keepawake.py", [390], "app"),
    ("test_offline.py", [500], "app"),
    ("test_install.py", [390, 1400], "app"),
    ("test_languages.py", [1400], "app"),
    ("test_login.py", [390, 1400], "login"),
    ("test_favorites.py", [390, 1400], "app"),
    ("test_favorites_login.py", [1400], "login"),
    ("test_play_layout.py", [390, 1400], "app"),
    ("test_tuner.py", [390, 1400], "app"),
    ("test_tuner_audio.py", [1400], "app"),
    ("test_share.py", [390, 1400], "login"),
    ("test_share_song.py", [390, 1400], "login"),
    ("test_collab.py", [390, 1400], "login"),
    ("test_chordpro.py", [390, 1400], "app"),
    ("test_notation.py", [390, 1400], "app"),
    ("test_guest_off.py", [390, 1400], "login-noguest"),
    ("test_bulk.py", [390, 1400], "login"),
    ("test_list_index.py", [390, 1400], "login"),
    ("test_campfire.py", [390, 1400], "login-noguest"),
    ("test_english.py", [390, 1400], "app"),
    ("test_single_user.py", [390, 1400], "app"),
    ("test_user_admin.py", [390, 1400], "login"),
    ("test_routes.py", [1400], "login"),
    ("test_tours.py", [390, 1400], "login"),
    ("test_tours.py", [1400], "app"),
    ("test_startup.py", [1400], "slowstart"),
    ("test_palette.py", [390, 1400], "app"),
    ("test_logo.py", [390, 1400], "app"),
    ("test_icons.py", [390, 1400], "app"),
    ("test_theme_default.py", [390, 1400], "app"),
    ("test_oled.py", [390, 1400], "app"),
    ("test_help.py", [390, 1400], "app"),
    ("test_help.py", [390, 1400], "login"),
    ("test_print_song.py", [390, 1400], "app"),
    ("test_print_song.py", [1400], "login"),
    ("test_tablet_layout.py", [360, 375, 390, 412, 768, 810, 820, 1024, 1180], "login"),
]


def start_server(kind, songs, port):
    env = {**os.environ, "SONG_DIR": songs, "PORT": str(port)}
    if kind == "login-noguest":  # as "login", but GUEST_ACCESS=off (server on the internet)
        env["GUEST_ACCESS"], kind = "off", "login"
    if kind == "slowstart":  # single-user app whose start-up takes a while (see slow_start_server.py)
        env = {k: v for k, v in env.items() if not k.startswith("OIDC_")}
        cmd = [sys.executable, os.path.join(HERE, "slow_start_server.py")]
    elif kind == "login":  # app with login against a fake OpenID provider (see tests/unit/helpers.py FakeKeycloak)
        cmd = [sys.executable, os.path.join(HERE, "login_server.py")]
    else:
        cmd = [sys.executable, "-I", os.path.join(ROOT, "app.py")]
        env = {k: v for k, v in env.items() if not k.startswith("OIDC_")}
    proc = subprocess.Popen(cmd, env=env, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        try:
            urllib.request.urlopen(f"http://localhost:{port}/healthz", timeout=1).read()
            return proc
        except OSError:
            time.sleep(0.1)
    proc.kill()
    raise RuntimeError("app did not start")


def run_one(test, w, kind):
    """One test file at one window width against a fresh app. Returns (status, output, seconds)."""
    songs = tempfile.mkdtemp(prefix="diss-songs-")
    shutil.copytree(os.path.join(HERE, "fixtures", "songs"), songs, dirs_exist_ok=True)
    t0 = time.time()
    server = None
    try:
        with PORT_LOCK:  # free_port() only finds a free port; hand them out one at a time
            port = free_port()
            server = start_server(kind, songs, port)
        env = {**os.environ, "BASE": f"http://localhost:{port}", "W": str(w), "H": "900", "SERVER_PID": str(server.pid), "SONG_DIR": songs}
        p = subprocess.run([sys.executable, os.path.join(HERE, test)], env=env, capture_output=True, text=True, timeout=600)
        out = p.stdout + p.stderr
        status = "OK" if p.returncode == 0 else "FAILED"
    except subprocess.TimeoutExpired:
        out, status = "timeout", "FAILED"
    except RuntimeError as e:
        out, status = str(e), "FAILED"
    finally:
        if server:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
        shutil.rmtree(songs, ignore_errors=True)
    skipped = "SKIP " in out
    if status == "OK" and "PASS " not in out and not skipped:
        status, out = "FAILED", out + "\n(no checks ran)"
    return ("SKIPPED" if skipped and status == "OK" else status), out, time.time() - t0


PORT_LOCK, PRINT_LOCK = threading.Lock(), threading.Lock()


def main(argv):
    names = [a for a in argv if not a.startswith("-") and not a.isdigit()]
    widths = [int(argv[i + 1]) for i, a in enumerate(argv) if a == "--width"]
    jobs = next((int(argv[i + 1]) for i, a in enumerate(argv) if a == "--jobs"), min(6, max(1, (os.cpu_count() or 2) // 2)))
    runs = [(test, w, kind) for test, ws, kind in TESTS if not names or any(n in test for n in names) for w in widths or ws]
    t_all = time.time()

    def job(r):
        test, w, kind = r
        status, out, secs = run_one(test, w, kind)
        with PRINT_LOCK:
            print(f"{status:7} {test} @{w}px ({secs:.0f}s)", flush=True)
            if status == "FAILED" or "-v" in argv:
                print("\n".join("    " + line for line in out.strip().splitlines() if not line.startswith("PASS")), flush=True)
        return test, w, status

    with ThreadPoolExecutor(max_workers=jobs) as ex:
        results = list(ex.map(job, runs))
    failed = [r for r in results if r[2] == "FAILED"]
    print(f"\n{len(results) - len(failed)}/{len(results)} runs passed in {time.time() - t_all:.0f}s ({jobs} at a time)")
    if failed:
        print("failed: " + ", ".join(f"{t} @{w}px" for t, w, _ in failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

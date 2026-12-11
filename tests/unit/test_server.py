"""The server: API, files, history, songbooks, start-up, REQUIRE_DB – single-user mode."""
import io
import json
import os
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
import zipfile

from helpers import ROOT, AppServer, FakeKeycloak, example  # noqa: F401  (also puts the app on sys.path)


class Server(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tempfile
        from pathlib import Path
        import app
        cls.tmp = tempfile.TemporaryDirectory()
        app.SONG_DIR, app._db = Path(cls.tmp.name), None
        cls.app = app
        cls.srv = AppServer(app)
        cls.base = "http://127.0.0.1:%d" % cls.srv.port

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.tmp.cleanup()

    def post(self, path, obj):
        req = urllib.request.Request(self.base + path, json.dumps(obj).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(req) as r:
            return r.read()

    def call(self, method, path, obj=None):
        data = json.dumps(obj).encode() if obj is not None else None
        req = urllib.request.Request(self.base + path, data, {"Content-Type": "application/json"}, method=method)
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_starting_up(self):
        """Right after a (re)start the server reads all songs once (warm_up); meanwhile the API answers 503
        {"starting": true} at once, api/me and /healthz still work."""
        app = self.app
        (app.SONG_DIR / "Start - Lied.cho").write_text("{title: Startlied}\n[C]la\n", encoding="utf-8")
        app._meta_cache.clear()
        app.READY.clear()
        try:
            st, r = self.call("GET", "/api/songs")
            self.assertEqual((st, r["ok"], r["starting"]), (503, False, True))
            self.assertEqual(self.call("POST", "/api/me/tours", {"seen": "list"})[0], 503)
            st, r = self.call("GET", "/api/me")
            self.assertEqual((st, r["ok"], r["starting"]), (200, True, True))
            with urllib.request.urlopen(self.base + "/healthz") as h:
                self.assertEqual(h.status, 200)
            app.warm_up()
        finally:
            app.READY.set()
        self.assertIn("Start - Lied.cho", app._meta_cache)  # read in advance: the first song list is quick
        self.assertFalse(self.call("GET", "/api/me")[1]["starting"])
        self.assertIn("Startlied", [s["title"] for s in self.call("GET", "/api/songs")[1]["songs"]])
        (app.SONG_DIR / "Start - Lied.cho").unlink()

    def test_tours_single_user(self):
        """Without login the page introductions are shown once (stored on the server, not per browser)."""
        self.call("POST", "/api/me/tours", {"reset": True})
        self.assertEqual(self.call("GET", "/api/me")[1]["tours"], [])
        st, r = self.call("POST", "/api/me/tours", {"seen": "list"})
        self.assertEqual((st, r["tours"]), (200, ["list"]))
        self.call("POST", "/api/me/tours", {"seen": "song"})
        self.call("POST", "/api/me/tours", {"seen": "list"})  # twice: no error, no duplicate
        self.assertEqual(self.call("GET", "/api/me")[1]["tours"], ["list", "song"])
        for bad in ({"seen": "../x"}, {"seen": ""}, {"seen": 3}, {}):
            self.assertEqual(self.call("POST", "/api/me/tours", bad)[0], 400)
        self.assertEqual(self.call("POST", "/api/me/tours", {"reset": True})[1]["tours"], [])

    def test_single_user_has_no_sharing_or_visibility(self):
        """Without login: no visibility, share links, campfire mode or collaborators; new things are always public;
        the owner of legacy songs can be set in bulk edit once users exist (e.g. before switching on the login)."""
        st, song = self.call("POST", "/api/songs", {"content": "{title: Einzel}\n[C]x\n", "public": False})
        self.assertEqual(st, 200)
        st, book = self.call("POST", "/api/books", {"name": "Einzelbuch", "public": False})
        listed = {s["title"]: s for s in self.call("GET", "/api/songs")[1]["songs"]}
        self.assertTrue(listed["Einzel"]["public"])  # "public": false is ignored
        self.assertTrue(self.call("GET", f"/api/books/{book['id']}")[1]["public"])
        for path, body in ((f"/api/books/{book['id']}/share", {"on": True}), (f"/api/books/{book['id']}/campfire", {"days": 2}),
                           ("/api/visibility", {"song": song["id"], "public": False}),
                           (f"/api/collab/song/{song['id']}", {"users": [], "all": True})):
            self.assertEqual(self.call("POST" if "collab" not in path else "PUT", path, body)[0], 404, path)
        self.assertEqual(self.call("GET", "/api/shared/" + "x" * 24)[0], 404)
        self.assertEqual(self.call("GET", "/api/me")[1]["campfire"], [])
        self.assertEqual(self.call("POST", "/api/songs/bulk", {"ids": [song["id"]], "changes": {"public": False}})[0], 400)
        # owner in bulk edit: only known users
        self.assertEqual(self.call("POST", "/api/songs/bulk", {"ids": [song["id"]], "changes": {"owner": "nobody"}})[0], 404)
        with self.app.tx() as c:
            c.execute("INSERT INTO users (sub, username, name, admin) VALUES ('s-1', 'sam', 'Sam', 0)")
        self.assertEqual([u["username"] for u in self.call("GET", "/api/users")[1]["users"]], ["sam"])
        st, r = self.call("POST", "/api/songs/bulk", {"ids": [song["id"]], "changes": {"owner": "s-1"}})
        self.assertEqual((st, r["changed"]), (200, 1))
        with self.app.tx() as c:
            self.assertEqual(c.execute("SELECT owner FROM songs WHERE id=?", (song["id"],)).fetchone()[0], "s-1")
            self.assertEqual(c.execute("SELECT count(*) FROM activity").fetchone()[0], 0)  # nobody to record it for
            c.execute("DELETE FROM users")
        self.call("DELETE", "/api/songs/Einzel.cho")
        self.call("DELETE", f"/api/books/{book['id']}")

    def test_http_layer(self):
        """Behaviour both servers (Waitress and the built-in fallback) must share."""
        def req(method, path, body=None, headers=None):
            r = urllib.request.Request(self.base + path, data=body, method=method, headers=headers or {})
            try:
                with urllib.request.urlopen(r) as resp:
                    return resp.status, dict(resp.headers), resp.read()
            except urllib.error.HTTPError as e:
                return e.code, dict(e.headers), e.read()
        st, h, body = req("GET", "/")
        self.assertEqual(st, 200)
        self.assertIn("default-src 'self'", h["Content-Security-Policy"])
        self.assertEqual((h["X-Content-Type-Options"], h["Content-Length"]), ("nosniff", str(len(body))))
        self.assertEqual(h["X-Robots-Tag"], "noindex, nofollow")
        st, h, body = req("GET", "/robots.txt")
        self.assertEqual((st, body), (200, b"User-agent: *\nDisallow: /\n"))
        st, h, body = req("HEAD", "/healthz")
        self.assertEqual((st, body, h["Content-Length"]), (200, b"", "3"))
        st, h, body = req("PATCH", "/api/songs", b"{}")
        self.assertIn(st, (405, 501))
        st, h, body = req("POST", "/api/convert", b"not json", {"Content-Type": "application/json"})
        self.assertEqual(st, 400)
        st, h, body = req("GET", "/api/songs/" + urllib.parse.quote("../app.py"))
        self.assertEqual(st, 400)
        st, h, body = req("GET", "/api/songs/%2e%2e%2Fapp.cho")
        self.assertEqual(st, 400)
        st, h, body = req("POST", "/api/songs", b"{}", {"Origin": "https://evil.example"})
        self.assertEqual(st, 403)
        # a song with spaces and umlauts in its name round-trips through the URL
        st, h, body = req("POST", "/api/songs", json.dumps({"content": "{title: Über Brücken}\n{artist: Ä Ö}\n[C]x\n"}).encode())
        f = json.loads(body)["file"]
        st, h, body = req("GET", "/api/songs/" + urllib.parse.quote(f))
        self.assertEqual((st, json.loads(body)["file"]), (200, f))
        req("DELETE", "/api/songs/" + urllib.parse.quote(f))

    def test_body_limit(self):
        import socket
        with socket.create_connection(("127.0.0.1", int(self.base.rsplit(":", 1)[1]))) as sock:
            sock.sendall(b"POST /api/songs HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\n"
                         b"Content-Length: %d\r\nConnection: close\r\n\r\n" % (self.app.MAX_BODY + 1))
            sock.settimeout(10)
            head = sock.recv(200)
        self.assertRegex(head, rb"^HTTP/1\.[01] 413")

    def test_language_of_errors(self):
        st, r = self.call("POST", "/api/songs", {"content": "[C]no title"})
        self.assertEqual(r["error"], "Please add a title: {title: …}")  # no language info: English
        req = urllib.request.Request(self.base + "/api/songs", json.dumps({"content": "[C]x"}).encode(),
                                     {"Content-Type": "application/json", "Accept-Language": "de-AT,de"}, method="POST")
        try:
            urllib.request.urlopen(req)
        except urllib.error.HTTPError as e:
            self.assertEqual(json.loads(e.read())["error"], "Bitte einen Titel angeben: {title: …}")
        req.add_header("X-Lang", "en")
        try:
            urllib.request.urlopen(req)
        except urllib.error.HTTPError as e:
            self.assertIn("Please add a title", json.loads(e.read())["error"])

    def test_static(self):
        for p in ("/sw.js", "/manifest.webmanifest", "/icon.svg"):
            with urllib.request.urlopen(self.base + p) as r:
                self.assertEqual(r.status, 200, p)

    def test_version(self):
        version = open(os.path.join(ROOT, "VERSION")).read().strip()
        self.assertRegex(version, r"^\d+\.\d+\.\d+(-(alpha|beta|rc)\.\d+)?$")  # test releases: 1.1.0-beta.1
        with urllib.request.urlopen(self.base + "/sw.js") as r:
            self.assertIn(f'"dissonance-{version}"', r.read().decode())  # offline cache per release
        self.assertEqual(self.call("GET", "/api/me")[1]["version"], version)

    def test_songbook(self):
        song = "{title: Über den Wolken}\n{artist: Reinhard Mey}\n{key: G}\n\n[G]Wind Nord-Ost\n"
        st, r = self.call("POST", "/api/songs", {"content": song})
        self.assertEqual((st, r["file"]), (200, "Reinhard Mey - Über den Wolken.cho"))
        f, mt = r["file"], r["mtime"]
        # same name again without overwrite -> 409, with -> ok
        st, r = self.call("POST", "/api/songs", {"content": song})
        self.assertEqual((st, r["conflict"]), (409, "exists"))
        st, r = self.call("GET", "/api/songs")
        self.assertEqual([(s["title"], s["artist"], s["key"]) for s in r["songs"]], [("Über den Wolken", "Reinhard Mey", "G")])
        st, r = self.call("GET", "/api/songs/" + urllib.parse.quote(f))
        self.assertEqual(r["content"], song)
        # edit with a stale mtime -> conflict; with the right one -> ok
        st, r = self.call("POST", "/api/songs", {"content": song + "x\n", "old": f, "base_mtime": mt - 5})
        self.assertEqual((st, r["conflict"]), (409, "changed"))
        st, r = self.call("POST", "/api/songs", {"content": song + "x\n", "old": f, "base_mtime": mt})
        self.assertEqual(st, 200)
        # rename via title -> old file goes to the trash
        st, r = self.call("POST", "/api/songs", {"content": song.replace("Über den Wolken", "Wolken"), "old": f})
        self.assertEqual(r["file"], "Reinhard Mey - Wolken.cho")
        names = sorted(p.name for p in self.app.SONG_DIR.iterdir() if not p.name.startswith(".dissonance.db"))
        self.assertEqual(names, [".trash", "Reinhard Mey - Wolken.cho"])
        st, r = self.call("DELETE", "/api/songs/" + urllib.parse.quote("Reinhard Mey - Wolken.cho"))
        self.assertEqual(st, 200)
        trash = [p.name for p in (self.app.SONG_DIR / ".trash").iterdir() if "Reinhard Mey" in p.name]
        self.assertEqual(len(trash), 2)
        self.assertEqual(self.call("GET", "/api/songs")[1]["songs"], [])

    def test_history_and_restore(self):
        song = "{title: Verlauf}\n{artist: Test}\n\n[C]eins\n"
        st, r = self.call("POST", "/api/songs", {"content": song})
        sid, f = r["id"], r["file"]
        self.call("POST", "/api/songs", {"content": song.replace("eins", "zwei"), "old": f})
        self.call("POST", "/api/songs", {"content": song.replace("eins", "zwei"), "old": f})  # unchanged: no version
        # edit outside the app (SMB) shows up as its own version
        p = self.app.SONG_DIR / f
        p.write_text(song.replace("eins", "drei"), encoding="utf-8")
        os.utime(p, ns=(p.stat().st_mtime_ns + 10**9,) * 2)
        st, h = self.call("GET", f"/api/history/{sid}")
        self.assertEqual([v["action"] for v in h["versions"]], ["außerhalb geändert", "geändert", "neu"])
        first = h["versions"][-1]
        st, r = self.call("POST", "/api/restore", {"version": first["id"]})
        self.assertEqual((st, r["id"]), (200, sid))
        self.assertEqual(p.read_text(encoding="utf-8"), song)
        # rename keeps the history, delete + restore brings the song back under its id
        st, r = self.call("POST", "/api/songs", {"content": song.replace("Verlauf", "Verlauf 2"), "old": f})
        self.assertEqual((r["id"], r["file"]), (sid, "Test - Verlauf 2.cho"))
        self.call("DELETE", "/api/songs/" + urllib.parse.quote(r["file"]))
        st, d = self.call("GET", "/api/deleted")
        (gone,) = [s for s in d["songs"] if s["id"] == sid]
        self.assertEqual(gone["title"], "Verlauf 2")
        st, h = self.call("GET", f"/api/history/{sid}")
        acts = [v["action"] for v in h["versions"]]
        self.assertEqual(acts[:2], ["gelöscht", "umbenannt"])
        self.assertTrue(acts[2].startswith("wiederhergestellt (Stand "), acts[2])
        older = [v for v in h["versions"] if "drei" in v["content"]][0]
        st, r = self.call("POST", "/api/restore", {"version": older["id"]})
        self.assertEqual((st, r["id"], r["file"]), (200, sid, f))
        self.assertIn("drei", p.read_text(encoding="utf-8"))
        # restoring onto a name that another song uses -> 409, with overwrite the other one is retired
        st, other = self.call("POST", "/api/songs", {"content": song.replace("Verlauf", "Verlauf 2")})
        st, r = self.call("POST", "/api/restore", {"version": h["versions"][1]["id"]})  # "Verlauf 2"
        self.assertEqual((st, r["conflict"]), (409, "exists"))
        st, r = self.call("POST", "/api/restore", {"version": h["versions"][1]["id"], "overwrite": True})
        self.assertEqual((st, r["id"], r["file"]), (200, sid, "Test - Verlauf 2.cho"))
        self.assertFalse(p.exists())
        st, h2 = self.call("GET", f"/api/history/{other['id']}")
        self.assertEqual((h2["file"], h2["versions"][0]["action"]), (None, "überschrieben"))
        self.call("DELETE", "/api/songs/" + urllib.parse.quote("Test - Verlauf 2.cho"))

    def test_books(self):
        ids = []
        for t in ("Alpha", "Beta", "Gamma"):
            st, r = self.call("POST", "/api/songs", {"content": f"{{title: {t}}}\n{{artist: Buch}}\n[G]{t}\n"})
            ids.append(r["id"])
        st, r = self.call("POST", "/api/books", {"name": "  Lagerfeuer  2026 "})
        bid = r["id"]
        st, b = self.call("GET", f"/api/books/{bid}")
        self.assertEqual((b["name"], b["songs"]), ("Lagerfeuer 2026", []))
        st, r = self.call("PUT", f"/api/books/{bid}", {"songs": [ids[2], ids[0], ids[2], 99999], "base_updated": b["updated"]})
        self.assertEqual(st, 200)
        st, r2 = self.call("PUT", f"/api/books/{bid}", {"name": "x", "base_updated": b["updated"]})
        self.assertEqual((st, r2["conflict"]), (409, "changed"))
        self.call("POST", f"/api/books/{bid}/songs", {"song": ids[1], "add": True})
        st, b = self.call("GET", f"/api/books/{bid}/contents")
        self.assertEqual([s["title"] for s in b["songs"]], ["Gamma", "Alpha", "Beta"])
        self.assertIn("[G]Gamma", b["songs"][0]["content"])
        st, s = self.call("GET", "/api/songs/" + urllib.parse.quote("Buch - Beta.cho"))
        self.assertEqual(s["books"], [bid])
        # renaming a song keeps it in the book
        self.call("POST", "/api/songs", {"content": "{title: Alpha neu}\n{artist: Buch}\n", "old": "Buch - Alpha.cho"})
        with urllib.request.urlopen(self.base + f"/api/books/{bid}/export.cho") as r:
            self.assertIn("filename*=UTF-8''Lagerfeuer%202026.cho", r.headers["Content-Disposition"])
            text = r.read().decode()
        self.assertEqual(text.count("{new_song}"), 2)
        self.assertLess(text.index("Gamma"), text.index("Alpha neu"))
        with urllib.request.urlopen(self.base + f"/api/books/{bid}/export.zip") as r:
            self.assertEqual(zipfile.ZipFile(io.BytesIO(r.read())).namelist(),
                             ["1 Buch - Gamma.cho", "2 Buch - Alpha neu.cho", "3 Buch - Beta.cho"])
        # a deleted song leaves the book – and a page with the old order can't put it back
        beta = ids[1]
        old = self.call("GET", f"/api/books/{bid}")[1]
        self.call("DELETE", "/api/songs/" + urllib.parse.quote("Buch - Beta.cho"))
        st, b = self.call("GET", f"/api/books/{bid}")
        self.assertEqual([s["title"] for s in b["songs"]], ["Gamma", "Alpha neu"])
        self.assertGreater(b["updated"], old["updated"])
        self.assertEqual(self.call("PUT", f"/api/books/{bid}", {"songs": [s["id"] for s in old["songs"]],
                                                                "base_updated": old["updated"]})[0], 409)
        self.call("PUT", f"/api/books/{bid}", {"songs": [s["id"] for s in old["songs"]], "overwrite": True})
        self.assertEqual([s["title"] for s in self.call("GET", f"/api/books/{bid}")[1]["songs"]], ["Gamma", "Alpha neu"])
        self.assertEqual(self.call("POST", f"/api/books/{bid}/songs", {"song": beta, "add": True})[0], 404)
        with self.app.tx() as c:
            self.assertIsNone(c.execute("SELECT 1 FROM book_songs WHERE song=?", (beta,)).fetchone())
        st, lst = self.call("GET", "/api/books")
        self.assertEqual([(x["name"], x["count"]) for x in lst["books"]], [("Lagerfeuer 2026", 2)])
        self.call("DELETE", f"/api/books/{bid}")
        self.assertEqual(self.call("GET", f"/api/books/{bid}")[0], 404)
        for f in ("Buch - Gamma.cho", "Buch - Alpha neu.cho"):
            self.call("DELETE", "/api/songs/" + urllib.parse.quote(f))

    def test_tempo_per_device(self):
        st, r = self.call("POST", "/api/songs", {"content": "{title: Tempo}\n{x_instrument: ukulele}\n[C]x\n"})
        sid, f = r["id"], r["file"]
        self.assertEqual(self.call("POST", "/api/tempo", {"song": sid, "device": "phone", "speed": 12})[0], 200)
        self.call("POST", "/api/tempo", {"song": sid, "device": "pc", "speed": 7})
        self.call("POST", "/api/tempo", {"song": sid, "device": "phone", "speed": 14})
        st, s = self.call("GET", "/api/songs/" + urllib.parse.quote(f))
        self.assertEqual(s["tempos"], {"phone": 14, "pc": 7})
        for bad in ({"song": sid, "device": "watch", "speed": 5}, {"song": sid, "device": "pc", "speed": 99}):
            self.assertEqual(self.call("POST", "/api/tempo", bad)[0], 400)
        self.assertEqual(self.call("POST", "/api/tempo", {"song": 99999, "device": "pc", "speed": 5})[0], 404)
        st, lst = self.call("GET", "/api/songs")
        self.assertEqual([x["instrument"] for x in lst["songs"] if x["id"] == sid], ["ukulele"])
        # renaming keeps the tempos (same song id)
        st, r = self.call("POST", "/api/songs", {"content": "{title: Tempo 2}\n[C]x\n", "old": f})
        st, s = self.call("GET", "/api/songs/" + urllib.parse.quote(r["file"]))
        self.assertEqual(s["tempos"]["phone"], 14)
        self.call("DELETE", "/api/songs/" + urllib.parse.quote(r["file"]))

    def test_favorites_server_wide(self):
        st, a = self.call("POST", "/api/songs", {"content": "{title: Fav A}\n[C]x\n"})
        st, b = self.call("POST", "/api/songs", {"content": "{title: Fav B}\n[C]x\n"})
        self.assertEqual(self.call("POST", "/api/favorite", {"song": a["id"], "fav": True})[0], 200)
        favs = {s["title"]: s["fav"] for s in self.call("GET", "/api/songs")[1]["songs"]}
        self.assertEqual((favs["Fav A"], favs["Fav B"]), (True, False))
        self.assertTrue(self.call("GET", "/api/songs/" + urllib.parse.quote(a["file"]))[1]["fav"])
        self.call("POST", "/api/favorite", {"song": a["id"], "fav": False})
        self.assertFalse(self.call("GET", "/api/songs/" + urllib.parse.quote(a["file"]))[1]["fav"])
        self.assertEqual(self.call("POST", "/api/favorite", {"song": 99999, "fav": True})[0], 404)
        for f in (a, b):
            self.call("DELETE", "/api/songs/" + urllib.parse.quote(f["file"]))

    def test_song_names(self):
        for bad in ["..%2Fapp.py", "%2Fetc%2Fpasswd.cho", ".papierkorb", ".trash", ".dissonance.db", "x.txt", "..%2F..%2Fx.cho"]:
            st, r = self.call("GET", "/api/songs/" + bad)
            self.assertIn(st, (400, 404), bad)
        st, r = self.call("POST", "/api/songs", {"content": "[C]no title"})
        self.assertEqual(st, 400)
        st, r = self.call("POST", "/api/songs", {"content": "{title: ../../evil}"})
        self.assertEqual((st, r["file"]), (200, "evil.cho"))
        self.call("DELETE", "/api/songs/evil.cho")

    def test_index(self):
        with urllib.request.urlopen(self.base + "/") as r:
            self.assertIn(b"ChordPro", r.read())

    def test_convert_html_and_zip(self):
        r = json.loads(self.post("/api/convert", {"source": "html", "value": example("SOLDAT"), "transpose": 2}))
        self.assertTrue(r["ok"])
        self.assertIn("Ich [F#m]weiß", r["chordpro"])
        z = zipfile.ZipFile(io.BytesIO(self.post("/api/zip", {"files": [
            {"name": r["filename"], "content": r["chordpro"]}, {"name": r["filename"], "content": "x"}]})))
        self.assertEqual(z.namelist(), ["ok.danke.tschüss - Soldat.cho", "ok.danke.tschüss - Soldat (2).cho"])

    def test_errors(self):
        r = json.loads(self.post("/api/convert", {"source": "url", "value": "https://evil.net/"}))
        self.assertFalse(r["ok"])
        r = json.loads(self.post("/api/convert", {"source": "html", "value": "<html></html>"}))
        self.assertFalse(r["ok"])
        self.assertIn("js-store", r["error"])


class RequireDb(unittest.TestCase):
    """REQUIRE_DB=on: an unmounted song folder (empty mountpoint) must not get a fresh, empty database."""

    def run_app(self, song_dir, require):
        import socket, subprocess, sys, tempfile  # noqa: E401
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
        env = {k: v for k, v in os.environ.items() if not k.startswith("OIDC_")}
        env.update(SONG_DIR=song_dir, PORT=str(port), REQUIRE_DB="on" if require else "off")
        p = subprocess.Popen([sys.executable, "-I", os.path.join(ROOT, "app.py")],
                             env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.addCleanup(lambda: (p.poll() is None and p.kill(), p.wait()))
        return p, f"http://127.0.0.1:{port}/healthz"

    def health(self, url):
        for _ in range(100):
            try:
                return urllib.request.urlopen(url, timeout=2).status
            except urllib.error.HTTPError as e:
                return e.code
            except OSError:
                time.sleep(0.1)
        self.fail("app did not start")

    def test_missing_db_refuses_to_start(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p, _ = self.run_app(d, True)
            out = p.communicate(timeout=20)[0]
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("is the song folder mounted", out)
            self.assertEqual(os.listdir(d), [])  # no new database created

    def test_db_removed_while_running_is_unhealthy(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p, url = self.run_app(d, False)  # first start: creates the database
            self.assertEqual(self.health(url), 200)
            p.kill(); p.wait()
            p, url = self.run_app(d, True)
            self.assertEqual(self.health(url), 200)
            os.rename(os.path.join(d, ".dissonance.db"), os.path.join(d, "moved.db"))  # like an unmount
            self.assertEqual(self.health(url), 503)


class OldNames(unittest.TestCase):
    """Before 1.3 the data files had German names: .liederbuch.db and .papierkorb/ – renamed once on start-up."""

    def setUp(self):
        import tempfile
        from pathlib import Path
        import app
        self.app, self.old_dir = app, app.SONG_DIR
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        app.SONG_DIR = self.d
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(setattr, app, "SONG_DIR", self.old_dir)

    def write(self, name, text):
        (self.d / name).parent.mkdir(exist_ok=True)
        (self.d / name).write_text(text)

    def listing(self):
        return sorted(str(p.relative_to(self.d)) for p in self.d.rglob("*"))

    def test_rename(self):
        self.write(".liederbuch.db", "db")
        self.write(".liederbuch.db-journal", "journal")  # a crash's hot journal: must stay with its database
        self.write(".liederbuch.db-shm", "shm")
        self.write(".papierkorb/Lied 2026-01-01 120000.cho", "x")
        self.app.migrate_names()
        self.assertEqual(self.listing(), [".dissonance.db", ".dissonance.db-journal", ".dissonance.db-shm",
                                          ".trash", ".trash/Lied 2026-01-01 120000.cho"])
        self.assertEqual((self.d / ".dissonance.db").read_text(), "db")
        self.assertEqual((self.d / ".dissonance.db-journal").read_text(), "journal")
        self.app.migrate_names()  # again: nothing to do
        self.assertEqual(len(self.listing()), 5)

    def test_half_done(self):
        """Stopped after the journal was renamed, before the database: the next start finishes."""
        self.write(".liederbuch.db", "db")
        self.write(".dissonance.db-journal", "journal")
        self.app.migrate_names()
        self.assertEqual(self.listing(), [".dissonance.db", ".dissonance.db-journal"])

    def test_both_exist(self):
        self.write(".liederbuch.db", "old")
        self.write(".dissonance.db", "new")
        self.write(".papierkorb/A.cho", "old a")
        self.write(".papierkorb/B.cho", "old b")
        self.write(".trash/A.cho", "new a")
        self.app.migrate_names()
        self.assertEqual(((self.d / ".liederbuch.db").read_text(), (self.d / ".dissonance.db").read_text()), ("old", "new"))
        self.assertEqual(self.listing(), [".dissonance.db", ".liederbuch.db", ".trash", ".trash/A (2).cho", ".trash/A.cho",
                                          ".trash/B.cho"])
        self.assertEqual(((self.d / ".trash/A.cho").read_text(), (self.d / ".trash/A (2).cho").read_text()), ("new a", "old a"))

    def test_empty_folder_stays_empty(self):
        self.app.migrate_names()  # an unmounted dataset's empty mountpoint: nothing may be created
        self.assertEqual(self.listing(), [])

    def test_upgrade_with_require_db(self):
        """A server from before 1.3 with REQUIRE_DB=on starts on its old database (renamed) – nothing lost."""
        run = RequireDb.run_app.__get__(self)
        health = RequireDb.health.__get__(self)
        p, url = run(str(self.d), False)
        self.assertEqual(health(url), 200)
        base = url.rsplit("/", 1)[0]
        req = lambda m, path, obj=None: json.loads(urllib.request.urlopen(urllib.request.Request(
            base + path, json.dumps(obj).encode() if obj is not None else None, {"Content-Type": "application/json"},
            method=m)).read())
        song = req("POST", "/api/songs", {"content": "{title: Alt}\n[C]x\n"})
        req("DELETE", "/api/songs/" + urllib.parse.quote(song["file"]))  # into the trash
        p.kill(); p.wait()
        os.rename(self.d / ".dissonance.db", self.d / ".liederbuch.db")  # as a server before 1.3 left it
        os.rename(self.d / ".trash", self.d / ".papierkorb")
        p, url = run(str(self.d), True)
        self.assertEqual(health(url), 200)
        base = url.rsplit("/", 1)[0]  # a new port
        names = sorted(x.name for x in self.d.iterdir())
        self.assertIn(".dissonance.db", names)
        self.assertIn(".trash", names)
        self.assertNotIn(".liederbuch.db", names)
        self.assertNotIn(".papierkorb", names)
        self.assertEqual([x["title"] for x in req("GET", "/api/deleted")["songs"]], ["Alt"])  # history kept
        self.assertEqual(len(list((self.d / ".trash").iterdir())), 1)
        p.kill()
        self.assertIn("renamed .liederbuch.db -> .dissonance.db", p.communicate()[0])

class CampfireMigration(unittest.TestCase):
    """Before 1.3 campfire durations were 1–21 days (setting campfire_days)."""

    def run_migration(self, days, until_hours):
        import sqlite3
        import app
        db = sqlite3.connect(":memory:")
        db.executescript("CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT); "
                         "CREATE TABLE books (id INTEGER PRIMARY KEY, campfire_until INTEGER);")
        if days is not None:
            db.execute("INSERT INTO settings VALUES ('campfire_days', ?)", (days,))
        now = app.now_ms()
        db.execute("INSERT INTO books VALUES (1, ?), (2, NULL)", (now + until_hours * 3_600_000,))
        app.migrate_campfire(db)
        keys = dict(db.execute("SELECT key, value FROM settings"))
        left = db.execute("SELECT campfire_until FROM books WHERE id=1").fetchone()[0]
        return keys, round((left - now) / 3_600_000)

    def test_setting_and_running(self):
        for days, hours in (("1", "24"), ("2", "48"), ("5", "72"), ("7", "168"), ("21", "168"), ("x", "24")):
            keys, _ = self.run_migration(days, 1)
            self.assertEqual(keys, {"campfire_hours": hours}, days)
        keys, left = self.run_migration(None, 21 * 24)  # running for 3 weeks -> at most a week from now
        self.assertEqual((keys, left), ({}, 168))
        self.assertEqual(self.run_migration(None, 5)[1], 5)  # shorter ones stay

if __name__ == "__main__":
    unittest.main()

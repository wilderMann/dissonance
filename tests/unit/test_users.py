"""With login (fake OpenID provider): roles, visibility, collaboration, share links, campfire mode, admin pages."""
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


class Users(unittest.TestCase):
    """Login via (fake) Keycloak, public/private songs and songbooks, roles."""

    @classmethod
    def setUpClass(cls):
        import tempfile
        from pathlib import Path
        import app
        import auth
        cls.tmp = tempfile.TemporaryDirectory()
        app.SONG_DIR, app._db = Path(cls.tmp.name), None
        (app.SONG_DIR / "Alt - Altes Lied.cho").write_text("{title: Altes Lied}\n{artist: Alt}\n[C]x\n", encoding="utf-8")
        cls.kc = FakeKeycloak()
        cls.srv = AppServer(app)
        cls.base = "http://127.0.0.1:%d" % cls.srv.port
        app.PUBLIC_URL = cls.base
        app.OIDC = auth.OIDC(auth.Config(issuer=cls.kc.base, client_id="dissonance", client_secret="geheim"), cls.base + "/auth/callback")
        cls.app = app

    @classmethod
    def tearDownClass(cls):
        cls.app.OIDC, cls.app.PUBLIC_URL, cls.app._db = None, "", None
        cls.srv.shutdown()
        cls.kc.srv.shutdown()
        cls.tmp.cleanup()

    def client(self, who=None):
        import http.cookiejar
        jar = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        if who:
            self.kc.next = who
            with opener.open(self.base + "/auth/login?r=" + urllib.parse.quote("#/songbooks")) as r:
                self.assertTrue(r.url.endswith("/#/songbooks"), r.url)
        return opener

    def call(self, opener, method, path, obj=None, headers=None):
        data = json.dumps(obj).encode() if obj is not None else None
        req = urllib.request.Request(self.base + path, data, {"Content-Type": "application/json", **(headers or {})}, method=method)
        try:
            with opener.open(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_owner_change_and_activity(self):
        """Admins give songs a new owner in bulk edit (also legacy songs without owner); the admin page shows a user
        with their songs, songbooks and activity record."""
        dave = self.client({"sub": "d-4", "preferred_username": "dave", "name": "Dave", "groups": []})
        admin = self.client({"sub": "c-3", "preferred_username": "carol", "name": "Carol", "groups": ["/admin"]})
        st, song = self.call(dave, "POST", "/api/songs", {"content": "{title: Daves Lied}\n[C]x\n"})
        st, book = self.call(dave, "POST", "/api/books", {"name": "Daves Buch"})
        self.call(dave, "POST", f"/api/books/{book['id']}/songs", {"song": song["id"], "add": True})
        self.call(dave, "PUT", f"/api/books/{book['id']}", {"name": "Daves Liederbuch"})
        self.call(dave, "POST", "/api/visibility", {"book": book["id"], "public": False})
        self.call(dave, "POST", f"/api/books/{book['id']}/share", {"on": True})
        legacy = next(s for s in self.call(admin, "GET", "/api/songs")[1]["songs"] if s["title"] == "Altes Lied")
        # only admins may change the owner
        self.assertEqual(self.call(dave, "POST", "/api/songs/bulk", {"ids": [song["id"]], "changes": {"owner": "c-3"}})[0], 403)
        st, r = self.call(admin, "POST", "/api/songs/bulk", {"ids": [legacy["id"]], "changes": {"owner": "d-4"}})
        self.assertEqual((st, r["changed"]), (200, 1))
        mine = {s["title"]: s for s in self.call(dave, "GET", "/api/songs")[1]["songs"]}
        self.assertTrue(mine["Altes Lied"]["mine"] and mine["Altes Lied"]["editable"])
        # admin page: the user
        self.assertEqual(self.call(dave, "GET", "/api/admin/users/d-4")[0], 403)
        self.assertEqual(self.call(admin, "GET", "/api/admin/users/nobody")[0], 404)
        st, u = self.call(admin, "GET", "/api/admin/users/d-4")
        self.assertEqual((st, u["user"]["username"]), (200, "dave"))
        self.assertEqual(sorted(s["title"] for s in u["songs"]), ["Altes Lied", "Daves Lied"])
        self.assertEqual([(b["name"], b["public"], b["songs"]) for b in u["books"]], [("Daves Liederbuch", False, 1)])
        acts = [a["action"] for a in u["activity"]]
        for a in ("angemeldet", "neu", "Liederbuch angelegt", "Lied hinzugefügt", "Liederbuch umbenannt", "privat gemacht",
                  "Teilen-Link erstellt"):
            self.assertIn(a, acts)
        self.assertEqual(acts[0], "Teilen-Link erstellt")  # newest first
        st, carol = self.call(admin, "GET", "/api/admin/users/c-3")
        self.assertIn(("Besitzer geändert", "Altes Lied → dave"), [(a["action"], a["detail"]) for a in carol["activity"]])
        # clean up: songs back, book gone
        self.call(admin, "DELETE", f"/api/books/{book['id']}")
        self.assertIsNone(next(a for a in self.call(admin, "GET", "/api/admin/users/d-4")[1]["activity"]
                               if a["action"] == "Liederbuch angelegt")["id"])  # deleted book: no link
        with self.app.tx() as c:
            c.execute("UPDATE songs SET owner=NULL WHERE id=?", (legacy["id"],))
        self.call(dave, "DELETE", "/api/songs/Daves%20Lied.cho")

    def test_roles_and_visibility(self):
        alice = self.client({"sub": "a-1", "preferred_username": "alice", "name": "Alice", "groups": ["users"]})
        bob = self.client({"sub": "b-2", "preferred_username": "bob", "groups": []})
        admin = self.client({"sub": "c-3", "preferred_username": "carol", "name": "Carol", "groups": ["/admin"]})
        guest = self.client()
        self.assertEqual(self.call(alice, "GET", "/api/me")[1]["user"], {"name": "Alice", "username": "alice", "admin": False})
        self.assertTrue(self.call(admin, "GET", "/api/me")[1]["user"]["admin"])
        self.assertEqual(self.call(guest, "GET", "/api/me")[1], {"ok": True, "auth": True, "user": None, "provider": "", "account_url": "",
                                                              "notation": None, "notation_default": "intl", "guest_access": True, "version": self.app.VERSION,
                                                              "campfire": [], "tours": None, "starting": False, "palette": "amber", "theme": "dark"})
        # guests can't change anything
        self.assertEqual(self.call(guest, "POST", "/api/songs", {"content": "{title: G}\n"})[0], 401)
        self.assertEqual(self.call(guest, "POST", "/api/convert", {"source": "text", "value": "C\nx"})[0], 401)
        # alice: public (default) + private song, private book
        st, pub = self.call(alice, "POST", "/api/songs", {"content": "{title: Offen}\n{artist: A}\n[C]x\n"})
        st, priv = self.call(alice, "POST", "/api/songs", {"content": "{title: Geheim}\n{artist: A}\n[D]y\n", "public": False})
        st, book = self.call(alice, "POST", "/api/books", {"name": "Alices Buch", "public": False})
        self.call(alice, "POST", f"/api/books/{book['id']}/songs", {"song": priv["id"], "add": True})
        self.call(alice, "POST", f"/api/books/{book['id']}/songs", {"song": pub["id"], "add": True})
        titles = lambda o: sorted(s["title"] for s in self.call(o, "GET", "/api/songs")[1]["songs"])
        self.assertEqual(titles(guest), ["Altes Lied", "Offen"])
        self.assertEqual(titles(bob), ["Altes Lied", "Offen"])
        self.assertEqual(titles(alice), ["Altes Lied", "Geheim", "Offen"])
        self.assertEqual(titles(admin), ["Altes Lied", "Geheim", "Offen"])
        mine = {s["title"]: s for s in self.call(alice, "GET", "/api/songs")[1]["songs"]}
        self.assertEqual((mine["Geheim"]["public"], mine["Geheim"]["mine"], mine["Geheim"]["editable"], mine["Geheim"]["owner"]),
                         (False, True, True, "alice"))  # by nick (username), not the full name
        self.assertEqual((mine["Altes Lied"]["editable"], mine["Altes Lied"]["owner"]), (False, ""))  # from before: admins only
        # owners: shown by nick to signed-in users, never to guests; never the full name
        self.assertEqual({s["owner"] for s in self.call(guest, "GET", "/api/songs")[1]["songs"]}, {""})
        self.assertIn("alice", {s["owner"] for s in self.call(bob, "GET", "/api/songs")[1]["songs"]})
        self.assertIn("alice", {s["owner"] for s in self.call(admin, "GET", "/api/songs")[1]["songs"]})
        self.assertNotIn("Alice", {s["owner"] for s in self.call(bob, "GET", "/api/songs")[1]["songs"]})
        q = lambda f: "/api/songs/" + urllib.parse.quote(f)
        self.assertEqual(self.call(bob, "GET", q(priv["file"]))[0], 404)
        self.assertEqual(self.call(guest, "GET", q(priv["file"]))[0], 404)
        self.assertEqual(self.call(admin, "GET", q(priv["file"]))[0], 200)
        # bob can't edit/delete alice's song; the same song by bob simply becomes his own version "… (bob)"
        self.assertEqual(self.call(bob, "POST", "/api/songs", {"content": "{title: Offen}\n{artist: A}\n[G]z\n", "old": pub["file"]})[0], 403)
        self.assertEqual(self.call(bob, "DELETE", q(pub["file"]))[0], 403)
        st, copy = self.call(bob, "POST", "/api/songs", {"content": "{title: Offen}\n{artist: A}\n[G]z\n"})
        self.assertEqual((st, copy["file"]), (200, "A - Offen (bob).cho"))
        st, again = self.call(bob, "POST", "/api/songs", {"content": "{title: Offen}\n{artist: A}\n[G]z2\n", "overwrite": True})
        self.assertEqual((st, again["file"]), (200, "A - Offen (bob 2).cho"))  # never touches alice's song
        self.assertIn("[C]x", self.call(alice, "GET", q(pub["file"]))[1]["content"])
        titles_b = [s["title"] for s in self.call(bob, "GET", "/api/songs")[1]["songs"] if s["title"] == "Offen"]
        self.assertEqual(len(titles_b), 3)  # same title three times, told apart by the owner
        self.assertEqual(self.call(bob, "POST", "/api/songs", {"content": "{title: Altes Lied}\n{artist: Alt}\n[G]z\n", "old": "Alt - Altes Lied.cho"})[0], 403)
        self.assertEqual(self.call(admin, "POST", "/api/songs", {"content": "{title: Altes Lied}\n{artist: Alt}\n[G]z\n", "old": "Alt - Altes Lied.cho"})[0], 200)
        # books: private book invisible, bob's book may hold alice's public song but not the private one
        self.assertEqual(self.call(bob, "GET", f"/api/books/{book['id']}")[0], 404)
        with self.assertRaises(urllib.error.HTTPError) as cm:
            guest.open(self.base + f"/api/books/{book['id']}/export.zip")
        self.assertEqual(cm.exception.code, 404)
        st, bb = self.call(bob, "POST", "/api/books", {"name": "Bobs Buch"})
        self.assertEqual(self.call(bob, "POST", f"/api/books/{bb['id']}/songs", {"song": pub["id"], "add": True})[0], 200)
        self.assertEqual(self.call(bob, "POST", f"/api/books/{bb['id']}/songs", {"song": priv["id"], "add": True})[0], 404)
        self.assertEqual(self.call(bob, "POST", f"/api/books/{book['id']}/songs", {"song": pub["id"], "add": False})[0], 404)
        self.assertEqual(self.call(alice, "POST", f"/api/books/{bb['id']}/songs", {"song": pub["id"], "add": False})[0], 403)
        self.assertEqual([b["name"] for b in self.call(guest, "GET", "/api/books")[1]["books"]], ["Bobs Buch"])
        # alice makes her book public: guests see it, but only the public song in it
        self.assertEqual(self.call(bob, "POST", "/api/visibility", {"book": book["id"], "public": True})[0], 404)
        self.assertEqual(self.call(alice, "POST", "/api/visibility", {"book": book["id"], "public": True})[0], 200)
        st, gb = self.call(guest, "GET", f"/api/books/{book['id']}")
        self.assertEqual(([s["title"] for s in gb["songs"]], gb["editable"]), (["Offen"], False))
        self.assertEqual([s["title"] for s in self.call(alice, "GET", f"/api/books/{book['id']}")[1]["songs"]], ["Geheim", "Offen"])
        with guest.open(self.base + f"/api/books/{book['id']}/export.cho") as r:
            text = r.read().decode()
        self.assertIn("Offen", text)
        self.assertNotIn("Geheim", text)
        # reordering by alice keeps songs she can see; an admin-added private song of someone else stays in the book
        st, carols = self.call(admin, "POST", "/api/songs", {"content": "{title: Carols}\n[E]e\n", "public": False})
        self.call(admin, "POST", f"/api/books/{book['id']}/songs", {"song": carols["id"], "add": True})
        st, ab = self.call(alice, "GET", f"/api/books/{book['id']}")
        self.call(alice, "PUT", f"/api/books/{book['id']}", {"songs": [pub["id"], priv["id"]], "base_updated": ab["updated"]})
        self.assertEqual([s["title"] for s in self.call(admin, "GET", f"/api/books/{book['id']}")[1]["songs"]], ["Offen", "Geheim", "Carols"])
        # tempos per user: bob sees alice's (owner) tempo until he sets his own
        self.call(alice, "POST", "/api/tempo", {"song": pub["id"], "device": "phone", "speed": 12})
        self.assertEqual(self.call(bob, "GET", q(pub["file"]))[1]["tempos"], {"phone": 12})
        self.call(bob, "POST", "/api/tempo", {"song": pub["id"], "device": "phone", "speed": 20})
        self.assertEqual(self.call(bob, "GET", q(pub["file"]))[1]["tempos"], {"phone": 20})
        self.assertEqual(self.call(alice, "GET", q(pub["file"]))[1]["tempos"], {"phone": 12})
        self.assertEqual(self.call(guest, "POST", "/api/tempo", {"song": pub["id"], "device": "phone", "speed": 5})[0], 401)
        # history / deleted list respect ownership
        self.assertEqual(self.call(bob, "GET", f"/api/history/{priv['id']}")[0], 404)
        self.assertFalse(self.call(bob, "GET", f"/api/history/{pub['id']}")[1]["editable"])
        self.call(alice, "DELETE", q(priv["file"]))
        self.assertEqual([s["title"] for s in self.call(alice, "GET", "/api/deleted")[1]["songs"]], ["Geheim"])
        self.assertEqual(self.call(bob, "GET", "/api/deleted")[1]["songs"], [])
        st, h = self.call(alice, "GET", f"/api/history/{priv['id']}")
        self.assertEqual(self.call(bob, "POST", "/api/restore", {"version": h["versions"][0]["id"]})[0], 404)
        self.assertEqual(self.call(alice, "POST", "/api/restore", {"version": h["versions"][0]["id"]})[0], 200)
        # logout ends the session (and the Keycloak session)
        before = self.kc.logouts
        alice.open(self.base + "/auth/logout").read()
        self.assertEqual((self.kc.logouts, self.call(alice, "GET", "/api/me")[1]["user"]), (before + 1, None))

    def login_status(self, who):
        try:
            self.client(who)
            return 200
        except urllib.error.HTTPError as e:
            return e.code

    def test_offline_data(self):
        """One answer with every song and songbook the user may see, the same as asking for each of them."""
        alice = self.client({"sub": "off-a", "preferred_username": "offalice", "groups": []})
        bob = self.client({"sub": "off-b", "preferred_username": "offbob", "groups": []})
        priv = self.call(alice, "POST", "/api/songs", {"content": "{title: Offline Geheim}\n[D]y\n", "public": False})[1]["id"]
        pub = self.call(alice, "POST", "/api/songs", {"content": "{title: Offline Offen}\n[D]y\n"})[1]["id"]
        book = self.call(alice, "POST", "/api/books", {"name": "Offline-Buch"})[1]["id"]
        for s in (priv, pub):
            self.call(alice, "POST", f"/api/books/{book}/songs", {"song": s, "add": True})
        for who in (alice, bob, self.client()):
            st, d = self.call(who, "GET", "/api/offline")
            self.assertEqual((st, d["version"]), (200, self.app.VERSION))
            self.assertEqual(set(d["songs"]), {str(s["id"]) for s in self.call(who, "GET", "/api/songs")[1]["songs"]})
            self.assertEqual(set(d["books"]), {str(b["id"]) for b in self.call(who, "GET", "/api/books")[1]["books"]})
            self.assertEqual(str(priv) in d["songs"], who is alice)
            self.assertEqual([s["id"] for s in d["books"][str(book)]["songs"]], [priv, pub] if who is alice else [pub])
            self.assertEqual(d["songs"][str(pub)], self.call(who, "GET", f"/api/songs/{pub}")[1])
            self.assertEqual(d["books"][str(book)], self.call(who, "GET", f"/api/books/{book}")[1])
        for path in (f"/api/books/{book}", f"/api/songs/{priv}", f"/api/songs/{pub}"):  # other tests count the songs
            self.assertEqual(self.call(alice, "DELETE", path)[0], 200)

    def test_chord_view_per_user(self):
        """"Chords once" is stored per account, for songs and songbooks."""
        ann = self.client({"sub": "cv-a", "preferred_username": "cvann", "groups": []})
        bob = self.client({"sub": "cv-b", "preferred_username": "cvbob", "groups": []})
        song = self.call(ann, "POST", "/api/songs", {"content": "{title: CV Lied}\n[D]y\n"})[1]["id"]
        priv = self.call(ann, "POST", "/api/songs", {"content": "{title: CV Geheim}\n[D]y\n", "public": False})[1]["id"]
        book = self.call(ann, "POST", "/api/books", {"name": "CV-Buch"})[1]["id"]
        self.call(ann, "POST", f"/api/books/{book}/songs", {"song": song, "add": True})
        put = lambda who, **body: self.call(who, "POST", "/api/chord-view", body)
        self.assertEqual(put(ann, song=song, mode="first"), (200, {"ok": True, "chord_view": "first"}))
        self.assertEqual(put(ann, book=book, mode="strict")[0], 200)
        view = lambda who: (self.call(who, "GET", f"/api/songs/{song}")[1]["chord_view"], self.call(who, "GET", f"/api/books/{book}")[1]["chord_view"],
                            self.call(who, "GET", f"/api/books/{book}/contents")[1]["songs"][0]["chord_view"])
        self.assertEqual(view(ann), ("first", "strict", "first"))
        self.assertEqual(view(bob), (None, None, None))  # only for that account
        self.assertEqual(view(self.client()), (None, None, None))
        put(ann, song=song, mode="all")
        self.assertEqual(view(ann)[0], "all")
        put(ann, song=song, mode=None)
        self.assertEqual(view(ann), (None, "strict", None))
        self.assertEqual(put(ann, song=song, mode="quatsch")[0], 400)
        self.assertEqual(put(self.client(), song=song, mode="first")[0], 401)
        self.assertNotEqual(put(bob, song=priv, mode="first")[0], 200)  # a song bob may not see
        for path in (f"/api/books/{book}", f"/api/songs/{song}", f"/api/songs/{priv}"):  # other tests count the songs
            self.assertEqual(self.call(ann, "DELETE", path)[0], 200)

    def test_generic_provider_options(self):
        import auth
        cfg, saved = self.app.OIDC.cfg, dict(vars(self.app.OIDC.cfg))
        try:
            # roles in a nested claim (e.g. Keycloak realm roles), admin by role
            cfg.groups_claim, cfg.admin_groups = "realm_access.roles", ["dissonance-admin"]
            self.assertEqual(self.login_status({"sub": "r-1", "preferred_username": "rita", "realm_access": {"roles": ["dissonance-admin"]}}), 200)
            # groups only in userinfo (some providers), allowed_groups gate
            cfg.groups_claim, cfg.admin_groups, cfg.allowed_groups = "groups", ["admin"], ["band"]
            self.kc.userinfo = {"groups": ["band"], "email": "Uwe@Example.org"}
            self.assertEqual(self.login_status({"sub": "u-1", "preferred_username": "uwe"}), 200)
            self.kc.userinfo = {"groups": ["other"]}
            self.assertEqual(self.login_status({"sub": "u-2", "preferred_username": "olga"}), 403)
            # allowed domains / users
            cfg.allowed_groups, cfg.allowed_domains = [], ["example.org"]
            self.kc.userinfo = {}
            self.assertEqual(self.login_status({"sub": "d-1", "preferred_username": "dora", "email": "dora@example.org"}), 200)
            self.assertEqual(self.login_status({"sub": "d-2", "preferred_username": "evil", "email": "evil@example.com"}), 403)
            cfg.allowed_domains, cfg.allowed_users = [], ["dora@example.org"]
            self.assertEqual(self.login_status({"sub": "d-1", "preferred_username": "dora", "email": "dora@example.org"}), 200)
            self.assertEqual(self.login_status({"sub": "d-3", "preferred_username": "x", "email": "x@example.org"}), 403)
            # secret via POST body instead of Basic auth; public client (no secret, PKCE only)
            cfg.allowed_users, cfg.token_auth = [], "post"
            self.assertEqual(self.login_status({"sub": "p-1", "preferred_username": "paul"}), 200)
            cfg.client_secret, self.kc.public_ok = "", True
            self.assertEqual(self.login_status({"sub": "p-2", "preferred_username": "pia"}), 200)
        finally:
            vars(cfg).update(saved)
            self.kc.public_ok, self.kc.userinfo = False, {}
        st, me = self.call(self.client({"sub": "r-1", "preferred_username": "rita", "realm_access": {"roles": ["dissonance-admin"]}}), "GET", "/api/me")
        self.assertFalse(me["user"]["admin"])  # back to the default "groups" claim

    def test_config_from_env(self):
        import auth
        import tempfile
        self.assertIsNone(auth.Config.from_env({}))
        with tempfile.NamedTemporaryFile("w", suffix=".secret", delete=False) as f:
            f.write("s3cr3t\n")
        c = auth.Config.from_env({"OIDC_ISSUER": "https://idp.example/realms/x", "OIDC_CLIENT_ID": "songs",
                                  "OIDC_CLIENT_SECRET_PATH": f.name, "OIDC_SCOPE": "profile email groups",
                                  "OIDC_ADMIN_GROUPS": "admins, /music-admins", "OIDC_ALLOWED_GROUPS": "band",
                                  "OIDC_EXTRA_PARAMS": "prompt=login&kc_idp_hint=google", "OIDC_TOKEN_AUTH": "post",
                                  "OIDC_GROUPS_CLAIM": "roles", "OIDC_PROVIDER_NAME": "Authentik"})
        os.unlink(f.name)
        self.assertEqual((c.client_id, c.client_secret, c.scope, c.admin_groups, c.allowed_groups, c.token_auth, c.groups_claim),
                         ("songs", "s3cr3t", ["openid", "profile", "email", "groups"], ["admins", "/music-admins"], ["band"], "post", "roles"))
        self.assertEqual(c.extra_params, {"prompt": "login", "kc_idp_hint": "google"})
        with self.assertRaises(ValueError):
            auth.Config.from_env({"OIDC_ISSUER": "https://idp.example", "OIDC_PKCE": "off"})  # public client needs PKCE

    def test_admin_users(self):
        dora = self.client({"sub": "d-9", "preferred_username": "dora9", "name": "Dora"})
        eve = self.client({"sub": "e-9", "preferred_username": "eve9"})
        admin = self.client({"sub": "c-3", "preferred_username": "carol", "groups": ["admin"]})
        st, ds = self.call(dora, "POST", "/api/songs", {"content": "{title: Doras Lied}\n[C]x\n", "public": False})
        st, db = self.call(dora, "POST", "/api/books", {"name": "Doras Buch"})
        st, es = self.call(eve, "POST", "/api/songs", {"content": "{title: Eves Lied}\n[C]x\n"})
        self.assertEqual(self.call(dora, "GET", "/api/admin/users")[0], 403)
        st, r = self.call(admin, "GET", "/api/admin/users")
        users = {x["username"]: x for x in r["users"]}
        self.assertEqual((users["dora9"]["songs"], users["dora9"]["private"], users["dora9"]["books"]), (1, 1, 1))
        self.assertTrue(users["carol"]["me"])
        self.assertEqual(self.call(admin, "DELETE", "/api/admin/users/c-3?mode=transfer")[0], 400)  # not yourself
        self.assertEqual(self.call(dora, "DELETE", "/api/admin/users/e-9?mode=delete")[0], 403)
        self.assertEqual(self.call(admin, "DELETE", "/api/admin/users/d-9")[0], 400)  # mode missing
        # transfer: dora's song + book now belong to the admin, dora is logged out
        st, r = self.call(admin, "DELETE", "/api/admin/users/d-9?mode=transfer")
        self.assertEqual((st, r["songs"], r["books"]), (200, 1, 1))
        self.assertIsNone(self.call(dora, "GET", "/api/me")[1]["user"])
        mine = {x["title"]: x for x in self.call(admin, "GET", "/api/songs")[1]["songs"]}
        self.assertTrue(mine["Doras Lied"]["mine"])
        # delete: eve's song goes to the trash folder and the deleted list, restorable by the admin
        st, r = self.call(admin, "DELETE", "/api/admin/users/e-9?mode=delete")
        self.assertEqual((st, r["songs"]), (200, 1))
        self.assertNotIn("Eves Lied", [x["title"] for x in self.call(admin, "GET", "/api/songs")[1]["songs"]])
        self.assertIn("Eves Lied", [x["title"] for x in self.call(admin, "GET", "/api/deleted")[1]["songs"]])
        self.assertEqual(self.call(admin, "DELETE", "/api/admin/users/e-9?mode=delete")[0], 404)
        self.call(admin, "DELETE", "/api/songs/" + urllib.parse.quote(ds["file"]))  # leave nothing for other tests
        self.call(admin, "DELETE", f"/api/books/{db['id']}")

    def test_favorites_per_user(self):
        fred = self.client({"sub": "f-1", "preferred_username": "fred"})
        gina = self.client({"sub": "g-1", "preferred_username": "gina"})
        guest = self.client()
        st, pub = self.call(fred, "POST", "/api/songs", {"content": "{title: Herzlied}\n[C]x\n"})
        st, priv = self.call(gina, "POST", "/api/songs", {"content": "{title: Ginas Geheimnis}\n[C]x\n", "public": False})
        self.assertEqual(self.call(guest, "POST", "/api/favorite", {"song": pub["id"], "fav": True})[0], 401)  # guests: browser
        self.call(fred, "POST", "/api/favorite", {"song": pub["id"], "fav": True})
        fav = lambda o: {s["title"] for s in self.call(o, "GET", "/api/songs")[1]["songs"] if s["fav"]}
        self.assertEqual((fav(fred), fav(gina), fav(guest)), ({"Herzlied"}, set(), set()))
        self.assertEqual(self.call(fred, "POST", "/api/favorite", {"song": priv["id"], "fav": True})[0], 404)  # private of others
        # merging a guest's browser favorites after login: unknown/private ids are skipped
        st, r = self.call(gina, "POST", "/api/favorite", {"songs": [pub["id"], priv["id"], 99999], "fav": True})
        self.assertEqual((st, fav(gina)), (200, {"Herzlied", "Ginas Geheimnis"}))
        admin = self.client({"sub": "c-3", "preferred_username": "carol", "groups": ["admin"]})
        self.call(admin, "DELETE", "/api/admin/users/f-1?mode=transfer")
        with self.app.tx() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM favorites WHERE user='f-1'").fetchone()[0], 0)
        for f in (pub, priv):
            self.call(admin, "DELETE", "/api/songs/" + urllib.parse.quote(f["file"]))

    def test_share_links(self):
        hans = self.client({"sub": "h-1", "preferred_username": "hans"})
        ida = self.client({"sub": "i-1", "preferred_username": "ida"})
        admin = self.client({"sub": "c-3", "preferred_username": "carol", "groups": ["admin"]})
        guest = self.client()
        st, mine = self.call(hans, "POST", "/api/songs", {"content": "{title: Hans privat}\n[C]x\n", "public": False})
        st, pub = self.call(hans, "POST", "/api/songs", {"content": "{title: Hans offen}\n[C]x\n"})
        st, other = self.call(ida, "POST", "/api/songs", {"content": "{title: Idas Geheimnis}\n[C]x\n", "public": False})
        st, book = self.call(hans, "POST", "/api/books", {"name": "Hans Buch", "public": False})
        bid = book["id"]
        for s in (mine, pub):
            self.call(hans, "POST", f"/api/books/{bid}/songs", {"song": s["id"], "add": True})
        self.call(admin, "POST", f"/api/books/{bid}/songs", {"song": other["id"], "add": True})  # someone else's private song
        self.assertIsNone(self.call(hans, "GET", f"/api/books/{bid}")[1]["share"])
        # only who may edit the book can share it
        self.assertEqual(self.call(ida, "POST", f"/api/books/{bid}/share", {"on": True})[0], 404)
        self.assertEqual(self.call(guest, "POST", f"/api/books/{bid}/share", {"on": True})[0], 404)
        st, r = self.call(hans, "POST", f"/api/books/{bid}/share", {"on": True})
        tok = r["share"]
        self.assertTrue(st == 200 and len(tok) >= 20, r)
        self.assertEqual(self.call(hans, "POST", f"/api/books/{bid}/share", {"on": True})[1]["share"], tok)  # stays the same
        self.assertEqual(self.call(hans, "GET", f"/api/books/{bid}")[1]["share"], tok)
        self.assertTrue([b for b in self.call(hans, "GET", "/api/books")[1]["books"] if b["id"] == bid][0]["shared"])
        # with the link a guest sees the private book, read-only, with the owner's songs but not ida's private one
        st, gb = self.call(guest, "GET", f"/api/shared/{tok}")
        self.assertEqual((st, gb["name"], gb["editable"], gb["share"], gb["via_share"]), (200, "Hans Buch", False, None, True))
        self.assertEqual([s["title"] for s in gb["songs"]], ["Hans privat", "Hans offen"])
        q = lambda f: "/api/shared/" + tok + "/songs/" + urllib.parse.quote(f)
        st, s = self.call(guest, "GET", q(mine["file"]))
        self.assertEqual((st, s["via_share"], s["editable"]), (200, True, False))
        self.assertEqual(self.call(guest, "GET", q(other["file"]))[0], 404)
        self.assertEqual(self.call(guest, "GET", "/api/songs/" + urllib.parse.quote(mine["file"]))[0], 404)  # without the link
        st, iv = self.call(ida, "GET", q(other["file"]))  # her own song: visible to her anyway
        self.assertEqual((st, iv["via_share"]), (200, False))
        st, s = self.call(ida, "GET", q(pub["file"]))
        self.assertEqual((st, s["via_share"]), (200, False))
        self.assertEqual(self.call(guest, "GET", f"/api/shared/{tok}/contents")[1]["songs"][0]["content"], "{title: Hans privat}\n[C]x\n")
        with guest.open(self.base + f"/api/shared/{tok}/export.cho") as r:
            text = r.read().decode()
        self.assertIn("Hans privat", text)
        self.assertNotIn("Idas Geheimnis", text)
        # a private song that is not in the book can't be read through the link
        st, lone = self.call(hans, "POST", "/api/songs", {"content": "{title: Hans allein}\n[C]x\n", "public": False})
        self.assertEqual(self.call(guest, "GET", q(lone["file"]))[0], 404)
        # new link: the old one stops working; switching off: no link at all
        st, r = self.call(hans, "POST", f"/api/books/{bid}/share", {"on": True, "renew": True})
        self.assertNotEqual(r["share"], tok)
        self.assertEqual(self.call(guest, "GET", f"/api/shared/{tok}")[0], 404)
        tok = r["share"]
        self.assertEqual(self.call(hans, "POST", f"/api/books/{bid}/share", {"on": False})[1]["share"], None)
        self.assertEqual(self.call(guest, "GET", f"/api/shared/{tok}")[0], 404)
        self.assertEqual(self.call(guest, "GET", "/api/shared/short")[0], 404)
        for f in (mine, pub, lone):
            self.call(admin, "DELETE", "/api/songs/" + urllib.parse.quote(f["file"]))
        self.call(admin, "DELETE", "/api/songs/" + urllib.parse.quote(other["file"]))
        self.call(admin, "DELETE", f"/api/books/{bid}")

    def test_tours_per_user(self):
        """Page introductions: per signed-in user, the same on every device; guests get none."""
        tina = self.client({"sub": "t-1", "preferred_username": "tina"})
        tom = self.client({"sub": "t-2", "preferred_username": "tom"})
        guest = self.client()
        self.assertEqual(self.call(tina, "GET", "/api/me")[1]["tours"], [])
        self.assertEqual(self.call(tina, "POST", "/api/me/tours", {"seen": "book"})[1]["tours"], ["book"])
        other_device = self.client({"sub": "t-1", "preferred_username": "tina"})
        self.assertEqual(self.call(other_device, "GET", "/api/me")[1]["tours"], ["book"])
        self.assertEqual(self.call(tom, "GET", "/api/me")[1]["tours"], [])
        self.assertIsNone(self.call(guest, "GET", "/api/me")[1]["tours"])
        self.assertEqual(self.call(guest, "POST", "/api/me/tours", {"seen": "book"})[0], 401)
        self.assertEqual(self.call(tina, "POST", "/api/me/tours", {"seen": "off"})[1]["tours"], ["book", "off"])  # switched off
        self.assertEqual(self.call(tina, "POST", "/api/me/tours", {"unseen": "off"})[1]["tours"], ["book"])
        self.assertEqual(self.call(tina, "POST", "/api/me/tours", {"unseen": "Bad!"})[0], 400)
        self.assertEqual(self.call(tina, "POST", "/api/me/tours", {"reset": True})[1]["tours"], [])
        self.assertEqual(self.call(other_device, "GET", "/api/me")[1]["tours"], [])

    def test_ids_in_addresses(self):
        """Links use numbers (#/song/42-…, #/songbook/4-…): guessing one must not tell whether something private
        exists – a private song or songbook of someone else answers exactly like one that does not exist."""
        nora = self.client({"sub": "n-1", "preferred_username": "nora"})  # own user: her deleted songs stay out of other tests
        bob = self.client({"sub": "b-2", "preferred_username": "bob", "groups": []})
        guest = self.client()
        st, priv = self.call(nora, "POST", "/api/songs", {"content": "{title: Nummer geheim}\n[C]x\n", "public": False})
        st, pub = self.call(nora, "POST", "/api/songs", {"content": "{title: Nummer offen}\n[C]x\n"})
        st, book = self.call(nora, "POST", "/api/books", {"name": "Nummernbuch", "public": False})
        bid = book["id"]
        self.call(nora, "POST", f"/api/books/{bid}/songs", {"song": priv["id"], "add": True})
        # the owner opens songs by id as by file name
        st, s = self.call(nora, "GET", f"/api/songs/{priv['id']}")
        self.assertEqual((st, s["id"], s["file"]), (200, priv["id"], priv["file"]))
        self.assertEqual(self.call(guest, "GET", f"/api/songs/{pub['id']}")[1]["file"], pub["file"])
        # others: same answer as for nothing at all
        for who in (bob, guest):
            self.assertEqual(self.call(who, "GET", f"/api/songs/{priv['id']}"), self.call(who, "GET", "/api/songs/999999"))
            self.assertEqual(self.call(who, "GET", "/api/songs/" + urllib.parse.quote(priv["file"])),
                             self.call(who, "GET", "/api/songs/" + urllib.parse.quote("Gibt es - nicht.cho")))
            for sub in ("", "/contents", "/inhalt"):
                self.assertEqual(self.call(who, "GET", f"/api/books/{bid}{sub}"), self.call(who, "GET", f"/api/books/999999{sub}"))
        self.assertEqual(self.call(bob, "GET", f"/api/songs/{priv['id']}")[0], 404)
        self.assertEqual(self.call(nora, "GET", "/api/songs/0")[0], 404)
        # the German sub-paths from before 1.1.0 still work
        self.assertEqual(self.call(nora, "GET", f"/api/books/{bid}/inhalt"), self.call(nora, "GET", f"/api/books/{bid}/contents"))
        st, r = self.call(nora, "POST", f"/api/books/{bid}/lied", {"song": pub["id"], "add": True})
        self.assertEqual(st, 200)
        self.assertEqual([x["id"] for x in self.call(nora, "GET", f"/api/books/{bid}")[1]["songs"]], [priv["id"], pub["id"]])
        # through a share link: songs of the book by id, nothing else
        tok = self.call(nora, "POST", f"/api/books/{bid}/share", {"on": True})[1]["share"]
        st, s = self.call(guest, "GET", f"/api/shared/{tok}/songs/{priv['id']}")
        self.assertEqual((st, s["file"], s["via_share"]), (200, priv["file"], True))
        st, lone = self.call(nora, "POST", "/api/songs", {"content": "{title: Nummer allein}\n[C]x\n", "public": False})
        self.assertEqual(self.call(guest, "GET", f"/api/shared/{tok}/songs/{lone['id']}"),
                         self.call(guest, "GET", f"/api/shared/{tok}/songs/999999"))
        self.assertEqual(self.call(guest, "GET", f"/api/shared/{tok}/inhalt"), self.call(guest, "GET", f"/api/shared/{tok}/contents"))
        # a deleted song's id leads nowhere
        self.call(nora, "DELETE", f"/api/songs/{lone['id']}")
        self.assertEqual(self.call(nora, "GET", f"/api/songs/{lone['id']}")[0], 404)
        for f in (priv, pub):
            self.call(nora, "DELETE", f"/api/songs/{f['id']}")
        self.call(nora, "DELETE", f"/api/books/{bid}")

    def test_palette(self):
        """Colour scheme: one for the whole server, set by admins, everybody (guests too) gets it with api/me."""
        hans = self.client({"sub": "h-1", "preferred_username": "hans"})
        admin = self.client({"sub": "c-3", "preferred_username": "carol", "groups": ["admin"]})
        guest = self.client()
        self.assertEqual(self.call(admin, "GET", "/api/admin/settings")[1]["palette"], "amber")  # out of the box
        for p in ("/icon.svg", "/icon-192.png", "/icon-512.png", "/icon-maskable-512.png", "/apple-touch-icon.png"):
            with urllib.request.urlopen(self.base + p) as r:
                self.assertEqual(r.status, 200, p)
                if p == "/icon.svg":
                    self.assertIn(b"#f59e0b", r.read())
        self.assertEqual(self.call(hans, "PUT", "/api/admin/settings", {"palette": "ember"})[0], 403)
        self.assertEqual(self.call(guest, "PUT", "/api/admin/settings", {"palette": "ember"})[0], 403)
        for bad in ("pink", "", None, 3, ["ember"]):
            self.assertEqual(self.call(admin, "PUT", "/api/admin/settings", {"palette": bad})[0], 400, bad)
        try:
            self.assertEqual(self.call(admin, "PUT", "/api/admin/settings", {"palette": "ember"})[1]["palette"], "ember")
            for who in (hans, admin, guest):
                self.assertEqual(self.call(who, "GET", "/api/me")[1]["palette"], "ember")
            self.assertEqual(self.call(admin, "PUT", "/api/admin/settings", {"share_days": 30})[1]["palette"], "ember")  # untouched
            with urllib.request.urlopen(self.base + "/icon.svg") as r:  # the app icon follows the scheme
                self.assertIn(b"#ff7a59", r.read())
        finally:
            self.call(admin, "PUT", "/api/admin/settings", {"palette": "amber"})

    def test_theme_default(self):
        """Light/dark/auto for everybody who hasn't chosen: set by admins, dark out of the box, sent with api/me."""
        hans = self.client({"sub": "h-1", "preferred_username": "hans"})
        admin = self.client({"sub": "c-3", "preferred_username": "carol", "groups": ["admin"]})
        guest = self.client()
        self.assertEqual(self.call(admin, "GET", "/api/admin/settings")[1]["theme"], "dark")
        self.assertEqual(self.call(guest, "GET", "/api/me")[1]["theme"], "dark")
        self.assertEqual(self.call(hans, "PUT", "/api/admin/settings", {"theme": "light"})[0], 403)
        self.assertEqual(self.call(guest, "PUT", "/api/admin/settings", {"theme": "light"})[0], 403)
        for bad in ("pink", "", None, 3, ["light"]):
            self.assertEqual(self.call(admin, "PUT", "/api/admin/settings", {"theme": bad})[0], 400, bad)
        try:
            for t in ("light", "auto"):
                self.assertEqual(self.call(admin, "PUT", "/api/admin/settings", {"theme": t})[1]["theme"], t)
                for who in (hans, admin, guest):
                    self.assertEqual(self.call(who, "GET", "/api/me")[1]["theme"], t)
            self.assertEqual(self.call(admin, "PUT", "/api/admin/settings", {"palette": "amber"})[1]["theme"], "auto")  # untouched
        finally:
            self.call(admin, "PUT", "/api/admin/settings", {"theme": "dark"})

    def test_share_lifetime(self):
        hans = self.client({"sub": "h-1", "preferred_username": "hans"})
        admin = self.client({"sub": "c-3", "preferred_username": "carol", "groups": ["admin"]})
        guest = self.client()
        st, book = self.call(hans, "POST", "/api/books", {"name": "Ablaufbuch", "public": False})
        bid, day = book["id"], 86_400_000
        # the default lifetime is an admin setting (built-in 30 days); only admins read or change it
        self.assertEqual(self.call(hans, "GET", "/api/admin/settings")[0], 403)
        self.assertEqual(self.call(hans, "PUT", "/api/admin/settings", {"share_days": 0})[0], 403)
        self.assertEqual(self.call(guest, "GET", "/api/admin/settings")[0], 403)
        self.assertEqual(self.call(admin, "GET", "/api/admin/settings")[1]["share_days"], 30)
        now = time.time() * 1000
        st, r = self.call(hans, "POST", f"/api/books/{bid}/share", {"on": True})
        self.assertAlmostEqual(r["share_expires"], now + 30 * day, delta=60_000)
        self.assertEqual(self.call(hans, "GET", f"/api/books/{bid}")[1]["share_days"], 30)
        for bad in (-1, 3651, "7", True, 1.5):
            self.assertEqual(self.call(admin, "PUT", "/api/admin/settings", {"share_days": bad})[0], 400, bad)
            self.assertEqual(self.call(hans, "POST", f"/api/books/{bid}/share", {"on": True, "days": bad})[0], 400, bad)
        self.assertEqual(self.call(admin, "PUT", "/api/admin/settings", {"share_days": 7})[1]["share_days"], 7)
        # existing links keep their date; new links get the new default; an explicit choice wins
        self.assertAlmostEqual(self.call(hans, "POST", f"/api/books/{bid}/share", {"on": True})[1]["share_expires"],
                               now + 30 * day, delta=60_000)
        st, r = self.call(hans, "POST", f"/api/books/{bid}/share", {"on": True, "renew": True})
        self.assertAlmostEqual(r["share_expires"], now + 7 * day, delta=60_000)
        st, r = self.call(hans, "POST", f"/api/books/{bid}/share", {"on": True, "renew": True, "days": 1})
        self.assertAlmostEqual(r["share_expires"], now + day, delta=60_000)
        tok = r["share"]
        # extend without a new token; 0 = no expiry
        st, r = self.call(hans, "POST", f"/api/books/{bid}/share", {"on": True, "days": 0})
        self.assertEqual((r["share"], r["share_expires"]), (tok, None))
        self.assertEqual(self.call(guest, "GET", f"/api/shared/{tok}")[0], 200)
        # expired: the link stops working, the book list no longer says "shared"; extending revives the same link
        self.call(hans, "POST", f"/api/books/{bid}/share", {"on": True, "days": 1})
        with self.app.tx() as c:
            c.execute("UPDATE books SET share_expires=? WHERE id=?", (int(now) - 1000, bid))
        st, err = self.call(guest, "GET", f"/api/shared/{tok}")
        self.assertEqual((st, err["error"]), (404, "This link has expired."))
        self.assertEqual(self.call(guest, "GET", f"/api/shared/{tok}/contents")[0], 404)
        self.assertFalse([b for b in self.call(hans, "GET", "/api/books")[1]["books"] if b["id"] == bid][0]["shared"])
        self.assertEqual(self.call(hans, "GET", f"/api/books/{bid}")[1]["share"], tok)  # the owner still sees it
        self.assertEqual(self.call(hans, "POST", f"/api/books/{bid}/share", {"on": True, "days": 90})[1]["share"], tok)
        self.assertEqual(self.call(guest, "GET", f"/api/shared/{tok}")[0], 200)
        # switching off clears the date too
        self.assertEqual(self.call(hans, "POST", f"/api/books/{bid}/share", {"on": False})[1]["share_expires"], None)
        self.call(admin, "PUT", "/api/admin/settings", {"share_days": 30})
        self.call(admin, "DELETE", f"/api/books/{bid}")

    def test_collaboration(self):
        ann = self.client({"sub": "n-1", "preferred_username": "ann", "name": "Ann"})
        ben = self.client({"sub": "b-9", "preferred_username": "ben", "name": "Ben"})
        cat = self.client({"sub": "k-7", "preferred_username": "cat", "name": "Cat"})
        admin = self.client({"sub": "c-3", "preferred_username": "carol", "groups": ["admin"]})
        guest = self.client()
        q = lambda f: "/api/songs/" + urllib.parse.quote(f)
        st, song = self.call(ann, "POST", "/api/songs", {"content": "{title: Zusammen}\n{artist: Ann}\n[C]eins\n", "public": False})
        sid, f = song["id"], song["file"]
        # the user directory is for signed-in users only
        self.assertEqual(self.call(guest, "GET", "/api/users")[0], 401)
        names = [x["username"] for x in self.call(ben, "GET", "/api/users")[1]["users"]]
        self.assertTrue({"ann", "ben", "cat"} <= set(names), names)
        # nobody but ann (and admins) sees/edits the private song yet
        self.assertEqual(self.call(ben, "GET", q(f))[0], 404)
        self.assertEqual(self.call(ben, "GET", f"/api/collab/song/{sid}")[0], 404)
        self.assertEqual(self.call(ben, "PUT", f"/api/collab/song/{sid}", {"users": ["b-9"]})[0], 404)
        # ann invites ben (unknown ids and herself are ignored)
        st, co = self.call(ann, "PUT", f"/api/collab/song/{sid}", {"users": ["b-9", "n-1", "nobody"]})
        self.assertEqual((st, co["all"], [x["username"] for x in co["users"]]), (200, False, ["ben"]))
        st, s = self.call(ben, "GET", q(f))
        self.assertEqual((st, s["editable"], s["manage"], s["collab"], s["owner"]), (200, True, False, True, "ann"))  # owner by nick, not full name
        self.assertTrue([x for x in self.call(ben, "GET", "/api/songs")[1]["songs"] if x["id"] == sid][0]["collab"])
        self.assertEqual(self.call(cat, "GET", q(f))[0], 404)
        # ben edits; the history says who did what (only to people working on the song)
        st, r = self.call(ben, "POST", "/api/songs", {"content": "{title: Zusammen}\n{artist: Ann}\n[C]eins [G]zwei\n",
                                                      "old": f, "base_mtime": s["mtime"], "public": True})
        self.assertEqual(st, 200, r)
        self.assertEqual(self.call(ann, "GET", q(f))[1]["public"], False)  # collaborators can't change visibility
        st, h = self.call(ann, "GET", f"/api/history/{sid}")
        self.assertEqual([(v["action"], v["by"]) for v in h["versions"]], [("geändert", "ben"), ("neu", "ann")])
        # but not delete it, change visibility or the collaborators
        self.assertEqual(self.call(ben, "DELETE", q(f))[0], 403)
        self.assertEqual(self.call(ben, "POST", "/api/visibility", {"song": sid, "public": True})[0], 403)
        self.assertEqual(self.call(ben, "PUT", f"/api/collab/song/{sid}", {"users": ["b-9", "k-7"]})[0], 403)
        self.assertEqual(self.call(ben, "GET", f"/api/collab/song/{sid}")[1]["manage"], False)
        # he may restore an older version
        st, r = self.call(ben, "POST", "/api/restore", {"version": h["versions"][1]["id"]})
        self.assertEqual(st, 200, r)
        # "all signed-in users": cat may edit now, guests still see nothing (the song is private)
        self.call(ann, "PUT", f"/api/collab/song/{sid}", {"all": True, "users": ["b-9"]})
        self.assertEqual(self.call(cat, "GET", q(f))[1]["editable"], True)
        self.assertEqual(self.call(guest, "GET", q(f))[0], 404)
        self.assertEqual(self.call(guest, "GET", f"/api/history/{sid}")[0], 404)
        # taking it back
        self.call(ann, "PUT", f"/api/collab/song/{sid}", {"all": False, "users": []})
        self.assertEqual(self.call(ben, "GET", q(f))[0], 404)
        self.assertEqual(self.call(cat, "POST", "/api/songs", {"content": "{title: Zusammen}\n{artist: Ann}\nx\n", "old": f})[0], 404)

        # songbook collaboration: ben may change the book's songs and edit ann's songs in it – not other people's
        st, own2 = self.call(ann, "POST", "/api/songs", {"content": "{title: Annas Zweites}\n[D]x\n", "public": False})
        st, catsong = self.call(cat, "POST", "/api/songs", {"content": "{title: Cats Lied}\n[E]x\n"})
        st, bk = self.call(ann, "POST", "/api/books", {"name": "Bandbuch", "public": False})
        bid = bk["id"]
        for x in (song, own2):
            self.call(ann, "POST", f"/api/books/{bid}/songs", {"song": x["id"], "add": True})
        self.call(ann, "POST", f"/api/books/{bid}/songs", {"song": catsong["id"], "add": True})
        self.assertEqual(self.call(ben, "GET", f"/api/books/{bid}")[0], 404)
        self.call(ann, "PUT", f"/api/collab/book/{bid}", {"users": ["b-9"]})
        st, b = self.call(ben, "GET", f"/api/books/{bid}")
        self.assertEqual((st, b["editable"], b["manage"], b["share"]), (200, True, False, None))
        self.assertEqual([x["title"] for x in b["songs"]], ["Zusammen", "Annas Zweites", "Cats Lied"])
        lst = [x for x in self.call(ben, "GET", "/api/books")[1]["books"] if x["id"] == bid][0]
        self.assertEqual((lst["together"], lst["collab"], lst["count"]), (True, True, 3))
        self.assertEqual(self.call(ben, "GET", q(own2["file"]))[1]["editable"], True)
        self.assertEqual(self.call(ben, "GET", q(catsong["file"]))[1]["editable"], False)  # cat's song: read only
        self.assertEqual(self.call(ben, "POST", "/api/songs", {"content": "{title: Cats Lied}\n[E]y\n", "old": catsong["file"]})[0], 403)
        self.assertEqual(self.call(ben, "PUT", f"/api/books/{bid}", {"name": "Bandbuch 2"})[0], 200)
        self.assertIn(bid, self.call(ben, "GET", q(own2["file"]))[1]["books"])  # shows in his 📚 dialog
        self.assertEqual(self.call(ben, "POST", f"/api/books/{bid}/songs", {"song": own2["id"], "add": False})[0], 200)
        self.assertEqual(self.call(ben, "GET", q(own2["file"]))[0], 404)  # out of the book: private again for him
        self.assertEqual(self.call(ben, "POST", "/api/visibility", {"book": bid, "public": True})[0], 403)
        # passing on a private book: collaborators may (share link, campfire mode) – see test_pass_on
        self.assertEqual(self.call(ben, "DELETE", f"/api/books/{bid}")[0], 403)
        self.assertEqual(self.call(ben, "PUT", f"/api/collab/book/{bid}", {"users": []})[0], 403)
        # deleting the user removes the collaboration
        self.call(admin, "DELETE", "/api/admin/users/b-9?mode=transfer")
        with self.app.tx() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM collab WHERE who='b-9'").fetchone()[0], 0)
        self.call(ann, "DELETE", f"/api/books/{bid}")
        with self.app.tx() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM collab WHERE kind='book' AND rid=?", (bid,)).fetchone()[0], 0)
        for x in (song, own2):
            self.call(ann, "DELETE", q(x["file"]))
        self.call(cat, "DELETE", q(catsong["file"]))

    def test_import_over_existing_song(self):
        """Importing a song that exists: conflict with the file name; overwrite = next version of that song."""
        ann = self.client({"sub": "n-1", "preferred_username": "ann", "name": "Ann"})
        q = lambda f: "/api/songs/" + urllib.parse.quote(f)
        st, a = self.call(ann, "POST", "/api/songs", {"content": "{title: Doppelt}\n[C]alt\n"})
        st, err = self.call(ann, "POST", "/api/songs", {"content": "{title: Doppelt}\n[C]neu\n"})
        self.assertEqual((st, err["conflict"], err["file"], err["editable"]), (409, "exists", a["file"], True))
        st, b = self.call(ann, "POST", "/api/songs", {"content": "{title: Doppelt}\n[C]neu\n", "overwrite": True})
        self.assertEqual((st, b["id"], b["file"]), (200, a["id"], a["file"]))  # same song, history kept
        st, h = self.call(ann, "GET", f"/api/history/{a['id']}")
        self.assertEqual([v["action"] for v in h["versions"]], ["importiert", "neu"])
        st, c2 = self.call(ann, "POST", "/api/songs", {"content": "{title: Doppelt}\n[C]drei\n", "copy": True})
        self.assertEqual((st, c2["file"]), (200, "Doppelt (2).cho"))
        # the same text again: no extra version
        self.call(ann, "POST", "/api/songs", {"content": "{title: Doppelt}\n[C]neu\n", "overwrite": True})
        self.assertEqual(len(self.call(ann, "GET", f"/api/history/{a['id']}")[1]["versions"]), 2)
        for f in (a["file"], c2["file"]):
            self.call(ann, "DELETE", q(f))

    def test_chord_notation_setting(self):
        """Chord names on screen: per user (intl/german), default for everybody set by admins."""
        ann = self.client({"sub": "n-1", "preferred_username": "ann", "name": "Ann"})
        admin = self.client({"sub": "c-3", "preferred_username": "carol", "groups": ["admin"]})
        guest = self.client()
        me = lambda o: {k: v for k, v in self.call(o, "GET", "/api/me")[1].items() if k.startswith("notation")}
        self.assertEqual(me(ann), {"notation": None, "notation_default": "intl"})
        self.assertEqual(self.call(guest, "PUT", "/api/me/notation", {"notation": "german"})[0], 401)
        self.assertEqual(self.call(ann, "PUT", "/api/me/notation", {"notation": "deutsch"})[0], 400)
        self.assertEqual(self.call(ann, "PUT", "/api/me/notation", {"notation": "german"})[1]["notation"], "german")
        self.assertEqual(me(ann), {"notation": "german", "notation_default": "intl"})
        # admin default: only admins; applies to users without their own choice and to guests
        self.assertEqual(self.call(ann, "PUT", "/api/admin/settings", {"notation": "german"})[0], 403)
        self.assertEqual(self.call(admin, "PUT", "/api/admin/settings", {"notation": "x"})[0], 400)
        self.assertEqual(self.call(admin, "PUT", "/api/admin/settings", {"notation": "german"})[1]["notation"], "german")
        self.assertEqual(me(guest), {"notation": None, "notation_default": "german"})
        self.assertEqual(self.call(ann, "PUT", "/api/me/notation", {"notation": None})[1]["notation"], None)  # back to default
        self.assertEqual(me(ann), {"notation": None, "notation_default": "german"})
        self.assertEqual(self.call(admin, "GET", "/api/admin/settings")[1]["notation"], "german")
        self.call(admin, "PUT", "/api/admin/settings", {"notation": "intl"})

    def test_guest_access_off(self):
        """GUEST_ACCESS=off: guests see nothing but share links; signed-in users see public things as before."""
        ann = self.client({"sub": "n-1", "preferred_username": "ann", "name": "Ann"})
        guest = self.client()
        q = lambda f: "/api/songs/" + urllib.parse.quote(f)
        st, song = self.call(ann, "POST", "/api/songs", {"content": "{title: Offenes Lied}\n[C]x\n"})
        st, book = self.call(ann, "POST", "/api/books", {"name": "Offenes Buch"})
        self.call(ann, "POST", f"/api/books/{book['id']}/songs", {"song": song["id"], "add": True})
        tok = self.call(ann, "POST", f"/api/books/{book['id']}/share", {"on": True})[1]["share"]
        self.assertEqual(self.call(guest, "GET", q(song["file"]))[0], 200)  # default: guests read public songs
        self.app.GUEST_ACCESS = False
        try:
            self.assertEqual(self.call(guest, "GET", "/api/me")[1]["guest_access"], False)
            self.assertEqual(self.call(guest, "GET", "/api/songs")[1]["songs"], [])
            self.assertEqual(self.call(guest, "GET", "/api/books")[1]["books"], [])
            self.assertEqual(self.call(guest, "GET", q(song["file"]))[0], 404)
            self.assertEqual(self.call(guest, "GET", f"/api/books/{book['id']}")[0], 404)
            self.assertEqual(self.call(guest, "GET", f"/api/history/{song['id']}")[0], 404)
            # the share link still works, song included
            st, b = self.call(guest, "GET", f"/api/shared/{tok}")
            self.assertEqual((st, [x["title"] for x in b["songs"]]), (200, ["Offenes Lied"]))
            self.assertEqual(self.call(guest, "GET", f"/api/shared/{tok}/songs/" + urllib.parse.quote(song["file"]))[0], 200)
            # signed-in users: unchanged
            self.assertIn(song["id"], [x["id"] for x in self.call(ann, "GET", "/api/songs")[1]["songs"]])
            self.assertEqual(self.call(ann, "GET", "/api/me")[1]["guest_access"], False)
        finally:
            self.app.GUEST_ACCESS = True
        self.call(ann, "DELETE", f"/api/books/{book['id']}")
        self.call(ann, "DELETE", q(song["file"]))

    def test_bulk_edit(self):
        ann = self.client({"sub": "n-1", "preferred_username": "ann", "name": "Ann"})
        ben = self.client({"sub": "b-9", "preferred_username": "ben", "name": "Ben"})
        guest = self.client()
        q = lambda f: "/api/songs/" + urllib.parse.quote(f)
        text = lambda f: self.call(ann, "GET", q(f))[1]["content"]
        mk = lambda who, t: self.call(who, "POST", "/api/songs", {"content": t})[1]
        a = mk(ann, "{title: Bulk A}\n{artist: Ann}\n{key: C}\n{transpose: 2}\n[C]eins\n")
        b = mk(ann, "{title: Bulk B}\n{artist: Ann}\n[G]zwei\n")
        o = mk(ann, "{title: Bulk Alt}\n{x_transpose: -1}\n[D]alt\n")
        x = mk(ben, "{title: Bens Lied}\n[E]drei\n")
        bulk = lambda who, ids, ch: self.call(who, "POST", "/api/songs/bulk", {"ids": ids, "changes": ch})
        ids = [a["id"], b["id"], o["id"]]
        # input checks
        self.assertEqual(bulk(guest, ids, {"public": False})[0], 401)
        self.assertEqual(bulk(ann, [], {"public": False})[0], 400)
        self.assertEqual(bulk(ann, ids, {})[0], 400)
        self.assertEqual(bulk(ann, ids, {"key": "Hallo"})[0], 400)
        self.assertEqual(bulk(ann, ids, {"transpose_by": 12})[0], 400)
        # visibility + key + instrument in one go; ben's song is skipped (not hers)
        st, r = bulk(ann, ids + [x["id"]], {"public": False, "key": "G", "instrument": "ukulele"})
        self.assertEqual((st, r["changed"], [(s["title"], s["reason"]) for s in r["skipped"]]), (200, 3, [("Bens Lied", "keine Berechtigung")]))
        self.assertEqual(self.call(ben, "GET", q(a["file"]))[0], 404)  # private now
        self.assertIn("{key: G}", text(a["file"]))
        self.assertNotIn("{key: C}", text(a["file"]))
        self.assertTrue(text(b["file"]).startswith("{title: Bulk B}\n{artist: Ann}\n{key: G}\n{x_instrument: ukulele}\n"), text(b["file"]))
        h = self.call(ann, "GET", f"/api/history/{a['id']}")[1]["versions"]
        self.assertEqual((h[0]["action"], h[0]["by"]), ("Sammelbearbeitung", "ann"))
        # transpose: moves the song's own {transpose}, converts the old x_transpose, 0 removes it
        bulk(ann, ids, {"transpose_by": 2})
        self.assertIn("{transpose: 4}", text(a["file"]))
        self.assertIn("{transpose: 2}", text(b["file"]))
        self.assertIn("{transpose: 1}", text(o["file"]))
        self.assertNotIn("x_transpose", text(o["file"]))
        self.assertIn("[C]eins", text(a["file"]))  # chords in the text unchanged
        bulk(ann, [b["id"]], {"transpose_by": -2})
        self.assertNotIn("transpose", text(b["file"]))
        bulk(ann, ids, {"key": "", "instrument": ""})
        self.assertNotIn("{key:", text(a["file"]))
        self.assertNotIn("x_instrument", text(b["file"]))
        # collaborators: add ben -> he may change the key, but not visibility or delete
        bulk(ann, ids, {"collab": {"add": ["b-9", "nobody", "n-1"]}})
        self.assertEqual([u["username"] for u in self.call(ann, "GET", f"/api/collab/song/{a['id']}")[1]["users"]], ["ben"])
        st, r = bulk(ben, [a["id"]], {"key": "D"})
        self.assertEqual((st, r["changed"]), (200, 1))
        st, r = bulk(ben, [a["id"]], {"public": True})
        self.assertEqual((r["changed"], r["skipped"][0]["reason"]), (0, "keine Berechtigung"))
        self.assertEqual(bulk(ben, [a["id"]], {"delete": True})[1]["changed"], 0)
        bulk(ann, ids, {"collab": {"remove": ["b-9"], "all": True}})
        self.assertEqual(self.call(ann, "GET", f"/api/collab/song/{a['id']}")[1]["all"], True)
        bulk(ann, ids, {"collab": {"all": False}})
        self.assertEqual(self.call(ben, "GET", q(a["file"]))[0], 404)
        # songbooks
        bk = self.call(ann, "POST", "/api/books", {"name": "Bulkbuch"})[1]["id"]
        bulk(ann, ids, {"book_add": bk})
        self.assertEqual([s["title"] for s in self.call(ann, "GET", f"/api/books/{bk}")[1]["songs"]], ["Bulk A", "Bulk B", "Bulk Alt"])
        bulk(ann, [b["id"]], {"book_remove": bk})
        self.assertEqual(len(self.call(ann, "GET", f"/api/books/{bk}")[1]["songs"]), 2)
        self.assertEqual(bulk(ben, [x["id"]], {"book_add": bk})[0], 403)  # public book of ann: visible, not his to change
        # owner shown by nick to other signed-in users
        bulk(ann, [a["id"]], {"public": True})
        self.assertEqual(self.call(ben, "GET", q(a["file"]))[1]["owner"], "ann")
        # delete: into the trash, restorable
        st, r = bulk(ann, ids, {"delete": True})
        self.assertEqual(r["changed"], 3)
        self.assertEqual(self.call(ann, "GET", q(a["file"]))[0], 404)
        self.assertEqual({s["title"] for s in self.call(ann, "GET", "/api/deleted")[1]["songs"]} >= {"Bulk A", "Bulk B", "Bulk Alt"}, True)
        self.call(ann, "DELETE", f"/api/books/{bk}")
        self.call(ben, "DELETE", q(x["file"]))

    def test_pass_on(self):
        """Share links (songbooks and songs) and campfire mode: on public items everybody signed in, on private ones
        owner, collaborators and admins. What a link shows depends on who made it, checked on every use."""
        ann = self.client({"sub": "p-1", "preferred_username": "pann", "name": "PAnn"})
        bob = self.client({"sub": "p-2", "preferred_username": "pbob", "name": "PBob"})
        cid = self.client({"sub": "p-3", "preferred_username": "pcid", "name": "PCid"})  # collaborates
        guest = self.client()
        mk = lambda who, t, pub=True: self.call(who, "POST", "/api/songs", {"content": t, "public": pub})[1]
        pub = mk(ann, "{title: PA Offen}\n[C]x\n")
        priv = mk(ann, "{title: PA Geheim}\n[D]y\n", False)
        bid = self.call(ann, "POST", "/api/books", {"name": "PA Buch"})[1]["id"]  # public
        for x in (pub, priv):
            self.call(ann, "POST", f"/api/books/{bid}/songs", {"song": x["id"], "add": True})
        book_titles = lambda who, path: [x["title"] for x in self.call(who, "GET", path)[1]["songs"]]
        # public book: bob (no rights at all) may share it and start campfire mode; guests may not
        self.assertEqual(self.call(guest, "POST", f"/api/books/{bid}/share", {"on": True})[0], 403)
        self.assertEqual(self.call(guest, "POST", f"/api/books/{bid}/campfire", {})[0], 403)
        b = self.call(bob, "GET", f"/api/books/{bid}")[1]
        self.assertEqual((b["pass_on"], b["manage"]), (True, False))
        st, r = self.call(bob, "POST", f"/api/books/{bid}/share", {"on": True})
        self.assertEqual(st, 200)
        bobs = r["share"]
        # …but his link never reveals ann's private song (only she, collaborators and admins can see it)
        self.assertEqual(book_titles(guest, f"/api/shared/{bobs}"), ["PA Offen"])
        self.assertEqual(self.call(guest, "GET", f"/api/shared/{bobs}/songs/{priv['id']}")[0], 404)
        # ann renews it: now it is her link and shows her private song too
        anns = self.call(ann, "POST", f"/api/books/{bid}/share", {"on": True, "renew": True})[1]["share"]
        self.assertEqual(book_titles(guest, f"/api/shared/{anns}"), ["PA Offen", "PA Geheim"])
        self.assertEqual(self.call(guest, "GET", f"/api/shared/{bobs}")[0], 404)  # replaced
        # campfire started by bob: public songs only; restarted by ann: hers as well
        self.app.GUEST_ACCESS = False
        try:
            self.assertEqual(self.call(bob, "POST", f"/api/books/{bid}/campfire", {"days": 1})[0], 200)
            self.assertEqual(book_titles(guest, f"/api/books/{bid}"), ["PA Offen"])
            self.assertEqual(self.call(guest, "GET", f"/api/songs/{priv['id']}")[0], 404)
            self.call(ann, "POST", f"/api/books/{bid}/campfire", {"days": 1})
            self.assertEqual(book_titles(guest, f"/api/books/{bid}"), ["PA Offen", "PA Geheim"])
            # bob may end it as well
            self.assertEqual(self.call(bob, "POST", f"/api/books/{bid}/campfire", {"days": 0})[0], 200)
            self.assertEqual(self.call(guest, "GET", f"/api/books/{bid}")[0], 404)
            # private book: bob may no longer; a collaborator may
            self.call(bob, "POST", f"/api/books/{bid}/campfire", {"days": 1})
            bobs = self.call(bob, "POST", f"/api/books/{bid}/share", {"on": True, "renew": True})[1]["share"]
            self.call(ann, "POST", "/api/visibility", {"book": bid, "public": False})
            self.assertEqual(self.call(bob, "POST", f"/api/books/{bid}/share", {"on": True})[0], 404)  # can't see it
            self.assertEqual(self.call(bob, "POST", f"/api/books/{bid}/campfire", {})[0], 404)
            # what bob passed on stops working with it
            self.assertEqual(self.call(guest, "GET", f"/api/shared/{bobs}")[0], 404)
            self.assertEqual(self.call(guest, "GET", f"/api/books/{bid}")[0], 404)
            self.assertEqual(self.call(guest, "GET", "/api/me")[1]["campfire"], [])
            self.call(ann, "PUT", f"/api/collab/book/{bid}", {"users": ["p-3"]})
            self.assertTrue(self.call(cid, "GET", f"/api/books/{bid}")[1]["pass_on"])
            self.assertEqual(self.call(cid, "POST", f"/api/books/{bid}/campfire", {"days": 2})[0], 200)
            self.assertEqual(book_titles(guest, f"/api/books/{bid}"), ["PA Offen", "PA Geheim"])  # cid may edit ann's songs
            cids = self.call(cid, "POST", f"/api/books/{bid}/share", {"on": True, "renew": True})[1]["share"]
            self.assertEqual(book_titles(guest, f"/api/shared/{cids}"), ["PA Offen", "PA Geheim"])
            # collaborator removed: his link and campfire stop
            self.call(ann, "PUT", f"/api/collab/book/{bid}", {"users": []})
            self.assertEqual(self.call(guest, "GET", f"/api/shared/{cids}")[0], 404)
            self.assertEqual(self.call(guest, "GET", f"/api/books/{bid}")[0], 404)
        finally:
            self.app.GUEST_ACCESS = True
        # songs: public song – everybody signed in; private – owner, collaborators, admins
        st, r = self.call(bob, "POST", f"/api/songs/{pub['id']}/share", {"on": True})
        self.assertEqual(st, 200)
        tok = r["share"]
        st, s = self.call(guest, "GET", f"/api/shared-song/{tok}")
        self.assertEqual((st, s["title"] if "title" in s else s["content"].splitlines()[0], s["editable"], s["pass_on"]),
                         (200, "{title: PA Offen}", False, False))
        self.assertEqual(self.call(bob, "GET", f"/api/songs/{pub['id']}")[1]["share"], tok)  # passer-on sees the link
        self.assertEqual(self.call(guest, "POST", f"/api/songs/{pub['id']}/share", {"on": True})[0], 403)
        self.assertEqual(self.call(bob, "POST", f"/api/songs/{priv['id']}/share", {"on": True})[0], 404)
        self.assertEqual(self.call(cid, "POST", f"/api/songs/{priv['id']}/share", {"on": True})[0], 404)
        self.call(ann, "PUT", f"/api/collab/song/{priv['id']}", {"users": ["p-3"]})
        st, r = self.call(cid, "POST", f"/api/songs/{priv['id']}/share", {"on": True, "days": 1})
        self.assertEqual(st, 200)
        self.assertEqual(self.call(guest, "GET", f"/api/shared-song/{r['share']}")[1]["via_share"], True)
        # bob's link to the public song dies when ann makes it private; expiry and switching off work as for books
        self.call(ann, "POST", "/api/visibility", {"song": pub["id"], "public": False})
        self.assertEqual(self.call(guest, "GET", f"/api/shared-song/{tok}")[0], 404)
        with self.app.tx() as c:
            c.execute("UPDATE songs SET share_expires=? WHERE id=?", (int(time.time() * 1000) - 1000, priv["id"]))
        self.assertEqual(self.call(guest, "GET", f"/api/shared-song/{r['share']}")[0], 404)
        self.call(ann, "POST", f"/api/songs/{priv['id']}/share", {"on": False})
        self.assertIsNone(self.call(ann, "GET", f"/api/songs/{priv['id']}")[1]["share"])
        self.assertEqual(self.call(guest, "GET", "/api/shared-song/nonsense-token-12345")[0], 404)
        # clean up
        self.call(ann, "DELETE", f"/api/books/{bid}")
        for x in (pub, priv):
            self.call(ann, "DELETE", f"/api/songs/{x['id']}")

    def test_campfire_mode(self):
        """Campfire mode: a songbook open to everybody for a few days, without login or link – also with guest access off."""
        ann = self.client({"sub": "n-1", "preferred_username": "ann", "name": "Ann"})
        ben = self.client({"sub": "b-9", "preferred_username": "ben", "name": "Ben"})
        admin = self.client({"sub": "c-3", "preferred_username": "carol", "groups": ["admin"]})
        guest = self.client()
        q = lambda f: "/api/songs/" + urllib.parse.quote(f)
        mk = lambda who, t, pub=True: self.call(who, "POST", "/api/songs", {"content": t, "public": pub})[1]
        mine = mk(ann, "{title: Lagerlied}\n[C]x\n", False)
        other = mk(ben, "{title: Bens Geheimnis}\n[D]y\n", False)
        alone = mk(ann, "{title: Nicht im Buch}\n[E]z\n", False)
        bid = self.call(ann, "POST", "/api/books", {"name": "Sommerlager", "public": False})[1]["id"]
        for x in (mine, other):
            self.call(admin, "POST", f"/api/books/{bid}/songs", {"song": x["id"], "add": True})
        # duration: 3 h, 6 h, 12 h, 1 d, 2 d, 3 d, 1 week; default 1 day, admins pick another one
        st, r = self.call(admin, "GET", "/api/admin/settings")
        self.assertEqual((r["campfire_hours"], r["campfire_choices"]), (24, [3, 6, 12, 24, 48, 72, 168]))
        for bad in (0, 1, 4, 25, 169, 240, "3", True):
            self.assertEqual(self.call(admin, "PUT", "/api/admin/settings", {"campfire_hours": bad})[0], 400, bad)
            if bad != 0:
                self.assertEqual(self.call(ann, "POST", f"/api/books/{bid}/campfire", {"hours": bad})[0], 400, bad)
        for bad in (4, 10, 21, "1"):  # "days" from apps loaded before 1.3: only 1, 2, 3, 7
            self.assertEqual(self.call(ann, "POST", f"/api/books/{bid}/campfire", {"days": bad})[0], 400, bad)
        self.assertEqual(self.call(admin, "PUT", "/api/admin/settings", {"campfire_hours": 12})[1]["campfire_hours"], 12)
        self.app.GUEST_ACCESS = False
        try:
            self.assertEqual(self.call(guest, "GET", f"/api/books/{bid}")[0], 404)
            self.assertEqual(self.call(guest, "GET", "/api/me")[1]["campfire"], [])
            # a private book: not for people without rights on it (see test_pass_on)
            self.assertEqual(self.call(ben, "POST", f"/api/books/{bid}/campfire", {})[0], 404)
            self.assertEqual(self.call(guest, "POST", f"/api/books/{bid}/campfire", {})[0], 404)
            now = time.time() * 1000
            st, r = self.call(ann, "POST", f"/api/books/{bid}/campfire", {})
            self.assertAlmostEqual(r["campfire_until"], now + 12 * 3_600_000, delta=60_000)  # admin default
            self.assertEqual(self.call(ann, "GET", f"/api/books/{bid}")[1]["campfire_hours"], 12)
            st, r = self.call(ann, "POST", f"/api/books/{bid}/campfire", {"days": 7})  # old app: 7 days = 1 week
            self.assertAlmostEqual(r["campfire_until"], now + 168 * 3_600_000, delta=60_000)
            st, r = self.call(ann, "POST", f"/api/books/{bid}/campfire", {"hours": 72})
            self.assertAlmostEqual(r["campfire_until"], now + 3 * 86_400_000, delta=60_000)
            # guests: book listed on the start page, opens, songs play – but not others' private songs, no history
            fires = self.call(guest, "GET", "/api/me")[1]["campfire"]
            self.assertEqual([(f["id"], f["name"]) for f in fires], [(bid, "Sommerlager")])
            st, b = self.call(guest, "GET", f"/api/books/{bid}")
            self.assertEqual((st, b["via_campfire"], b["editable"], b["manage"], [x["title"] for x in b["songs"]]),
                             (200, True, False, False, ["Lagerlied"]))
            self.assertAlmostEqual(b["campfire_until"], now + 3 * 86_400_000, delta=60_000)
            self.assertEqual(self.call(guest, "GET", q(mine["file"]))[0], 200)
            self.assertEqual(self.call(guest, "GET", q(other["file"]))[0], 404)  # ben's private song stays hidden
            self.assertEqual(self.call(guest, "GET", q(alone["file"]))[0], 404)  # not in the book
            self.assertEqual(self.call(guest, "GET", f"/api/history/{mine['id']}")[0], 404)
            self.assertEqual(self.call(guest, "GET", "/api/songs")[1]["songs"], [])  # not in the general list
            self.assertIn(bid, [x["id"] for x in self.call(guest, "GET", "/api/books")[1]["books"]])
            with guest.open(self.base + f"/api/books/{bid}/export.cho") as resp:
                txt = resp.read().decode()
            self.assertIn("Lagerlied", txt)
            self.assertNotIn("Bens Geheimnis", txt)
            # read only for guests and other users
            self.assertIn(self.call(ben, "PUT", f"/api/books/{bid}", {"name": "Meins"})[0], (403, 404))  # not his: no change
            self.assertEqual(self.call(guest, "POST", "/api/songs", {"content": "{title: x}\n", "old": mine["file"]})[0], 401)
            # switched off -> closed again
            self.call(ann, "POST", f"/api/books/{bid}/campfire", {"hours": 0})
            self.assertEqual(self.call(guest, "GET", f"/api/books/{bid}")[0], 404)
            self.assertEqual(self.call(guest, "GET", q(mine["file"]))[0], 404)
            # expired -> closed
            self.call(ann, "POST", f"/api/books/{bid}/campfire", {"days": 1})
            with self.app.tx() as c:
                c.execute("UPDATE books SET campfire_until=? WHERE id=?", (int(now) - 1000, bid))
            self.assertEqual(self.call(guest, "GET", f"/api/books/{bid}")[0], 404)
            self.assertEqual(self.call(guest, "GET", "/api/me")[1]["campfire"], [])
        finally:
            self.app.GUEST_ACCESS = True
            self.call(admin, "PUT", "/api/admin/settings", {"campfire_hours": 24})
        self.call(ann, "DELETE", f"/api/books/{bid}")
        for x, who in ((mine, ann), (alone, ann), (other, ben)):
            self.call(who, "DELETE", q(x["file"]))

    def test_copy_song(self):
        """A user's own version of an existing song: someone else's -> "(nick)", own -> "(2)"; original unchanged."""
        ann = self.client({"sub": "n-1", "preferred_username": "ann", "name": "Ann"})
        ben = self.client({"sub": "b-9", "preferred_username": "ben", "name": "Ben"})
        guest = self.client()
        q = lambda f: "/api/songs/" + urllib.parse.quote(f)
        st, orig = self.call(ann, "POST", "/api/songs", {"content": "{title: Vorlage}\n{artist: Ann}\n[C]Original\n"})
        st, priv = self.call(ann, "POST", "/api/songs", {"content": "{title: Geheimvorlage}\n[D]x\n", "public": False})
        self.assertEqual(self.call(guest, "POST", "/api/copy", {"file": orig["file"]})[0], 401)
        self.assertEqual(self.call(ben, "POST", "/api/copy", {"file": priv["file"]})[0], 404)  # can't see it
        self.assertEqual(self.call(ben, "POST", "/api/copy", {"file": "../x.cho"})[0], 400)
        st, mine = self.call(ben, "POST", "/api/copy", {"file": orig["file"]})
        self.assertEqual((st, mine["file"]), (200, "Ann - Vorlage (ben).cho"))
        s = self.call(ben, "GET", q(mine["file"]))[1]
        self.assertEqual((s["owner"], s["mine"], s["manage"], s["public"], s["content"]), ("ben", True, True, True, "{title: Vorlage}\n{artist: Ann}\n[C]Original\n"))
        h = self.call(ben, "GET", f"/api/history/{mine['id']}")[1]["versions"]
        self.assertEqual((len(h), h[0]["action"], h[0]["by"]), (1, "Kopie von „Vorlage“ (ann)", "ben"))
        # ben changes his version; ann's stays
        st, r = self.call(ben, "POST", "/api/songs", {"content": "{title: Vorlage}\n{artist: Ann}\n[G]Bens Fassung\n", "old": mine["file"]})
        self.assertEqual((st, r["file"]), (200, mine["file"]))
        self.assertIn("[C]Original", self.call(ann, "GET", q(orig["file"]))[1]["content"])
        h2 = self.call(ben, "GET", f"/api/history/{mine['id']}")[1]["versions"]
        st, r = self.call(ben, "POST", "/api/restore", {"version": h2[-1]["id"]})  # back to the copied text
        self.assertEqual((st, r.get("file")), (200, mine["file"]), r)
        # a copy of one's own song: "(2)", private stays private; editing it keeps the name (no "already exists")
        st, again = self.call(ann, "POST", "/api/copy", {"file": priv["file"]})
        self.assertEqual((st, again["file"]), (200, "Geheimvorlage (2).cho"))
        self.assertFalse(self.call(ann, "GET", q(again["file"]))[1]["public"])
        st, r = self.call(ann, "POST", "/api/songs", {"content": "{title: Geheimvorlage}\n[E]geändert\n", "old": again["file"]})
        self.assertEqual((st, r.get("file")), (200, again["file"]), r)
        # a changed title gives the version a new name again
        st, r = self.call(ben, "POST", "/api/songs", {"content": "{title: Bens Lied}\n[G]x\n", "old": mine["file"]})
        self.assertEqual((st, r["file"]), (200, "Bens Lied.cho"))
        mine["file"] = r["file"]
        for who, f in ((ben, mine["file"]), (ann, orig["file"]), (ann, priv["file"]), (ann, again["file"])):
            self.call(who, "DELETE", q(f))

    def test_denied_login_offers_other_account(self):
        cfg = self.app.OIDC.cfg
        cfg.allowed_groups = ["band"]
        try:
            self.client({"sub": "z-1", "preferred_username": "zoe", "groups": ["other"]})
            self.fail("not refused")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 403)
            page = e.read().decode()
            self.assertIn("group missing", page)
            self.assertIn("/realm/logout?", page)  # sign out at the provider to try another account
        finally:
            cfg.allowed_groups = []

    def test_attacks(self):
        bob = self.client({"sub": "b-2", "preferred_username": "bob"})
        # changes from other sites are refused
        st, r = self.call(bob, "POST", "/api/books", {"name": "x"}, {"Origin": "https://evil.example"})
        self.assertEqual(st, 403)
        # callback with an unknown state / login page error -> error page, no session
        for qs in ("code=c99&state=nope", "error=access_denied"):
            try:
                bob.open(self.base + "/auth/callback?" + qs)
                self.fail("no error")
            except urllib.error.HTTPError as e:
                self.assertEqual(e.code, 400)
        # only own hash routes as return target
        self.assertEqual(self.app.safe_return("https://evil.example/"), "#/")
        self.assertEqual(self.app.safe_return("#/song/x"), "#/song/x")
        # forged cookie
        forged = self.client()
        forged.addheaders = [("Cookie", "diss_session=abc")]
        self.assertIsNone(self.call(forged, "GET", "/api/me")[1]["user"])


if __name__ == "__main__":
    unittest.main()

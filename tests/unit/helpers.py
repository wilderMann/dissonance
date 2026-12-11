"""Shared by the unit tests (and the browser tests' login server): paths, saved example pages, the app on a free port,
a fake OpenID provider. Puts the repository root on sys.path so the tests import the app's modules."""
import glob
import json
import time
import os
import sys
import threading
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def example(word):
    """Saved song pages are not in the repository (other people's lyrics) – put them into examples/ to run these tests."""
    paths = [p for p in glob.glob(os.path.join(ROOT, "examples", "*.html")) if word in p]
    if not paths:
        raise unittest.SkipTest(f"example page '{word}' not in examples/")
    (path,) = paths
    with open(path, encoding="utf-8") as f:
        return f.read()


class AppServer:
    """The app on a free port: Waitress when installed (as in production), else the built-in server;
    TEST_SERVER=builtin forces the built-in one."""

    def __init__(self, app):
        try:
            if os.environ.get("TEST_SERVER") == "builtin":
                raise ImportError
            import waitress.server
        except ImportError:
            self.srv = app.ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
            self.port, run, self.stop = self.srv.server_address[1], self.srv.serve_forever, self.srv.shutdown
            self.kind = "builtin"
        else:
            self.srv = waitress.server.create_server(app.wsgi_app, host="127.0.0.1", port=0, threads=4,
                                                     max_request_body_size=app.MAX_BODY)
            self.port, run, self.stop = int(self.srv.effective_port), self.srv.run, self.srv.close
            self.kind = "waitress"
        threading.Thread(target=run, daemon=True).start()

    def shutdown(self):
        self.stop()


class FakeKeycloak:
    """Minimal OIDC provider: /auth logs in whoever is in `self.next` and redirects straight back."""

    def __init__(self):
        import base64
        import hashlib
        import http.server
        import urllib.parse as up
        fake = self
        self.next, self.codes, self.logouts, self.public_ok, self.userinfo, self.tokens = None, {}, 0, False, {}, {}

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def reply(self, code, body=b"", headers=()):
                self.send_response(code)
                for k, v in headers:
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                u = up.urlsplit(self.path)
                q = dict(up.parse_qsl(u.query))
                if u.path == "/realm/.well-known/openid-configuration":
                    b = fake.base
                    cfg = {"issuer": b, "authorization_endpoint": b + "/auth", "token_endpoint": b + "/token",
                           "end_session_endpoint": b + "/logout", "userinfo_endpoint": b + "/userinfo"}
                    return self.reply(200, json.dumps(cfg).encode(), [("Content-Type", "application/json")])
                if u.path == "/realm/auth":
                    code = "c" + str(len(fake.codes))
                    fake.codes[code] = (q, fake.next)
                    return self.reply(302, headers=[("Location", q["redirect_uri"] + "?" + up.urlencode({"code": code, "state": q["state"]}))])
                if u.path == "/realm/userinfo":
                    who = fake.tokens.get(self.headers.get("Authorization", "")[7:])
                    if not who:
                        return self.reply(401)
                    return self.reply(200, json.dumps({"sub": who["sub"], **fake.userinfo}).encode(), [("Content-Type", "application/json")])
                if u.path == "/realm/logout":
                    fake.logouts += 1
                    return self.reply(302, headers=[("Location", q["post_logout_redirect_uri"])])
                self.reply(404)

            def do_POST(self):
                form = dict(up.parse_qsl(self.rfile.read(int(self.headers["Content-Length"])).decode()))
                q, who = fake.codes.pop(form.get("code"), (None, None))
                challenge = base64.urlsafe_b64encode(hashlib.sha256(form.get("code_verifier", "").encode()).digest()).rstrip(b"=").decode()
                basic = self.headers.get("Authorization", "")
                secret_ok = form.get("client_secret") == "geheim" or basic == "Basic " + base64.b64encode(b"dissonance:geheim").decode()
                if not q or not (secret_ok or fake.public_ok) or challenge != q.get("code_challenge"):
                    return self.reply(400, b'{"error":"invalid_grant"}')
                claims = {"iss": fake.base, "aud": "dissonance", "azp": "dissonance", "exp": time.time() + 300,
                          "nonce": q["nonce"], **who}
                seg = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()
                access = "at" + str(len(fake.tokens))
                fake.tokens[access] = who
                tok = {"id_token": seg({"alg": "RS256"}) + "." + seg(claims) + ".sig", "access_token": access}
                self.reply(200, json.dumps(tok).encode(), [("Content-Type", "application/json")])

        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.base = "http://127.0.0.1:%d/realm" % self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

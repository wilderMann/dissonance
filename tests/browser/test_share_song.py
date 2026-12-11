"""Passing on: a song gets its own share link (⋯ → Share) that opens it read-only for a guest; on someone else's
public songbook every signed-in user may share it and start campfire mode, and the dialogs say that only the
public songs show."""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from browser import BASE, W, Browser, check, finish  # noqa: E402

WHO = os.path.join(os.environ["SONG_DIR"], ".who.json")  # read by login_server.py
API = ("const done=arguments[arguments.length-1]; fetch(arguments[0], {method: arguments[1], headers: {'Content-Type': 'application/json'},"
       " body: arguments[2] ? JSON.stringify(arguments[2]) : undefined}).then(r => r.json().then(j => done([r.status, j])))")
ALICE = {"sub": "a-1", "preferred_username": "alice", "name": "Alice"}
BOB = {"sub": "b-2", "preferred_username": "bob", "name": "Bob"}


def api(method, path, body=None):
    return m.cmd("WebDriver:ExecuteAsyncScript", {"script": API, "args": [path, method, body]})["value"]


def sign_in(who):
    m.cmd("WebDriver:DeleteAllCookies")
    m.cmd("WebDriver:Navigate", {"url": "about:blank"})  # a real reload (same address + hash would not reload)
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/"})
    assert wait("document.querySelector('#acct').textContent==='Anmelden'"), "not signed out"
    json.dump(who, open(WHO, "w"))
    m.js("setTimeout(() => document.querySelector('#acct').click(), 50)"); time.sleep(2)
    assert wait(f"document.querySelector('#acct').textContent==='👤 {who['name']}'", 10), "not signed in"


def menu(more, item):
    m.js(f"document.querySelector('{more}').click()")
    return wait(f"!!document.querySelector('{item}') && document.querySelector('{item}').offsetParent !== null")


b = Browser(capabilities={"unhandledPromptBehavior": "accept"})
m, wait = b.m, b.wait
vis = lambda sel: m.js("const e=document.querySelector(arguments[0]); return !!e && e.offsetParent !== null", sel)
try:
    sign_in(BOB)  # known to the server
    sign_in(ALICE)
    st, secret = api("POST", "api/songs", {"content": "{title: Nur für mich}\n{artist: Alice}\n[G]ganz [D]privat\n", "public": False})
    st, open_ = api("POST", "api/songs", {"content": "{title: Für alle}\n{artist: Alice}\n[C]offen\n"})
    st, bk = api("POST", "api/books", {"name": "Alices Abend"})
    assert st == 200, (st, bk)
    for s in (secret, open_):
        api("POST", f"api/books/{bk['id']}/songs", {"song": s["id"], "add": True})
    # a private song of her own: ⋯ → Share makes a link
    m.cmd("WebDriver:Navigate", {"url": BASE + f"/#/song/{secret['id']}"})
    wait("document.querySelector('#sheet .c')")
    check("song ⋯ menu has Share", menu("#s-more", "#s-share"))
    m.js("document.querySelector('#s-share').click()")
    check("share dialog for the song", wait("document.querySelector('#dlg-share').open")
          and m.js("return document.querySelector('#sh-title').textContent") == "Lied teilen")
    link = m.js("return document.querySelector('#sh-link').value")
    check("a song link", "#/share/song/" in link, link)
    check("lifetime, new link and stop for the owner", vis("#sh-days") and vis("#sh-renew") and vis("#sh-off"))
    m.js("document.querySelector('#sh-close').click()")
    # a guest opens it
    m.cmd("WebDriver:DeleteAllCookies")
    m.cmd("WebDriver:Navigate", {"url": "about:blank"})
    m.cmd("WebDriver:Navigate", {"url": link})
    check("guest: the private song opens through its link", wait("document.querySelector('#sheet .c')")
          and "Nur für mich" in m.js("return document.querySelector('#s-title').textContent"))
    check("guest: read only, no favorite", not vis("#to-edit") and not vis("#s-fav"))
    check("the address stays the share link", "#/share/song/" in m.js("return location.hash"))
    # Bob on Alice's public songbook: share and campfire, only public songs
    sign_in(BOB)
    m.cmd("WebDriver:Navigate", {"url": BASE + f"/#/songbook/{bk['id']}"})
    wait("document.querySelector('#b-title').textContent==='Alices Abend'")
    check("Bob sees only the public song", m.js("return [...document.querySelectorAll('#b-songs .tt')].map(e => e.textContent)") == ["Für alle"],
          m.js("return [...document.querySelectorAll('#b-songs .tt')].map(e => e.textContent)"))
    check("Bob: share and campfire in the ⋯ menu, visibility not", menu("#b-more", "#b-campfire") and vis("#b-share") and not vis("#b-vis"))
    m.js("document.querySelector('#b-campfire').click()")
    check("campfire dialog: only public songs", wait("document.querySelector('#dlg-campfire').open")
          and "nur die öffentlichen Lieder" in m.js("return document.querySelector('#cf2-text').textContent"))
    m.js("document.querySelector('#cf2-go').click()")
    check("Bob started campfire mode", wait("!document.querySelector('#b-fire-badge').hidden"))
    m.js("document.querySelector('#b-more').click(); document.querySelector('#b-share').click()")
    check("share dialog: Bob's link, only public songs", wait("document.querySelector('#dlg-share').open")
          and "nur die öffentlichen Lieder" in m.js("return document.querySelector('#sh-text').textContent")
          and "#/share/" in m.js("return document.querySelector('#sh-link').value"))
    booklink = m.js("return document.querySelector('#sh-link').value")
    m.js("document.querySelector('#sh-close').click()")
    # Bob's public-song share
    m.cmd("WebDriver:Navigate", {"url": BASE + f"/#/song/{open_['id']}"})
    wait("document.querySelector('#sheet .c')")
    check("Bob may share Alice's public song", menu("#s-more", "#s-share"))
    # the guest through Bob's book link: the public song only
    m.cmd("WebDriver:DeleteAllCookies")
    m.cmd("WebDriver:Navigate", {"url": "about:blank"})
    m.cmd("WebDriver:Navigate", {"url": booklink})
    check("guest through Bob's link: only the public song", wait("document.querySelectorAll('#b-songs .tt').length > 0")
          and m.js("return [...document.querySelectorAll('#b-songs .tt')].map(e => e.textContent)") == ["Für alle"])
    b.shot(f"share-song-{W}")
finally:
    b.close()
finish()

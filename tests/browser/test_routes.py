"""Addresses: links use English routes with a number and a readable name (#/song/42-artist-title); the German
routes before 1.1.0 (#/lied/…, #/buch/4, #/teilen/…) still work and are sent on to the new address."""
import json, os, re, sys, time, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from browser import BASE, Browser, check, finish  # noqa: E402

WHO = os.path.join(os.environ["SONG_DIR"], ".who.json")  # read by login_server.py
API = ("const done=arguments[arguments.length-1]; fetch(arguments[0], {method: arguments[1], headers: {'Content-Type': 'application/json'},"
       " body: arguments[2] ? JSON.stringify(arguments[2]) : undefined}).then(r => r.json().then(j => done([r.status, j])))")


def api(method, path, body=None):
    return m.cmd("WebDriver:ExecuteAsyncScript", {"script": API, "args": [path, method, body]})["value"]


def go(path):
    m.cmd("WebDriver:Navigate", {"url": "about:blank"})  # a real reload, also when only the hash differs
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#" + path})


def lands(name, path, hash_re, ready):
    go(path)
    ok = wait(f"new RegExp({json.dumps(hash_re)}).test(decodeURIComponent(location.hash)) && ({ready})")
    check(name, ok, m.js("return location.hash"))


def back_to(url, t=8):
    """Go back in the history; True once the browser is at url. Asks the browser, not the page: a script waiting in
    the page would be cut off when that page is unloaded."""
    m.cmd("WebDriver:Back")
    end = time.time() + t
    while m.cmd("WebDriver:GetCurrentURL")["value"] != url:
        if time.time() > end:
            return False
        time.sleep(0.1)
    return True


b = Browser(capabilities={"unhandledPromptBehavior": "accept"})
m, wait = b.m, b.wait
try:
    json.dump({"sub": "a-1", "preferred_username": "alice", "name": "Alice"}, open(WHO, "w"))
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/"})
    wait("document.querySelector('#acct').textContent==='Anmelden'")
    m.js("setTimeout(() => document.querySelector('#acct').click(), 50)"); time.sleep(2)
    wait("document.querySelector('#acct').textContent==='👤 Alice'", 10)
    st, song = api("POST", "api/songs", {"content": "{title: Grüße & Küsse}\n{artist: Die Ärzte}\n[G]hallo [D]du\n", "public": False})
    sid, f = song["id"], urllib.parse.quote(song["file"])
    st, bk = api("POST", "api/books", {"name": "Über den Wolken", "public": False})
    bid = bk["id"]
    api("POST", f"api/books/{bid}/songs", {"song": sid, "add": True})
    sheet = "document.querySelector('#sheet .c')"
    # new addresses come out of the app itself: number, then the name in lower case without accents
    go("/")
    wait("[...document.querySelectorAll('#songs a')].some(a => a.textContent.includes('Grüße'))")
    href = urllib.parse.unquote(m.js("return [...document.querySelectorAll('#songs a')].find(a => a.textContent.includes('Grüße')).getAttribute('href')"))
    check("list links to #/song/<id>-<name>", re.fullmatch(f"#/song/{sid}-die-arzte-gruße-kusse", href), href)
    song_seg = href[len("#/song/"):]
    lands("song by id and name", f"/song/{song_seg}", f"^#/song/{song_seg}$", sheet)
    lands("wrong or missing name gets corrected", f"/song/{sid}-quatsch", f"^#/song/{song_seg}$", sheet)
    lands("only the number is enough", f"/song/{sid}", f"^#/song/{song_seg}$", sheet)
    lands("songbook by id", f"/songbook/{bid}", f"^#/songbook/{bid}-uber-den-wolken$", "document.querySelector('#b-title').textContent==='Über den Wolken'")
    m.js("document.querySelector('#b-songs a').click()")
    check("song in a songbook", wait(f"decodeURIComponent(location.hash)==='#/songbook/{bid}-uber-den-wolken/song/{song_seg}' && {sheet}"),
          m.js("return location.hash"))
    # old German addresses
    lands("#/lied/<file>", f"/lied/{f}", f"^#/song/{song_seg}$", sheet)
    lands("#/bearbeiten/<file>", f"/bearbeiten/{f}", f"^#/edit/{song_seg}$", "!document.querySelector('#edit').hidden")
    lands("#/buch/<id>", f"/buch/{bid}", f"^#/songbook/{bid}-uber-den-wolken$", "document.querySelector('#b-title').textContent==='Über den Wolken'")
    lands("#/buch/<id>/lied/<file>", f"/buch/{bid}/lied/{f}", f"^#/songbook/{bid}-uber-den-wolken/song/{song_seg}$", sheet)
    lands("#/buch/<id>/druck", f"/buch/{bid}/druck", f"^#/songbook/{bid}/print$", "document.querySelector('#pbook').textContent.includes('hallo')")
    lands("#/buecher", "/buecher", "^#/songbooks$", "!document.querySelector('#v-books').hidden")
    lands("#/verlauf/<id>", f"/verlauf/{sid}", f"^#/history/{sid}$", "!document.querySelector('#v-history').hidden")
    lands("#/geloescht", "/geloescht", "^#/deleted$", "!document.querySelector('#v-deleted').hidden")
    lands("#/einstellungen", "/einstellungen", "^#/settings$", "!document.querySelector('#v-settings').hidden")
    lands("#/neu", "/neu", "^#/new$", "!document.querySelector('#edit').hidden")
    check("the redirect adds no history entry", back_to("about:blank"))
    # an old share link (already sent to friends) still opens for a guest
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/"})
    wait("document.querySelector('#acct').textContent==='👤 Alice'")
    tok = api("POST", f"api/books/{bid}/share", {"on": True})[1]["share"]
    m.js("document.querySelector('#acct').click()")
    m.js("setTimeout(() => [...document.querySelectorAll('#acct-menu button')].find(b=>b.textContent.includes('Abmelden')).click(), 50)")
    time.sleep(2)
    wait("document.querySelector('#acct').textContent==='Anmelden'")
    lands("guest: #/teilen/<token>", f"/teilen/{tok}", f"^#/share/{tok}$", "document.querySelector('#b-title').textContent==='Über den Wolken'")
    lands("guest: #/teilen/<token>/lied/<file>", f"/teilen/{tok}/lied/{f}", f"^#/share/{tok}/song/{song_seg}$", sheet)
    lands("guest: #/teilen/<token>/druck", f"/teilen/{tok}/druck", f"^#/share/{tok}/print$", "document.querySelector('#pbook').textContent.includes('hallo')")
    go(f"/song/{sid}")
    check("guest: the private song by its number is not found", wait("document.querySelector('#s-title').textContent.includes('nicht gefunden')")
          and not m.js("return !!document.querySelector('#sheet .c')"))
    private = m.js("return document.querySelector('#s-title').textContent")
    go("/song/999999")
    wait("document.querySelector('#s-title').textContent.includes('nicht gefunden')")
    check("guest: not found looks the same as a number that does not exist", m.js("return document.querySelector('#s-title').textContent") == private)
finally:
    b.close()
finish()

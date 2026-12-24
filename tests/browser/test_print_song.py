"""Printing one song (⋯ → Print): the browser's print dialog gets only the song – the ⋯ menu that holds "Print" is
closed before print() (which blocks, so a menu closed afterwards would be on paper), and menus and overlays are hidden
in print anyway (Ctrl+P with a menu open). On paper the head is one line "title – artist", without the owner and the
songbook (run with login: only there songs have an owner). Writes the PDF to the screenshot folder (song-print-<width>.pdf)."""
import base64, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from browser import BASE, SHOTS, W, Browser, check, finish  # noqa: E402

PRINT_HIDES = ("return [...document.styleSheets].flatMap(s => [...s.cssRules]).filter(r => r.media && r.media.mediaText === 'print')"
               ".flatMap(r => [...r.cssRules]).filter(r => r.style && r.style.display === 'none').map(r => r.selectorText).join(',')")

API = ("const done=arguments[arguments.length-1]; fetch(arguments[0], {method: arguments[1], headers: {'Content-Type': 'application/json'},"
       " body: arguments[2] ? JSON.stringify(arguments[2]) : undefined}).then(r => r.json()).then(done)")
# the print rules applied on the screen, to look at what ends up on paper
AS_PRINTED = ("const s = document.createElement('style'); s.textContent = [...document.styleSheets].flatMap(s => [...s.cssRules])"
              ".filter(r => r.media && r.media.mediaText === 'print').flatMap(r => [...r.cssRules]).filter(r => r.style && r.selectorText)"
              ".map(r => r.cssText).join('\\n'); document.head.append(s);")


def api(method, path, body=None):
    return m.cmd("WebDriver:ExecuteAsyncScript", {"script": API, "args": [path, method, body]})["value"]


b = Browser()
m, wait = b.m, b.wait
try:
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/"})
    wait("document.querySelectorAll('#songs li.row2 a').length > 0")
    m.js("document.querySelector('#songs li.row2 a').click()")
    wait("!document.querySelector('#v-song').hidden && document.querySelector('#sheet').textContent.length > 0")
    m.js("document.querySelector('#s-more').click()")
    check("⋯ menu open", wait("!document.querySelector('#s-menu').hidden"))
    # print() blocks in a real browser: what matters is the page at the moment it is called
    m.js("window.print = () => { window.menuAtPrint = !document.querySelector('#s-menu').hidden; }")
    m.js("document.querySelector('#s-print').click()")
    check("menu closed when the print dialog opens", m.js("return window.menuAtPrint") is False, m.js("return window.menuAtPrint"))
    hidden = m.js(PRINT_HIDES)
    for sel in (".menu", ".tour", ".starting", ".az", ".bar", ".top"):
        check(f"print hides {sel}", sel in [x.strip() for x in hidden.split(",")], hidden)
    # Ctrl+P with the menu open: the PDF must show the song only
    m.js("document.querySelector('#s-more').click()")
    wait("!document.querySelector('#s-menu').hidden")
    pdf = base64.b64decode(m.cmd("WebDriver:Print", {"background": True})["value"])
    open(os.path.join(SHOTS, f"song-print-{W}.pdf"), "wb").write(pdf)
    check("PDF written", pdf.startswith(b"%PDF"))
    # opened from a songbook, with an owner: both are shown on the screen, not on paper
    login = api("GET", "api/me")["auth"]
    if login:
        json.dump({"sub": "a-1", "preferred_username": "alice", "name": "Alice"}, open(os.path.join(os.environ["SONG_DIR"], ".who.json"), "w"))
        m.cmd("WebDriver:Navigate", {"url": BASE + "/#/"})
        wait("document.querySelector('#acct').textContent==='Anmelden'")
        m.js("setTimeout(() => document.querySelector('#acct').click(), 50)"); time.sleep(2)
        wait("document.querySelector('#acct').textContent==='👤 Alice'", 10)
    song = api("POST", "api/songs", {"content": "{title: Kurzes Lied}\n{artist: Die Band}\n[G]hallo [D]du\n"})
    book = api("POST", "api/books", {"name": "Zeltlager"})
    api("POST", f"api/books/{book['id']}/songs", {"song": song["id"], "add": True})
    m.cmd("WebDriver:Navigate", {"url": "about:blank"})
    m.cmd("WebDriver:Navigate", {"url": BASE + f"/#/songbook/{book['id']}/song/{song['id']}"})
    wait("document.querySelector('#sheet .c') && document.querySelector('#s-title').textContent.includes('Zeltlager')")
    head = lambda: m.js("return document.querySelector('#s-title').innerText.replace(/\\s+/g, ' ').trim()")
    on_screen = head()
    check("screen: songbook (and owner) in the head", "Zeltlager · 1/1" in on_screen and ("von alice" in on_screen) == login, on_screen)
    pdf = base64.b64decode(m.cmd("WebDriver:Print", {"background": True})["value"])
    open(os.path.join(SHOTS, f"song-print-book-{'login-' if login else ''}{W}.pdf"), "wb").write(pdf)
    m.js(AS_PRINTED)
    check("paper: only title and artist", head() == "Kurzes Lied Die Band", head())  # the "–" between them is CSS
    check("paper: a dash between them", "–" in m.js("return getComputedStyle(document.querySelector('#s-title .sartist'), '::before').content"))
    check("paper: title and artist in one line", m.js("""const r = document.createRange(); r.selectNode(document.querySelector('#s-title').firstChild);
      const t = r.getBoundingClientRect(), a = document.querySelector('#s-title .sartist').getBoundingClientRect();
      return a.top < t.bottom && a.bottom > t.top && a.left >= t.right"""))
finally:
    b.close()
finish()

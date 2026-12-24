"""Page introductions (tours): on the first visit of a page a signed-in user gets a short tour with arrows and "Skip";
it is stored on the server and comes back after "Show the introductions again" in the settings. Steps the user
cannot see (no rights) are left out; guests get no tour. With SONG_DIR of a single-user server (no login) the
tours show as well, without the steps about visibility and collaboration."""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from browser import BASE, W, Browser, check, finish  # noqa: E402

WHO = os.path.join(os.environ["SONG_DIR"], ".who.json")  # read by login_server.py
API = ("const done=arguments[arguments.length-1]; fetch(arguments[0], {method: arguments[1], headers: {'Content-Type': 'application/json'},"
       " body: arguments[2] ? JSON.stringify(arguments[2]) : undefined}).then(r => r.json().then(j => done([r.status, j])))")
TIP = "document.querySelector('.tour-tip')"


def api(method, path, body=None):
    return m.cmd("WebDriver:ExecuteAsyncScript", {"script": API, "args": [path, method, body]})["value"]


def go(path):
    m.cmd("WebDriver:Navigate", {"url": "about:blank"})
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#" + path})


def title():
    return m.js(f"return {TIP} ? {TIP}.querySelector('h3').textContent : null")


def walk():
    """Click → through the whole tour; returns the step titles."""
    seen = []
    for _ in range(30):
        t = title()
        if t is None:
            break
        seen.append(t)
        m.js(f"[...{TIP}.querySelectorAll('button')].pop().click()")
        wait(f"!{TIP} || {TIP}.querySelector('h3').textContent !== {json.dumps(t)}", 3)
    return seen


def tour_seen():
    return api("GET", "api/me")[1]["tours"]


def in_view():
    return m.js(f"const r = {TIP}.getBoundingClientRect(); return r.left >= 0 && r.top >= 0 && r.right <= innerWidth + 1 && r.bottom <= innerHeight + 1")


def sign_in(claims):
    json.dump(claims, open(WHO, "w"))
    m.js("setTimeout(() => document.querySelector('#acct').click(), 50)"); time.sleep(2)
    wait(f"document.querySelector('#acct').textContent==='👤 {claims['name']}'", 10)


def sign_out():
    m.js("document.querySelector('#acct').click()")
    m.js("setTimeout(() => [...document.querySelectorAll('#acct-menu button')].find(b=>b.textContent.includes('Abmelden')).click(), 50)")
    time.sleep(2)
    wait("document.querySelector('#acct').textContent==='Anmelden'")


b = Browser(capabilities={"unhandledPromptBehavior": "accept"})
m, wait = b.m, b.wait
try:
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/settings"})
    m.js("localStorage.setItem('lb.tourtest', 'true')")  # tours are off under automation unless this is set
    LOGIN = api("GET", "api/me")[1]["auth"]  # run.py runs this test on a login server and on a single-user server
    if LOGIN:
        go("/")
        check("guest: no tour", wait("document.querySelector('#acct').textContent==='Anmelden'") and not wait(TIP, 2))
        sign_in({"sub": "a-1", "preferred_username": "alice", "name": "Alice"})
    go("/")
    # song list
    check("first visit: the tour opens", wait(TIP, 5) and title() == "Willkommen bei Dissonance!", title())
    check("bubble inside the window", in_view())
    time.sleep(0.4); b.shot(f"tour-list-start-{W}")
    m.js(f"[...{TIP}.querySelectorAll('button')].pop().click()")
    check("→ points at the song tab", wait(f"{TIP}.querySelector('h3').textContent==='Lieder'"))
    hole = wait("(h => (e => h.left <= e.left && h.top <= e.top && h.right >= e.right && h.bottom >= e.bottom)"
                "(document.querySelector('[data-nav=\"list\"]').getBoundingClientRect()))(document.querySelector('.tour-hole').getBoundingClientRect())", 3)
    check("highlight around the element", hole)
    m.js("document.querySelector('.tour-tip').dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowRight', bubbles: true}))")
    check("arrow key: next step", wait(f"{TIP}.querySelector('h3').textContent==='Die Liederliste'"), title())
    m.js(f"{TIP}.querySelectorAll('button')[1].click()")
    check("← goes back", wait(f"{TIP}.querySelector('h3').textContent==='Lieder'"), title())
    rest = walk()
    expect = ["Lieder", "Die Liederliste", "Suchen", "Sortieren", "Liederbücher", "Neues Lied und Importieren",
              "Einstellungen, Hilfe und Stimmgerät", "Offline verfügbar machen", "Mehrere Lieder auf einmal bearbeiten"]
    check("song list: all steps", rest == expect, rest)
    check("finished: stored on the server", "list" in tour_seen(), tour_seen())
    go("/")
    wait("document.querySelectorAll('#songs li.row2').length>0")
    check("second visit: no tour", not wait(TIP, 2))
    # song: the ⋯ of the play bar opens for its step and closes again
    m.js("document.querySelector('#songs li.row2 a').click()")
    check("song: tour", wait(TIP, 5) and title() == "Auto-Scroll", title())
    m.js(f"[...{TIP}.querySelectorAll('button')].pop().click()")
    check("song: first the ⋯ button", wait(f"{TIP}.querySelector('h3').textContent==='Mehr Knöpfe' && document.querySelector('#p-extra').hidden"), title())
    m.js(f"[...{TIP}.querySelectorAll('button')].pop().click()")
    check("song: display options shown", wait(f"{TIP}.querySelector('h3').textContent==='Darstellung' && !document.querySelector('#p-extra').hidden"))
    time.sleep(0.4); b.shot(f"tour-song-{W}")
    m.js(f"{TIP}.querySelector('button').click()")  # skip
    check("skip: tour closed, play bar back as it was", wait(f"!{TIP}") and m.js("return document.querySelector('#p-extra').hidden"))
    check("skipped counts as seen", "song" in tour_seen())
    # editor (of an own song): ChordPro explained with code
    st, song = api("POST", "api/songs", {"content": "{title: Tourlied}\n[G]hey\n"})
    go(f"/edit/{song['id']}")
    check("editor: tour", wait(TIP, 5) and title() == "ChordPro", title())
    check("ChordPro examples as code", m.js(f"return [...{TIP}.querySelectorAll('code')].map(c => c.textContent)")[:1] == ["[Am]Hallo [G]Welt"])
    steps = walk()
    check("editor: steps for this mode", steps == (["ChordPro", "Vorschau", "Einfügen", "Transponieren", "Das Menü ⋯", "Sichtbarkeit", "Instrument",
                                                     "Mitarbeit", "Verlauf", "Lieder und Liederbücher – wer sieht was?", "Speichern"] if LOGIN else
                                                    ["ChordPro", "Vorschau", "Einfügen", "Transponieren", "Das Menü ⋯", "Instrument", "Verlauf", "Speichern"]), steps)
    # a new song, reached inside the app (not a fresh page load), also gets the editor tour if not seen yet
    api("POST", "api/me/tours", {"unseen": "edit"})
    go("/")
    wait("document.querySelectorAll('#songs li.row2').length>0")
    m.js("location.hash = '#/new'")
    check("new song: editor tour", wait(TIP, 5) and title() == "ChordPro", title())
    m.js(f"{TIP}.querySelector('button').click()")
    wait(f"!{TIP}")
    # songbook: menu entries are highlighted inside the opened ⋯ menu
    st, bk = api("POST", "api/books", {"name": "Tourbuch"})
    api("POST", f"api/books/{bk['id']}/songs", {"song": song["id"], "add": True})
    for i in range(14):  # long enough to scroll on every width
        api("POST", f"api/books/{bk['id']}/songs", {"song": api("POST", "api/songs", {"content": f"{{title: Füller {i}}}\n[C]la\n"})[1]["id"], "add": True})
    go(f"/songbook/{bk['id']}")
    check("songbook: tour", wait(TIP, 5) and title() == "Ein Liederbuch", title())
    target, want = ("#b-campfire", "Lagerfeuer-Modus") if LOGIN else ("#b-export", "Drucken und Herunterladen")
    seen = []
    for _ in range(13):
        seen.append(title())
        if title() in (want, None):
            break
        m.js(f"[...{TIP}.querySelectorAll('button')].pop().click()"); time.sleep(0.3)
    check("songbook: a step for the search", "Im Liederbuch suchen" in seen, seen)
    sel = json.dumps(target)  # the highlight glides there (0.2 s): wait for it
    check("menu step: ⋯ menu open, entry highlighted", wait(
        f"(h => (e => !document.querySelector('#b-menu').hidden && Math.abs(h.left - e.left + 6) < 2 && Math.abs(h.top - e.top + 6) < 2)"
        f"(document.querySelector({sel}).getBoundingClientRect()))(document.querySelector('.tour-hole').getBoundingClientRect())", 3))
    check("bubble inside the window (menu step)", in_view())
    check("menu step says the menu was opened for you", m.js(f"return !!{TIP}.querySelector('.tour-note')"))
    check("menu entry scrolled into view", m.js(f"const r = document.querySelector({sel}).getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight"))
    check("menu inside the window", m.js("const r = document.querySelector('#b-menu').getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth + 1"))
    time.sleep(0.4); b.shot(f"tour-book-menu-{W}")
    m.js(f"{TIP}.querySelector('button').click()")
    check("skip closes the menu", wait(f"!{TIP}") and m.js("return document.querySelector('#b-menu').hidden"))
    # import, reached inside the app: the route must not cancel its own tour
    m.js("location.hash = '#/'")
    wait("document.querySelectorAll('#songs li.row2').length>0")
    m.js("location.hash = '#/import'")
    check("import: tour", wait(TIP, 5) and title() == "Woher kommen die Lieder?", title())
    check("sources as a list", m.js(f"return {TIP}.querySelectorAll('li').length") == 4)
    m.js("document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}))")
    check("Esc ends the tour", wait(f"!{TIP}") and "import" in tour_seen())
    if LOGIN:
        # someone else's public songbook: share and campfire (everybody signed in may), no visibility or collaborators
        api("POST", "api/visibility", {"book": bk["id"], "public": True})
        sign_out()
        sign_in({"sub": "b-2", "preferred_username": "bob", "name": "Bob"})
        go(f"/songbook/{bk['id']}")
        check("bob: songbook tour", wait(TIP, 5) and title() == "Ein Liederbuch", title())
        steps = walk()
        check("bob: only what he may use", not {"Sichtbarkeit", "Mitarbeit", "Reihenfolge"} & set(steps)
              and "Teilen" in steps and "Lagerfeuer-Modus" in steps and "Lieder und Liederbücher – wer sieht was?" in steps, steps)
    # settings: switch off and on
    go("/settings")
    check("settings: switch shown and on", wait("document.querySelector('#set-tours-on').offsetParent !== null") and m.js("return document.querySelector('#set-tours-on').checked"))
    m.js("document.querySelector('#set-tours-on').click()")
    check("switched off on the server", wait("JSON.parse(localStorage.getItem('lb.me')).tours.includes('off')") and "off" in tour_seen(), tour_seen())
    api("POST", "api/me/tours", {"unseen": "list"})
    go("/")
    wait("document.querySelectorAll('#songs li.row2').length>0")
    check("off: no tour on an unseen page", not wait(TIP, 2))
    go("/settings")
    check("settings: switch shows off", wait("document.querySelector('#set-tours-on').offsetParent !== null") and not m.js("return document.querySelector('#set-tours-on').checked"))
    m.js("document.querySelector('#set-tours-on').click()")
    check("switched on again", wait("!JSON.parse(localStorage.getItem('lb.me')).tours.includes('off')") and "off" not in tour_seen(), tour_seen())
    # settings: show again
    check("settings: show again offered", wait("document.querySelector('#set-tours').offsetParent !== null"))
    m.js("document.querySelector('#set-tours').click()")
    check("reset on the server", wait("document.querySelector('#toast').textContent.includes('wieder')") and tour_seen() == [])
    go("/")
    check("after the reset the tour comes again", wait(TIP, 5) and title() == "Willkommen bei Dissonance!", title())
finally:
    b.close()
finish()

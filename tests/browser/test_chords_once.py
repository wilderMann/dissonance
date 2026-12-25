"""ChordPro sections and "Akkorde nur 1×": chord types (A, B …), the warning before chords would get lost, per song and per
songbook, printing, {x_chords} in the editor. With login the setting belongs to the account, guests keep it in the browser."""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from browser import BASE, W, Browser, check, finish  # noqa: E402

API = ("const done=arguments[arguments.length-1]; fetch(arguments[0], {method: arguments[1], headers: {'Content-Type': 'application/json'},"
       " body: arguments[2] ? JSON.stringify(arguments[2]) : undefined}).then(r => r.json()).then(done)")
v = lambda label, chords: "{start_of_verse: %s}\n%s\n{end_of_verse}\n\n" % (label, "\n".join(f"[{a}]la la [{b}]la" for a, b in chords))
GCD, OTHER = [("G", "C"), ("D", "G")], [("Am", "F#m"), ("D", "G")]
REF = "{start_of_chorus}\n[C]Ref [G]rain\n{end_of_chorus}\n\n"
BR = "{start_of_bridge}\n[Em]Brü [D]cke\n{end_of_bridge}\n\n"
# an intro tagged as a verse (common), verse 3 has other chords, verse 5 repeats them, verse 4 = verse 1 twice
SONG = ("{title: Einmal}\n{artist: Test}\n\n{start_of_verse: Intro}\n[G] [C]\n{end_of_verse}\n\n" + v("Strophe 1", GCD) + REF + v("Strophe 2", GCD) + REF + BR
        + v("Strophe 3", OTHER) + v("Strophe 4", GCD * 2) + BR + v("Strophe 5", OTHER))
PLAIN = "{title: Gleich}\n{artist: Test}\n\n" + v("Strophe 1", GCD) + REF + v("Strophe 2", GCD) + REF
# visible chords per section
SHOWN = """return [...document.querySelectorAll('%s .sec')].map(s => (s.querySelector('.lbl') || {textContent: '?'}).textContent + ' '
  + [...s.querySelectorAll('.c')].filter(c => c.offsetParent).length).join('|')"""

b = Browser(capabilities={"unhandledPromptBehavior": "accept"})
m, wait = b.m, b.wait
api = lambda method, path, body=None: m.cmd("WebDriver:ExecuteAsyncScript", {"script": API, "args": [path, method, body]})["value"]
click = lambda sel: m.js("document.querySelector(arguments[0]).click()", sel)
shown = lambda root="#sheet": m.js(SHOWN % root)
asked = lambda: wait("document.querySelector('#dlg-once').open", 3)


def go(path, ready):
    m.cmd("WebDriver:Navigate", {"url": "about:blank"})
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#" + path})
    wait(ready)


try:
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/"})
    login = api("GET", "api/me")["auth"]
    if login:
        json.dump({"sub": "a-1", "preferred_username": "alice", "name": "Alice"}, open(os.path.join(os.environ["SONG_DIR"], ".who.json"), "w"))
        wait("document.querySelector('#acct').textContent==='Anmelden'")
        m.js("setTimeout(() => document.querySelector('#acct').click(), 50)"); time.sleep(2)
        wait("document.querySelector('#acct').textContent==='👤 Alice'", 10)
    a, p = [api("POST", "api/songs", {"content": t})["id"] for t in (SONG, PLAIN)]
    book = api("POST", "api/books", {"name": "Einmal-Buch"})["id"]
    for s in (a, p):
        api("POST", f"api/books/{book}/songs", {"song": s, "add": True})
    SHEET = "document.querySelector('#sheet .c')"
    ALL = "Intro 2|Strophe 1 4|Refrain 2|Strophe 2 4|Refrain 2|Bridge 2|Strophe 3 4|Strophe 4 8|Bridge 2|Strophe 5 4"
    FIRST = "Intro 2|Strophe 1 · Typ A 4|Refrain 2|Strophe 2 · Typ A 0|Refrain 0|Bridge 2|Strophe 3 · Typ B 4|Strophe 4 · Typ A 0|Bridge 2|Strophe 5 · Typ B 0"
    STRICT = ("Intro 2|Strophe 1 · Typ A 4|Refrain 2|Strophe 2 · Typ A 0|Refrain 0|Bridge 2|Strophe 3 · andere Akkorde 0|Strophe 4 · Typ A 0|Bridge 2"
              "|Strophe 5 · andere Akkorde 0")
    go(f"/song/{a}", SHEET)
    check("default: all chords", shown() == ALL, shown())
    high = m.js("return document.querySelector('#sheet').offsetHeight")
    click("#p-more"); click("#p-once")
    check("warning before chords would get lost", asked())
    items = m.js("return [...document.querySelectorAll('#on-list li')].map(e => e.textContent)")
    check("warning names the section and its new chords", items == ["Strophe 3 – neu: Am, F#m"], items)
    b.shot(f"once-warning-{W}")
    click("#on-cancel")
    check("cancelled: nothing changes", shown() == ALL and not m.js("return document.querySelector('#p-once').classList.contains('on')"))
    click("#p-once"); asked(); click("#on-first")
    check("each chord type once, letters say which", wait("document.querySelector('#sheet .nch')") and shown() == FIRST, shown())
    check("saves space", m.js("return document.querySelector('#sheet').offsetHeight") < high)
    m.js("scrollTo(0, 0)"); b.shot(f"once-first-{W}")
    m.js("document.querySelector('#p-diag').click()")
    check("diagrams still show every chord of the song", set(m.js("return [...document.querySelectorAll('#sheet .dg')].map(d => d.getAttribute('aria-label'))")) == {"G", "C", "D", "Em", "Am", "F#m"})
    m.js("document.querySelector('#p-diag').click()")
    go(f"/song/{a}", SHEET)
    check("remembered after reload", shown() == FIRST, shown())
    check("kept on the server", api("GET", f"api/songs/{a}")["chord_view"] == "first")
    click("#p-once")
    check("off again", wait("!document.querySelector('#sheet .nch')") and shown() == ALL and api("GET", f"api/songs/{a}")["chord_view"] is None)
    click("#p-once"); asked(); click("#on-strict")
    check("hidden anyway: says where the chords differ", wait("document.querySelector('#sheet .nch')") and shown() == STRICT, shown())
    click("#p-once"); wait("!document.querySelector('#sheet .nch')")
    go(f"/song/{p}", SHEET)
    click("#p-once")
    check("same chords everywhere: no warning, no letters", wait("document.querySelector('#sheet .nch')") and not m.js("return document.querySelector('#dlg-once').open")
          and shown() == "Strophe 1 4|Refrain 2|Strophe 2 0|Refrain 0", shown())
    click("#p-once"); wait("!document.querySelector('#sheet .nch')")

    # whole songbook; a song's own setting wins
    BOOK = "document.querySelectorAll('#b-songs li.row2').length === 2"
    go(f"/songbook/{book}", BOOK)
    click("#b-more"); click("#b-once")
    check("songbook: warning lists the songs", asked() and m.js("return document.querySelector('#on-text').textContent").startswith("In 1 von 2 Liedern")
          and m.js("return document.querySelector('#on-list').textContent") == "Einmal")
    click("#on-first")
    check("songbook: menu entry switches back", wait("document.querySelector('#b-once').textContent.includes('Alle Akkorde zeigen')"))
    go(f"/songbook/{book}/song/{a}", SHEET)
    check("song opened from the songbook follows it", shown() == FIRST, shown())
    go(f"/song/{a}", SHEET)
    check("the same song from the list does not", shown() == ALL, shown())
    go(f"/songbook/{book}/song/{p}", SHEET)
    click("#p-once")
    check("off for one song of the songbook", wait("!document.querySelector('#sheet .nch')") and api("GET", f"api/songs/{p}")["chord_view"] == "all")
    go(f"/songbook/{book}/print", "document.querySelectorAll('#pbook .psong').length === 2")
    first = m.js("return document.querySelectorAll('#pbook .psong')[0].querySelectorAll('.nch').length > 0")
    second = m.js("return document.querySelectorAll('#pbook .psong')[1].querySelectorAll('.nch').length")
    check("print: chords once, except for the song set to all", first and second == 0 and m.js("return document.querySelector('#pr-once').checked"), (first, second))
    click("#pr-once")
    check("print option switches the songbook", wait("!document.querySelector('#pbook .nch')") and api("GET", f"api/books/{book}")["chord_view"] is None)

    # editor: types by hand and filled in
    go(f"/edit/{a}", "!document.querySelector('#edit').hidden && document.querySelector('#e-preview .c')")
    text = lambda: m.js("return document.querySelector('#e-text').value")
    cursor = lambda s: m.js("const t = document.querySelector('#e-text'), i = t.value.indexOf(arguments[0]); t.focus(); t.setSelectionRange(i + 3, i + 3)", s)
    cursor("{start_of_verse: Strophe 2}")
    click("#e-type")
    check("type A set in the section", "{start_of_verse: Strophe 2}\n{x_chords: A}\n[G]la" in text(), text()[150:330])
    click("#e-type")
    check("next tap: type B", "{start_of_verse: Strophe 2}\n{x_chords: B}\n[G]la" in text() and "x_chords: A" not in text())
    check("preview shows the type", "Strophe 2 · Typ B 4" in shown("#e-preview"), shown("#e-preview"))
    for _ in range(3):
        click("#e-type")
    check("after D: no type, text as before", text().strip() == SONG.strip(), text()[150:330])
    click("#e-more"); click("#e-types")
    marks = lambda: [(x.split("}")[0], x.split("{x_chords: ")[1][0]) for x in text().split("{start_of_verse: ")[1:] if "{x_chords: " in x.split("{end_of")[0]]
    check("types filled in for all verses, not for the intro or the choruses", marks() == [("Strophe 1", "A"), ("Strophe 2", "A"), ("Strophe 3", "B"), ("Strophe 4", "A"), ("Strophe 5", "B")]
          and text().count("x_chords") == 5, marks())
    b.shot(f"once-editor-{W}")
    # a type set by hand counts, whatever the chords are (here: verse 3 declared the same as verse 1)
    m.js("const t = document.querySelector('#e-text'); t.value = t.value.replaceAll('{x_chords: B}', '{x_chords: A}'); t.oninput()")
    click("#e-save"); wait("!document.querySelector('#play').hidden && " + SHEET)
    if m.js("return document.querySelector('#p-extra').hidden"):
        click("#p-more")
    click("#p-once")
    check("types by hand: no warning, only the first verse has chords", wait("document.querySelector('#sheet .nch')") and not m.js("return document.querySelector('#dlg-once').open")
          and [x[-1] for x in shown().split("|") if "Strophe" in x] == ["4", "0", "0", "0", "0"], shown())

    if login:  # a guest: public song, setting in this browser only
        m.cmd("WebDriver:Navigate", {"url": BASE + "/#/"})
        click("#acct")
        m.js("setTimeout(() => [...document.querySelectorAll('#acct-menu button')].find(b=>b.textContent.includes('Abmelden')).click(), 50)"); time.sleep(2)
        wait("document.querySelector('#acct').textContent==='Anmelden'", 10)
        go(f"/song/{p}", SHEET)
        check("guest: not the account's setting", not m.js("return !!document.querySelector('#sheet .nch')"))
        click("#p-once"); wait("document.querySelector('#sheet .nch')")
        go(f"/song/{p}", SHEET)
        check("guest: kept in the browser", m.js("return !!document.querySelector('#sheet .nch')") and api("GET", f"api/songs/{p}")["chord_view"] is None)
finally:
    b.close()
finish()

"""Right after a (re)start the server first reads all songs (app.warm_up); meanwhile the app shows a "starting up"
page instead of an empty song list, and loads the list by itself once the server is ready."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from browser import BASE, W, Browser, check, finish  # noqa: E402

b = Browser()
m, wait = b.m, b.wait
try:
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/"})
    check("starting page shown", wait("!document.querySelector('#starting').hidden", 5))
    check("says what is going on", m.js("return document.querySelector('#starting h1').textContent") == "Noch werden die Instrumente gestimmt …",
          m.js("return document.querySelector('#starting h1').textContent"))
    check("no error toast meanwhile", not m.js("const t = document.querySelector('#toast'); return !!t && t.offsetParent !== null && t.textContent.length > 0"))
    b.shot(f"starting-{W}")
    open(os.path.join(os.environ["SONG_DIR"], ".go"), "w").close()  # now let the server finish starting
    check("then the song list loads by itself", wait("document.querySelector('#starting').hidden && document.querySelectorAll('#songs li.row2').length > 0", 10))
finally:
    b.close()
finish()

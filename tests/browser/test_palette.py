"""Colour schemes: admins pick one in the Server settings (six cards with a light and a dark sample); it applies to
the whole app at once, stays after a reload (stored on the server) and has a light and a dark variant. Screenshots of
a song in every scheme, light and dark (palette-<name>-<theme>-<width>.png)."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from browser import BASE, W, Browser, check, finish  # noqa: E402

ACC = "return getComputedStyle(document.documentElement).getPropertyValue('--acc').trim()"
SCHEMES = {"amber": ("#b45309", "#f59e0b"), "ember": ("#b3261e", "#ff7a59"), "forest": ("#1d6b43", "#6fcf97"),
           "night": ("#5a3fc0", "#a996ff"), "lagoon": ("#0f6e68", "#3fd3c2"), "parchment": ("#8c2a3c", "#e8899a")}

b = Browser()
m, wait = b.m, b.wait
try:
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/server"})
    check("six colour schemes offered", wait("document.querySelectorAll('#set-palette .pal').length === 6"))
    check("amber chosen out of the box", m.js("return document.querySelector('#set-palette input:checked').value") == "amber")
    m.js("document.documentElement.dataset.theme = 'light'")
    check("light: amber accent", m.js(ACC) == "#b45309", m.js(ACC))
    b.shot(f"palette-settings-{W}")
    m.js("document.querySelector('#set-palette input[value=ember]').click()")
    check("saved", wait("document.querySelector('#toast').textContent.includes('gespeichert')"))
    check("applied at once (light)", wait(f"getComputedStyle(document.documentElement).getPropertyValue('--acc').trim() === '#b3261e'", 3), m.js(ACC))
    m.js("document.documentElement.dataset.theme = 'dark'")
    check("dark variant", m.js(ACC) == "#ff7a59", m.js(ACC))
    m.js("document.documentElement.dataset.theme = 'light'")
    check("printing keeps black on white", m.js("return [...document.styleSheets].some(s => s.ownerNode && s.ownerNode.id === 'palette-css' && s.cssRules[0].media.mediaText === 'screen')"))
    # stays after a reload, also in a fresh browser (comes from the server)
    m.cmd("WebDriver:Navigate", {"url": "about:blank"})
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/"})
    wait("document.querySelectorAll('#songs li.row2').length > 0")
    m.js("localStorage.removeItem('lb.me')")
    m.cmd("WebDriver:Navigate", {"url": "about:blank"})
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/"})
    check("after a reload: still ember", wait("getComputedStyle(document.documentElement).getPropertyValue('--acc').trim() === '#b3261e' || "
                                              "getComputedStyle(document.documentElement).getPropertyValue('--acc').trim() === '#ff7a59'", 5), m.js(ACC))
    # a song in every scheme
    wait("document.querySelectorAll('#songs li.row2 a').length > 0")
    m.js("document.querySelector('#songs li.row2 a').click()")
    wait("!document.querySelector('#v-song').hidden && document.querySelector('#sheet .chord, #sheet b, #sheet')")
    time.sleep(0.5)
    for name, (light, dark) in SCHEMES.items():
        m.js(f"applyPalette('{name}')")
        for theme, acc in (("light", light), ("dark", dark)):
            m.js(f"document.documentElement.dataset.theme = '{theme}'")
            check(f"{name} {theme}", m.js(ACC) == acc, m.js(ACC))
            b.shot(f"palette-{name}-{theme}-{W}")
finally:
    b.close()
finish()

"""True black (OLED): a per-device switch in the settings makes the dark design's background black – with every colour
scheme and when the design follows a dark system – and leaves the light design alone."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from browser import BASE, W, Browser, check, finish  # noqa: E402

BG = "return getComputedStyle(document.body).backgroundColor"
BLACK = "rgb(0, 0, 0)"
SETTINGS = "!document.querySelector('#v-settings').hidden"


def setv(sel, v):
    m.js("const s = document.querySelector(arguments[0]); if (s.type === 'checkbox') s.checked = arguments[1]; else s.value = arguments[1];"
         " s.dispatchEvent(new Event('change'))", sel, v)


def reload_settings():
    m.cmd("WebDriver:Navigate", {"url": "about:blank"})
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/settings"})
    wait(SETTINGS)


b = Browser()
m, wait = b.m, b.wait
try:
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/settings"})
    wait(SETTINGS)
    check("off by default", m.js("return document.querySelector('#set-oled').checked") is False)
    check("dark design is not black by default", m.js(BG) not in (BLACK, ""), m.js(BG))
    setv("#set-oled", True)
    check("switched on: black background", wait(f"getComputedStyle(document.body).backgroundColor === '{BLACK}'"), m.js(BG))
    check("cards black too", m.js("return getComputedStyle(document.querySelector('#v-settings .card')).backgroundColor") == BLACK)
    check("browser bar colour black", m.js("return document.querySelectorAll('meta[name=\"theme-color\"]')[1].content") == "#000000")
    check("text still light", m.js("return getComputedStyle(document.body).color") != BLACK)
    reload_settings()
    check("remembered on this device", m.js("return document.querySelector('#set-oled').checked") is True and m.js(BG) == BLACK)
    setv("#set-theme", "light")
    check("light design stays light", m.js(BG) != BLACK, m.js(BG))
    setv("#set-theme", "auto")  # headless Firefox reports a light system: light
    check("'like the system' on a light system: light", m.js(BG) != BLACK, m.js(BG))
    setv("#set-theme", "dark")
    check("dark again: black", m.js(BG) == BLACK)
    # another colour scheme (admins choose it for the server; single-user mode is admin)
    m.js("return fetch('api/admin/settings', {method: 'PUT', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({palette: 'ember'})})")
    reload_settings()
    wait("document.documentElement.dataset.palette === 'ember'")
    check("with another colour scheme: black as well", m.js(BG) == BLACK, m.js(BG))
    check("…keeping its accent colour", m.js("return getComputedStyle(document.documentElement).getPropertyValue('--acc').trim()") == "#ff7a59")
    setv("#set-oled", False)
    check("switched off: the scheme's own dark background", m.js(BG) == "rgb(20, 14, 12)", m.js(BG))
    check("browser bar colour back", m.js("return document.querySelectorAll('meta[name=\"theme-color\"]')[1].content") == "#140e0c")
finally:
    try:
        m.js("return fetch('api/admin/settings', {method: 'PUT', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({palette: 'amber'})})")
        m.js("localStorage.clear()")
    except Exception:
        pass
    b.close()
finish()

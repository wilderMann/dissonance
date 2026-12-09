"""Design default: dark out of the box; admins pick light, dark or like the system for everybody in the server settings;
an own choice in the settings (this device) wins, "Default (…)" follows the server again."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from browser import BASE, W, Browser, check, finish  # noqa: E402

THEME = "return document.documentElement.dataset.theme"

b = Browser()
m, wait = b.m, b.wait
try:
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/"})
    wait("document.querySelectorAll('#songs a').length > 0")
    check("dark out of the box", m.js(THEME) == "dark", m.js(THEME))
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/server"})
    check("server settings offer the design default", wait("document.querySelector('#set-theme-default').value === 'dark'"))
    m.js("const s = document.querySelector('#set-theme-default'); s.value = 'light'; s.dispatchEvent(new Event('change'))")
    check("saved and applied at once", wait("document.querySelector('#toast').textContent.includes('gespeichert') && "
                                            "document.documentElement.dataset.theme === 'light'"))
    m.cmd("WebDriver:Navigate", {"url": "about:blank"})
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/"})
    wait("document.querySelectorAll('#songs a').length > 0")
    check("after a reload: light", wait("document.documentElement.dataset.theme === 'light'"), m.js(THEME))
    # own choice wins
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/settings"})
    wait("!document.querySelector('#v-settings').hidden")
    check("own setting: 'Default (light)' chosen", m.js("const s = document.querySelector('#set-theme'); return [s.value, s.selectedOptions[0].textContent]")
          == ["", "Standard (hell)"], m.js("const s = document.querySelector('#set-theme'); return [s.value, s.selectedOptions[0].textContent]"))
    m.js("const s = document.querySelector('#set-theme'); s.value = 'dark'; s.dispatchEvent(new Event('change'))")
    check("own choice dark wins over the server's light", m.js(THEME) == "dark")
    m.cmd("WebDriver:Navigate", {"url": "about:blank"})
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/"})
    wait("document.querySelectorAll('#songs a').length > 0")
    check("…also after a reload", m.js(THEME) == "dark", m.js(THEME))
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/settings"})
    wait("!document.querySelector('#v-settings').hidden")
    m.js("const s = document.querySelector('#set-theme'); s.value = ''; s.dispatchEvent(new Event('change'))")
    check("back to the default: light again", m.js(THEME) == "light")
finally:
    try:  # leave the server as it was
        m.js("return fetch('api/admin/settings', {method: 'PUT', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({theme: 'dark'})}).then(r => r.ok)")
    except Exception:
        pass
    b.close()
finish()

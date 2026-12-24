"""Settings → "Als App installieren": the browser's install dialog where there is one (Chrome, Edge; imitated here),
otherwise the steps for the device."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from browser import BASE, W, Browser, check, finish  # noqa: E402

UA = {
    "ios": [("Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 Version/18.5 Mobile/15E148 Safari/604.1", True),
            ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/18.5 Safari/605.1.15", True)],  # iPad
    "mac": [("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/18.5 Safari/605.1.15", False)],
    "android": [("Mozilla/5.0 (Android 15; Mobile; rv:140.0) Gecko/140.0 Firefox/140.0", True)],
    "firefox": [("Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0", False)],
    "desktop": [("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140.0.0.0 Safari/537.36", False),
                ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/140.0.0.0 Safari/537.36", False)],
}

b = Browser()
m, wait = b.m, b.wait
page = lambda script: m.js("const s = document.createElement('script'); s.textContent = arguments[0]; document.head.append(s)", script)
try:
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/settings"})
    wait("!document.querySelector('#v-settings').hidden")
    check("first entry of the settings", m.js("return [...document.querySelectorAll('#v-settings .card')].find(c => c.offsetParent).querySelector('button').textContent") == "Als App installieren")
    b.shot(f"settings-install-{W}")
    for way, uas in UA.items():
        got = [m.js("return installWay(arguments[0], arguments[1])", ua, touch) for ua, touch in uas]
        check(f"device: {way}", got == [way] * len(uas), got)
    m.js("document.querySelector('#set-install').click()")
    check("no install dialog in this browser: steps instead", m.js("return document.querySelector('#dlg-install').open && document.querySelectorAll('#in-steps li').length >= 2"))
    m.js("document.querySelector('#in-close').click()")
    m.js("showInstallSteps('ios')")
    check("iPad: Share → Home Screen", all(x in m.js("return document.querySelector('#in-steps').textContent") for x in ("Safari", "Teilen", "Zum Home-Bildschirm")))
    check("dialog fits the window", m.js("const r = document.querySelector('#dlg-install').getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth && r.bottom <= innerHeight"))
    b.shot(f"install-ios-{W}")
    m.js("document.querySelector('#in-close').click()")
    check("closed", m.js("return !document.querySelector('#dlg-install').open"))
    # a browser with an install dialog hands it over as an event
    page("""window.asked = 0; const e = new Event('beforeinstallprompt', {cancelable: true});
      e.prompt = () => { window.asked++; }; e.userChoice = Promise.resolve({outcome: 'dismissed'}); dispatchEvent(e);""")
    m.js("document.querySelector('#set-install').click()")
    check("opens the browser's install dialog, no steps", m.js("return document.defaultView.wrappedJSObject ? document.defaultView.wrappedJSObject.asked : window.asked") == 1
          and m.js("return !document.querySelector('#dlg-install').open"))
    m.js("document.querySelector('#set-install').click()")
    check("dismissed: the next tap shows the steps", m.js("return document.querySelector('#dlg-install').open"))
    m.js("document.querySelector('#in-close').click()")
    page("dispatchEvent(new Event('appinstalled'))")
    check("installed: the entry is gone", m.js("return document.querySelector('#set-install-card').hidden"))
finally:
    b.close()
finish()

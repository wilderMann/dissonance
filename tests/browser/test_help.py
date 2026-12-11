"""Help and FAQ: the menu opens #/help; the questions open and close; #/help/<name> opens one; the questions about
visibility and collaboration only appear on servers with login; nothing German is left in the English page."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from browser import BASE, W, Browser, check, finish  # noqa: E402

GERMAN = (r"/[äöüÄÖÜß]|\b(der|die|das|und|nicht|ein|eine|einen|Lied|Lieder|Liederbuch|mit|für|auf|von|wird|wer|nur|"
          r"bitte|alle|noch|kein|keine|Speichern|Löschen|Zurück|Bearbeiten|Spielen|öffentlich|privat)\b/")
SCAN = """const G = %s; const hits = [];
const w = document.createTreeWalker(document.querySelector('#v-help'), NodeFilter.SHOW_TEXT);
for (let n; (n = w.nextNode());) { const t = n.textContent.trim(), p = n.parentElement;
  if (t && p.getClientRects().length && !p.closest('pre') && G.test(t)) hits.push(t.slice(0, 80)); }
for (const e of document.querySelectorAll('#v-help [title]')) if (G.test(e.title)) hits.push('title: ' + e.title);
return hits;""" % GERMAN
SHOWN = "return [...document.querySelectorAll('#v-help details')].filter(d => d.getClientRects().length).map(d => d.id)"
ALL = ["faq-where", "faq-word", "faq-cho", "faq-bulk", "faq-undo", "faq-key", "faq-conflict",
       "faq-vis", "faq-collab", "faq-share", "faq-campfire", "faq-bookedit", "faq-sites"]
AUTH_ONLY = {"faq-vis", "faq-collab", "faq-share", "faq-campfire", "faq-bookedit"}

b = Browser()
m, wait = b.m, b.wait
try:
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/"})
    wait("document.querySelectorAll('#songs a').length > 0")
    auth = not m.js("return document.body.classList.contains('noauth')")
    # the menu (👤 or ⚙) has the help page
    # ⚙ without login and for guests, 👤 when signed in (for guests #acct is the sign-in link)
    m.js("const g = document.querySelector('#gear'); (g && g.offsetParent ? g : document.querySelector('#acct')).click()")
    check("menu has 'Hilfe und häufige Fragen'", wait("[...document.querySelectorAll('#acct-menu a')].some(a => a.getAttribute('href') === '#/help' && a.textContent.includes('Hilfe und häufige Fragen'))"))
    check("…with a pixel icon", m.js("return !!document.querySelector('#acct-menu a[href=\"#/help\"] .pi')"))
    m.js("document.querySelector('#acct-menu a[href=\"#/help\"]').click()")
    check("help page opens", wait("!document.querySelector('#v-help').hidden && location.hash === '#/help'"))
    shown = m.js(SHOWN)
    want = ALL if auth else [x for x in ALL if x not in AUTH_ONLY]
    check("questions shown " + ("(with login: all)" if auth else "(single user: no visibility/collaboration)"), shown == want, shown)
    check("all closed at first", m.js("return [...document.querySelectorAll('#v-help details')].every(d => !d.open)"))
    m.js("document.querySelector('#faq-cho summary').click()")
    check("a tap opens a question", m.js("return document.querySelector('#faq-cho').open"))
    check("ChordPro example shown", "{start_of_chorus}" in m.js("return document.querySelector('#faq-cho pre').textContent"))
    check("glyphs in answers are pixel icons", m.js("return document.querySelectorAll('#faq-word .faq-a .pi').length >= 2"))
    check("no horizontal overflow", m.js("return document.documentElement.scrollWidth <= innerWidth + 1"),
          m.js("return [document.documentElement.scrollWidth, innerWidth]"))
    # deep link
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/help/sites"})
    check("#/help/sites opens that question", wait("!document.querySelector('#v-help').hidden && document.querySelector('#faq-sites').open"))
    check("…and asks for an issue or a pull request on GitHub",
          m.js("return [...document.querySelectorAll('#faq-sites a')].map(a => a.href)")
          == ["https://github.com/wilderMann/dissonance/issues", "https://github.com/wilderMann/dissonance/pulls"])
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/help/nonsense"})
    check("unknown question: just the page", wait("!document.querySelector('#v-help').hidden"))
    b.shot("help-de")
    # English
    m.js("localStorage.setItem('lb.lang', JSON.stringify('en'))")
    m.cmd("WebDriver:Navigate", {"url": "about:blank"})
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/help"})
    wait("!document.querySelector('#v-help').hidden")
    m.js("document.querySelectorAll('#v-help details').forEach(d => d.open = true)")
    check("English title", m.js("return document.querySelector('#v-help h1').textContent") == "Help and FAQ")
    check("English question", "Where are my songs?" in m.js("return document.querySelector('#faq-where summary').textContent"))
    hits = m.js(SCAN)
    check("no German left in the English help page", hits == [], hits)
    check("English answers keep the login-only parts hidden without login" if not auth else "English: login parts shown",
          m.js("return [...document.querySelectorAll('#v-help .faq-a .needs-auth')].every(e => !!e.getClientRects().length)") == auth)
    b.shot("help-en")
finally:
    try:
        m.js("localStorage.removeItem('lb.lang')")
    except Exception:
        pass
    b.close()
finish()

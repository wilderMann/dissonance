"""Printing one song (⋯ → Print): the browser's print dialog gets only the song – the ⋯ menu that holds "Print" is
closed before print() (which blocks, so a menu closed afterwards would be on paper), and menus and overlays are hidden
in print anyway (Ctrl+P with a menu open). Writes the PDF to the screenshot folder (song-print-<width>.pdf)."""
import base64, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from browser import BASE, SHOTS, W, Browser, check, finish  # noqa: E402

PRINT_HIDES = ("return [...document.styleSheets].flatMap(s => [...s.cssRules]).filter(r => r.media && r.media.mediaText === 'print')"
               ".flatMap(r => [...r.cssRules]).filter(r => r.style && r.style.display === 'none').map(r => r.selectorText).join(',')")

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
finally:
    b.close()
finish()

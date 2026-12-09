"""Pixel icons: the glyphs on buttons, in menus and tags are pixel drawings in the accent colour; the glyph stays in
the page for screen readers (textContent is unchanged); visibility is a toggle with the icons. Pressing a button makes its icon glitch
(at least 350 ms), releasing stops it. Screenshots: icons-list/song/menu/press-<width>.png."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from browser import BASE, W, Browser, check, finish  # noqa: E402

VISIBLE_GLYPHS = """return [...document.querySelectorAll('{sel}')].filter(e => e.offsetParent || e.getClientRects().length)
  .flatMap(e => {{ const w = document.createTreeWalker(e, NodeFilter.SHOW_TEXT), out = [];
    for (let n; (n = w.nextNode());) if (!n.parentElement.closest('.pi-g, option, select, textarea, pre')
        && /[⋯←▶⏸＋✕⚙👤👥🔒🌐♡♥🖨⇩📥🔗🗑📚✎⧉🕘🎲⇅☑↻🎵🔑⛶☀☾◐⏱⠿🛠]/.test(n.nodeValue.trim().slice(0, 2))) out.push(n.nodeValue);
    return out; }})"""

b = Browser()
m, wait = b.m, b.wait
try:
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/"})
    wait("document.querySelectorAll('#songs a').length > 0")
    check("header: ＋ is a pixel icon", m.js("return document.querySelector('#new-btn svg.pi[data-pi=plus]') !== null"))
    check("header: textContent keeps the glyph", m.js("return document.querySelector('#new-btn').textContent.trim()") == "＋")
    fill = m.js("return getComputedStyle(document.querySelector('#new-btn .pi path')).fill")
    check("icon in the accent colour", fill.replace(" ", "") in ("rgb(245,158,11)", "rgb(180,83,9)"), fill)
    check("no glyphs left on buttons and links", m.js(VISIBLE_GLYPHS.format(sel="button, a.ib, [role=menuitem], .tag")) == [],
          m.js(VISIBLE_GLYPHS.format(sel="button, a.ib, [role=menuitem], .tag")))
    b.shot(f"icons-list-{W}")
    # a song: favorite, edit, ⋯ menu
    m.js("document.querySelector('#songs a').click()")
    wait("!document.querySelector('#v-song').hidden && document.querySelector('#to-edit .pi')")
    check("song: ✎ and ♡ are icons", m.js("return !!document.querySelector('#to-edit .pi[data-pi=edit]') && "
                                          "!!document.querySelector('#s-fav .pi')"))
    m.js("document.querySelector('#s-fav').click()")
    check("favorite toggles to ♥ icon", wait("document.querySelector('#s-fav .pi[data-pi=\"fav-on\"]')"))
    b.shot(f"icons-song-{W}")
    m.js("document.querySelector('#s-more').click()")
    wait("document.querySelector('#s-more').getAttribute('aria-expanded') === 'true'")
    check("menu entries have icons", m.js("return ['#s-books', '#s-copy', '#s-print', '#s-dl'].every(s => document.querySelector(s + ' .pi'))"))
    b.shot(f"icons-menu-{W}")
    m.js("document.querySelector('#s-more').click()")
    # pressing glitches, releasing stops after the minimum time
    m.js("const t = document.querySelector('#to-edit'); t.dispatchEvent(new PointerEvent('pointerdown', {bubbles: true}))")
    check("press: icon glitches", m.js("const s = document.querySelector('#to-edit .pi'); return s.classList.contains('on') && "
                                       "!!s.querySelector('.pi-x') && s.getAnimations({subtree: true}).length > 0"))
    m.js("document.querySelector('#to-edit .pi').getAnimations({subtree: true}).forEach(a => { a.pause(); a.currentTime = 200; })")
    b.shot(f"icons-press-{W}")
    m.js("document.dispatchEvent(new PointerEvent('pointerup', {bubbles: true}))")
    time.sleep(0.6)
    check("release: icon calm again", m.js("const s = document.querySelector('#to-edit .pi'); return !s.classList.contains('on') && "
                                           "!s.querySelector('.pi-m').hasAttribute('mask')"))
    # visibility: a toggle with the pixel icons (an <option> could not show them); a tap switches, the menu stays open
    m.js("document.querySelector('#to-edit').click()")
    wait("document.querySelector('#e-text').offsetParent && document.querySelector('#e-vis .pi')")
    vis = "const b = document.querySelector('#e-vis'); return [b.value, b.querySelector('.pi') && b.querySelector('.pi').dataset.pi]"
    check("visibility toggle shows 🌐 as an icon", m.js(vis) == ["1", "globe"], m.js(vis))
    m.js("document.querySelector('#e-more').click()")
    m.js("document.querySelector('#e-vis').click()")
    check("a tap switches to 🔒, menu stays open", m.js(vis) == ["0", "lock"] and not m.js("return document.querySelector('#e-menu').hidden"), m.js(vis))
    m.js("document.querySelector('#e-vis').click()")
    check("…and back to 🌐", m.js(vis) == ["1", "globe"], m.js(vis))
    check("campfire icon is pixel art", m.js("return [...document.querySelectorAll('.ico-fire')].every(e => e.querySelector('svg.pi[data-pi=fire]'))"))
finally:
    b.close()
finish()

"""Logo: pixel-art D note in the accent colour. In the header its glitch (an interference band that jumps, climbs
through the D carrying the rainbow colour, pauses, flickers and comes to rest) plays once when the page loads and not
again while navigating, only when the logo is tapped; on the settings page it glitches over and over with its own masks.
Screenshots of a few moments of the animation (logo-<moment>-<width>.png)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from browser import BASE, W, Browser, check, finish  # noqa: E402

ANIMS = "return document.querySelector('{sel}').getAnimations({{subtree: true}})"
STATE = ("return document.querySelector('{sel}').getAnimations({{subtree: true}})"
         ".map(a => [a.animationName, a.effect.getTiming().iterations, a.playState])")

b = Browser()
m, wait = b.m, b.wait
try:
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/"})
    wait("document.querySelectorAll('#songs a').length > 0")
    check("header: logo instead of the emoji", m.js("return !!document.querySelector('.top .brand svg.logo') && "
                                                     "!document.querySelector('.top .brand').textContent.includes('🎸')"))
    acc = m.js("return getComputedStyle(document.documentElement).getPropertyValue('--acc').trim()")
    fill = m.js("return getComputedStyle(document.querySelector('.top .logo .lg-d')).fill")
    check("D in the accent colour", fill.replace(" ", "") in ("rgb(245,158,11)", "rgb(180,83,9)"), (acc, fill))
    state = m.js(STATE.format(sel=".top .logo"))
    check("header: glitch plays once (band, slice, stripes, red edge, colour)",
          state and all(s[1] == 1 for s in state) and {s[0] for s in state} == {"lg-band", "lg-sl", "lg-st", "lg-red", "lg-rb"}, state)
    # a few moments of the load animation
    for name, ms in (("jump", 300), ("colour", 1150), ("pause", 1700), ("rest", 2400)):
        m.js(f"document.querySelector('.top .logo').getAnimations({{subtree: true}}).forEach(a => {{ a.pause(); a.currentTime = {ms}; }})")
        b.shot(f"logo-{name}-{W}")
        if name == "colour":
            check("colour climbs with the band", m.js("return getComputedStyle(document.querySelector('.top .logo .lg-rb')).opacity") == "1")
    slice_x = m.js("return new DOMMatrix(getComputedStyle(document.querySelector('.top .logo .lg-sl')).transform).e")
    check("ends in the resting look (slice 2 px left)", slice_x == -2, slice_x)
    m.js("document.querySelector('.top .logo').getAnimations({subtree: true}).forEach(a => a.finish())")
    # navigating does not start it again
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/songbooks"})
    wait("!document.querySelector('#v-books').hidden")
    check("navigating: no new header animation",
          all(s[2] == "finished" for s in m.js(STATE.format(sel=".top .logo"))), m.js(STATE.format(sel=".top .logo")))
    # tapping the logo plays it again, from the start, and leads to the song list
    m.js("document.querySelector('.top .brand').click()")
    state = m.js(STATE.format(sel=".top .logo"))
    check("tap on the logo: glitch plays again", state and all(s[2] == "running" for s in state), state)
    check("tap on the logo: from the start", m.js("return document.querySelector('.top .logo').getAnimations({subtree: true}).every(a => a.currentTime < 400)"))
    check("tap on the logo: song list", wait("!document.querySelector('#v-list').hidden"))
    m.js("document.querySelector('.top .logo').getAnimations({subtree: true}).forEach(a => a.finish())")
    # settings: the same logo, looping
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/settings"})
    check("settings: logo above the version", wait("document.querySelector('#set-logo svg.logo.loop') && "
                                                   "document.querySelector('#set-version').textContent.includes('Dissonance')"))
    state = m.js(STATE.format(sel="#set-logo .logo"))
    check("settings: glitch loops", state and all(s[1] is None for s in state)  # Infinity comes back as null
          and all(s[0].endswith("-loop") and s[2] == "running" for s in state), state)
    check("settings: own masks and clips", m.js("return [...document.querySelectorAll('#set-logo [mask], #set-logo [clip-path]')]"
                                                ".every(e => /-s\\)$/.test(e.getAttribute('mask') || e.getAttribute('clip-path'))) && "
                                                "document.querySelectorAll('[id=lg-m]').length === 1"))
    m.js("document.querySelector('#set-logo').scrollIntoView()")
    b.shot(f"logo-settings-{W}")
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/"})
    wait("!document.querySelector('#v-list').hidden")
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/settings"})
    wait("!document.querySelector('#v-settings').hidden")
    check("settings shown again: still one logo", m.js("return document.querySelectorAll('#set-logo svg').length") == 1)
finally:
    b.close()
finish()

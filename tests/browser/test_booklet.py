"""Booklet (A5 heft) print test: setup via API, check page flow, imposition order, TOC numbers, PDF."""
import base64, glob, json, os, signal, sys, time, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from browser import BASE, W, H, SHOTS, FIXTURES, EXAMPLES, Browser, check, finish, skip  # noqa: E402

tag = f"{W}"
def call(method, path, obj=None):
    req = urllib.request.Request(BASE + path, json.dumps(obj).encode() if obj is not None else None,
                                 {"Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


def gen(title, verses):
    out = [f"{{title: {title}}}", "{artist: Generator}", "{key: G}", ""]
    for v in range(verses):
        kind = "chorus" if v % 2 else "verse"
        out.append(f"{{start_of_{kind}: {'Refrain' if v % 2 else 'Strophe ' + str(v // 2 + 1)}}}")
        for l in range(6):
            out.append(f"[G]Zeile {l + 1} von Teil {v + 1}, [D]ein bisschen [Em]Text zum [C]Singen")
        out.append(f"{{end_of_{kind}}}")
        out.append("")
    return "\n".join(out)


songs = call("GET", "/api/songs")["songs"]
ids = [s["id"] for s in songs]
for t, v in [("Kurz", 2), ("Sehr lang", 18), ("Mittel", 5), ("Lang", 9), ("Noch eins", 3)]:
    ids.append(call("POST", "/api/songs", {"content": gen(t, v), "overwrite": True})["id"])
# many different chords: the chord overview on the back cover has to shrink (or take more than one page)
many = " ".join(f"[{r}{q}]la" for r in ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B") for q in ("", "m", "7", "maj7", "m7", "sus4"))
ids.append(call("POST", "/api/songs", {"content": "{title: Akkordreich}\n" + many + "\n", "overwrite": True})["id"])
# only verses, 5 × 6 lines: its page ended with the empty line between two verses, which used to get a page of its own
ids.append(call("POST", "/api/songs", {"content": "{title: Randfall}\n{artist: Generator}\n\n" + "\n".join(
    "{start_of_verse: Strophe %d}\n" % (v + 1) + "\n".join(f"[G]Zeile {l + 1} von Teil {v + 1}, [D]ein bisschen [Em]Text zum [C]Singen" for l in range(6))
    + "\n{end_of_verse}\n" for v in range(5)), "overwrite": True})["id"])
bid = call("POST", "/api/books", {"name": "Heft-Test"})["id"]
call("PUT", f"/api/books/{bid}", {"songs": ids})

b = Browser(capabilities={"unhandledPromptBehavior": "accept"})
m, wait = b.m, b.wait
try:
    if os.environ.get("DIAG"):
        m.cmd("WebDriver:Navigate", {"url": BASE + "/#/"})
        m.js("localStorage.setItem('lb.diagDefault', JSON.stringify(arguments[0]))", os.environ["DIAG"])
        m.cmd("WebDriver:Navigate", {"url": "about:blank"})
    m.cmd("WebDriver:Navigate", {"url": BASE + f"/#/songbook/{bid}/print"})
    wait("document.querySelectorAll('#pbook .psong').length===9")
    check("A4: cover says made with Dissonance", m.js("return document.querySelector('#pbook .cover .made').textContent") == "Erstellt mit Dissonance")
    check("A4: chord overview at the end", m.js("return document.querySelector('#pbook > :last-child').classList.contains('pchart') && document.querySelectorAll('#pbook .pchart .dg').length") > 70)
    if os.environ.get("DIAG"):
        check("diagrams in print", m.js("return document.querySelectorAll('#pbook .diag .dg').length") > 10)
    m.js("const s=document.querySelector('#pr-format'); s.value='heft'; s.onchange();")
    check("booklet drawn", wait("document.querySelectorAll('#pbook .bsheet').length>0"))
    info = m.js("""
      const sheets=[...document.querySelectorAll('#pbook .bsheet')];
      const num = p => p.classList.contains('bcover') ? 1 : (p.querySelector('.pno') ? +p.querySelector('.pno').textContent : null);
      return {
        sheets: sheets.map(s => [...s.children].map(p => [num(p), p.classList.contains('left') ? 'L' : 'R', p.classList.contains('bblank')])),
        overflow: [...document.querySelectorAll('#pbook .bbody')].filter(b => b.scrollHeight > b.clientHeight + 1).map(b => [b.scrollHeight, b.clientHeight, document.querySelector('.bsheets').style.zoom]),
        toc: [...document.querySelectorAll('#pbook .tocl')].map(r => [r.querySelector('.tt').textContent, +r.querySelector('.tp').textContent]),
        titles: [...document.querySelectorAll('#pbook .bpage .ttl')].map(t => [[...t.childNodes].filter(n => n.className !== 'sartist').map(n => n.textContent).join('').trim(), +(t.closest('.bpage').querySelector('.pno')||{textContent:0}).textContent]),
        forts: [...document.querySelectorAll('#pbook .lbl')].filter(l => l.textContent.includes('Forts.')).length,
        pagestyle: document.querySelector('#pstyle') && document.querySelector('#pstyle').textContent,
        label: document.querySelector('#pbook .blabel').textContent,
      };""")
    chart = m.js("""
      const pages = [...document.querySelectorAll('#pbook .bpage')], num = p => +(p.querySelector('.pno') || {textContent: 0}).textContent;
      const order = [...document.querySelectorAll('#pbook .bsheet')].flatMap(s => [...s.children]);
      const N = order.length, byPage = new Array(N);
      // page number of every page from the imposition (sheet s front = N-2s | 2s+1, back = 2s+2 | N-2s-1)
      for (let s = 0; s < N / 4; s++) [[N - 2 * s, 2 * s + 1], [2 * s + 2, N - 2 * s - 1]].forEach(([l, r], k) => { byPage[l - 1] = order[4 * s + 2 * k]; byPage[r - 1] = order[4 * s + 2 * k + 1]; });
      const used = new Set([...document.querySelectorAll('#pbook .bpage:not(.bchart) .c[data-c]')].map(e => e.textContent));
      const shown = [...document.querySelectorAll('#pbook .bchart .dg .dn')].map(t => t.textContent);
      return { last: byPage[N - 1].classList.contains('bchart'), lastNo: !byPage[N - 1].querySelector('.pno'),
               blanksBefore: byPage.map((p, i) => p.classList.contains('bblank') ? i + 1 : 0).filter(Boolean),
               chartPages: byPage.map((p, i) => p.classList.contains('bchart') ? i + 1 : 0).filter(Boolean), N,
               missing: [...used].filter(c => !shown.includes(c)), extra: shown.filter(c => !used.has(c)), dup: shown.length - new Set(shown).size,
               made: document.querySelector('#pbook .bcover .made').textContent,
               firstChords: shown.slice(0, 4) };""")
    print("chart:", chart["chartPages"], "blanks:", chart["blanksBefore"], "of", chart["N"])
    check("back cover = chord overview, without page number", chart["last"] and chart["lastNo"], chart)
    check("chord overview at the end, blank pages in front of it", all(b < min(chart["chartPages"]) for b in chart["blanksBefore"]), chart)
    check("every chord of the songs in the overview, once", not chart["missing"] and not chart["extra"] and not chart["dup"], chart)
    check("sorted by root note", chart["firstChords"][0] == "C", chart["firstChords"])
    check("cover: made with Dissonance", chart["made"] == "Erstellt mit Dissonance")
    # chord pages for guitar and ukulele: the last two pages, guitar left, ukulele on the back cover
    m.js("const s=document.querySelector('#pr-chartinst'); s.value='both'; s.onchange();")
    wait("document.querySelectorAll('#pbook .bchart').length >= 2")
    both = m.js("""
      const order = [...document.querySelectorAll('#pbook .bsheet')].flatMap(s => [...s.children]), N = order.length, byPage = new Array(N);
      for (let s = 0; s < N / 4; s++) [[N - 2 * s, 2 * s + 1], [2 * s + 2, N - 2 * s - 1]].forEach(([l, r], k) => { byPage[l - 1] = order[4 * s + 2 * k]; byPage[r - 1] = order[4 * s + 2 * k + 1]; });
      return byPage.slice(-2).map(p => p.classList.contains('bchart') && p.querySelector('.charth').textContent);""")
    check("chords for both: guitar, then ukulele on the last two pages", both == ["Griffe in diesem Liederbuch – Gitarre", "Griffe in diesem Liederbuch – Ukulele"], both)
    m.js("const s=document.querySelector('#pr-chartinst'); s.value='ukulele'; s.onchange();")
    wait("document.querySelectorAll('#pbook .bchart').length === 1")
    uke = m.js("return [document.querySelector('#pbook .bchart .charth').textContent, document.querySelectorAll('#pbook .bchart .dg').length]")
    check("chords for ukulele only", uke[0].endswith("– Ukulele") and uke[1] > 50, uke)
    m.js("const s=document.querySelector('#pr-chartinst'); s.value='auto'; s.onchange();")
    # own cover texts: per songbook, empty = default
    m.js("""const set = (id, v) => { const i = document.querySelector(id); i.value = v; i.onchange(); };
      set('#pr-ctitle', 'Sommerlager 2027'); set('#pr-csub', 'Lieder am Feuer'); set('#pr-cauthor', 'Gruppe Adler');""")
    wait("document.querySelector('#pbook .bcover h1').textContent === 'Sommerlager 2027'")
    cov = m.js("const c = document.querySelector('#pbook .bcover'); return [c.querySelector('.sub').textContent, c.querySelector('.by').textContent, document.title]")
    check("cover: own title, subtitle and author", cov == ["Lieder am Feuer", "von Gruppe Adler", "Sommerlager 2027"], cov)
    m.js("""const set = (id, v) => { const i = document.querySelector(id); i.value = v; i.onchange(); };
      set('#pr-ctitle', ''); set('#pr-csub', ''); set('#pr-cauthor', '');""")
    wait("document.querySelector('#pbook .bcover h1').textContent === 'Heft-Test'")
    check("cover: back to the default when emptied", m.js("return !document.querySelector('#pbook .bcover .sub') && !localStorage.getItem('lb.printCover').includes('Adler')"))
    sheets = info["sheets"]
    N = len(sheets) * 2
    print("pages:", len(sheets) * 2)
    check("page count multiple of 4", N % 4 == 0, N)
    # expected imposition; blank pages have no number -> compare by position via index map
    exp = []
    for s in range(N // 4):
        exp += [[N - 2 * s, 2 * s + 1], [2 * s + 2, N - 2 * s - 1]]
    got = [[p[0] for p in side] for side in sheets]
    check("imposition order", all(g == e or (g[0] in (None, e[0]) and g[1] in (None, e[1])) for g, e in zip(got, exp)), got)
    check("left/right per side", all(side[0][1] == "L" and side[1][1] == "R" for side in sheets[1:]) and sheets[0][1][1] == "R")
    check("no page overflows", not info["overflow"], info["overflow"])
    empty = m.js("return [...document.querySelectorAll('#pbook .bpage:not(.bblank):not(.bcover):not(.bchart)')].filter(p => !p.querySelector('.bbody').textContent.trim()).length")
    check("no empty song pages", empty == 0, empty)
    tmap = {t.split(". ", 1)[1]: p for t, p in info["titles"]}
    check("title and artist in one line", m.js("""return [...document.querySelectorAll('#pbook .ttl .sartist')].length > 0
      && ![...document.querySelectorAll('#pbook .ttl + .meta')].some(e => e.textContent === (e.previousElementSibling.querySelector('.sartist') || {}).textContent)"""))
    check("TOC page numbers match", all(tmap[t.split(" – ")[0]] == p for t, p in info["toc"]), (info["toc"], info["titles"]))
    starts = {t.split(". ", 1)[1]: p for t, p in info["titles"]}
    check("long songs start on a left (even) page", starts["Sehr lang"] % 2 == 0 and starts["Lang"] % 2 == 0, starts)
    check("split sections marked (Forts.)", info["forts"] > 0, info["forts"])
    check("@page A4 landscape active", "A4 landscape" in (info["pagestyle"] or ""))
    print("label:", info["label"])
    open(os.path.join(SHOTS, "booklet.png"), "wb").write(base64.b64decode(m.cmd("WebDriver:TakeScreenshot", {"full": False})["value"]))
    pdf = base64.b64decode(m.cmd("WebDriver:Print", {"background": True, "orientation": "landscape", "shrinkToFit": False,
        "page": {"width": 21.0, "height": 29.7}, "margin": {"top": 0, "bottom": 0, "left": 0, "right": 0}})["value"])
    open(os.path.join(SHOTS, "booklet%s.pdf" % os.environ.get("DIAG", "")), "wb").write(pdf)
    # optimise song order: one-page songs move up (at most 3 places) so that long songs need no blank page in front
    STATE = """
      const pages = [...document.querySelectorAll('#pbook .bsheet')].flatMap(s => [...s.children]), N = pages.length, byPage = new Array(N);
      for (let s = 0; s < N / 4; s++) [[N - 2 * s, 2 * s + 1], [2 * s + 2, N - 2 * s - 1]].forEach(([l, r], k) => { byPage[l - 1] = pages[4 * s + 2 * k]; byPage[r - 1] = pages[4 * s + 2 * k + 1]; });
      const songs = []; byPage.forEach((p, i) => p.querySelectorAll('.ttl').forEach(t => songs.push([[...t.childNodes].filter(n => n.className !== 'sartist').map(n => n.textContent).join('').trim(), i + 1])));
      const len = {}; songs.forEach(([t], k) => { const nx = songs[k + 1]; len[t] = (nx ? nx[1] : byPage.findIndex(p => p.classList.contains('bchart')) + 1 || N + 1) - songs[k][1]; });
      const lastSong = Math.max(...songs.map(([, p]) => p));
      return { songs, N, blanks: byPage.filter((p, i) => p.classList.contains('bblank') && i + 1 < lastSong).length,
               toc: [...document.querySelectorAll('#pbook .tocl')].map(r => [r.querySelector('.tn').textContent, r.querySelector('.tt').textContent, +r.querySelector('.tp').textContent]),
               hint: document.querySelector('#pbook > p.hint').textContent,
               overflow: [...document.querySelectorAll('#pbook .bbody')].filter(b => b.scrollHeight > b.clientHeight + 1).length };"""
    plain = m.js(STATE)
    m.js("const o=document.querySelector('#pr-opt'); o.checked=true; o.onchange();")
    opt = m.js(STATE)
    print("blanks:", plain["blanks"], "->", opt["blanks"], "|", opt["hint"])
    names = lambda st: [t.split(". ", 1)[1] for t, _ in st["songs"]]
    check("optimised: fewer blank pages between the songs, never more pages", opt["blanks"] < plain["blanks"] and opt["N"] <= plain["N"], (plain["blanks"], opt["blanks"], plain["N"], opt["N"]))
    check("optimised: same songs, numbered 1…n in the new order", sorted(names(opt)) == sorted(names(plain))
          and [t.split(". ")[0] for t, _ in opt["songs"]] == [str(k + 1) for k in range(len(opt["songs"]))], opt["songs"])
    check("optimised: songs move at most 3 places", all(abs(names(opt).index(t) - k) <= 3 for k, t in enumerate(names(plain))), (names(plain), names(opt)))
    check("optimised: long songs still start left", all(p % 2 == 0 for t, p in opt["songs"] if t.split(". ", 1)[1] in ("Sehr lang", "Lang")), opt["songs"])
    check("optimised: table of contents follows", all(f"{n}." == f"{t.split('. ')[0]}." and tt.split(" – ")[0] == t.split(". ", 1)[1] and tp == p
                                                     for (n, tt, tp), (t, p) in zip([(r[0][:-1], r[1], r[2]) for r in opt["toc"]], opt["songs"])), (opt["toc"], opt["songs"]))
    check("optimised: hint says what changed", "verschoben" in opt["hint"] and "zwischen den Liedern weniger" in opt["hint"]
          and (opt["N"] == plain["N"] or f"{plain['N'] - opt['N']} Seiten kürzer" in opt["hint"]), opt["hint"])
    m.js("const o=document.querySelector('#pr-opt'); o.checked=false; o.onchange();")
    # ASCII art on blank pages
    m.js("const a=document.querySelector('#pr-art'); a.checked=true; a.onchange();")
    art = m.js("""return { blanks: document.querySelectorAll('#pbook .bblank').length, art: document.querySelectorAll('#pbook .bblank .bart').length,
                           first: (document.querySelector('#pbook .bblank .bart') || {}).textContent || '',
                           overflow: [...document.querySelectorAll('#pbook .bart')].filter(a => a.offsetHeight > a.parentNode.clientHeight || a.scrollWidth > a.parentNode.clientWidth + 1).length,
                           wide: [...document.querySelectorAll('#pbook .bart')].every(a => a.offsetWidth > a.parentNode.clientWidth * 0.9) };""")
    lines = art["first"].split("\n")
    check("art on every blank page", art["blanks"] > 0 and art["art"] == art["blanks"], art)
    check("art: framed like ssh-keygen", lines[0].startswith("+") and lines[-1].startswith("+") and all(l.startswith("|") or l.endswith("|") for l in lines[1:-1])
          and len({len(l) for l in lines}) == 1, lines[:3])
    # the pattern's name runs down the frame at the outer edge (left pages: left, right pages: right), the spine side stays plain
    edges = m.js("""return [...document.querySelectorAll('#pbook .bblank')].map(p => { const l = p.querySelector('.bart').textContent.split('\\n').slice(1, -1);
      const left = p.classList.contains('left'), outer = l.map(s => left ? s[0] : s.at(-1)).join('').replace(/\\|/g, ''), inner = l.map(s => left ? s.at(-1) : s[0]).join('').replace(/\\|/g, '');
      return [p.querySelector('.bart').dataset.art, outer, inner]; });""")
    print("edges:", edges)
    names = {"bishop": "Drunken Bishop", "ripples": "Wellen", "contours": "Höhenlinien", "automaton": "Zellulärer Automat", "maze": "10 PRINT", "lissajous": "Lissajous-Figuren", "night": "Lagerfeuernacht"}
    halfs = m.js("""return [...document.querySelectorAll('#pbook .bart.half')].map(a => { const body = a.closest('.bbody'), box = body.firstChild;
      return [box.offsetHeight, body.clientHeight, box.getBoundingClientRect().bottom <= a.getBoundingClientRect().top, a.getBoundingClientRect().bottom <= body.getBoundingClientRect().bottom + 1]; });""")
    print("half art:", halfs)
    check("art: half a page on mostly empty song pages, below the song, inside the page",
          halfs and all(h <= b / 4 and below and inside for h, b, below, inside in halfs), halfs)
    big = m.js("""return [...document.querySelectorAll('#pbook .bpage:not(.bblank):not(.bcover):not(.bchart)')].filter(p => !p.querySelector('.bart.half'))
      .map(p => p.querySelector('.bbody')).filter(b => b.firstChild && b.firstChild.offsetHeight <= b.clientHeight / 4 && b.querySelector('.psong, .sheet')).length""")
    check("art: no mostly empty song page left without", big == 0, big)
    check("art: name of the pattern at the outer edge", all(o.startswith("[" + names[k]) and o.endswith("]") and not i for k, o, i in edges), edges)
    kinds = m.js("return [...document.querySelectorAll('#pbook .bart')].map(a => a.dataset.art)")
    check("art: patterns take turns (no repeat before all were used)", len(set(kinds)) == min(len(kinds), 7), kinds)
    # seeded by the song on the facing page: its title is in the frame
    facing = m.js("""
      const pages = [...document.querySelectorAll('#pbook .bsheet')].flatMap(s => [...s.children]), N = pages.length, byPage = new Array(N);
      for (let s = 0; s < N / 4; s++) [[N - 2 * s, 2 * s + 1], [2 * s + 2, N - 2 * s - 1]].forEach(([l, r], k) => { byPage[l - 1] = pages[4 * s + 2 * k]; byPage[r - 1] = pages[4 * s + 2 * k + 1]; });
      return byPage.map((p, i) => p.querySelector('.bart') ? [i + 1, p.querySelector('.bart').textContent.split('\\n')[0],
        [(byPage[(i + 1) % 2 ? i - 1 : i + 1] || p).querySelector('.ttl')].map(t => t ? [...t.childNodes].filter(n => n.className !== 'sartist').map(n => n.textContent).join('').trim() : '')[0]] : null).filter(Boolean);""")
    print("art pages:", [(n, t.strip("+-")[:30], tt) for n, t, tt in facing], kinds)
    check("art: the facing song's title in the frame", any(tt and tt.split(". ", 1)[1] in t for n, t, tt in facing), facing)
    check("art fills the page without overflowing", not art["overflow"] and art["wide"] and len(lines) > 30, (art["overflow"], art["wide"], len(lines)))
    b.shot(f"booklet-art-{W}")
    m.js("const a=document.querySelector('#pr-art'); a.onchange();")
    check("art: same picture when drawn again (preview = print)", m.js("return document.querySelector('#pbook .bblank .bart').textContent") == art["first"])
    pdf = base64.b64decode(m.cmd("WebDriver:Print", {"background": True, "orientation": "landscape", "shrinkToFit": False,
        "page": {"width": 21.0, "height": 29.7}, "margin": {"top": 0, "bottom": 0, "left": 0, "right": 0}})["value"])
    open(os.path.join(SHOTS, "booklet-art.pdf"), "wb").write(pdf)
    m.js("const a=document.querySelector('#pr-art'); a.checked=false; a.onchange();")
    m.js("const s=document.querySelector('#pr-flip'); s.value='long'; s.onchange();")
    check("long-edge: back sides rotated", m.js("return document.querySelectorAll('#pbook .bsheet.flip').length") == N // 4)
    m.js("const s=document.querySelector('#pr-flip'); s.value='short'; s.onchange(); const p=document.querySelector('#pr-page'); p.checked=false; p.onchange();")
    check("flowing mode (no new page per song) fits", m.js("return [...document.querySelectorAll('#pbook .bbody')].every(b => b.scrollHeight <= b.clientHeight + 1)"))
    print("flow pages:", m.js("return document.querySelectorAll('#pbook .bpage').length"))
    m.js("const p=document.querySelector('#pr-page'); p.checked=true; p.onchange(); const s=document.querySelector('#pr-format'); s.value='a4'; s.onchange();")
    check("back to A4: page style removed", m.js("return !document.querySelector('#pstyle') && document.querySelectorAll('#pbook .psong').length===9"))
    m.js("const s=document.querySelector('#pr-format'); s.value='heft'; s.onchange(); const c=document.querySelector('#pr-chart'); c.checked=false; c.onchange();")
    check("without the overview: no chord page", wait("document.querySelectorAll('#pbook .bsheet').length>0") and m.js("return document.querySelectorAll('#pbook .bchart').length") == 0)
    m.js("const c=document.querySelector('#pr-chart'); c.checked=true; c.onchange(); const s=document.querySelector('#pr-format'); s.value='a4'; s.onchange();")
finally:
    b.close()
finish()

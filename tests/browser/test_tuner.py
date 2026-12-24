"""Tuner: pitch detection on synthetic string sounds, and the dialog with a fake microphone (Firefox fake stream)."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from browser import BASE, W, Browser, check, finish  # noqa: E402

# Firefox runs no AudioContext on a machine without a sound output (servers, containers): it stays "suspended" and
# delivers silence. Then the analyser hears a 440 Hz tone instead of the microphone; everything else (getUserMedia with
# the fake stream, dialog, timer, pitch detection, reference tone, closing) stays the real thing.
AUDIO_RUNS = """const done = arguments[arguments.length - 1], c = new AudioContext();
  const end = r => { c.close().catch(() => {}); done(r); };
  c.resume().then(() => end(true), () => end(false)); setTimeout(() => end(false), 3000);"""
TONE_440 = """const s = document.createElement('script'); s.textContent = `
  window.AudioContext = class extends AudioContext {
    createAnalyser() {
      const an = super.createAnalyser(), sr = this.sampleRate, t0 = performance.now();
      an.getFloatTimeDomainData = b => { const t = (performance.now() - t0) / 1000;
        for (let i = 0; i < b.length; i++) b[i] = 0.5 * Math.sin(2 * Math.PI * 440 * (t + i / sr)); };
      return an;
    }
  };`; document.head.append(s);"""

b = Browser(prefs={"media.navigator.streams.fake": True, "media.navigator.permission.disabled": True,
                   "media.autoplay.default": 0, "media.autoplay.block-webaudio": False})
m, wait = b.m, b.wait
try:
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/"})
    wait("document.querySelectorAll('#songs a').length===2")
    # plucked-string-like signal: fundamental + harmonics, decaying, a little noise; at the rates the tuner uses
    errs = m.js("""
      const out = [];
      const sig = (f, sr, n, phase) => { const b = new Float32Array(n);
        for (let i = 0; i < n; i++) { const t = i / sr;
          b[i] = Math.exp(-t * 2) * (0.5 * Math.sin(2*Math.PI*f*t + phase) + 0.35 * Math.sin(4*Math.PI*f*t) + 0.2 * Math.sin(6*Math.PI*f*t + 1) + 0.1 * Math.sin(8*Math.PI*f*t))
                 + (Math.random() - 0.5) * 0.01; }
        return b; };
      for (const midi of [38, 40, 45, 50, 55, 59, 64, 55, 60, 64, 67, 69, 76])
        for (const det of [0, -23, 17])
          for (const [sr, n] of [[24000, 2048], [22050, 2048], [48000, 4096]]) {
            const f = 440 * Math.pow(2, (midi - 69) / 12 + det / 1200), hz = detectPitch(sig(f, sr, n, midi), sr);
            out.push([midi, det, sr, hz ? 1200 * Math.log2(hz / f) : null]);
          }
      return out;""")
    bad = [e for e in errs if e[3] is None or abs(e[3]) > 2]
    check(f"detects {len(errs)} string sounds within ±2 cents", not bad, bad[:5])
    check("silence -> no pitch", m.js("return detectPitch(new Float32Array(2048), 24000)") == 0)
    check("noise -> no pitch", m.js("const b=new Float32Array(2048); for(let i=0;i<b.length;i++) b[i]=Math.random()-.5; return detectPitch(b, 24000)") == 0)
    # dialog with the (fake) microphone
    real_audio = m.js_async(AUDIO_RUNS)
    if not real_audio:
        print("NOTE no sound output on this machine: a 440 Hz tone stands in for the microphone signal", flush=True)
        m.js(TONE_440)
    m.js("document.querySelector('#gear').click(); [...document.querySelectorAll('#acct-menu button')].find(b=>b.textContent.includes('Stimmgerät')).click()")
    check("tuner dialog opens", wait("document.querySelector('#dlg-tuner').open"))
    check("guitar: 6 strings E A D G B E (international chord names = default)", m.js("return [...document.querySelectorAll('#tu-strings .ib')].map(b=>b.firstChild.textContent).join(' ')") == "E A D G B E")
    check("tuning name follows the notation", "(E A D G B E)" in m.js("return document.querySelector('#tu-tuning').selectedOptions[0].textContent"))
    got = wait("document.querySelector('#dlg-tuner').dataset.mic==='on' && /Hz/.test(document.querySelector('#tu-info').textContent)", 10)
    check("fake microphone: a pitch is shown", got, m.js("return [document.querySelector('#tu-info').textContent, document.querySelector('#tu-msg').textContent, document.querySelector('#tu-note').textContent]"))
    if not real_audio:
        check("the 440 Hz tone reads as 440 Hz (±2 cents)", wait("Math.abs(parseFloat(document.querySelector('#tu-info').textContent) - 440) <= 0.5"),
              m.js("return document.querySelector('#tu-info').textContent"))
    m.js("const s=document.querySelector('#tu-tuning'); s.value='ukulele'; s.onchange({target:s})")
    check("ukulele: 4 strings G C E A", m.js("return [...document.querySelectorAll('#tu-strings .ib')].map(b=>b.firstChild.textContent).join(' ')") == "G C E A")
    m.js("document.querySelectorAll('#tu-strings .ib')[1].click()")
    check("tap locks a string", m.js("return document.querySelectorAll('#tu-strings .ib')[1].classList.contains('on') && document.querySelector('#tu-hint').textContent.includes('C')"))
    b.shot(f"tuner-{W}")
    m.js("document.querySelector('#tu-close').click()")
    check("closing stops the microphone", wait("!document.querySelector('#dlg-tuner').open && document.querySelector('#dlg-tuner').dataset.mic==='off'"))
    # strings heard an octave (or two) too high (loud harmonics, small mics) still count as their own string:
    # the G string's G4 must not show up as the high E, the ukulele's C5 not as the A (dialog closed = mic off)
    reads = m.js("""
      const out = {}, hz = m => 440 * Math.pow(2, (m - 69) / 12), sel = document.querySelector('#tu-tuning');
      const read = (t, m, lock) => { sel.value = t; sel.onchange({target: sel});
        if (lock !== undefined) document.querySelectorAll('#tu-strings .ib')[lock].click();
        for (let i = 0; i < 40; i++) showPitch(hz(m));
        return document.querySelector('#tu-note').firstChild.textContent + ' ' + document.querySelector('#tu-info').textContent.split(' · ')[1]; };
      out.g_octave = read('guitar', 67.1);          // G4 = 2nd harmonic of G3, 10 ct sharp
      out.g_two = read('guitar', 79);               // 4th harmonic
      out.lowe_octave = read('guitar', 52);         // E3 = 2nd harmonic of the low E (not the D string)
      out.d_octave = read('guitar', 62);            // D4 = 2nd harmonic of D3 (not the high E)
      out.g_flat = read('guitar', 53);              // G string 2 semitones flat: still G
      out.g = read('guitar', 54.8);
      out.uke_c = read('ukulele', 72);              // C5 = 2nd harmonic of C4 (not the A)
      out.locked = read('guitar', 67.05, 3);        // G string tapped, G4 heard
      out.chromatic = read('guitar', 86);           // D6: no string or harmonic near
      return out;""")
    want = {"g_octave": "G +10 ct", "g_two": "G 0 ct", "lowe_octave": "E 0 ct", "d_octave": "D 0 ct", "g_flat": "G -50 ct",
            "g": "G -20 ct", "uke_c": "C 0 ct", "locked": "G +5 ct", "chromatic": "D 0 ct"}
    check("octave harmonics map onto their own string", reads == want, {k: (reads.get(k), v) for k, v in want.items() if reads.get(k) != v})
    check("note in pixel letters, string buttons too", m.js("""return document.querySelector('#tu-note .tu-l .pi[data-pi="tu-D"]') !== null
      && [...document.querySelectorAll('#tu-strings .ib')].every(b => b.querySelector('.tu-l .pi'))"""))
    # trace: the G string plucked, tuned up from 40 ct flat past the note and back; out of tune the note glitches,
    # in tune it comes to rest
    m.js("""document.querySelector('#dlg-tuner').showModal(); const sel = document.querySelector('#tu-tuning');
      sel.value = 'guitar'; sel.onchange({target: sel});
      const path = [-40, -40, -38, -35, -30, -26, -22, -18, -14, -10, -6, -2, 3, 9, 14, 16, 15, 12, 8, 4, 1, 0, 0, 0, 0];
      let i = 0; window.__tu = setInterval(() => { const c = path[Math.min(i >> 2, path.length - 1)]; i++;
        showPitch(440 * Math.pow(2, (55 + c / 100 - 69) / 12)); traceDraw(); }, 50);""")
    time.sleep(1)
    check("out of tune: the note glitches", m.js("""const n = document.querySelector('#tu-note');
      return n.classList.contains('glitch') && [...n.querySelectorAll('.pi')].every(s => s.classList.contains('on'))
        && getComputedStyle(n.querySelector('.tu-l')).animationName === 'tu-jit'"""))
    time.sleep(4.6)
    check("in tune: the note is at rest", m.js("""const n = document.querySelector('#tu-note');
      return !n.classList.contains('glitch') && !n.querySelector('.pi.on') && getComputedStyle(n.querySelector('.tu-l')).animationName === 'none'"""))
    lit = m.js("""const c = document.querySelector('#tu-trace'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
      let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i] > 200) n++; return n""")
    check("the trace is drawn", lit > 200, lit)
    b.shot(f"tuner-trace-{W}")
    m.js("clearInterval(window.__tu); for (let i = 0; i < 14; i++) showPitch(0)")
    check("silence: the note is at rest", m.js("return !document.querySelector('#tu-note').classList.contains('glitch')"))
    m.js("document.querySelector('#dlg-tuner').close()")
    # from a song: the ⚙ menu opens the tuner for the song's instrument
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/song/Beispiel%20Chor%20-%20Abendlied.cho"})
    wait("document.querySelector('#sheet .c')")
    m.js("document.querySelector('#p-more').click(); document.querySelector('#p-diag').click()")  # diagrams on: the switch shows the instrument
    inst = m.js("return document.querySelector('#sheet .dinst .ib.on').textContent")
    m.js("document.querySelector('#p-diag').click()")  # back to off
    m.js("document.querySelector('#gear').click(); [...document.querySelectorAll('#acct-menu button')].find(b=>b.textContent.includes('Stimmgerät')).click()")
    n = 4 if inst == "Ukulele" else 6
    check("from the song: tuner for the song's instrument", wait("document.querySelector('#dlg-tuner').open")
          and m.js("return document.querySelectorAll('#tu-strings .ib').length") == n, (inst, n))
    y = m.js("return scrollY")
    m.js("document.dispatchEvent(new KeyboardEvent('keydown', {key: 'PageDown'}))")
    time.sleep(0.5)
    check("page keys do nothing while the tuner is open", m.js("return scrollY") == y)
    m.js("document.querySelector('#dlg-tuner').close()")
finally:
    b.close()
finish()

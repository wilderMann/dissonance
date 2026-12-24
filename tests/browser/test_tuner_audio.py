"""Tuner on real recordings (fixtures/audio, guitars with steel and with nylon strings): the right string, in tune where
it is, the high -> low -> in tune path while tuning (steel: with an overshoot), few gaps in the display, and a tone followed into
its decay."""
import base64, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from browser import BASE, FIXTURES, Browser, check, finish  # noqa: E402

AUDIO = os.path.join(FIXTURES, "audio")
STRINGS = {"e2": 40, "a2": 45, "d3": 50, "g3": 55, "b3": 59, "e4": 64}

b = Browser()
m, wait = b.m, b.wait
try:
    m.cmd("WebDriver:Navigate", {"url": BASE + "/#/"})
    wait("document.querySelectorAll('#songs a').length>0")

    def replay(name):
        data = base64.b64encode(open(os.path.join(AUDIO, name + ".flac"), "rb").read()).decode()
        return m.js("""const bytes = Uint8Array.from(atob(arguments[0]), c => c.charCodeAt(0));
          return new OfflineAudioContext(1, 1, 48000).decodeAudioData(bytes.buffer)
            .then(a => tunerReplay(a.getChannelData(0), a.sampleRate, 'guitar'));""", data)

    # readings of a recording: share of the blocks with a clearly audible tone (rms >= 0.004) that show one, and how many
    # there are below that level (the string fading away); in the page, as single samples
    # are slow to read through the test's sandbox
    m.js("""const s = document.createElement('script'); s.textContent = `function loudBlocks(x) { const out = [];
      for (let e = 4096; e <= x.length; e += 2400) { let q = 0; for (let i = e - 4096; i < e; i++) q += x[i] * x[i]; out.push(Math.sqrt(q / 4096) >= 0.004); }
      return out; }`; document.head.append(s);""")

    def coverage(name, r):
        data = base64.b64encode(open(os.path.join(AUDIO, name + ".flac"), "rb").read()).decode()
        loud = m.js("""const bytes = Uint8Array.from(atob(arguments[0]), c => c.charCodeAt(0));
          return new OfflineAudioContext(1, 1, 48000).decodeAudioData(bytes.buffer).then(a => loudBlocks(a.getChannelData(0)));""", data)
        shown = [x is not None for x, l in zip(r, loud) if l]
        return round(sum(shown) / len(shown), 3), sum(1 for x, l in zip(r, loud) if x and not l)

    def median(xs):
        xs = sorted(xs)
        return xs[len(xs) // 2] if xs else None

    faded = []
    for s, midi in STRINGS.items():
        # in tune: (almost) every reading names this string, the median is within ±6 cents
        r = [x for x in replay(s + "-in-tune") if x]
        right = sum(1 for x in r if x[1] == midi)
        med = median([x[2] for x in r if x[1] == midi])
        check(f"{s} in tune: string recognised, about 0 cents", len(r) >= 5 and right >= 0.97 * len(r) and abs(med) <= 6,
              (len(r), right, med))
        # tuning: too high, then too low, then (after the overshoot) in tune at the end
        r = [x for x in replay(s + "-high-low-tune") if x]
        right = sum(1 for x in r if x[1] == midi)
        mine = [x for x in r if x[1] == midi]
        hi = next((i for i, x in enumerate(mine) if x[2] > 15), None)
        lo = next((i for i, x in enumerate(mine) if hi is not None and i > hi and x[2] < -15), None)
        over = next((i for i, x in enumerate(mine) if lo is not None and i > lo and x[2] > 5), None)
        # the last 2 s: about 0 cents, mostly shown as in tune (a fresh pluck reads sharp for a moment on steel strings)
        end = [x for x in mine if x[0] > mine[-1][0] - 2] if mine else []
        ok_share = sum(1 for x in end if x[3]) / len(end) if end else 0
        check(f"{s} tuning: string recognised, high -> low -> overshoot -> in tune",
              right >= 0.95 * len(r) and None not in (hi, lo, over) and abs(median([x[2] for x in end])) <= 6 and ok_share >= 0.5,
              (len(r), right, hi, lo, over, median([x[2] for x in end]), round(ok_share, 2)))

        # nylon strings (classical guitar): first too high, then too low, then in tune – no overshoot needed
        name = s + "-nylon-high-low-tune"
        every = replay(name)
        r = [x for x in every if x]
        right = sum(1 for x in r if x[1] == midi)
        mine = [x for x in r if x[1] == midi]
        hi = next((i for i, x in enumerate(mine) if x[2] > 8), None)
        lo = next((i for i, x in enumerate(mine) if hi is not None and i > hi and x[2] < -8), None)
        end = [x for x in mine if x[0] > mine[-1][0] - 2] if mine else []
        ok_share = sum(1 for x in end if x[3]) / len(end) if end else 0
        check(f"{s} nylon tuning: string recognised, high -> low -> in tune",
              right == len(r) and None not in (hi, lo) and abs(median([x[2] for x in end])) <= 6 and ok_share >= 0.8,
              (len(r), right, hi, lo, median([x[2] for x in end]), round(ok_share, 2)))
        cov = [coverage(n, x) for n, x in ((name, every), (s + "-high-low-tune", replay(s + "-high-low-tune")))]
        check(f"{s}: few gaps while the string sounds (nylon, steel)", min(c[0] for c in cov) >= 0.82, cov)
        faded += [c[1] for c in cov]

    check("fading tones are followed further down (15 s in all recordings together)", sum(faded) * 0.05 >= 15, faded)

    # kalimba (no tuning for it): the pitch detection alone, as tick() runs it, on the notes C4–F5 – every reading is the
    # right note (no octave errors). G5–E6 are not checked: hardly any readings (see fixtures/audio/README.md).
    data = base64.b64encode(open(os.path.join(AUDIO, "kalimba-c4-e6.flac"), "rb").read()).decode()
    onsets = [2.6, 4.3, 6.0, 7.6, 9.25, 10.9, 12.6, 14.15, 15.85, 17.45, 19.25, 20.9]
    notes = [60, 62, 64, 65, 67, 69, 71, 72, 74, 76, 77]  # C4 … F5
    reads = m.js("""const bytes = Uint8Array.from(atob(arguments[0]), c => c.charCodeAt(0)), on = arguments[1];
      return new OfflineAudioContext(1, 1, 48000).decodeAudioData(bytes.buffer).then(a => {
        const x = a.getChannelData(0), sr = a.sampleRate, out = [];
        for (let k = 0; k + 1 < on.length; k++) {
          const r = []; let hist = [];
          for (let end = Math.round(on[k] * sr) + 4096; end < on[k + 1] * sr; end += sr / 20) {
            const raw = x.subarray(end - 4096, end), buf = new Float32Array(2048);
            for (let i = 0; i < 2048; i++) buf[i] = (raw[2 * i] + raw[2 * i + 1]) / 2;
            const hz = detectPitch(buf, sr / 2);
            if (hz) { hist.push(hz); if (hist.length > 5) hist.shift(); } else hist = [];
            if (hist.length >= 3) r.push(69 + 12 * Math.log2([...hist].sort((p, q) => p - q)[hist.length >> 1] / 440));
          }
          out.push(r);
        }
        return out; });""", data, onsets)
    bad = {}
    for want, r in zip(notes, reads):
        wrong = [round(x, 1) for x in r if abs(x - want) >= 0.5]
        if len(r) < 5 or wrong:
            bad[want] = (len(r), wrong[:3])
    check("kalimba C4–F5: every reading is the right note", not bad, bad)
finally:
    b.close()
finish()

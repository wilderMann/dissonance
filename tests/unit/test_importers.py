"""Importers: Ultimate Guitar and Ukulele-Tabs.com pages, chords-over-lyrics text, chords, links."""
import io
import json
import os
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
import zipfile

from helpers import ROOT, AppServer, FakeKeycloak, example  # noqa: F401  (also puts the app on sys.path)
import importers  # noqa: E402
from importers import ultimate_guitar  # noqa: E402,F401


class Examples(unittest.TestCase):
    def test_soldat(self):
        s, t = importers.convert_page(example("SOLDAT"))
        self.assertEqual(importers.filename(s["title"], s["artist"]), "ok.danke.tschüss - Soldat.cho")
        self.assertIn("{title: Soldat}\n{artist: ok.danke.tschüss}\n", t)
        self.assertIn("{comment: * = One strum}", t)
        self.assertIn("Ich [Em]weiß nicht was der Staat die [D]erzählt hat.", t)
        self.assertIn("{start_of_chorus: Chorus}\nSold[Em]at, leg die [B]Waffen nieder", t)
        self.assertIn("Glaubst du [C]blutgetränktest Land, [*N.C.]dass du eingenommen hast", t)
        # strum marker stays glued to its chord, words are not split
        self.assertIn("Sold[Em][**]at, leg die W[B][**]affen nieder", t)
        self.assertNotIn("[ch]", t)
        self.assertNotIn("[tab]", t)
        self.assertEqual(t.count("{start_of_"), t.count("{end_of_"))

    def test_liegen(self):
        s, t = importers.convert_page(example("LIEGEN"))
        self.assertIn("{start_of_verse: Intro}\n[C#m] [E] [B] [F#]\n{end_of_verse}", t)
        self.assertIn("([Am]  [C]  [G]  [D]  - Capo 4)", t)
        self.assertIn("Ich hör den [B]Vögeln zu, die sagen, schön, dass Du\nUns [F#]zuhörst", t)
        self.assertIn("[*n.C.]Nutze den Tag", t)
        self.assertIn("[E] [B] [F#] [C#m] [*(only once, than stop)]", t)
        self.assertIn("         (Aufstehen, rausgehen)", t)  # backing vocals kept as lyrics
        self.assertIn("{start_of_bridge: Bridge}", t)

    def test_transpose_capo(self):
        _, t = importers.convert_page(example("LIEGEN"), steps=-4)
        self.assertIn("{start_of_verse: Intro}\n[Am] [C] [G] [D]", t)
        _, t = importers.convert_page(example("SOLDAT"), steps=3)  # Em -> Gm = flat key
        self.assertIn("Ich [Gm]weiß nicht was der Staat die [F]erzählt hat.", t)
        _, t = importers.convert_page(example("SOLDAT"), steps=2)  # Em -> F#m = sharp key
        self.assertIn("Aber [A]das ist auch [C#]egal.", t)
        _, t = importers.convert_page(example("SOLDAT"), steps=1, flats=True)
        self.assertIn("Ich [Fm]weiß nicht was der Staat die [Eb]erzählt hat.", t)


class UkuleleTabs(unittest.TestCase):
    def test_bubbly(self):
        s, t = importers.convert_page(example("Bubbly"))
        self.assertEqual(importers.filename(s["title"], s["artist"]), "Colbie Caillat - Bubbly.cho")
        self.assertTrue(t.startswith("{title: Bubbly}\n{artist: Colbie Caillat}\n{key: A}\n{x_instrument: ukulele}\n"
                                     "# Source: https://www.ukulele-tabs.com/uke-songs/colbie-caillat/bubbly-uke-tab-1455.html\n"))
        s, t = importers.convert_page(example("Bubbly"), lang="de")
        self.assertIn("# Quelle: https://www.ukulele-tabs.com/", t)
        self.assertIn("[A]I've been awake for a [Amaj7]while now\n[D]you've got me feelin like a [A]child now\n", t)
        self.assertNotIn("<", t)

    def test_death_of_a_bachelor(self):
        s, t = importers.convert_page(example("Bachelor"))
        self.assertEqual((s["title"], s["artist"], s["instrument"]), ("Death Of A Bachelor", "Panic! At The Disco", "ukulele"))
        self.assertIn("{comment: Hey guys! This is my first tab, so I might mess up.}", t)
        self.assertIn("I'm walking the [F]long road[Fm], watching the [C]sky fall", t)  # &#039; unescaped
        self.assertIn("Interlude: [Am] [C] [Dm] [G]", t)

    def test_album_page(self):
        with self.assertRaises(importers.AlbumPage) as cm:
            importers.convert_page(example("Bellyache"))
        self.assertEqual(cm.exception.url, "https://www.ukulele-tabs.com/uke-songs/billie-eilish/bellyache-uke-tab-78428.html")

    def test_unknown_page(self):
        with self.assertRaises(ValueError):
            importers.convert_page("<html><body>nix</body></html>")


class Chords(unittest.TestCase):
    def test_transpose(self):
        self.assertEqual(importers.transpose_chord("Em", 2, False), "F#m")
        self.assertEqual(importers.transpose_chord("C#m7b5/G#", 1, False), "Dm7b5/A")
        self.assertEqual(importers.transpose_chord("Bb", 2, False), "C")
        self.assertEqual(importers.transpose_chord("A", 1, True), "Bb")
        self.assertEqual(importers.transpose_chord("Hm", 1, False), "Cm")

    def test_is_chord(self):
        for c in ["C", "Am7", "F#m", "Bbmaj7", "Dsus4", "Cadd9", "G/B", "E7(#9)", "Asus2", "C#m"]:
            self.assertTrue(importers.is_chord(c), c)
        for w in ["Dad", "Bad", "Cab", "Ebbe", "Gold", "And", "Am Ende"]:
            self.assertFalse(importers.is_chord(w), w)


class PlainText(unittest.TestCase):
    def test_plain_without_sections(self):
        t = importers.convert("Am         G\nHier steht der Text\nNoch eine Zeile\n")
        self.assertEqual(t, "[Am]Hier steht [G]der Text\nNoch eine Zeile\n")

    def test_plain_sections_and_tab(self):
        src = "[Intro]\ne|---0---|\nB|---1---|\n\n[Chorus]\nC   G\nLa la la\n"
        t = importers.convert(src, "T", "A")
        self.assertIn("{start_of_verse: Intro}\n{start_of_tab}\ne|---0---|\nB|---1---|\n{end_of_tab}\n{end_of_verse}", t)
        self.assertIn("{start_of_chorus: Chorus}\n[C]La l[G]a la\n{end_of_chorus}", t)

    def test_chordpro_passthrough(self):
        self.assertEqual(importers.convert("[Am]Hallo [G]Welt"), "[Am]Hallo [G]Welt\n")
        self.assertEqual(importers.convert("[C]Hi", steps=2), "[D]Hi\n")

    def test_lyric_brackets(self):
        self.assertEqual(importers.convert("Text [laut]"), "Text (laut)\n")

    def test_lyric_shorter_than_chords(self):
        self.assertEqual(importers.convert("C     G     Am\nOh no\n"), "[C]Oh no [G]      [Am]\n")


class Instrument(unittest.TestCase):
    def test_detect(self):
        self.assertEqual(ultimate_guitar.instrument_of("Ukulele Chords", "", ""), "ukulele")
        self.assertEqual(ultimate_guitar.instrument_of("Chords", "https://tabs.ultimate-guitar.com/tab/x/y-ukulele-123", ""), "ukulele")
        self.assertEqual(ultimate_guitar.instrument_of("Chords", "", "G C E A"), "ukulele")
        self.assertEqual(ultimate_guitar.instrument_of("Chords", "https://tabs.ultimate-guitar.com/tab/x/y-chords-1", "E A D G B E"), "guitar")
        self.assertEqual(ultimate_guitar.instrument_of("Bass Tabs", "", ""), "")

    def test_marked_in_output(self):
        s, t = importers.convert_page(example("SOLDAT"))
        self.assertEqual(s["instrument"], "guitar")
        self.assertIn("{x_instrument: guitar}", t)
        s, t = importers.convert_page(example("SOLDAT"), instrument="ukulele")
        self.assertIn("{x_instrument: ukulele}", t)
        self.assertNotIn("x_instrument", importers.convert("[C]x", "T"))


class Urls(unittest.TestCase):
    def test_check_url(self):
        importers.check_url("https://tabs.ultimate-guitar.com/tab/4211443")
        importers.check_url("https://www.ukulele-tabs.com/uke-songs/colbie-caillat/bubbly-uke-tab-1455.html")
        for bad in ["http://tabs.ultimate-guitar.com/tab/1", "https://ultimate-guitar.com.evil.net/x",
                    "https://evil.net/?u=ultimate-guitar.com", "file:///etc/passwd", "https://10.0.0.1/"]:
            with self.assertRaises(ValueError, msg=bad):
                importers.check_url(bad)


if __name__ == "__main__":
    unittest.main()

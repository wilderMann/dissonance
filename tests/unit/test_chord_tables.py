"""Chord tables: tools/update_chord_tables.py without network, and the committed web/chords.json."""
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


class ChordProChords(unittest.TestCase):
    """tools/update_chord_tables.py (ChordPro's chord tables -> chords.json) without network, and the committed file."""

    def setUp(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("cpc", os.path.join(ROOT, "tools", "update_chord_tables.py"))
        self.cpc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.cpc)

    def test_relaxed_json(self):
        cfg = self.cpc.rjson("""// ChordPro Configuration.
config {
  type : instrument   # comment
  title : "Ukulele with Fingering"
}
tuning : [ G4 C4 E4 A4 ]
chords : [
  { name : "A"  base : 1  frets : [ 2 1 0 0 ]  fingers : [ 2 1 0 0 ] }
  { name : Bb7  base : 1  frets : [ 1 2 1 1 ] fingers : [ 1 2 1 1 ] }
  { name : A#7  copy : Bb7 }
  { name : Cx   frets : [ x 0 0 3 ] }
]
pdf.diagrams.vcells : 5
""")
        self.assertEqual(cfg["config"]["title"], "Ukulele with Fingering")
        self.assertEqual(cfg["pdf"], {"diagrams": {"vcells": 5}})
        out = self.cpc.convert([cfg], "ukulele")
        self.assertEqual(out["A"], [1, [2, 1, 0, 0], [2, 1, 0, 0]])
        self.assertEqual(out["A#7"], "Bb7")
        self.assertEqual(out["Cx"], [1, [-1, 0, 0, 3]])
        with self.assertRaises(ValueError):
            self.cpc.convert([{"tuning": ["D4", "G4", "B4", "E5"], "chords": []}], "ukulele")

    def test_aliases_resolve(self):
        out = self.cpc.convert([{"chords": [{"name": "X", "copy": "Y"}, {"name": "Y", "copy": "Z"},
                                            {"name": "Z", "base": 1, "frets": [0, 0, 0, 3]},
                                            {"name": "L1", "copy": "L2"}, {"name": "L2", "copy": "L1"}, {"name": "B", "copy": "nope"}]}], "ukulele")
        self.assertEqual((out["X"], out["Y"]), ("Z", "Z"))
        self.assertNotIn("L1", out)
        self.assertNotIn("B", out)

    def test_committed_chords_json(self):
        with open(os.path.join(ROOT, "web", "chords.json"), encoding="utf-8") as f:
            d = json.load(f)
        self.assertEqual(d["source"]["license"], "Artistic-2.0")
        for inst, n in (("guitar", 6), ("ukulele", 4)):
            shapes = {k: v for k, v in d[inst].items() if isinstance(v, list)}
            self.assertGreater(len(shapes), 150, inst)
            for k, v in d[inst].items():
                if isinstance(v, str):
                    self.assertIsInstance(d[inst][v], list, (inst, k))
                else:
                    self.assertEqual(len(v[1]), n, (inst, k))
        self.assertEqual(d["guitar"]["C"][1], [-1, 3, 2, 0, 1, 0])
        self.assertEqual(d["ukulele"]["C"][1], [0, 0, 0, 3])


if __name__ == "__main__":
    unittest.main()

"""Languages: picking English or German, server messages, every German text translated."""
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


class Languages(unittest.TestCase):
    def test_pick(self):
        import i18n
        self.assertEqual(i18n.pick(), "en")
        self.assertEqual(i18n.pick(accept="de-AT,de;q=0.9,en;q=0.8"), "de")
        self.assertEqual(i18n.pick(accept="fr-FR,fr;q=0.9"), "en")
        self.assertEqual(i18n.pick(accept="fr,de;q=0.5"), "de")
        self.assertEqual(i18n.pick("en", "de", "de"), "en")          # the app's choice wins
        self.assertEqual(i18n.pick(None, "de", "en-US"), "de")       # then the cookie

    def test_messages(self):
        import i18n
        self.assertEqual(i18n.tr("en", "„{name}“ gibt es schon.", name="x.cho"), "“x.cho” already exists.")
        self.assertEqual(i18n.tr("de", "„{name}“ gibt es schon.", name="x.cho"), "„x.cho“ gibt es schon.")
        self.assertEqual(i18n.tr("en", "Bitte einen Titel angeben: {{title: …}}"), "Please add a title: {title: …}")
        e = importers.ConvertError("Dieser Tab ({kind}) enthält keinen Text – Pro-/Official-Tabs werden nicht unterstützt.", kind="Pro")
        self.assertIn("This tab (Pro)", e.localized("en"))
        self.assertIn("Dieser Tab (Pro)", str(e))
        # every German text in the code has an English translation
        import re
        import glob
        for f in ["app.py", "auth.py"] + sorted(glob.glob(os.path.join(ROOT, "importers", "*.py"))):
            src = open(os.path.join(ROOT, f), encoding="utf-8").read()
            for m in re.finditer(r'(?:HttpError\(\d+, |ConvertError\(|AuthError\(|Message\()"([^"]+)"', src):
                self.assertIn(m.group(1), i18n.EN, f"{f}: {m.group(1)}")

    def test_converter_labels(self):
        t = importers.convert("C\nla", "T", tuning="D A D G B E", url="https://x", lang="de")
        self.assertIn("{comment: Stimmung: D A D G B E}", t)
        self.assertIn("# Quelle: https://x", importers.convert("C\nla", "T", url="https://x", lang="de"))
        self.assertIn("{comment: Tuning: D A D G B E}", importers.convert("C\nla", "T", tuning="D A D G B E"))


if __name__ == "__main__":
    unittest.main()

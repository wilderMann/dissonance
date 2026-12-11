"""Song importers: pages of chord sites and plain text -> ChordPro (no dependencies, Python >= 3.11).

Every supported site is a module with NAME, HOSTS, recognizes(page_html) and extract(page_html) -> the song's details
and text (see ultimate_guitar.py). To support another site: write such a module, add it to SITES and add a test
(tests/unit/test_importers.py) – links are only fetched from the HOSTS of the sites listed here.
"""
import re
import urllib.parse
import urllib.request

from . import ukulele_tabs, ultimate_guitar
from .base import INSTRUMENTS, ConvertError
from .text import CHORD_RE, SECTION_RE, convert, filename, is_chord, parse_line, transpose_chord
from .ukulele_tabs import AlbumPage

SITES = (ultimate_guitar, ukulele_tabs)

__all__ = ["SITES", "INSTRUMENTS", "ConvertError", "AlbumPage", "CHORD_RE", "SECTION_RE", "convert", "convert_page",
           "extract_page", "fetch_page", "check_url", "filename", "is_chord", "parse_line", "transpose_chord"]


def extract_page(page_html):
    """The song on a saved or fetched page of one of the SITES."""
    for site in SITES:
        if site.recognizes(page_html):
            return site.extract(page_html)
    raise ConvertError("Keine Songdaten gefunden – unterstützt werden Seiten von Ultimate Guitar (js-store) und Ukulele-Tabs.com.")


def convert_page(page_html, instrument="", **opts):
    """instrument: "" = as detected from the page, else guitar/ukulele."""
    s = extract_page(page_html)
    s["instrument"] = instrument or s["instrument"]
    text = convert(s["content"], s["title"], s["artist"], s["key"], s["capo"], s["tuning"], s["url"],
                   instrument=s["instrument"], **opts)
    return s, text


# ---------------------------------------------------------------- fetching links (only from the SITES)

ALLOWED_HOST = re.compile(r"^([a-z0-9-]+\.)?(%s)$" % "|".join(re.escape(h) for s in SITES for h in s.HOSTS))
UA = "Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0"


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def check_url(url):
    u = urllib.parse.urlsplit(url.strip())
    if u.scheme != "https" or not ALLOWED_HOST.match((u.hostname or "").lower()):
        raise ConvertError("Nur https-Links von ultimate-guitar.com und ukulele-tabs.com werden geladen.")
    return u.geturl()


def fetch_page(url, timeout=15, limit=5 * 1024 * 1024):
    url = check_url(url)
    opener = urllib.request.build_opener(_SafeRedirect)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "de,en;q=0.8"})
    with opener.open(req, timeout=timeout) as r:
        body = r.read(limit + 1)
    if len(body) > limit:
        raise ConvertError("Seite zu groß.")
    return body.decode("utf-8", "replace")

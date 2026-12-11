"""Ultimate Guitar (ultimate-guitar.com): tab pages carry the song as JSON in a `js-store` element; the text uses
UG's own markup ([ch]..[/ch], [tab]..[/tab]), which text.convert understands."""
import html
import json
import re

from .base import ConvertError

NAME = "Ultimate Guitar"
HOSTS = ("ultimate-guitar.com",)


def recognizes(page_html):
    return "js-store" in page_html


def extract(page_html):
    m = re.search(r'class="js-store"\s+data-content="([^"]*)"', page_html)
    if not m:
        raise ConvertError("Keine Ultimate-Guitar-Songdaten in der Seite gefunden (js-store fehlt).")
    data = json.loads(html.unescape(m.group(1)))
    page = data.get("store", {}).get("page", {}).get("data", {})
    tv = page.get("tab_view") or {}
    tab = page.get("tab") or {}
    content = (tv.get("wiki_tab") or {}).get("content")
    if not content:
        kind = tab.get("type") or "?"
        raise ConvertError("Dieser Tab ({kind}) enthält keinen Text – Pro-/Official-Tabs werden nicht unterstützt.", kind=kind)
    meta = tv.get("meta") or {}
    tuning = meta.get("tuning") or {}
    return {
        "title": tab.get("song_name") or "",
        "artist": tab.get("artist_name") or "",
        "key": tab.get("tonality_name") or meta.get("tonality") or "",
        "capo": meta.get("capo") or 0,
        "tuning": tuning.get("value") if tuning.get("name") not in (None, "", "Standard") else "",
        "type": tab.get("type") or "",
        "instrument": instrument_of(tab.get("type") or "", tab.get("tab_url") or "", tuning.get("value") or ""),
        "url": tab.get("tab_url") or "",
        "content": content,
    }


def instrument_of(kind, url, tuning):
    """UG marks ukulele sheets as type "Ukulele Chords" and in the URL (…-ukulele-123); guitar otherwise, bass unmarked."""
    if "ukulele" in kind.lower() or "-ukulele-" in url.lower() or re.sub(r"\s+", "", tuning.upper()) in ("GCEA", "ADF#B", "DGBE"):
        return "ukulele"
    if "bass" in kind.lower():
        return ""
    return "guitar"

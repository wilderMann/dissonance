"""Ukulele-Tabs.com: song pages have the song in a <pre> with the chords as links; album pages only link to it."""
import html
import re

from .base import ConvertError

NAME = "Ukulele-Tabs.com"
HOSTS = ("ukulele-tabs.com",)


def recognizes(page_html):
    return bool(re.search(r'content="Ukulele-Tabs\.com"|ukulele-tabs\.com/', page_html, re.I))


class AlbumPage(ConvertError):
    """ukulele-tabs.com album page: no song on it, only a link to the song page (url, may be empty)."""
    def __init__(self, url=""):
        if url:
            super().__init__("Das ist eine Album-Seite von Ukulele-Tabs.com, kein Lied. Das Lied ist hier: {url}", url=url)
        else:
            super().__init__("Das ist eine Album-Seite von Ukulele-Tabs.com, kein Lied.")
        self.url = url


BASE = "https://www.ukulele-tabs.com"


def _meta(page_html, prop):
    m = re.search(r'<meta\s+(?:property|name)="%s"\s+content="([^"]*)"' % re.escape(prop), page_html)
    return html.unescape(m.group(1)).strip() if m else ""


def extract(page_html):
    """Song page of ukulele-tabs.com: lyrics + chords in a <pre>, chords are <a class="… chord">Am</a> with a hidden
    diagram image inside; artist/song in the page's ad script, key in itemprop="musicalKey"."""
    url = _meta(page_html, "og:url")
    pre = re.search(r"<pre[^>]*>(.*?)</pre>", page_html, re.S)
    if not pre:
        # album page: link to the tab of the same song, if there is one
        title = _meta(page_html, "og:title")
        song = re.split(r"\s+by\s+", title)[0]
        slug = re.sub(r"[^a-z0-9]+", "-", song.lower()).strip("-")
        links = re.findall(r'href="(/uke-songs/[^"/]+/[^"]*-uke-tab-\d+\.html)"', page_html)
        link = next((l for l in links if slug and l.rsplit("/", 1)[1].startswith(slug + "-uke-tab-")), "")
        raise AlbumPage(BASE + link if link else "")
    body = re.sub(r"<span>\s*<img[^>]*>\s*</span>", "", pre.group(1))
    body = re.sub(r'<a\b[^>]*class="[^"]*\bchord\b[^"]*"[^>]*>(.*?)</a>', r"[ch]\1[/ch]", body, flags=re.S)
    body = re.sub(r"<br\s*/?>", "\n", body)
    body = html.unescape(re.sub(r"<[^>]+>", "", body)).replace("\r", "").replace("\xa0", " ")
    m = re.search(r"artist:\s*'((?:[^'\\]|\\.)*)',\s*song:\s*'((?:[^'\\]|\\.)*)'", page_html)
    if m:
        artist, title = (html.unescape(x.replace("\\'", "'")) for x in m.groups())
    else:  # "Bubbly Uke tab by Colbie Caillat"
        title, _, artist = _meta(page_html, "og:title").partition(" by ")
        title = re.sub(r"\s+Uke tab$", "", title, flags=re.I)
    key = re.search(r'itemprop="musicalKey"\s+content="\s*([^"]*?)\s*"', page_html)
    return {"title": title.strip(), "artist": artist.strip(), "key": key.group(1) if key else "", "capo": 0,
            "tuning": "", "type": "Ukulele", "instrument": "ukulele", "url": url, "content": body.strip("\n") + "\n"}

# Changelog

All notable changes. Versions follow [semantic versioning](https://semver.org/): a new major version means you may
have to change something in your setup (see the notes of that release).

## [Unreleased]

- Colour schemes: admins choose the colours of the whole app in the Server settings – Amber (as before), Embers,
  Forest, Night sky, Lagoon or Parchment, each in a light and a dark variant made for reading at night and by the
  campfire. Everybody, guests included, gets the chosen scheme; the default stays Amber.
- Printing a song: the ⋯ menu with "Print" was printed over the song (it closed only after the print dialog). It now
  closes first, and menus and overlays never go on paper, also with Ctrl+P while one is open.

## [1.1.0] – 2026-12-09

- Introductions: on the first visit of a page, signed-in users (and the single user without login) get a short,
  skippable tour of it – song list, songbook, import, play mode and editor, with how visibility and collaboration of
  songs and songbooks work together. Shown once per user (stored on the server), back via *Settings → Show all
  introductions again*; *Settings → Show introductions* switches them off and on.
- Songbook ⋯ menu: on narrow screens it no longer opens past the left edge.
- Start-up: after a restart the server reads all songs once before answering the API; meanwhile the app shows
  "Still tuning the instruments …" and then loads by itself. Before, the first song list after a restart could take
  longer than the app waited (on a NAS with a cold disk) and stayed empty until you switched pages.
- Addresses in English and with a number plus a readable name, without `.cho`: `#/song/42-artist-title`,
  `#/songbook/4-name`, `#/edit/…`, `#/share/<token>`, `#/settings`, … A link keeps working when a song is renamed,
  songs with the same title cannot be mixed up. Old links (`#/lied/…`, `#/buch/4`, `#/teilen/…`, bookmarks, share
  links already sent) are forwarded to the new address.
- API: songs can be fetched by id (`/api/songs/42`, also through share links); `/api/books/<id>/contents` and
  `/api/books/<id>/songs` replace `/inhalt` and `/lied`, which keep working.

## [1.0.0] – 2026-11-08

First public release.

- Songs as plain ChordPro files: chords above the lyrics, sections, grids, comments, chord diagrams for guitar and
  ukulele, transposition, German or international chord names.
- Play mode with auto-scroll (tempo saved per song and device type), keeps the screen awake, page-turner keys, tuner.
- Editor with live preview, insert buttons and version history; deleted songs can be restored.
- Import from Ultimate Guitar and Ukulele-Tabs.com links or saved pages, ChordPro files and "chords over lyrics" text.
- Songbooks: order, play in sequence, random song, print on A4 or as a folded A5 booklet, export as ChordPro or ZIP.
- Optional login via OpenID Connect: guests, users and admins, private songs and songbooks, share links, campfire
  mode, collaboration, own versions of songs, bulk edit with owner change, user pages with an activity record.
- Single-user mode without login.
- Installable as an app (PWA), offline use, English and German interface, light and dark theme.
- Docker image for amd64 and arm64 (`ghcr.io/wildermann/dissonance`); `REQUIRE_DB` protects against an unmounted
  songs folder.

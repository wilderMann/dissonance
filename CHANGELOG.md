# Changelog

All notable changes. Versions follow [semantic versioning](https://semver.org/): a new major version means you may
have to change something in your setup (see the notes of that release).

## [Unreleased]

- *Chords once*: hides chords that repeat – the first verse, the first chorus and bridges keep theirs. Per song (⋯ in play
  mode) or for a whole songbook (its ⋯ menu, print view), saved in your account. Sections with other chords than the
  first of their kind are recognised: you are warned and choose whether they keep their chords. Chord types A, B, C … can
  be set in the editor and are stored in the song as `{x_chords: A}`, which other ChordPro programs ignore.
- Tuner, improved with recordings of a classical guitar (nylon strings): it follows a string much further into its decay,
  shows a re-plucked string sooner, and the needle keeps up while you turn the peg but stays quiet otherwise. Harmonics
  and other strings ringing along are hardly ever taken for another string any more. Fixed: the reading was still smoothed
  across plucks.
- Fixed: *Save offline* asked the server for every song separately. With a few hundred songs that looked like a crawler to
  intrusion detection (CrowdSec), which then blocked the user's whole address. It is one request now, and much faster;
  the button shows a turning ring while it works.
- Songbooks have a search field: it shows the songs of the songbook whose title or artist matches, with their number in
  the book.
- Printing: title and artist share one line (single songs, songbooks, A5 booklet). A single song no longer shows its
  owner and songbook on paper.
- *Settings → Install as an app*, at the very top: opens the browser's install dialog, or shows the steps for the device
  where the browser doesn't let a website do that (Safari, Firefox).
- Chord diagrams: their settings are now right above the diagrams – *Guitar | Ukulele* and, on wider screens, *Move to
  side →* / *Move above ↑* – instead of in the play bar's ⋯, where *Diagrams* now only switches them on and off (they
  come back where you put them last). None of these buttons is printed.
- Other fingerings: in play mode, tap a chord diagram to see the chord's fingerings up the neck (open position,
  barre shapes, closed shapes – one per position). Tapping one uses it for that chord on this device in every song;
  *Default fingering* goes back.
- Tuner: a line below the meter shows the pitch since the pluck, scrolling down – coloured by whether you are getting
  closer to the note, moving away from it or are in tune. The note and the string buttons are drawn in pixel letters;
  the note glitches while the string sounds out of tune and comes to rest when it is in tune.
- Fixed: the tuner showed the G string as the high E (and the low E as D, the D string as the high E, the ukulele C
  as A) when the microphone mostly heard the string an octave higher; the needle then stuck at +50 cents. A string's
  octave now counts as that string. On narrow phones the tuner's ✕ was cut off.
- Help and FAQ: a new page in the menu (👤 or ⚙ → *Help and FAQ*, `#/help`) answers the common questions – where your
  songs are, Word and PDF, what ChordPro and `.cho` files are, editing several songs at once, getting an old version
  back, changing the key for good, saving while somebody else edits, how visibility and collaboration of songs and
  songbooks work and who may edit the songs in a shared songbook (the last three only on servers with login), and
  how to get songs from other websites. `#/help/<name>` opens one question (e.g. `#/help/sites`).
- True black for OLED screens: *Settings → On this device → True black (OLED)* makes the background of the dark
  design completely black on this device (every colour scheme; light design and printing stay as they are).
- README: *How can I contribute?* – pull requests, asking for more import sites, translations.
- Passing on songs and songbooks: share links and campfire mode may now be started by **everybody signed in** for
  public songbooks, and by the owner, **collaborators** and admins for private ones (before: owner and admins only).
  Ending and extending work the same way. A link or campfire mode started by someone who doesn't own or collaborate
  on the songbook shows only its public songs; the owner's private songs show only when the owner or a collaborator
  started it. Links stop working when the person who made them may no longer pass the item on (it was made private,
  they no longer collaborate, their account was deleted). Links made before this version count as the owner's.
- **Share links for songs**: song → ⋯ → 🔗 Share makes a link (`#/share/song/<token>`) that opens the song read-only
  without an account, also a private one – with the same lifetime choices, *New link* and *Stop sharing* as for
  songbooks, and the same rule for who may make one.
- **The data files have English names now**: the database `.liederbuch.db` → `.dissonance.db`, the trash folder
  `.papierkorb/` → `.trash/` (both in the songs folder). The first start of this version renames them by itself –
  with SQLite's journal files, before `REQUIRE_DB=on` checks for the database – and logs what it did; nothing else
  changes. If you have **backup scripts or monitoring that name these files**, change them to the new names. If both
  databases exist (e.g. an old backup copied back), the old one is left alone and `.dissonance.db` is used.
- **Campfire mode runs for 3, 6 or 12 hours, 1, 2 or 3 days or 1 week** (before: 1 day to 3 weeks); 1 day unless
  chosen otherwise (the built-in default was 7 days). An admin default from before becomes the longest new choice
  that isn't longer (e.g. 5 days → 3 days, 2 weeks → 1 week); campfires already running longer than a week from now
  are shortened to a week.
- **Deleting a song takes it out of every songbook** (before it stayed in them, struck through, for editors). The
  same for songs removed outside the app or replaced by another one of the same name. Songs deleted earlier leave
  their songbooks on the first start of this version. Restoring a song doesn't put it back into songbooks.
- Help and FAQ: new questions *What is campfire mode?* and *How do I share a song or songbook with a link?*; the
  answers about visibility and collaboration follow the new rules.
- For developers – the code is reorganised (no change for running servers; the image's contents moved, the data
  folder stays as it is):
  - `ug2chordpro.py` (which handled more than Ultimate Guitar) is now the package `importers/`: `text.py` (chords over
    lyrics → ChordPro), one module per site (`ultimate_guitar.py`, `ukulele_tabs.py`) and `SITES` in `__init__.py` –
    supporting another site means adding one module.
  - Everything the browser loads is in `web/` (`index.html`, `sw.js`, `manifest.webmanifest`, `chords.json`,
    `icons/`, `nosleep.*`).
  - The unit tests moved from `test_ug2chordpro.py` to `tests/unit/` (importers, chord tables, languages, server,
    users); run them with `python3 -m unittest discover -s tests/unit`.
  - **Alpha builds**: a tag `vX.Y.Z-alpha.N` on any commit builds the images `X.Y.Z-alpha.N` and `alpha` after the
    unit tests – no release page, no `VERSION` change needed (the tag is the version). Release pages only for betas
    and real releases.
  - Tools renamed after what they do: `tools/update_chord_tables.py` (was `chordpro_chords.py`),
    `tools/make_app_icons.py` (was `make_icons.py`).

## [1.2.1] – 2026-12-13

- Fixed: the tuner showed the G string as the high E (and the low E as D, the D string as the high E, the ukulele C
  as A) when the microphone mostly heard the string an octave higher – common with phone microphones, which cut the
  bass; the needle then stuck at +50 cents. A string's octave (or double octave) now counts as that string, also
  when a string is tapped.
- Tuner: a new pluck starts the reading afresh (no smoothing across plucks), so the noisy first moment of the
  previous pluck no longer lingers in the display.
- Fixed: on narrow phones the tuner's ✕ was cut off.
- Tests: the tuner is now also checked with real recordings (steel-string guitar: each string in tune and while
  tuning; a kalimba for the pitch detection).

## [1.2.0] – 2026-12-09

- README: new screenshots (pixel icons, editor, phone, a song in the A5 booklet next to a page of ASCII art) and
  feature list.
- New logo and app icon: a pixel-art capital D whose bar is a note stem, with a retro rainbow glitch. The note takes
  the accent colour of the server's colour scheme – in the header, the browser tab, bookmarks and on the home screen
  (an app installed before may keep its old icon until the system refreshes it). When the page loads, an
  interference band runs through the logo in the header – it jumps, climbs through the D carrying the rainbow colour
  and comes to rest, and plays again whenever the logo is tapped; on the settings page it keeps glitching above the
  version. With "reduce motion" switched on in the system, the logo stays still.
- Pixel-art icons: the emoji and symbols on buttons, in menus and tags (play, print, share, favorite, lock, tuner,
  campfire …) are now pixel drawings in the same style as the logo, in the accent colour of the colour scheme with
  colours from the logo's rainbow. While a button is pressed, its icon glitches like the logo (not with "reduce
  motion"). Screen readers still read the symbols; the choices in other drop-down lists keep their emoji.
- Dark by default: admins choose in the Server settings whether the app is dark, light or follows the device for
  everybody who hasn't picked their own; in the settings, "Default (…)" follows the server, or pick your own.
- Visibility of a song (editor menu and editing several songs) is now a button that switches between public and
  private with every tap – with the pixel icons, which a drop-down list can't show.
- The home-screen shortcut "Songbooks" opens `#/songbooks` directly instead of the old German address.
- Songbook print: own title, subtitle and author for the cover (per songbook, remembered in the browser; empty =
  name and owner); chord diagrams on the back for the songs' instruments, for guitar, for ukulele, or both on the
  last two pages.
- Colour schemes: admins choose the colours of the whole app in the Server settings – Amber (as before), Embers,
  Forest, Night sky, Lagoon or Parchment, each in a light and a dark variant made for reading at night and by the
  campfire. Everybody, guests included, gets the chosen scheme; the default stays Amber.
- Songbook print: the cover shows the author and "Made with Dissonance"; new option *Chord diagrams (back cover)* – a
  page with every chord of the songbook. In the A5 booklet it is the outside back cover, and blank pages that fill the
  last sheet now go in front of it (before, the last page could be a song page on the outside of the booklet).
- A5 booklet, two new options: *Optimise song order* finds the order with the fewest blank pages between songs while
  no song is pushed back by more than three places; *ASCII art on blank pages* fills blank pages with ASCII art in the
  style of ssh-keygen's key pictures – seven patterns in turn, each seeded by the song on the facing page, the
  pattern's name down the frame at the outer edge; song pages that are more than three quarters empty get half
  a page of it at the bottom.
- A5 booklet: a song could get an empty extra page when the empty line between two verses no longer fit on its page.
- Printing (song and songbook on A4): Chrome and other Chromium browsers no longer add their own header and footer
  (web address, date, title) – Chrome on Android has no switch for them. Firefox and Safari don't allow a page to do
  that; there switch *Print headers and footers* off in the print dialog (the print view now says so).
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

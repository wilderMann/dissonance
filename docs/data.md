# Data, backup and updating

[← Documentation](index.md)

Everything lives in `SONG_DIR`:

| File | Content |
|---|---|
| `Artist - Title.cho` | The songs (plain text, the source of truth) |
| `.dissonance.db` | SQLite: version history, songbooks, users, sessions, tempos, favorites, which introductions each user has seen |
| `.trash/` | Deleted and renamed songs with a timestamp (never emptied automatically) |

Before version 1.3 these were called `.liederbuch.db` and `.papierkorb/` (German, from the app's old name). The first
start of 1.3 or newer renames them – together with SQLite's journal files, also with `REQUIRE_DB=on` – and says so in
the log. If both databases exist, the old one is left alone and `.dissonance.db` is used. Backup scripts or
monitoring that name these files need the new names.

Back up the whole folder. Losing the database loses history, songbooks and users, never the songs. Files added,
changed or removed outside the app (e.g. over a network share) are picked up and recorded in the history.

**Updating**: `docker compose pull && docker compose up -d` (without Docker: replace the code and restart). The database is upgraded automatically on the first
start; back up the folder before you update. The browser loads the new interface on the next visit (installed apps:
close and reopen once).

# Changelog

## 0.3.0 — 2026-12-30

- Highlights and their notes sync with your other devices, such as a Kobo, through a
  BookOrbit server. It is off at first: turn on "Sync highlights and notes" under Settings →
  KOReader sync, or press "Sync now" in the notes sidebar. EPUB and KEPUB only.
- Deletions sync too: a highlight deleted in Avid is also deleted on your other devices, and
  the other way round. One that was edited in the meantime is kept.
- When the sync server refuses the password, Avid stops asking until you sign in again.
  Before, it asked again on every page, until the server blocked it for a while.
- Avid says so when the system keyring can't be read, instead of calling the password wrong.

## 0.2.8 — 2026-12-28

- With "Sync automatically" off, notes sync only when you press "Sync now". Before, opening
  a book or the notes sidebar synced them anyway.
- The Flatpak and the AppImage always run their own code, whichever folder you start them in.
- No more "Binding loop" warning at startup when the system title bar is on.

## 0.2.7 — 2026-12-27

- Quitting while catalog covers are still loading no longer logs errors.
- Otherwise internal changes only: clearer names in the code, more tests, and `PLAN.md`
  describes the app as it is.

## 0.2.6 — 2026-12-27

- Internal changes only: the library, catalog, sidebar and notes screens are built from
  smaller parts. Nothing looks or works differently.

## 0.2.5 — 2026-12-27

- In the scrolled layout, going on at the end of a book, or back at the start, no longer
  stops all navigation until you open the book again.
- Going to a bookmark, note, chapter or search result right after turning a page always
  works. Before, a jump made while the page was still turning was ignored.
- The "opened" count above a library updates when you close a book.

## 0.2.4 — 2026-12-27

- Signing in to a catalog says so when the system keyring refuses the password. Before, the
  dialog stayed on "Signing in…", and the username was saved without its password.
- Covers load after you leave a catalog page and quickly come back. Before, some stayed on
  their generated cover.
- A damaged "last library" or "Save to" setting no longer stops Avid from starting.

## 0.2.3 — 2026-12-27

- A note changed in Blinko and edited in Avid while it was syncing keeps both texts. Before,
  the text from Blinko was lost.
- Ctrl+−, Ctrl++ and F11 work in the reader when the keyboard is outside the page.
- "Browse catalogs" in an empty library opens the catalogs.
- KOReader sync and Blinko servers on the internet are refused when their address starts with
  `HTTP://` in capitals, as they already were with `http://`.

## 0.2.2 — 2026-12-26

- A library's first scan shows a card for each book as it is found. Before, all the new books
  sat behind a single card until the scan finished.
- A watched library moved with "Locate folder…" is watched at its new folder straight away.
  Before, Avid kept watching the old one until it was restarted.
- A damaged marker in a book's Blinko note no longer stops that book's notes from syncing.
- "Refresh" in a catalog's menu loads the feed once instead of twice.

## 0.2.1 — 2026-12-22

- A book's note moved to Blinko's bin stays there until you edit that book's notes in Avid.
  Before, opening the book made the note again.

## 0.2.0 — 2026-12-22

- **Export notes:** save a book's highlights and notes as Markdown or plain text, from the
  book's menu or the notes sidebar.
- **Notes in the library:** books with notes are marked, and a book's menu shows how many
  highlights and notes it has and opens them.
- **Keyboard highlighting:** with text selected, H highlights it, N adds a note and Tab goes
  to the selection menu.
- Going to an entry from the notes sidebar blinks its place on the page.
- Quitting waits a few seconds for notes that are still syncing.
- Turning the page closes the menu of a highlight that was clicked.

## 0.1.0 — 2026-12-21

The first public release.

- **Libraries:** any number of folder libraries, indexed without changing a file. The
  formats of one book are grouped together; shelves come from folders, series or genres;
  search covers titles, series and authors; folders can be watched for changes.
- **Reader:** EPUB, KEPUB, MOBI, AZW3, FB2 and CBZ in single-page, two-page or continuous
  layouts, with sixteen paper themes, reading fonts (Avid Serif, Literata, EB Garamond,
  Inter, Atkinson Hyperlegible, OpenDyslexic), search, contents and bookmarks.
- **Highlights and notes:** four highlight colours, Markdown notes on a passage or a page,
  and a notes sidebar (Ctrl+Shift+N) with filters and search.
- **Note sync:** each book's highlights and notes kept as one Markdown note on a Blinko
  server, merged both ways.
- **KOReader sync:** reading position shared with KOReader through a sync server.
- **OPDS:** browse and search OPDS 1.2 and 2.0 catalogs and download books into a library.
- **Appearance:** light, dark and OLED modes, or follow the system, with accent colours.
- **Accessibility:** full keyboard navigation, focus rings and screen reader names.

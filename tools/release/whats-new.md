<!--
  What changed since the last image, in plain words, for the release notes of
  the next image. .github/workflows/release.yml puts this text (everything
  below this note) into the draft release; tools/release/release-notes.py
  adds the rest (what you need, how it was tested, the package list).

  The line "since:" names the release this text compares with. A real release
  stops if it isn't the newest public one: then rewrite this file for the
  new release, and change the line. Keep it short: a few lines a person
  reads before downloading.
-->
since: image-20261216-020946

- **A new startup password screen.** Two looks to choose from, Obsidian and
  Afterglow, in setup or later in Settings. **F2** shows or hides what you
  typed.
- **New update signing key.** Flint's own updates are now signed with a new
  key. This image already trusts it, so it needs no one-time command.
- **New release key.** This download is signed with Flint's new release key;
  the first one was lost with the old build machine (not stolen). Use the
  checker that comes with this release, and compare the fingerprint it shows
  with Flint's front page.
- **Easier first days.** Welcome shows **Is my stick ready?** and what to do
  next. **Make room** helps find what to clear when the stick fills up,
  without deleting your files. **Check this PC** and **Bring my files from
  Windows** are in Welcome and the Start menu.
- **Make a Flint stick.** From the Start menu, Flint downloads the newest
  Flint, checks it and writes it to another stick: a new, blank Flint for a
  friend, or a fresh one for yourself.
- **Back up Flint** can now **Get a file back**: search a spare stick by date,
  preview a version and restore a copy beside the original.
- **Safer and more reliable:** formatting a drive checks the whole drive and
  its name before erasing; setup keeps the country and accessibility choices
  across its restart; Undo reports when it fails, and installing an app no
  longer throws away an update that was ready; downloaded apps are checked
  before they replace an old version.
- The latest Debian 13 updates.

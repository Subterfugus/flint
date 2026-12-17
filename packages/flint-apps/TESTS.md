# flint-apps: how to check it

Without a VM, run `python3 -B tools/test/test_first_apps_choices.py` from
the repository root. This covers metered connections, estimates for the
remaining downloads, preserving removals and explicitly installing one
app again. `test_app_retries.py` covers interrupted installations.

The checks below run automatically in the VM smoke test (`tools/test/smoke.py`,
see `tools/test/README.md`). The number is the check file in
`tools/test/checks/`.

| Check | What it proves | Decision |
|---|---|---|
| 70 `first-apps` (and `-cut`, `-one-maker`, `-portal`, `-real`) | The image has none of the makers' apps; the first-online job installs all six, finishes after a cut, gets the others when one maker is down, and needs no Brave for a sign-in page (`flint-web`); `-real` (stage 2) uses the makers' own servers. | O8 |
| 70 `first-apps-rules` | With made-up servers and networks: Brave first and alone, the others one at a time and after setup's work; every wait has its text; a maker down, a full stick, a blocked test page and apt's lock held by the App Store are got over; a removed Proton app isn't downloaded again. | O8, J2 |
| 71 `default-apps` | For every line of `/etc/xdg/mimeapps.list`, the running Plasma session (`xdg-mime query default`, which asks KDE's own app ranking) answers that app; one sample per row of the J4 table is in the file. The Windows-program lines wait for `flint-desktop`'s `flint-windows-program.desktop` (W1.4); set `EXPLAINER_REQUIRED=yes` in the check once it ships. | J4 |
| 72 `flint-apps-package` | Every moved file (and the first-online job's files) is installed, owned by `flint-apps` and unchanged (`dpkg --verify`); the `/etc` ones are conffiles; the old `/etc/systemd/system` and `/etc/dbus-1/system.d` copies are gone; the helpers are 0755. | P (AR appendix) |
| 73 `app-store-sources` | Discover's default source for the user is `flatpak-backend` (Flathub, J7), all apps of Flint's front page are in Flathub's list, and that list's date is young, so it isn't fetched at every start; Flathub is a system remote with `gpg-verify=true` whose keyring holds the key shipped in `flathub.flatpakrepo`. | J7 |
| 74 `first-start-answers` | A brand-new account gets Brave Origin's `First Run` and `Local State` (free tier accepted), VLC's privacy answer, KDE Wallet's no-assistant defaults; `flint.xcd` parses and switches off What's New, tips, Get Involved and Donate. | J1, SPEC "Apps" |
| 76 `vendor-pins` | Each maker's repo supplies only its own apps; Proton's local repo pinned at 500; no `brave-browser`. | J2, J3 |
| 77 `app-sandbox` | No setuid `chrome-sandbox`; nothing world-writable. | audit M |
| 78 `brave-cache-in-memory` | Brave Origin reads `flint.json`: after opening a web page its cache is in `/tmp/brave-cache-USER` (tmpfs) and nothing new lands in `~/.cache/BraveSoftware`. | G7 (CK-W1, part) |
| 78 `brave-profile-in-memory` | Brave's profile is in memory while signed in and reaches the stick whole: on a save, when Brave closes, when the service ends; a killed service goes on; a cut-off save is finished or thrown away. On a PC with under 5 GiB it stays on the stick. | G7 |
| 79 `app-services` | The vendor timer and permissions service, and the first-online job's service, timer and network hook, are enabled from `/usr/lib/systemd/system` and ran; apt's after-install hook is set; Proton VPN's split tunnelling is skipped, not failed, and its D-Bus name is refused even to root; the KDE Wallet is open after login. | J2, J8 |
| 97 `apps-start` | Brave Origin, Signal, Element, Proton Mail, Proton Pass each show a window. | J1 |
| 98 `listening-with-apps` | With all five running at once, nothing listens beyond `tools/test/allowed-listeners.txt` (same rules as check 90). | I5 |

## By hand (not automated)

- **Brave and the graphics card (decision J1).** On a real PC with an NVIDIA
  card from the GTX 16 or RTX 20 series on, `brave://gpu` says "Hardware
  accelerated" and `GL_RENDERER` names zink and NVK, not llvmpipe; a full-screen
  video plays smoothly. The VMs have no such card.

- **Discover with a real duplicate.** Search the App Store for an app that is
  both in Debian and on Flathub (for example "VLC"): the Debian version is
  one click away on the app's page; Flathub's is shown first (J7). Needs Flathub's app list
  downloaded (network), about 2 minutes on first open.
- **Proton Mail's reports (decision J11).** The app has no local setting; see
  `/usr/share/doc/flint-apps/README.proton-mail`. Re-check after each Proton
  Mail update that changes its settings page.
- **Flathub key renewal.** When Flathub publishes a renewed key (current one
  expires 2027-06-14): put the new `flathub.flatpakrepo` in this package,
  build, install the new `flint-apps` on a test stick, and check
  `gpg --show-keys /var/lib/flatpak/repo/flathub.trustedkeys.gpg` lists the
  new expiry (`postinst` imports it with `flatpak remote-modify --gpg-import`).

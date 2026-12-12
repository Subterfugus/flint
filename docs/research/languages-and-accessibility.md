# Languages, keyboards and accessibility: research for milestone 4

> Research, 2026-12-10. **Built from it (task W1.5, 2026-12-11; written, not
> yet run; checks 87–89):** the 34 desktop languages (only Flint's own screens
> are English-only, O6); Fcitx 5, started only for people whose language needs
> it, with **Win+Space** switching keyboards; the Orca screen reader, started
> with **Ctrl+Win+Enter**; Flint High Contrast, switched from the Start menu;
> the sign-in screen following each language's date format and reading
> direction, with a clearer edge on the password box; `paper-size COUNTRY` and
> `input-method use LANG` ready for setup; a Help section on typing. Decisions
> the builder took:
>
> - A Chinese typing add-on that can send what is typed to Google or Baidu
>   ("cloud suggestions") is blocked.
> - A person's own region settings win over `/etc/papersize`; setup should also
>   set the system's `LC_PAPER` from the country.
> - Finnish and Persian have menus but no spelling check (accepted).
> - Least sure: Orca started after sign-in may leave some windows unread (the Qt
>   issue below); Fcitx 5 in Brave, Signal and Element may need an extra start
>   option (LA-5); check 88 runs Fcitx without a screen.
>
> It fed the SPEC redesign before milestone 4 (setup wizard) and milestone 5.
> Base checked: Debian 13 "trixie" as of today (Plasma 6.3.6, KWin 6.3.6,
> Qt 6.8.2, plymouth 24.004.60-5, dracut 106-6, systemd 257.13, glibc 2.41).
> Repo state read: the `m2-integration` worktree.
>
> **Reconciled 2026-12-11** (`docs/decisions.md`, group L). Decisions 1–6 and
> 8–10 are taken as recommended; decision 7 (languages of Flint's own screens)
> went to the owner as O6, who answered English only for v1. Two
> mechanisms here are superseded by their owning designs:
>
> - **Boot keyboard:** `password-and-unlock.md` §4 owns it (`flint.kbd=` and the
>   dracut module `91flint-unlock`). **Changed after W0.2:** the
>   `install_items` line for `/etc/default/keyboard` (merged in `ecae43e`) is
>   **not** harmless today. Through Debian's `09console-setup` dracut module it
>   *decides* the start-up keymap (cached at initramfs build time), overriding
>   `flint.kbd=`, and on `us,ru` systems it brings the Alt+Shift toggle, so a
>   Russian user pressing Alt+Shift at the prompt types Cyrillic. `flint-unlock`
>   omits that module (`omit_dracutmodules+=" console-setup "`); the line then
>   has no effect and task W2.6 removes it. The "first layout" rule becomes: the **start-up keyboard** is the
>   first Latin layout (for example `us` for Russian); the desktop may have
>   several layouts; passwords use only start-up-keyboard characters.
> - **Wizard page order:** `first-boot-handover.md` §6 owns it (decisions B2).
>   This note's §7 supplies the content of screen 1 (language) and screen 2
>   (country and keyboard); the time zone moves to the "About you" screen,
>   pre-selected from the country (decisions B3).
>
> Checklist items in §9 are numbered LA-1 to LA-19.

## Decisions for the owner

Each has a recommendation. The numbers are installed sizes over today's image
(see [How sizes were measured](#how-sizes-were-measured)).

1. **How to ship languages.** *Recommended:* use the middle path. Preinstall
   34 languages (office menus, spell checking, hyphenation and input methods,
   about **+390 MB**). Offer every other language KDE ships in the wizard, and
   let the user add its office and spelling packs later from a Flint "Add a
   language" page once online. The wizard never needs the network. Preinstalling
   everything costs about +1.35 GB. Downloading at setup needs Wi-Fi before the
   stick is secured, which the security redesign rules out.
2. **What the wizard lists.** *Recommended:* list all ~95 languages Plasma is
   translated into, each named in its own language. Languages where KDE is less
   than about 80% translated get the note "Some parts of Flint will appear in
   English".
3. **Chinese, Japanese, Korean, Vietnamese and Indic typing.** *Recommended:*
   preinstall Fcitx 5 with its Chinese, Japanese, Korean, Vietnamese and m17n
   (Indic) engines (**+169 MB**). Turn it on automatically only for those
   languages.
4. **Keyboard at the boot password prompt.** *Recommended:* fix the initramfs
   so the boot prompt uses the layout chosen in the wizard. This is a confirmed
   bug: today it is always US. Also make one rule: the startup password is typed
   on the *first* keyboard layout. For languages with a non-Latin script, that
   first layout is English (US), as Debian itself does.
5. **Screen reader.** *Recommended:* preinstall Orca, off by default
   (**+78 MB**). Make it startable from the first wizard screen with a
   Windows-like shortcut.
6. **On-screen keyboard.** *Recommended:* do not preinstall Maliit
   (**+202 MB**). Use the Qt Virtual Keyboard that is already installed inside
   the wizard only. Flint v1 needs a physical keyboard, because the boot
   password prompt has no on-screen keyboard at all.
7. **Flint's own screens** (wizard, App Store/Files/Settings/Task Manager names,
   sign-in screen). *Recommended:* translate them into the languages Flint's
   actual users speak, and let every other language fall back to English on
   those screens only. Please name the languages.
8. **High contrast.** *Recommended:* ship a small "Flint High Contrast" colour
   scheme, because Plasma 6.3 has none, and offer it in the wizard's
   accessibility panel.
9. **Time zone.** *Recommended:* take it from the country picked in the wizard,
   asking for a city only where a country has several zones. Never look it up
   over the network.
10. **LibreOffice thesaurus** (MyThes, +92 MB for 9 languages). *Recommended:*
    leave it out of v1 and make it part of "Add a language".

---

## How sizes were measured

- Package metadata comes from Debian's own indexes, downloaded today:
  `trixie`, `trixie-updates` and `trixie-security` `main/contrib/non-free-firmware`
  `binary-amd64/Packages.xz` from deb.debian.org / security.debian.org.
  The newest version wins.
- A small resolver computed the **dependency closure** of each candidate set
  *over the closure of Flint's current `config/packages/*.list`*. The current
  closure is 1,986 packages and 5,593 MB, which matches the 11 GiB sparse image
  once vendor apps and caches are added. It includes Recommends, because
  `build.sh` installs them, and excludes what `flint.pref` blocks.
  "+N MB" therefore means **what the image would actually grow by**.
- All sizes are `Installed-Size`, **uncompressed**. Flint's btrfs uses
  `compress=zstd:1`, so dictionaries and locale data take noticeably less on the
  stick. Treat every number as an upper bound.
- The resolver picks the first available alternative. It can differ from apt
  by a few small packages.

---

## 1. Languages

### What "choose a language" actually touches on trixie + Plasma 6

| Layer | How it's packaged in trixie | What switching needs | Network? |
|---|---|---|---|
| **glibc locales** (dates, sorting, number formats for non-Qt programs) | `locales` (15 MB) builds them on demand with `locale-gen`. `locales-all` ships all of them prebuilt: **231 MB**. glibc lists 327 UTF-8 locales for 210 languages ([SUPPORTED][glibc-supported]) | Run `locale-gen` for the chosen locale (seconds, offline). Plasma's Region & Language page does the same later through `plasma-localegen-helper`, which asks for the password ([plasma-workspace file list][pw-files]) | No |
| **KDE/Plasma translations** | **Bundled.** Each KDE package carries its own `.mo` files. For example, `plasma-workspace-data` has 97 languages and `kwin-data` 95 ([file list][pwd-files]). There are no `kde-l10n-*` packages any more | Set `LANGUAGE`/`LANG` for the session (`~/.config/plasma-localerc`) | No |
| **Debian language tasks** | `task-<lang>-desktop` only *recommends* LibreOffice l10n/help, hunspell, hyphen, mythes, Firefox l10n and sometimes fonts or IMs. `task-<lang>-kde-desktop` is empty except for zh-CN/zh-TW (Fcitx front-ends) (package metadata) | Flint doesn't use tasksel. Keep a Flint table that maps a language to its packages, built from these tasks | n/a |
| **LibreOffice** | Menus: one `libreoffice-l10n-<lang>` per language (95 exist, 1–8 MB each; 17 already in Flint). Help: `libreoffice-help-<lang>` (~33 MB each, not installed). Without it, Help opens the online help in the browser | Installed pack plus the session language. LibreOffice follows `LANGUAGE`/`LC_MESSAGES` | Only to add a pack |
| **Spelling / hyphenation / thesaurus** | `hunspell-*` (75 packages), `hyphen-*` (48, tiny), `mythes-*` (31). There is no hunspell for Chinese, Japanese or Finnish (Finnish uses Voikko) | Installed dictionary. LibreOffice and KDE (Sonnet) pick it from the locale | Only to add one |
| **Brave, Signal, Element, Proton apps** (Chromium/Electron) | All UI translations ship inside the app | They read `LANGUAGE`/`LANG` at start. Brave fetches spell-check dictionaries itself on demand (check where from: see the test list) | Brave spelling: yes |
| **Flatpak apps** | Translations come as `*.Locale` extensions, downloaded only for the system's configured languages | After a language change, the next Flatpak update fetches the new subset. Set the user's language in AccountsService too, so Flatpak sees it | Yes (at update time) |
| **Flint's own code** | Wizard (PySide6/QML): Qt `.ts/.qm` files. `rename-apps`: `.desktop` names. SDDM theme: QML strings | See below | No |

Two findings in Flint's code:

- **`/usr/lib/flint/rename-apps` deletes every translated name** of App Store,
  Files, Settings and Task Manager (`Name[de]=…` lines are dropped "so the new
  name shows in every language"). In German they'd read "App Store, Files,
  Settings, Task Manager" while everything else is German. Fix: give the table a
  `Name[<lang>]` per language Flint supports, using the words Windows uses in
  that language (German Windows says "Datei-Explorer", "Einstellungen",
  "Task-Manager"). For other languages, keep the app's own translated name
  instead of dropping it.
- **The SDDM theme has a hard-coded English string** ("Caps Lock is on",
  `Main.qml:264`). It also uses a fixed date pattern (`"dddd, d MMMM"`), which is
  wrong for US English, and doesn't mirror for right-to-left languages (see §3).

### Translation coverage (why "every language" needs a caveat)

KDE's statistics for the current stable branch ([KDE l10n stats][kde-stats],
per-team pages; trixie's 6.3.6 is a few months older, so treat this as close but
not exact):

| Core desktop translated (plasma-workspace / plasma-desktop / Dolphin / System Settings) | Languages |
|---|---|
| ~95–100% | German, French, Spanish, Italian, Catalan, Dutch, Polish, Czech, Slovak, Slovenian, Swedish, Russian, Ukrainian, Turkish, Arabic, Hebrew, Brazilian Portuguese, Chinese (Simplified and Traditional), Korean, Romanian, Hungarian, Norwegian Bokmål, Greek (KWin 54%) |
| ~85–95% | Japanese (89–100%), Tamil, Danish (plasma-desktop 59%), European Portuguese (63–98%), Indonesian (48–85%) |
| Partial (desktop half English) | Vietnamese (30–68%), Hindi (8–64%), Thai (8–92%), Persian (4–98%, only System Settings is good), Bengali (3–18%), Malay (3–15%) |

The partial languages are spoken by huge numbers of people. Offer them, but say
honestly that parts stay in English, and use `LANGUAGE=<lang>:en_US` so the
fallback is English and not raw message IDs.

### Three strategies compared

| | Preinstall everything | Download at setup | **Middle path (recommended)** |
|---|---|---|---|
| Locales | `locales-all`, +231 MB | generate on demand | generate on demand (offline, seconds), 0 MB up front |
| LibreOffice menus | all 95 l10n | chosen one | 34 preinstalled (+17 over today), **+84 MB** |
| Spelling | all hunspell | chosen one | 29 dictionaries (+13 over today), **+121 MB** |
| Hyphenation | all | chosen | 25 languages, **+12 MB** |
| Thesaurus | all mythes | chosen | none in v1 (9 languages would be +92 MB) |
| Input methods | Fcitx 5, all engines with Recommends, +306 MB | chosen engine | Fcitx 5 + zh/ja/ko/vi/m17n engines without Recommends, **+169 MB** |
| **Total over today** | **≈ +1,350 MB** (231 + 813 office/dictionaries + 306 IM) | ≈ 0 MB | **≈ +386 MB** |
| Network in the wizard | no | **yes, before the stick is secured** | no |
| A language outside the set | n/a | works | works for KDE, Brave and the apps at once. LibreOffice menus/spelling come from "Add a language" when online |

**Recommendation: the middle path.** "Download at setup" breaks the security
redesign: no user data and no network before "Securing your stick" is done.
"Everything" spends 1.35 GB, mostly on spelling and thesaurus files for
languages nobody on this stick will use.

**Proposed preinstalled set (34 entries):** English (US, UK), Spanish, French,
German, Italian, Portuguese (Portugal), Portuguese (Brazil), Dutch, Polish,
Czech, Slovak, Swedish, Danish, Norwegian Bokmål, Finnish, Hungarian, Romanian,
Greek, Turkish, Russian, Ukrainian, Catalan, Arabic, Hebrew, Persian, Hindi,
Bengali, Indonesian, Vietnamese, Thai, Chinese (Simplified), Chinese
(Traditional), Japanese, Korean.
This is today's 17 plus the well-translated European languages, plus the Middle
East and Asia scripts Flint already has fonts for. Finnish, Persian, Japanese
and Chinese get menus but no spelling, because Debian has no hunspell for them.

**"Add a language" (later, online):** a small Flint Settings page. It installs
`libreoffice-l10n-X`, `hunspell-X`, `hyphen-X`, `mythes-X` and
`libreoffice-help-X` through PackageKit, the same backend Discover uses, with
the user's password. It uses Flint's language→packages table. It also runs
`flatpak update` so Flatpak apps get their translations.

---

## 2. Keyboards and input methods

### Where the layout must reach, and how each place reads it

| Place | Reads its layout from | Written by |
|---|---|---|
| Plasma session (Wayland) and the lock screen | `~/.config/kxkbrc` `[Layout] LayoutList=…, Use=true, Options=…` | wizard, for the new user. Later the Keyboard settings page |
| SDDM greeter (X11 by default in trixie, rarely seen since Flint auto-logs in) | X server: `/etc/X11/xorg.conf.d/00-keyboard.conf`. Debian's systemd-localed writes **that file and `/etc/vconsole.conf`, not `/etc/default/keyboard`** ([localed-util.c][localed]) | `localectl set-x11-keymap` |
| Virtual console | `/etc/default/keyboard` via console-setup | keyboard-configuration (debconf) |
| **Boot password prompt (Plymouth in the dracut initramfs)** | Debian's plymouth is patched to read **`/etc/default/keyboard`** (`XKBLAYOUT/XKBMODEL/XKBVARIANT/XKBOPTIONS`) and compile it with xkbcommon ([patch][ply-patch], [ply-device-manager.c][ply-dm]) | must be copied into the initramfs |

**Root cause of the US fallback (confirmed):**
- Debian's *initramfs-tools* plymouth hook copies `/etc/default/keyboard` into
  the initramfs "for keymap detection" ([plymouth.hook][ply-hook]). Flint uses
  **dracut**, and dracut's plymouth path (`plymouth-populate-initrd`) copies the
  XKB data files but **not** `/etc/default/keyboard` ([populate-initrd][ply-pop]).
- dracut's own `10i18n` module can't help. It needs kbd keymaps under
  `/usr/share/keymaps` or `/usr/lib/kbd/keymaps` ([module-setup.sh][dracut-i18n]),
  and Debian's `kbd` ships none ([kbd file list][kbd-files]). The module
  silently skips itself.
- So Plymouth finds no XKB layout and falls back to raw terminal input with the
  kernel's default US keymap. Someone who picks "German" and a password with
  `z`, `y`, `ü` or `@` is locked out at the next boot.

**Fix (small):**
1. Add `/etc/dracut.conf.d/20-flint-keyboard.conf` with
   `install_items+=" /etc/default/keyboard "`. The XKB rules and symbols are
   already copied by plymouth-populate-initrd.
2. The wizard writes `/etc/default/keyboard` (debconf `keyboard-configuration`
   values, then `setupcon --save`), runs `localectl set-x11-keymap` with the same
   values, and writes the user's `kxkbrc`. The initramfs rebuild it already does
   on Finish picks the file up, and kernel updates keep it.
3. Add `keyboard.png` and `keymap-render.png` to the Flint Plymouth theme. The
   two-step plugin then shows the active layout's XKB code ("de", "fr"…; W0.2) beside the
   password box ([two-step plugin.c][ply-twostep], [ply-keymap-icon.c][ply-icon]).
   Debian's `spinner` theme has both images to start from (recolour them).
4. **Rule:** the boot prompt always starts on the *first* layout. For
   non-Latin primary layouts (Russian, Greek, Arabic, Hebrew, Persian, Thai,
   Ukrainian, Hindi…) Flint uses `us,<lang>`, like Debian's
   keyboard-configuration. The password is then typed in Latin letters. While
   the password fields have focus, the wizard switches to layout 1 (KWin's
   `org.kde.keyboard` D-Bus `setLayout(0)`) and shows "Keyboard: EN". The
   redesign's "prove the password with a real reboot" step catches anything left.
5. Later layout changes in System Settings only touch `kxkbrc`, so the boot
   layout stays as set in the wizard. That is the safe default. Flint's "Change
   password" page should show and allow changing the startup keyboard (and
   rebuild the initramfs).

Remaining edge: if the PC has no usable DRM device and Plymouth falls back to
text mode, input goes through the terminal again and is US. This is rare on
2016+ PCs with simpledrm. Accept it and document it.

### Input methods for CJK, Vietnamese and Indic scripts

- **Fcitx 5, not IBus, on Plasma Wayland.** On Plasma, the input method is
  started *by KWin* through System Settings → Keyboard → Virtual Keyboard, using
  the Wayland input-method protocol. Fcitx's own guide gives the "best setup"
  for KDE Plasma ([fcitx wiki][fcitx-wayland]): select Fcitx 5 there, set
  `XMODIFIERS=@im=fcitx` for XWayland apps, and do **not** set `GTK_IM_MODULE`,
  `QT_IM_MODULE` or `SDL_IM_MODULE` (doing so causes a blinking candidate
  window). Fcitx also manages the XKB layouts itself on Plasma. Debian's
  `task-chinese-*-kde-desktop` tasks choose Fcitx 5 too. IBus works through
  `ibus-wayland` but has no Plasma settings page.
- **Flint settings when an IM language is chosen:** in the user's `kwinrc`,
  `[Wayland] InputMethod=/usr/share/applications/org.fcitx.Fcitx5.desktop`
  (KWin reads its Wayland input-method settings from `kwinrc`, [inputmethod.cpp][kwin-im]).
  `XMODIFIERS=@im=fcitx` in the Plasma env script. Fcitx profile: the chosen
  layout plus the engine (Pinyin for zh-CN, Chewing for zh-TW, Mozc for ja,
  Hangul for ko, Unikey Telex for vi, m17n InScript/phonetic for Indic). Leave
  `im-config` on "do not set".
- **Chromium/Electron apps** (Brave, Signal, Element, Proton). Chromium 140 and
  later run on Wayland by default ([omgubuntu][chrome140]; Brave may differ:
  [Brave community][brave-ozone]). Under native Wayland they need
  `--enable-wayland-ime --wayland-text-input-version=1` on KWin
  ([fcitx wiki][fcitx-wayland]). Under XWayland, `XMODIFIERS` is enough.
  Decide this by testing, and put flags in Flint's launcher copies only if needed.
- **Plasma's virtual-keyboard setting holds one program.** If it's Fcitx, it
  can't also be Maliit (the on-screen keyboard). That's another reason not to
  ship Maliit in v1.
- **Typing a CJK name in the wizard:** the "Your name" field needs an IM. Start
  Fcitx in the kiosk session as soon as a CJK or Vietnamese language is picked.
  The login name itself stays ASCII.
- Sizes: Fcitx core with Qt/GTK front-ends and the KDE settings page is
  +51 MB. Adding Chinese, Mozc, Hangul, Unikey, m17n and Chewing makes
  **+169 MB** without Recommends, or +306 MB with them. The big parts are
  `libime-data*` (43 MB), `mozc-server` (20 MB) and GTK2/GTK4 libraries pulled in
  by front-ends (~50 MB).

### Switching layouts like Windows

- Windows habits: **Win+Space** switches the input language, and Left Alt+Shift
  is the old one. Plasma's default is Meta+Alt+K. Ship
  `Switch to Next Keyboard Layout = Meta+Space` (kxkb global shortcut, set in
  `user-setup` next to Win+I). When Fcitx is active, set Fcitx's
  "Enumerate input method forward" to `Super+Space` instead, so there's one key.
- Show the layout indicator in the taskbar tray only when more than one layout
  is configured (Plasma's default behaviour).
- **Dead keys / compose:** offer "English (US, international with dead keys)"
  (`us` variant `intl`), the same as Windows' "United States-International" that
  Dutch, Brazilian and other users rely on. Don't enable a Compose key by
  default (`compose:ralt` would take away AltGr). It's one click in Keyboard →
  Advanced.

---

## 3. Right-to-left and complex scripts

| Stage | Fonts it can use | RTL / shaping | Verdict |
|---|---|---|---|
| **GRUB** | With Secure Boot, Debian's signed GRUB refuses font files and uses its small built-in font (SPEC). That font covers ASCII only | none | Keep the menu text-free or English. Replace the hint "Starting Flint. Use the arrow keys and Enter to choose." with a pictogram (arrow keys + Enter), so no language is needed |
| **Plymouth** (initramfs) | Only the fonts named in the theme (`Noto Sans`, `Noto Sans Light`, `Noto Sans Mono`) plus fontconfig's default are copied in ([populate-initrd][ply-pop]). That means Latin, Greek and Cyrillic | `plymouth-label` (pango) is installed, so shaping would work *if* fonts were there | Keep the boot screen word-free: lock icon, Caps-Lock icon, new layout indicator. The update titles ("Installing updates…") are fixed English in `flint.plymouth`. Translate them only for Latin/Greek/Cyrillic languages, or replace them with a progress bar + icon. The disk prompt text itself comes from systemd-cryptsetup in English |
| **SDDM** (Qt) | Full fontconfig, so Noto Arabic, Hebrew, Thai, Indic and CJK all render | Qt shapes everything. The Flint theme must set `LayoutMirroring.enabled: Qt.application.layoutDirection === Qt.RightToLeft` and `LayoutMirroring.childrenInherit: true`, wrap strings in `qsTr()` and ship `.qm` files | Small fixes in `Main.qml` |
| **Plasma + apps** | Everything installed | Qt mirrors the whole desktop for RTL translations, including the panel | Works. Test the Windows-style centred taskbar in Arabic (Windows 11 mirrors too, so mirrored is right) |

**Fonts versus size.** Flint already has the right set:
- `fonts-noto-core` (41.6 MB) covers Arabic, Naskh Arabic, Nastaliq Urdu,
  Hebrew, Thai, Lao, Khmer, Myanmar, Devanagari, Bengali, Tamil, Telugu,
  Gujarati, Gurmukhi, Kannada, Malayalam, Sinhala, Tibetan, Ethiopic, Georgian
  and Armenian (checked in its [file list][noto-core-files]).
- `fonts-noto-cjk` (89.1 MB) has Sans and Serif CJK in Regular and Bold
  ([file list][noto-cjk-files]).
- Not needed: `fonts-noto-cjk-extra` (+210 MB, other weights) and
  `fonts-noto-extra` + `fonts-noto-ui-extra` (+397 MB). The SPEC already leaves
  these out.
- **Add:** `fonts-crosextra-carlito`, `fonts-crosextra-caladea` and
  `fonts-liberation2` (**+7 MB**). They are metric-compatible with Calibri,
  Cambria, Arial and Times, so Word/PowerPoint files from Windows users keep
  their layout.
- **Check (CJK):** Flint's `56-flint-fonts.conf` puts "Noto Sans" first. Make
  sure Chinese text still gets SC/TC glyph shapes and Japanese gets JP (the
  per-language rules in `fonts-noto-cjk`'s fontconfig file must still apply).
  See the test list.

---

## 4. Regional formats and time zone

- **System-wide:** `localectl set-locale LANG=<locale>` (systemd writes
  `/etc/locale.conf`; check that `/etc/default/locale` follows on Debian, see
  tests). SDDM, CUPS and system services use this.
  **Per user:** `~/.config/plasma-localerc`:
  `[Formats] LANG=…` (optionally `LC_TIME`, `LC_NUMERIC`, `LC_MONETARY`,
  `LC_MEASUREMENT`, `LC_PAPER`) and `[Translations] LANGUAGE=<lang>:en_US`.
  Also the user's language in AccountsService (Flatpak uses it).
  Users change these later in Settings → Region & Language, which generates
  missing locales with a password prompt. No terminal needed.
- **12/24-hour and first day of the week** both come from the formats locale
  (glibc/CLDR data). For example, en_US is 12 h with Sunday, en_GB 24 h with
  Monday. Plasma 6.3 has no separate first-day setting. The clock widget can
  override 12/24 h. *Rule for the wizard:* use `<language>_<country>` if glibc
  has it (327 UTF-8 locales). Otherwise use the country's main locale for
  numbers, currency, measurement and paper, and the language's main locale for
  `LC_TIME`. Example: English speaker in Germany = `en_US` time names with German
  numbers, € and A4. This avoids German day names on the clock while keeping
  € and A4 correct.
- **Paper size:** write `/etc/papersize` (`a4` or `letter`) from the country.
  Letter for the US, Canada, Mexico, the Philippines and a few Latin American
  countries; A4 elsewhere. libpaper (`libpaper2` 2.2.5) and CUPS' default
  `DefaultPaperSize Auto` pick it up. LibreOffice uses the user's `LC_PAPER`.
- **Time zone:** from the country (tzdata's `zone1970.tab` is offline). If the
  country has one zone, set it silently. If it has several (US, Brazil, Russia,
  Australia, Indonesia…), ask for a nearby city. **No automatic network
  lookup:** GeoIP shows the user's IP to a third party, and GeoClue/Wi-Fi
  location sends nearby access points to a location service. Both go against
  SPEC's privacy goal, and Plasma 6.3 has no automatic time zone feature anyway.
  Travellers change it in Settings → Date & Time (password).
- Tie-in for the redesign (out of scope here): Windows PCs keep the hardware
  clock in local time. Flint assumes UTC and, once NTP syncs, the kernel writes
  UTC back to the host's clock. The "RTC/time zone" item in `info.md` covers it.

---

## 5. Accessibility

### What Plasma 6.3 on Wayland in trixie actually has

Checked in Debian's KWin 6.3.6 and plasma-desktop 6.3.6 sources
([KWin plugins][kwin-plugins], [kcm access][kcm-access], [kaccess.cpp][kaccess])
and the release notes:

| Need | Status in trixie (Wayland) | Notes |
|---|---|---|
| Screen reader | **Orca 48** (not installed today). KWin 6.3.6 has the `org.freedesktop.a11y.KeyboardMonitor` interface Orca uses for its key commands on Wayland (`src/a11ykeyboardmonitor.cpp`). `kaccess` binds **Meta+Alt+S** to toggle Orca | Known bugs fixed only in Plasma 6.4: Caps Lock state not announced ([KDE 507545][bug507545]) and wrong keys for structural navigation on web pages ([KDE 506445][bug506445]). A Qt issue where Plasma stays invisible if Orca starts after the session ([RH 2320043][rh2320043]) needs a test. Workaround if it shows: `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1`. Backports has Orca 51 but no newer Plasma |
| Speech | speech-dispatcher + eSpeak NG (in Orca's +78 MB), about 100 languages, robotic but everywhere | — |
| Magnifier | KWin Zoom (`zoom` plugin, Meta+= / Meta+-). 6.3 added pixel-sharp zoom ([6.3 notes][pl63]) | `kmag` isn't needed |
| High contrast | **No high-contrast scheme in Plasma 6.3** (Breeze has only Classic, Dark and Light: [breeze colors][breeze-colors]) | Ship "Flint High Contrast" (decision 8) |
| Large text / HiDPI | Font size in Settings → Text & Fonts. Display scale per screen in Display Configuration (fractional, Wayland) | Wizard offers "Larger text". See below |
| Sticky keys | Full support on Wayland since 6.2 ([6.2 notes][pl62]), `stickykeys` plugin | — |
| Slow keys, bounce keys | In the settings page (`kcmaccessibilitykeyboardfilters.kcfg`). KWin has a `bouncekeys` plugin. **Test** slow keys on Wayland | — |
| Mouse keys | KWin 6.3.6 has a `mousekeys` plugin, but KDE announced number-pad pointer control as a 6.4 feature ([6.4 notes][pl64]) | Treat as "maybe" |
| Colour-blind filters | Settings → Accessibility, since 6.2 (`colorblindnesscorrection`) | Protanopia, deuteranopia, tritanopia |
| Shake cursor to find it | since 6.1 ([6.1 notes][pl61]) | on by default |
| On-screen keyboard | Plasma's virtual-keyboard slot: **Maliit** (`maliit-keyboard`, +202 MB with its prediction and pinyin data). **Qt Virtual Keyboard** (`qml6-module-qtquick-virtualkeyboard`) is *already installed* and usable inside a Qt app or SDDM (`InputMethod=qtvirtualkeyboard`) | No on-screen keyboard exists at the Plymouth boot prompt |

### Before login: what a blind or low-vision user meets

1. **GRUB** (3 s, no speech). Harmless: doing nothing boots Flint.
2. **First boot:** the factory key unlocks the disk with no prompt, so the
   first real obstacle is the wizard.
3. **Wizard** (kiosk session). This is where accessibility has to start:
   - The kiosk session must run KWin with the Zoom effect, and either start
     `kaccess` or have the wizard handle the shortcuts itself: **Meta+Alt+S**
     (KDE) *and* **Ctrl+Win+Enter** (Windows Narrator habit). Both start Orca.
   - Set `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1` in the kiosk session so the wizard
     is visible to Orca however it was started. Every QML control needs
     `Accessible.name` / `Accessible.role`. Full keyboard navigation: Tab, arrows,
     Enter, Esc.
   - After ~15 s with no input on the first screen, say once (spd-say, English,
     since the language isn't known yet): "To turn on the screen reader, press
     Control, Windows and Enter." Windows setup does the same.
   - An "Accessibility" button on every page (top corner, person icon): screen
     reader, larger text, high contrast, zoom, sticky keys and on-screen keyboard
     (Qt Virtual Keyboard, inside the wizard only).
   - Choices carry into the new account: `kaccessrc [ScreenReader] Enabled=true`,
     font size or scale, colour scheme, `[Keyboard] StickyKeys=true`.
4. **Every later boot: the Plymouth password prompt.** No speech, no zoom, no
   on-screen keyboard. A blind user can type blind if they know when the box
   appears. The wizard's tour (and Orca, if on) should say: "When Flint starts,
   wait for the start-up sound or about N seconds, type your password, press
   Enter." Accept this for v1 (see gaps).
5. **Desktop:** auto-login. Orca starts with the session if it was turned on.
   The **lock screen** runs in the user's session. Test Orca and Zoom there.
6. **SDDM** appears only after "Sign out" or "Switch user". It has no screen
   reader. Low priority because of auto-login.

### Flint's own themes, measured from source

Contrast is WCAG 2.x, computed from the hex values in the theme files:

| Element | Colours | Ratio | WCAG |
|---|---|---|---|
| Flint Dark: text on window | `#efe8e3` / `#211e1c` | 13.7:1 | AAA |
| Flint Dark: inactive text | `#a69c94` / `#211e1c` | 6.2:1 | AA |
| Flint Dark: selected text on ember | `#1a1210` / `#f26b3a` | 6.1:1 | AA |
| Flint Dark: focus ember on window (non-text) | `#f26b3a` / `#211e1c` | 5.5:1 | ≥3:1 ok |
| Flint Light: text on window | `#221e1b` / `#f2efec` | 14.4:1 | AAA |
| Flint Light: inactive text | `#675e57` / `#f2efec` | 5.5:1 | AA |
| Flint Light: white on selection `#c2410c` | | 5.2:1 | AA |
| Flint Light: focus `#c2410c` on window | | 4.5:1 | ok |
| SDDM: text / dim text / error / Caps warning on darkest overlay | vs `#141210` | 15.4 / 10.4 / 8.5 / 10.1 | AAA |
| SDDM: text where the overlay is lightest (60% over a *white* photo, worst case) | | 4.0:1 | below AA for small text; fine with the dark Flint wallpaper |
| **SDDM: password field border** `#5a514b` on field `#2e2a27` | | **1.8:1** | **fails 3:1** |
| **Plymouth: password box** `#2e2a27` on background `#141210` | | **1.3:1** | **fails 3:1** |
| GRUB: menu items `#a69c94` / `#141210`, selected `#1a1210` / ember | | 6.9 / 6.1 | AA |

Text sizes: interface Noto Sans 10 pt, smallest 8 pt (KDE default). SDDM text
is at least 15 px at 1080p and scales up with screen height (never down).
Plymouth uses 12 pt. These are fine.

Fixes:
- Give the Plymouth entry box (`entry.png`) and the SDDM field border at least
  3:1, e.g. a `#8a7f77` outline (about 4:1 on `#2e2a27`).
- With Secure Boot, GRUB's built-in font is tiny on 4K screens. Acceptable,
  because nobody has to read GRUB.

**HiDPI:** Plasma 6 picks a starting scale for each screen and the user can
change it (Display Configuration). The wizard should run with the same KWin
scaling. Its "Larger text" switch should set the user's font size to 12 pt
rather than change the screen scale, which also helps on low-DPI screens.

---

## 6. Packages to add

| Package(s) | +Installed size | Why |
|---|---|---|
| `libreoffice-l10n-` `ca cs da el en-gb fa fi he hu nb nl pl ro sk sv th uk` | +84 MB | Menus for the 17 added preinstalled languages |
| `hunspell-` `ca cs da el he hu nl no pl ro sk sv th uk` | +121 MB | Spelling for them (el 18, no 14, uk 13, he 10 MB are the big ones) |
| `hyphen-` × 25 (`en-us en-gb bn ca cs da de el es fr hi hu id it nl no pl pt-br pt-pt ro ru sk sv th uk`) | +12 MB | Correct word breaks in Writer |
| `fcitx5 fcitx5-frontend-qt6 fcitx5-frontend-qt5 fcitx5-frontend-gtk3 fcitx5-frontend-gtk4 kde-config-fcitx5 fcitx5-chinese-addons fcitx5-chewing fcitx5-mozc fcitx5-hangul fcitx5-unikey fcitx5-m17n` (installed with `--no-install-recommends`, or with Recommends blocked in `flint.pref`) | +169 MB | Typing Chinese, Japanese, Korean, Vietnamese and Indic scripts with no download |
| `orca` (brings `speech-dispatcher`, `espeak-ng`) | +78 MB | Screen reader, before and after login |
| `fonts-crosextra-carlito fonts-crosextra-caladea fonts-liberation2` | +7 MB | Office documents from Windows keep their layout |
| *(Flint files, ~0 MB)* `/etc/dracut.conf.d/20-flint-keyboard.conf`, Plymouth `keyboard.png` + `keymap-render.png`, "Flint High Contrast" `.colors`, translated `Name[xx]` for the 4 renamed apps | — | Boot keyboard fix, layout indicator, high contrast, translated names |
| **Total** | **≈ +471 MB** (≈ +386 MB for languages, 78 accessibility, 7 fonts) | about 4% of the 11 GiB image, less after zstd |

**Deliberately not added:**
- `locales-all` (231 MB): generate on demand instead.
- `mythes-*` (+92 MB for 9 languages) and `libreoffice-help-*` (~33 MB each):
  later, through "Add a language".
- `maliit-keyboard` (+202 MB).
- `fonts-noto-cjk-extra` (+210 MB) and `fonts-noto-extra`/`-ui-extra` (+397 MB).
- `ibus*`: Fcitx covers the same ground better on Plasma.
- `brltty` (+22 MB): braille displays. It also tends to grab common USB-serial
  chips (CH340/CP210x). Make it an optional add later.
- `kmag`, `kmousetool`: X11-era tools that KWin's built-ins replace.
- `task-*-desktop`: they recommend blocked Firefox packages. Flint's own table
  replaces them.

**Settings to ship:**
- `/etc/xdg/kdeglobals` stays as is.
- `user-setup`: `Meta+Space` = next layout.
- When an IM language is chosen (wizard): user `kwinrc [Wayland] InputMethod=…Fcitx5.desktop`
  and `XMODIFIERS=@im=fcitx` in `flint-desktop.sh`.
- Kiosk session env: `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1`. Qt Virtual Keyboard
  only when the user turns it on.
- `/etc/papersize` from the country.

---

## 7. The wizard's language / keyboard / region step

Two screens, with Next as the only click most people need on the second:

**Screen 1: "Choose your language"** (the very first wizard screen)
- A list of every language Plasma ships, each written in its own language
  ("Deutsch", "日本語", "العربية"), with a search box that matches both the
  English and the native name. Default selection: English (United States),
  because nothing reliable tells Flint the user's language before this. The
  firmware's `PlatformLang` usually says en-US regardless, and USB keyboards
  don't report their layout.
- Partly translated languages carry the note "Some parts of Flint will appear
  in English". Languages outside the preinstalled 34 carry "Office spelling for
  this language can be added later when you're online".
- Selecting a language switches the wizard to it at once (Qt retranslate).
  RTL languages mirror the wizard.
- The accessibility button sits in the corner from this screen on.

**Screen 2: "Your region and keyboard"**, three pre-filled rows, each with a
"Change" link:
1. **Country / region.** Guessed from the language's most likely country
   (CLDR "likely subtags": de→Germany, pt→Brazil, es→Spain, ar→Egypt,
   en→United States, zh-Hans→China, zh-Hant→Taiwan). The wizard asks outright
   only when the guess is weak, e.g. for English, Spanish, Portuguese, French
   and Arabic, show the top 3–5 countries as buttons.
   The country also sets **time zone** (a city dropdown appears only for
   multi-zone countries), **formats** (one summary line, e.g.
   "24-hour clock · weeks start Monday · 1.234,56 € · A4") and **paper size**.
2. **Keyboard.** Guessed from language + country (de-DE→German,
   de-CH→Swiss German, fr-FR→French AZERTY, fr-CA→Canadian French,
   en-GB→UK, pt-BR→Brazilian ABNT2, ru→English (US) + Russian, …). Debian's
   console-setup/keyboard-configuration language→layout defaults are a ready
   source. Under it: **"Type here to test your keyboard"**, plus "Add another
   keyboard" and a "US-International (dead keys)" choice. For non-Latin layouts,
   one sentence: "Your startup password is typed on the English (US) keyboard."
   When more than one layout is set: "Switch with Windows key + Space."
3. **Typing Chinese / Japanese / Korean / Vietnamese / Indic.** Shown only for
   those languages, already ticked: "Use the Pinyin input method" (etc.).

**On Finish (privileged helper, offline):**
`locale-gen` for the chosen locale(s) → `localectl set-locale` →
`/etc/default/keyboard` + `setupcon --save` + `localectl set-x11-keymap` →
`timedatectl set-timezone` → `/etc/papersize` → user's `plasma-localerc`,
`kxkbrc`, `kwinrc` (IM), `kaccessrc`, AccountsService language → initramfs
rebuild (already planned), which now includes `/etc/default/keyboard`.

Order matters: the keyboard is settled **before** the password step, and the
password fields force layout 1 (see §2).

---

## 8. Known gaps to accept for v1

1. **No speech, zoom or on-screen keyboard at the boot password prompt.**
   Plymouth can't speak, and adding audio to the initramfs is heavy. Blind users
   type blind; tablets without a keyboard can't unlock Flint.
2. **SDDM has no screen reader.** It's rarely seen thanks to auto-login.
3. **Partly translated desktops** for Vietnamese, Hindi, Thai, Persian, Bengali
   and others: that's upstream KDE's state.
4. **Boot screen and GRUB text stay English or wordless.** Signed GRUB has no
   fonts, and Plymouth carries only Latin, Greek and Cyrillic fonts.
5. ~~Text-mode Plymouth fallback uses the US layout.~~ Fixed by design:
   W0.2 showed the graphical and text prompts both read the VT keymap that
   `91flint-unlock` loads, and both unlocked with de, fr, es, gb, pl and tr.
   The text prompt shows no layout indicator and no hints; W0.2 saw it
   instead of the theme in 3 of 13 graphical boots, W1.8 in 2 of 35 BIOS
   boots (a timing race inside Plymouth; decision D9).
6. **Orca on Plasma 6.3:** no Caps Lock announcements, and web structural
   navigation keys are off until Plasma 6.4, which isn't in trixie or backports.
7. **Mouse keys on Wayland** may be missing (6.4 feature).
8. **No automatic time zone** when travelling: change it in Settings.
9. **LibreOffice help is online** (opens the browser) unless a help pack is added.
10. **Languages outside the 34** get KDE and app translations immediately, but
    LibreOffice menus and spelling only after "Add a language" online.

---

## 9. Test checklist

Run on a built image in all three boot modes unless noted.

- [ ] **LA-1** **Boot keyboard:** pick German in the wizard, set a password containing
      `z y ü @`, reboot. The Plymouth prompt accepts it and shows "DE".
      Repeat with French AZERTY and with Russian (`us,ru`: typed in Latin).
- [ ] **LA-2** `lsinitrd /boot/initrd.img-* | grep etc/default/keyboard` finds the file
      after the wizard and after a kernel update.
- [ ] **LA-3** Layout switching: Meta+Space cycles layouts in Dolphin, Brave, Signal and
      LibreOffice. The tray indicator appears only with 2+ layouts.
- [ ] **LA-4** Lock screen (Meta+L) uses the session layout.
- [ ] **LA-5** Fcitx: in zh-CN, Pinyin works in KWrite, LibreOffice, Brave, Signal and
      Element, with the candidate window in the right place. Note whether
      Brave/Electron need `--enable-wayland-ime`. Japanese Mozc, Korean Hangul,
      Vietnamese Unikey Telex, Hindi m17n.
- [ ] **LA-6** CJK glyph forms: 直 and 骨 render as Chinese forms in zh-CN and Japanese
      forms in ja, in Plasma and in Brave.
- [ ] **LA-7** Arabic and Hebrew: the desktop and taskbar mirror, the SDDM theme mirrors
      (after the fix), mixed Arabic/Latin text in Writer is correct. Thai and
      Devanagari shaping in KWrite and Brave.
- [ ] **LA-8** Locale: `/etc/locale.conf` and `/etc/default/locale` agree after
      `localectl set-locale`. SDDM's clock and the Plasma clock use the chosen
      formats. en-US shows 12 h/Sunday, en-GB 24 h/Monday.
- [ ] **LA-9** Region & Language page: choosing a new language generates the locale
      after a password prompt, offline.
- [ ] **LA-10** LibreOffice opens in the chosen language with spelling on. A
      non-preinstalled language (e.g. Swahili) falls back to English menus.
- [ ] **LA-11** Renamed apps show translated names (App Store, Files…) in German and
      Japanese.
- [ ] **LA-12** Paper: a new printer queue defaults to Letter for US and A4 for Germany.
      A new Writer document matches.
- [ ] **LA-13** Brave: UI language follows the system. Find out where spell-check
      dictionaries are downloaded from and whether a policy should preset them.
- [ ] **LA-14** Flatpak: after switching language and running Update, a Flathub app shows
      the new language.
- [ ] **LA-15** Orca: Ctrl+Win+Enter and Meta+Alt+S start it in the wizard. It reads every
      wizard control. It reads the Plasma panel and Start menu, also when turned
      on *after* login (Qt bug check). It works on the lock screen.
- [ ] **LA-16** Zoom (Meta+=), colour-blind filter, sticky keys, slow keys and bounce keys
      on Wayland. Mouse keys: record whether present.
- [ ] **LA-17** Qt Virtual Keyboard: usable for every wizard field, including the password.
- [ ] **LA-18** High-contrast scheme: all wizard and System Settings text ≥ 7:1.
- [ ] **LA-19** HiDPI laptop (≥ 200% scale): wizard, SDDM and Plymouth are readable, and
      the password box is visible (contrast fix).

---

## Sources

- Debian package indexes (trixie, trixie-updates, trixie-security, trixie-backports), deb.debian.org / security.debian.org, read 2026-12-10. Sizes and dependencies above are computed from these.
- [glibc-supported]: https://sources.debian.org/src/glibc/2.41-12+deb13u5/localedata/SUPPORTED
- [pw-files]: https://packages.debian.org/trixie/amd64/plasma-workspace/filelist (`plasma-localegen-helper`)
- [pwd-files]: https://packages.debian.org/trixie/all/plasma-workspace-data/filelist
- [kde-stats]: https://l10n.kde.org/stats/gui/stable-kf6/toplist/ and team pages, e.g. https://l10n.kde.org/stats/gui/stable-kf6/team/ja/
- [localed]: https://sources.debian.org/src/systemd/257.13-1~deb13u1/src/locale/localed-util.c
- [ply-patch]: https://sources.debian.org/src/plymouth/24.004.60-5/debian/patches/fallback-etc-default-keyboard.patch
- [ply-dm]: https://sources.debian.org/src/plymouth/24.004.60-5/src/libply-splash-core/ply-device-manager.c
- [ply-hook]: https://sources.debian.org/src/plymouth/24.004.60-5/debian/local/plymouth.hook
- [ply-pop]: https://sources.debian.org/src/plymouth/24.004.60-5/scripts/plymouth-populate-initrd.in
- [ply-twostep]: https://sources.debian.org/src/plymouth/24.004.60-5/src/plugins/splash/two-step/plugin.c
- [ply-icon]: https://sources.debian.org/src/plymouth/24.004.60-5/src/libply-splash-graphics/ply-keymap-icon.c
- [dracut-i18n]: https://sources.debian.org/src/dracut/106-6/modules.d/10i18n/module-setup.sh (and `45plymouth/module-setup.sh`)
- [kbd-files]: https://packages.debian.org/trixie/amd64/kbd/filelist
- [fcitx-wayland]: https://fcitx-im.org/wiki/Using_Fcitx_5_on_Wayland
- [kwin-im]: https://sources.debian.org/src/kwin/4:6.3.6-1+deb13u1/src/inputmethod.cpp
- [kwin-plugins]: https://sources.debian.org/src/kwin/4:6.3.6-1+deb13u1/src/plugins/ (and `src/a11ykeyboardmonitor.cpp`)
- [kcm-access]: https://sources.debian.org/src/plasma-desktop/4:6.3.6-1/kcms/access/
- [kaccess]: https://sources.debian.org/src/plasma-desktop/4:6.3.6-1/kaccess/kaccess.cpp
- [breeze-colors]: https://sources.debian.org/src/breeze/4:6.3.5-1/colors/
- [noto-core-files]: https://packages.debian.org/trixie/all/fonts-noto-core/filelist
- [noto-cjk-files]: https://packages.debian.org/trixie/all/fonts-noto-cjk/filelist
- [pl61]: https://kde.org/announcements/plasma/6/6.1.0/
- [pl62]: https://kde.org/announcements/plasma/6/6.2.0/
- [pl63]: https://kde.org/announcements/plasma/6/6.3.0/
- [pl64]: https://kde.org/announcements/plasma/6/6.4.0/
- [bug507545]: https://bugs.kde.org/show_bug.cgi?id=507545
- [bug506445]: https://mail.kde.org/pipermail/unassigned-bugs/2025-July/067776.html
- [rh2320043]: https://bugzilla.redhat.com/show_bug.cgi?id=2320043
- KDE commit "kcmaccess: Allow configuring Orca on Wayland": https://commits.kde.org/plasma-desktop/923e797209a3799cb600f9b39abff3558fa8f959
- [chrome140]: https://omgubuntu.co.uk/2025/08/chrome-140-wayland-auto-detection-linux
- [brave-ozone]: https://community.brave.app/t/brave-on-wayland-should-have-the-preferred-ozone-platform-flag-set-to-auto-by-default/554523
- Arch Wiki, Chromium (Wayland IME flags): https://wiki.archlinux.org/title/Chromium

[glibc-supported]: https://sources.debian.org/src/glibc/2.41-12+deb13u5/localedata/SUPPORTED
[pw-files]: https://packages.debian.org/trixie/amd64/plasma-workspace/filelist
[pwd-files]: https://packages.debian.org/trixie/all/plasma-workspace-data/filelist
[kde-stats]: https://l10n.kde.org/stats/gui/stable-kf6/toplist/
[localed]: https://sources.debian.org/src/systemd/257.13-1~deb13u1/src/locale/localed-util.c
[ply-patch]: https://sources.debian.org/src/plymouth/24.004.60-5/debian/patches/fallback-etc-default-keyboard.patch
[ply-dm]: https://sources.debian.org/src/plymouth/24.004.60-5/src/libply-splash-core/ply-device-manager.c
[ply-hook]: https://sources.debian.org/src/plymouth/24.004.60-5/debian/local/plymouth.hook
[ply-pop]: https://sources.debian.org/src/plymouth/24.004.60-5/scripts/plymouth-populate-initrd.in
[ply-twostep]: https://sources.debian.org/src/plymouth/24.004.60-5/src/plugins/splash/two-step/plugin.c
[ply-icon]: https://sources.debian.org/src/plymouth/24.004.60-5/src/libply-splash-graphics/ply-keymap-icon.c
[dracut-i18n]: https://sources.debian.org/src/dracut/106-6/modules.d/10i18n/module-setup.sh
[kbd-files]: https://packages.debian.org/trixie/amd64/kbd/filelist
[fcitx-wayland]: https://fcitx-im.org/wiki/Using_Fcitx_5_on_Wayland
[kwin-im]: https://sources.debian.org/src/kwin/4:6.3.6-1+deb13u1/src/inputmethod.cpp
[kwin-plugins]: https://sources.debian.org/src/kwin/4:6.3.6-1+deb13u1/src/plugins/
[kcm-access]: https://sources.debian.org/src/plasma-desktop/4:6.3.6-1/kcms/access/
[kaccess]: https://sources.debian.org/src/plasma-desktop/4:6.3.6-1/kaccess/kaccess.cpp
[breeze-colors]: https://sources.debian.org/src/breeze/4:6.3.5-1/colors/
[noto-core-files]: https://packages.debian.org/trixie/all/fonts-noto-core/filelist
[noto-cjk-files]: https://packages.debian.org/trixie/all/fonts-noto-cjk/filelist
[pl61]: https://kde.org/announcements/plasma/6/6.1.0/
[pl62]: https://kde.org/announcements/plasma/6/6.2.0/
[pl63]: https://kde.org/announcements/plasma/6/6.3.0/
[pl64]: https://kde.org/announcements/plasma/6/6.4.0/
[bug507545]: https://bugs.kde.org/show_bug.cgi?id=507545
[bug506445]: https://mail.kde.org/pipermail/unassigned-bugs/2025-July/067776.html
[rh2320043]: https://bugzilla.redhat.com/show_bug.cgi?id=2320043
[chrome140]: https://omgubuntu.co.uk/2025/08/chrome-140-wayland-auto-detection-linux
[brave-ozone]: https://community.brave.app/t/brave-on-wayland-should-have-the-preferred-ozone-platform-flag-set-to-auto-by-default/554523

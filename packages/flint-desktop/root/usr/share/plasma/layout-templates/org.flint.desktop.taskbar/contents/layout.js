// =============================================================================
//  The Flint taskbar: a panel laid out like the Windows 11 taskbar.
//
//    [            Start  Brave  Files  Writer  ...           tray  clock  ▌]
//
//  Plasma runs this once for each new user, on their first login (the Flint
//  global theme's first-login layout calls it). It's also offered in
//  "Add Panel > Flint Taskbar" (right-click the desktop > Enter Edit Mode),
//  so a deleted taskbar can be brought back.
//
//  This is Plasma's desktop scripting API, in JavaScript:
//  https://develop.kde.org/docs/plasma/scripting/
// =============================================================================

// ---- The pinned apps ---------------------------------------------------------
// These appear, in this order, as the Start menu's pinned apps and as the
// taskbar's pinned icons. Each entry is the app's .desktop file name. To
// change the list, edit it here (packages/flint-desktop in the Flint repo);
// it applies to users created after the change. People can always pin and
// unpin apps themselves (right-click an app > Pin / Unpin).
//
// Apps that aren't installed are simply left out, so there are never broken
// icons.
var PINNED = [
    "brave-browser.desktop",          // Brave web browser
    "org.kde.dolphin.desktop",        // Files
    "libreoffice-writer.desktop",     // LibreOffice Writer
    "me.proton.Mail.desktop",         // Proton Mail (Flatpak)
    "signal-desktop.desktop",         // Signal
    "org.kde.discover.desktop",       // App Store
    "systemsettings.desktop",         // Settings
];

var pinned = [];
for (var i = 0; i < PINNED.length; i++) {
    if (applicationExists(PINNED[i])) {
        pinned.push(PINNED[i]);
    } else {
        print("Flint taskbar: " + PINNED[i] + " is not installed; not pinning it");
    }
}

// ---- The panel -----------------------------------------------------------------
var panel = new Panel;
panel.location = "bottom";
// Windows 11's taskbar is 48 px tall at normal size; gridUnit is Plasma's
// size unit (18 px with the default font), so this scales with the font size.
panel.height = 2 * Math.round(gridUnit * 2.67 / 2);
// Full width and attached to the screen edge, like Windows (Plasma's own
// default is a "floating" panel with a gap around it).
try {
    panel.floating = false;
} catch (e) {
    print("Flint taskbar: this Plasma can't set floating: " + e);
}

// A flexible space on each side centres the Start button and the app icons.
// (Two flexible spaces in one panel automatically centre what's between them.)
panel.addWidget("org.kde.plasma.panelspacer");

// ---- Start button (Kickoff) ------------------------------------------------------
var start = panel.addWidget("org.kde.plasma.kickoff");
start.currentConfigGroup = ["Shortcuts"];
start.writeConfig("global", "Alt+F1");      // the Windows key alone also opens it
start.currentConfigGroup = ["General"];
start.writeConfig("icon", "flint");          // the Flint mark (flint-theme)
start.writeConfig("favorites", pinned);      // pinned apps, shown first
start.writeConfig("favoritesDisplay", 0);    // pinned apps as a grid
start.writeConfig("applicationsDisplay", 1); // "All applications" as a list
start.writeConfig("showActionButtonCaptions", true);

// ---- Task manager: icons only, pinned apps first ---------------------------------
var tasks = panel.addWidget("org.kde.plasma.icontasks");
tasks.currentConfigGroup = ["General"];
tasks.writeConfig("launchers", pinned.map(function (id) { return "applications:" + id; }));

panel.addWidget("org.kde.plasma.panelspacer");

// ---- Right side: tray (network, sound, battery...), clock, show desktop ----------
panel.addWidget("org.kde.plasma.systemtray");

var clock = panel.addWidget("org.kde.plasma.digitalclock");
clock.currentConfigGroup = ["Appearance"];
clock.writeConfig("showDate", true);
clock.writeConfig("dateFormat", "shortDate");

// The thin "show desktop" strip in the far right corner, like Windows.
panel.addWidget("org.kde.plasma.showdesktop");

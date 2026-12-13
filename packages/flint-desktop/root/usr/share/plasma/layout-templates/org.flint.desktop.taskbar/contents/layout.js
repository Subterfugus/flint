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
// The taskbar's pinned icons, in order. Each entry is the app's .desktop file
// name. Don't edit the list here: it's filled in from
// packages/flint-desktop/root/usr/share/flint/pinned-apps when the package is
// built (packages/flint-desktop/prepare.sh), and the Start menu gets the same
// list from that file (/usr/lib/flint/pin-apps).
//
// Apps that aren't installed are simply left out, so there are never broken
// icons.
var PINNED = [
    // @PINNED_APPS@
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
// A new panel lands on the screen in use, but Plasma notes the main one (number 0),
// and then it would jump there at the next sign-in. So: the first taskbar goes on the
// main screen; one added later stays where it is, and going to the main screen and
// back writes that down. (Other screens get theirs from the KWin script flint-taskbars.)
var here = panels().length > 1 ? panel.screen : 0;
panel.screen = 0;
if (here > 0) {
    panel.screen = here;
}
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
// The Start menu's pinned apps. Kickoff actually reads its pinned list before
// this line runs, from its built-in default, which /usr/lib/flint/pin-apps
// sets to the same list; this records it in the user's settings as well.
start.writeConfig("favorites", pinned);
start.writeConfig("favoritesDisplay", 0);    // pinned apps as a grid
start.writeConfig("applicationsDisplay", 1); // "All applications" as a list
start.writeConfig("showActionButtonCaptions", true);
// The buttons at the bottom: Lock, Sleep, Restart, Shut Down (decision K7).
// primaryActions 2 = "custom": exactly the systemFavorites list; the rest
// (Log Out) is under "More". "Switch user" is switched off system-wide
// (/etc/xdg/kdeglobals, [KDE Action Restrictions]).
start.writeConfig("systemFavorites", ["lock-screen", "suspend", "reboot", "shutdown"]);
start.writeConfig("primaryActions", 2);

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

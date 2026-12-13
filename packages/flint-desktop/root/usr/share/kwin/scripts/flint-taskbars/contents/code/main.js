// =============================================================================
//  A taskbar on every screen, as on Windows (SPEC section 10; first real-PC trial,
//  2026-12-12, point 1: the second screen had none).
//
//  Plasma puts Flint's taskbar (the org.flint.desktop.taskbar layout) on the main
//  screen only, and never adds one when a screen is plugged in. KWin, which runs
//  this script, knows when that happens. It then asks the desktop (plasmashell) to
//  run ADD, which makes a smaller taskbar for each new screen: Start, the apps,
//  clock. The network, sound and battery icons stay on the main one.
//
//  Each screen NUMBER gets one once: ~/.config/flint-taskbarsrc counts them. So a
//  taskbar somebody removes stays removed, and one whose screen is unplugged is
//  kept by Plasma and comes back with the screen.
//
//  It can't be done beforehand: at sign-in Plasma moves the panel of a screen that
//  isn't there to the main one.
// =============================================================================

// Runs inside plasmashell (https://develop.kde.org/docs/plasma/scripting/).
// Answers "done" or "wait" (the desktop isn't complete yet).
const ADD = `
var memory = ConfigFile("flint-taskbarsrc", "Taskbars");
var made = Math.max(1, parseInt(memory.readEntry("made")) || 1);

function tasksOf(panel) {
    return panel.widgets().filter(function (w) {
        return w.type === "org.kde.plasma.icontasks" || w.type === "org.kde.plasma.taskmanager";
    })[0];
}

function add(screen, main) {
    var panel = new Panel;
    // A new panel lands on the screen in use, but Plasma notes the main one. Going
    // there and back writes down the right one; otherwise it moves at the next sign-in.
    panel.screen = 0;
    panel.screen = screen;
    if (panel.screen !== screen) {
        panel.remove();
        return false;
    }
    panel.location = main.location;
    panel.height = main.height;
    try {
        panel.floating = main.floating;
    } catch (e) {}

    panel.addWidget("org.kde.plasma.panelspacer");
    var start = panel.addWidget("org.kde.plasma.kickoff");
    start.currentConfigGroup = ["General"];
    start.writeConfig("icon", "flint");
    start.writeConfig("favoritesDisplay", 0);
    start.writeConfig("applicationsDisplay", 1);
    start.writeConfig("showActionButtonCaptions", true);
    start.writeConfig("systemFavorites", ["lock-screen", "suspend", "reboot", "shutdown"]);
    start.writeConfig("primaryActions", 2);

    // The same pinned apps as on the main taskbar now.
    var from = tasksOf(main);
    from.currentConfigGroup = ["General"];
    var tasks = panel.addWidget("org.kde.plasma.icontasks");
    tasks.currentConfigGroup = ["General"];
    tasks.writeConfig("launchers", from.readConfig("launchers"));

    panel.addWidget("org.kde.plasma.panelspacer");
    var clock = panel.addWidget("org.kde.plasma.digitalclock");
    clock.currentConfigGroup = ["Appearance"];
    clock.writeConfig("showDate", true);
    clock.writeConfig("dateFormat", "shortDate");
    panel.addWidget("org.kde.plasma.showdesktop");
    return true;
}

var all = panels();
var main = all.filter(function (p) { return p.screen === 0 && tasksOf(p); })[0];
var answer = main ? "done" : "wait";
if (main) {
    for (var i = made; i < screenCount; i++) {
        if (!all.some(function (p) { return p.screen === i && tasksOf(p); }) && !add(i, main)) {
            answer = "wait";
            break;
        }
        made = i + 1;
        memory.writeEntry("made", made);
    }
    if (screenCount < SCREENS) {
        answer = "wait";
    }
}
print(answer);
`;

const EVERY = 3000;     // ms between two questions
const TRIES = 60;       // the desktop may take minutes to appear from a slow stick
const PATIENCE = 10;    // ask again if there's no answer for so many rounds

const timer = new QTimer();
timer.interval = EVERY;
let left = 0;
let waiting = 0;

function ask() {
    if (waiting > 0) {
        waiting--;
        return;
    }
    const screens = workspace.screens.length;
    if (screens < 2 || left-- <= 0) {
        timer.stop();
        return;
    }
    waiting = PATIENCE;
    callDBus("org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell", "evaluateScript",
             "var SCREENS = " + screens + ";" + ADD, function (answer) {
        waiting = 0;
        if (String(answer).trim() === "done") {
            timer.stop();
        }
    });
}

function begin() {
    left = TRIES;
    waiting = 0;
    if (workspace.screens.length > 1) {
        timer.start();
    }
}

timer.timeout.connect(ask);
workspace.screensChanged.connect(begin);
begin();

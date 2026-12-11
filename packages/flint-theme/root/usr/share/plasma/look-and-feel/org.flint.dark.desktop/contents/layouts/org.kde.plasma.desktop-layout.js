// Flint's first-login desktop. Plasma runs this once for each new user, the
// first time they log in (when they don't have a desktop layout yet). It is
// part of the Flint global theme, because Plasma takes the first-login layout
// from the global theme named in /etc/xdg/kdeglobals (LookAndFeelPackage).
// The light global theme has an identical copy.
//
// 1. Every desktop shows the Flint wallpaper (a package with a light and a
//    dark picture; Plasma picks the right one for the colour scheme).
// 2. The taskbar comes from the "Flint taskbar" panel template in the
//    flint-desktop package, which is where the Windows 11 layout and the
//    pinned apps are defined. Without flint-desktop, Plasma's normal panel is
//    used instead.

var allDesktops = desktops();
for (var i = 0; i < allDesktops.length; i++) {
    var desktop = allDesktops[i];
    desktop.wallpaperPlugin = "org.kde.image";
    desktop.currentConfigGroup = ["Wallpaper", "org.kde.image", "General"];
    desktop.writeConfig("Image", "/usr/share/wallpapers/Flint/");
}

// loadTemplate() answers false if the template isn't installed.
var loaded = false;
try {
    loaded = loadTemplate("org.flint.desktop.taskbar");
} catch (e) {
    loaded = false;
}
if (!loaded) {
    loadTemplate("org.kde.plasma.desktop.defaultPanel");
}

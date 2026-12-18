pragma Singleton

// Every text of first setup, in the order the screens come. To correct a text,
// change it here; nothing else has words in it, except the sentences about how
// good a password is (/usr/lib/flint/password_rules.py, shared with the
// Password app).
//
// English only for now (decision O6); qsTr() lets them be translated later.
// %1 and %2 are filled in by the program.
import QtQuick

QtObject {
    // ---- On every screen ----
    readonly property string windowTitle: qsTr("Flint setup")
    readonly property string back: qsTr("Back")
    readonly property string next: qsTr("Next")
    readonly property string cancel: qsTr("Cancel")
    readonly property string close: qsTr("Close")
    readonly property string search: qsTr("Type to search")
    readonly property string nothingFound: qsTr("Nothing found. Try fewer letters.")
    readonly property string oneMoment: qsTr("One moment…")
    readonly property string shutDown: qsTr("Shut down")
    readonly property string restart: qsTr("Restart")
    readonly property string step: qsTr("Step %1 of %2")

    // ---- Shut down / Restart, at the bottom of every screen ----
    readonly property string shutDownTitle: qsTr("Shut down now?")
    readonly property string restartTitle: qsTr("Restart now?")
    readonly property string powerBody: qsTr("That's fine at any time. Setup carries on when you start Flint again.")
    readonly property string powerBodyEarly: qsTr("That's fine. Flint keeps the language and keyboard you chose. If you already chose a password, you'll be asked for it again.")

    // ---- Accessibility, at the bottom of every screen ----
    readonly property string access: qsTr("Accessibility")
    readonly property string accessTitle: qsTr("Make setup easier to use")
    readonly property string textSize: qsTr("Text size")
    readonly property string textNormal: qsTr("Normal")
    readonly property string textLarge: qsTr("Large")
    readonly property string textLargest: qsTr("Largest")
    readonly property string highContrast: qsTr("High contrast")
    readonly property string screenReader: qsTr("Screen reader (reads the screen aloud)")
    readonly property string screenReaderKeys: qsTr("You can also press Ctrl + Windows + Enter on any screen.")
    readonly property string touchKeyboard: qsTr("On-screen keyboard")
    readonly property string touchKeyboardNote: qsTr("The screen goes dark for a moment when you switch this.")
    // Spoken once, if nobody touches anything on the first screen.
    readonly property string readerHint: qsTr("Welcome to Flint. To turn on the screen reader, press Control, Windows and Enter.")

    // ---- Starting ----
    readonly property string connectingTitle: qsTr("One moment…")
    readonly property string connectingBody: qsTr("Flint is getting ready.")
    readonly property string lostBody: qsTr("This is taking longer than it should. Restarting usually helps. Nothing is lost.")

    // ---- 1 Language ----
    readonly property string languageTitle: qsTr("Welcome to Flint. Choose your language.")
    readonly property string languageBody: qsTr("Your desktop and apps will use it. These setup screens are in English.")
    readonly property string languagePartly: qsTr("Some parts of Flint will appear in English.")

    // ---- 2 Country ----
    readonly property string countryTitle: qsTr("Where are you?")
    readonly property string countryBody: qsTr("Flint uses this for your keyboard, the clock, and how dates and numbers look.")

    // ---- 3 Keyboard ----
    readonly property string keyboardTitle: qsTr("Which keyboard do you have?")
    readonly property string keyboardBody: qsTr("The most likely one is already chosen. You can try it on the next screen.")
    readonly property string keyboardMore: qsTr("Show every kind of keyboard")
    readonly property string keyboardLoading: qsTr("Looking up keyboards…")
    readonly property string keyboardBoot: qsTr("You'll type your password on the %1 keyboard. On the desktop, Windows + Space switches between the two.")

    // ---- 3 Keyboard: try it ----
    readonly property string tryTitle: qsTr("Try your keyboard")
    readonly property string tryBody: qsTr("Type a few letters, numbers and signs. Do the right ones appear?")
    readonly property string tryName: qsTr("Keyboard: %1")
    readonly property string tryField: qsTr("Type here")
    readonly property string tryYes: qsTr("Yes, they're right")
    readonly property string tryNo: qsTr("No, choose another keyboard")

    // ---- 4 Password ----
    readonly property string passwordTitle: qsTr("Choose a password")
    readonly property string passwordBody: qsTr("You'll type it every time Flint starts. It locks the whole stick: if you forget it, nobody can get your files back, not even with help. (You can make a recovery key after setup.)")
    readonly property string passwordAgainNeeded: qsTr("Setup stopped before your password was tested, so please choose it again. It can be the same one.")
    readonly property string passwordField: qsTr("Password")
    readonly property string passwordRepeat: qsTr("The same password again")
    readonly property string passwordSuggest: qsTr("Suggest one")
    readonly property string passwordSuggestAgain: qsTr("Suggest another")
    readonly property string passwordSuggestNote: qsTr("Four random words, with spaces between them. Keep them on paper, away from the stick, until you know them by heart.")
    readonly property string passwordShow: qsTr("Show")
    readonly property string passwordHide: qsTr("Hide")
    readonly property string passwordKeyboard: qsTr("Keyboard: %1. Tip: plain letters, numbers and spaces are easiest to type on any computer.")
    readonly property string passwordDifferent: qsTr("The two passwords don't match.")
    readonly property string capsLock: qsTr("Caps Lock is on.")
    readonly property string numberPad: qsTr("Use the number keys above the letters. The number pad may not work when Flint starts.")
    readonly property string strength: qsTr("Password strength")

    // ---- Before every restart: what if Windows starts (%1: the key, from setup_flow.py) ----
    readonly property string windowsTitle: qsTr("If Windows starts instead of Flint")
    readonly property string windowsBody: qsTr("Many PCs do that. Nothing is lost. In Windows, choose Restart, and as soon as the screen goes dark, tap %1 over and over until a menu appears. Then choose your Flint stick.")
    readonly property string windowsOther: qsTr("Many PCs do that. Nothing is lost. In Windows, choose Restart, and as soon as the screen goes dark, tap F12 over and over until a menu appears. Then choose your Flint stick. If F12 does nothing, do the same with Esc, F10, F11 or F9.")
    readonly property string windowsSurface: qsTr("Nothing is lost. Shut Windows down. Then hold the Volume Down button while you press the power button, until Flint starts.")
    readonly property string windowsMac: qsTr("Nothing is lost. Restart the Mac and hold the Option (⌥) key until you see a row of disks. Then choose your Flint stick.")

    // ---- Before every restart in setup, with the screen reader or the on-screen keyboard on (SPEC, "v1 limits") ----
    readonly property string aidsTitle: qsTr("Before you restart")
    readonly property string aidsReader: qsTr("The start-up password screen can't speak. Wait about a minute after the restart, type your password and press Enter. Then the screen reader comes back on by itself.")
    readonly property string aidsTouch: qsTr("The start-up password screen has no on-screen keyboard. Plug in a keyboard now, to type your password there. Then the on-screen keyboard comes back by itself.")
    readonly property string aidsBoth: qsTr("The start-up password screen can't speak and has no on-screen keyboard. Plug in a keyboard now. Wait about a minute after the restart, type your password and press Enter. Then the screen reader and the on-screen keyboard come back by themselves.")

    // ---- 5 Check ----
    readonly property string checkTitle: qsTr("Let's make sure your password works")
    readonly property string checkBody: qsTr("Flint will restart. When it starts again, type your password on the start-up screen and press Enter.\n\nIf it doesn't work after 3 tries, Flint restarts and brings you back here. Nothing is lost.")
    readonly property string checkButton: qsTr("Restart now")
    readonly property string slowPortTitle: qsTr("This stick is plugged into a slow USB port")
    readonly property string slowPortBody: qsTr("Securing it will take about an hour here. In a faster port (usually blue inside, or marked SS) it takes 5 to 30 minutes.\n\nTo move it: shut down, plug the stick into another port, and start Flint again. Flint keeps your language and keyboard, and asks for your password again. Or just continue here with “Restart now”.")
    readonly property string slowPortButton: qsTr("Shut down to move it")
    readonly property string slowStickTitle: qsTr("This is a slower kind of stick")
    readonly property string slowStickBody: qsTr("Securing it will take about an hour, whichever USB port it's in. You don't have to stay with it.")

    // ---- 5 Check: getting ready for it ----
    readonly property string preparingTitle: qsTr("Getting ready…")
    readonly property string preparingBody: qsTr("This takes 1 to 5 minutes. Then Flint restarts by itself and asks for your new password.\n\nPlease leave the stick plugged in until then.")
    readonly property string restartingTitle: qsTr("Restarting…")
    readonly property string restartingBody: qsTr("When Flint asks for your password, type it and press Enter.")
    readonly property string restartNeededTitle: qsTr("Flint needs to restart")
    readonly property string restartNeededBody: qsTr("Everything is ready to test your password. Restart, then type the password you chose.")

    // ---- 5 Check: it failed ----
    readonly property string failedTitle: qsTr("Your password didn't work")
    readonly property string failedBody: qsTr("Flint didn't get the right password on the start-up screen. This can happen with a typing mistake, with Caps Lock on, with accented letters, or on a different keyboard. Nothing is lost.\n\nYour start-up keyboard is %1.")
    readonly property string failedRetry: qsTr("Try again")
    readonly property string failedOther: qsTr("Choose a different password")

    // ---- 6 Securing: the line at the top ----
    readonly property string securingStarting: qsTr("Getting ready to secure your stick…")
    readonly property string securing: qsTr("Securing your stick")
    readonly property string securingAgain: qsTr("Carrying on securing your stick")
    readonly property string securingEnd: qsTr("Finishing securing… This can take a few minutes.")
    readonly property string securingChecking: qsTr("Checking the stick after the interruption…")
    readonly property string securingTesting: qsTr("Checking how much your stick really holds…")
    readonly property string securingGrowing: qsTr("Getting the rest of the stick ready for your files…")
    readonly property string secured: qsTr("Your stick is secured.")
    readonly property string guess: qsTr("this takes about 5 to 30 minutes")
    readonly property string guessSlow: qsTr("this takes about an hour")
    readonly property string pullIsSafe: qsTr("If the stick comes out or the power goes off, nothing is lost: Flint carries on the next time it starts.")

    // ---- 6 About you: name ----
    readonly property string nameTitle: qsTr("What's your name?")
    readonly property string nameBody: qsTr("Flint is securing your stick now. Meanwhile, it has a few questions. Your name appears in the Start menu and stays on this stick.")
    readonly property string nameBodySecured: qsTr("A few questions and you're done. Your name appears in the Start menu and stays on this stick.")
    readonly property string nameField: qsTr("Your name")
    readonly property string nameAccount: qsTr("Your files will be in a folder called “%1”.")
    readonly property string nameChange: qsTr("Change the folder's name")
    readonly property string nameUser: qsTr("Folder name (small letters a to z, and numbers)")
    readonly property string nameKeyboard: qsTr("Switch keyboard")

    // ---- 6 About you: place and time ----
    readonly property string placeTitle: qsTr("Is this where you are?")
    readonly property string placeBody: qsTr("It sets your clock, and how dates and numbers look.")
    readonly property string placeChange: qsTr("Choose another country")
    readonly property string placeKeep: qsTr("Use this country")
    readonly property string placeZones: qsTr("Which place has the same time as you?")
    readonly property string placeOneZone: qsTr("Your clock will show the time in %1.")
    readonly property string placeExample: qsTr("Dates and numbers will look like this:  %1")

    // ---- 6 About you: look ----
    readonly property string lookTitle: qsTr("Choose how Flint looks")
    readonly property string lookBody: qsTr("You can change both choices later in Settings.")
    readonly property string lookDesktop: qsTr("Desktop")
    readonly property string lookStartup: qsTr("Start-up password screen")
    readonly property string lookObsidian: qsTr("Obsidian")
    readonly property string lookAfterglow: qsTr("Afterglow")
    readonly property string lookDark: qsTr("Dark")
    readonly property string lookLight: qsTr("Light")

    // ---- 6 About you: privacy ----
    readonly property string privacyTitle: qsTr("What Flint does for your privacy")
    readonly property string privacyBody: qsTr("There's nothing to choose here. This is how Flint always works.")
    readonly property var privacyPoints: [
        qsTr("Your files are locked with your password. Someone who finds the stick while Flint is shut down can't read them."),
        qsTr("Flint leaves the drives of the computers you use it on alone."),
        qsTr("Flint sends nobody reports about you or what you do."),
        qsTr("Wi-Fi networks see a made-up address instead of the computer's real one."),
        qsTr("What Flint can't do: protect you on a computer that someone has tampered with, or hide from a network which addresses you visit. Use Flint on computers you trust.")]
    readonly property string privacyButton: qsTr("OK")

    // ---- 6 About you: all answered, still securing ----
    readonly property string waitingTitle: qsTr("Almost there")
    readonly property string waitingBody: qsTr("That's all Flint needs to know. You can leave it alone now: securing goes on by itself, and Flint won't go to sleep on its own until it's done. Keep the stick plugged in and your laptop charging. If you close the lid, securing pauses and carries on when you open it again.")
    readonly property string waitingSlow: qsTr("The stick is in a slow USB port, so this takes a while. You can still move it: shut down, plug it into a faster port (usually blue inside, or marked SS), and start Flint again. It carries on where it stopped, and asks these few questions again.")
    readonly property string waitingSlowly: qsTr("These screens may answer more slowly than usual while this runs.")
    readonly property string waitingChange: qsTr("Change my answers")

    // ---- The password once more (only if Flint couldn't keep it) ----
    readonly property string againTitle: qsTr("Type your password once more")
    readonly property string againBody: qsTr("Flint needs it to continue. It's the password you typed when Flint started.")
    readonly property string againButton: qsTr("Continue")

    // ---- Something went wrong while securing ----
    readonly property string troubleTitle: qsTr("That didn't work")
    readonly property string troubleSecure: qsTr("Flint couldn't finish securing your stick. Nothing is lost. Try again, and if that doesn't help, restart.")
    readonly property string troubleGrow: qsTr("Your stick is secured, but Flint couldn't get the rest of it ready for your files. Nothing is lost. Try again, and if that doesn't help, restart.")
    readonly property string troubleBoot: qsTr("Flint can't use the part of the stick that it starts from. If another Flint stick is plugged in, shut down, take that one out, and start again. Otherwise, restart.")
    readonly property string troubleAgain: qsTr("It keeps failing? If a restart doesn't help either, write Flint to the stick again on another computer, the same way as the first time, and start over. You lose nothing: there are no files of yours on it yet. If it fails again after that, the stick is probably faulty: use a different one.")
    readonly property string tryAgain: qsTr("Try again")

    // ---- A fake stick ----
    readonly property string fakeTitle: qsTr("This stick holds less than it says")
    readonly property string fakeBody: qsTr("It says it holds %1 GB, but it really holds less. Sticks like this are sold as fakes.\n\nFlint will work, but only with the space it already has: about 1 GB is free for your files. A genuine stick from a known brand is worth it.")
    readonly property string fakeButton: qsTr("Continue with this stick")

    // ---- 7 All set ----
    readonly property string allSetTitle: qsTr("All set")
    readonly property string allSetTitleName: qsTr("All set, %1")
    readonly property string allSetBody: qsTr("Your stick is secured. Flint will restart into your desktop.\n\nFrom now on, type your password when Flint starts.")
    readonly property string allSetReader: qsTr("The start-up password screen can't speak. Wait about a minute after the restart, type your password and press Enter. On the desktop, Ctrl + Windows + Enter turns the screen reader on.")
    readonly property string allSetTouch: qsTr("The start-up password screen has no on-screen keyboard. Keep a keyboard plugged in to type your password when Flint starts. The desktop has its own on-screen keyboard.")
    readonly property string allSetButton: qsTr("Restart into my desktop")
    readonly property string finishingTitle: qsTr("Setting things up…")
    readonly property string finishingBody: qsTr("This takes 1 to 5 minutes. Then Flint restarts, asks for your password, and opens your desktop.\n\nPlease leave the stick plugged in until then.")
    readonly property string finishFailedBody: qsTr("Flint couldn't finish the last step. Nothing is lost. Try again, and if that doesn't help, restart.")

    // ---- 8 Damaged ----
    readonly property string damagedTitle: qsTr("Flint has to be put on the stick again")
    readonly property string damagedBody: qsTr("Flint's system files were damaged when the stick lost power during setup. None of your own files are affected, because there weren't any yet.\n\nPlease write Flint to the stick again, the same way as the first time, and start over. If it happens twice, try another stick.")

    // ---- When something is refused or fails: message ID -> words ----
    function problem(id: string): string {
        switch (id) {
        case "": return ""
        case "locale": return qsTr("That language couldn't be set up. Try again, or choose another one.")
        case "keyboard": return qsTr("That keyboard couldn't be set up. Try again, or choose another one.")
        case "keyboard-latin": return qsTr("That keyboard can't type the letters a to z, which the password needs. Choose another one.")
        case "password": return qsTr("That password can't be used. Choose another one.")
        case "keys": return qsTr("Your password couldn't be put on the stick. Please type it again and try once more.")
        case "start-files":
        case "start-entry": return qsTr("Flint couldn't get ready for the restart. Please type your password again and try once more. If that doesn't help, restart.")
        case "wrong": return qsTr("That isn't the right password. Try again.")
        case "full_name": return qsTr("Type a name of up to 64 letters, without a colon, comma or equals sign.")
        case "user_name": return qsTr("The folder's name must start with a letter and have only small letters a to z and numbers.")
        case "user_name_taken": return qsTr("Flint already uses that folder name itself. Choose another one.")
        case "timezone": return qsTr("Choose a place from the list.")
        case "startup_look": return qsTr("Choose a start-up password screen.")
        case "account": return qsTr("Your account couldn't be made. Nothing is lost. Try again.")
        case "finish": return qsTr("The last step didn't work. Nothing is lost. Try again.")
        default: return qsTr("That didn't work. Try again, and if that doesn't help, restart. Nothing is lost.")
        }
    }

    // ---- Time left ----
    function timeLeft(seconds: int): string {
        if (seconds < 0)
            return ""
        if (seconds < 60)
            return qsTr("less than a minute left")
        let minutes = Math.round(seconds / 60)
        if (minutes > 15)
            minutes = Math.round(minutes / 5) * 5
        if (minutes === 1)
            return qsTr("about a minute left")
        if (minutes < 60)
            return qsTr("about %1 minutes left").arg(minutes)
        const hours = Math.floor(minutes / 60), rest = minutes % 60
        const words = hours === 1 ? qsTr("about an hour") : qsTr("about %1 hours").arg(hours)
        return rest === 0 ? qsTr("%1 left").arg(words) : qsTr("%1 and %2 minutes left").arg(words).arg(rest)
    }
}

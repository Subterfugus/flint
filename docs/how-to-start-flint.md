# How to start Flint on a PC

Flint is a whole computer system on a USB stick. You start a PC from the stick
instead of from its own disk. Flint never reads or changes the PC's own disk:
nothing you do in Flint affects Windows, and Windows is just as you left it
afterwards.

There is a one-page version of this guide to print, `flint-card.html`, in
every Flint release. Keep it with the stick, but not on it: you need it most
when the stick doesn't start or is lost.

---

## Before the first start on any PC

- **Have the PC's BitLocker recovery key ready.** BitLocker is Windows' disk
  lock; many new PCs switch it on by themselves, so the owner may not know it's
  there. Starting Flint from the one-time start menu (below) normally doesn't
  bother it, but changing the PC's start-up settings can make Windows ask for
  the recovery key the next time it starts. Put the key on another device, such
  as your phone, or on paper. For a personal Microsoft account it is at
  **aka.ms/myrecoverykey**. On a work or school PC, ask IT first.
- **Use the one-time start menu.** Never change the PC's permanent start-up
  order or its security settings to start Flint.
- **Plug Flint straight into the computer,** not into a hub, dock or keyboard.
  A blue port, or one marked "SS", is faster.
- **First start only:** don't plug in two Flint sticks that haven't been set up
  yet at the same time.

---

## Way 1: from Windows (easiest)

1. Plug in Flint.
2. Hold **Shift** and click **Start → Power → Restart**. Keep holding Shift
   until a blue screen appears.
3. Click **Use a device**, then pick the Flint stick. It may be called
   "UEFI:" and the stick's brand name.

If you don't see "Use a device", use Way 2.

## Way 2: the start menu key

1. Plug in Flint. Then **Restart** the computer. Use Restart, not Shut down:
   after a Shut down, Windows' "fast startup" can make the computer skip the
   menu.
2. As soon as the screen goes dark, tap the key for your PC over and over:

   | PC maker | Key to tap |
   |---|---|
   | Dell | F12 |
   | HP | Esc, then F9 |
   | Lenovo (most) | F12, or the small "Novo" pinhole button; ThinkPad: Enter, then F12 |
   | Acer | F12 (some models need "F12 Boot Menu" switched on in their setup screen first) |
   | ASUS | Esc on laptops, F8 on desktops |
   | MSI | F11 |
   | Gigabyte | F12 |
   | Microsoft Surface | Hold Volume Down while you press Power (not yet tried on a real Surface) |
   | Intel Mac (2017 or older) | Hold Option (⌥) while it starts |
   | Anything else | Try F12, then Esc, F10, F11 and F9 |

3. Choose the line with **"UEFI"** and your stick's name. (If there are two
   lines for the stick, the one with "UEFI" is the right one.)

---

## What you'll see

- **The first time:** Flint starts by itself and opens its setup. Follow it.
  While it says **"Securing your stick"**, don't unplug the stick. On a laptop,
  plug in the charger.
- **On later starts**, type your password and press **Enter**. On **Unlock Flint**,
  press **F2** to show or hide what you type. Anyone looking can read it while
  it's visible. Flint hides it again when you press **Enter** or pause for five
  seconds. On some laptops, hold **Fn** while pressing **F2**.

  **Using the December 16 download?** Finish setup, connect to the internet
  and install the updates offered in the App Store. Restart when prompted.
  You can keep using the same stick.

  **Obsidian** is the default. To switch to **Afterglow**, open **Startup
  screen** in Settings and click **Apply**. If setup offers both designs,
  you can choose one there too.

  <img src="images/obsidian.jpg" width="420" alt="Obsidian with an orange-edged password field to the left of a black stone">
  <img src="images/afterglow.jpg" width="420" alt="Afterglow with a centered password field over a lake at sunset">

  Earlier releases and computers using the fallback screen may show the
  [orange Flint logo and password box](images/password.png) or a text prompt.
  Type your password and press **Enter** as usual. The password stays hidden.

- **When you're done:** shut down from Flint's Start menu, and pull the stick out
  when the computer is off. Then start the computer normally. In an emergency you
  can pull the stick out while Flint runs: Flint clears the computer's memory, shows
  that on the screen and switches off, but your last work can be lost.

---

## If something goes wrong

### The stick isn't in the list

- Try another port, ideally on the back or side of the computer, and straight
  into the PC, not through a hub or dock.
- On an older PC, try a black (USB 2) port: some older PCs can't see a stick in
  a blue one at start-up.
- Some PCs have a "USB boot" setting that is switched off. Only change it on
  your own PC, and only with the BitLocker recovery key at hand (see "Before
  the first start").

### Windows starts instead

You missed the key. Restart and try again, tapping as soon as the screen goes
dark, or use Way 1 from Windows.

This also happens when Flint restarts the PC by itself: twice during the first
setup, and after an update. On many PCs "start from the stick" counts for one
start only, and Flint never changes the PC's own start order. Nothing is lost:
start Flint again the same way, and it carries on where it was.

### The screen talks about security

You may see "Security Policy Violation", "Verification failed: Security
Violation", "Access Denied", "Secure Boot Violation" or "Invalid signature", or
the PC may skip the stick and start Windows. This PC's security check refused
Flint's start-up code. Your files are fine, and nothing on the stick or the PC
was changed.

It can look like one of these:

- two lines ending in **"Security Policy Violation"**, and a few seconds later
  the PC switches itself off;
- a blue box saying **"Verification failed: (0x1A) Security Violation"** with
  an OK button, then a screen saying **"Shim UEFI key management"** and "Press
  any key to perform MOK management", then the blue box again, over and over;
- the PC's own message, such as **"Access Denied"**, "Secure Boot Violation" or
  "Invalid signature", and then the PC's start menu or Windows.

What to do:

1. **First switch the PC off:** hold the power button for a few seconds. If a
   blue screen says "Shim UEFI key management" or "MOK management", **don't
   press any keys in it**: it can't fix this, and the message just comes back.
2. **If Flint updated itself recently and this PC is a few years old,** the
   PC's list of trusted makers is out of date. If the PC is yours and runs
   Windows, start Windows, let Windows Update finish (restart when it asks),
   then try Flint again. The PC maker's "BIOS" or "firmware" update also brings
   the new list. Updating Flint doesn't help in this case.
3. **Otherwise,** this PC has blocked an older part of Flint's start-up code.
   Start Flint on another computer, connect to the internet and let it install
   updates; afterwards Flint starts on this PC again. Or start from your spare
   Flint stick.

Some business laptops leave out the security key that Flint (and every other
Linux) is signed with. On **your own** PC, with the BitLocker recovery key at
hand, you can switch it on in the PC's setup screen:

- Lenovo: *Security → Secure Boot → Allow Microsoft 3rd Party UEFI CA*: On
- HP: *Security → Secure Boot Key Management → Enable MS UEFI CA key*
- Dell: *Boot Configuration → Enable Microsoft UEFI CA*

**Last resort, only on your own PC:** switch Secure Boot off for one start.
On a PC with BitLocker, Windows then asks for its BitLocker recovery key the
next time it starts, until Secure Boot is back on. Have the key ready, and
switch Secure Boot on again afterwards.

### The Flint logo appears, then the screen goes black

Wait two minutes: Flint usually notices and restarts with basic graphics by
itself, and tells you so on the desktop. (On a slow stick it can take five minutes.)
If it doesn't, restart, and in the menu that shows for a few seconds
choose **"Flint with basic graphics"** (arrow keys, then Enter). Everything
works with basic graphics, but it may be slower.

### The keyboard does nothing at the password box

Some tablets and Surface keyboards don't work at that point. Plug in a USB
keyboard.

---

## About BitLocker (Windows' disk lock)

- Starting Flint **once, from the start menu** (Way 1 or Way 2) normally
  doesn't bother BitLocker.
- **Changing settings** in the PC's setup screen (switching Secure Boot off,
  switching on the extra security key above, changing the permanent start-up
  order, turning on "USB boot") can make Windows ask for its **BitLocker
  recovery key** the next time it starts. Before changing any of them, have
  that key on another device. For a personal Microsoft account it is at
  **aka.ms/myrecoverykey**. On a work or school PC, ask IT first.

---

## Which PCs can start Flint

Flint aims to start on most 64-bit PCs from about the last ten years. It is
not a promise for every PC: it has been tried on very few real PCs so far. A
list of the PCs it has been tried on will be added to this guide.

These **can't** start Flint:

- Apple Macs with Apple's own chips (M1 and later);
- Windows laptops with ARM chips (for example Snapdragon);
- Chromebooks (with the software they came with);
- small tablets whose start-up firmware is 32-bit, even with a 64-bit chip.

These depend on the model:

- **Intel Macs from 2017 or earlier** start Flint when you hold Option (⌥) as
  they start. On some MacBook models from 2013 to 2015, Wi-Fi doesn't work.
- **Microsoft Surface:** keep a USB keyboard at hand for the password box.

Not supported: Intel Macs from 2018 to 2020 (those with Apple's "T2" chip).

---

## Making a stick from a download

You need a USB stick of 32 GB or more and about 10 GB of free space on the PC.
**Everything on the stick is erased.**

1. Download **every file** of the newest release into one empty folder:
   [github.com/Subterfugus/flint/releases/latest](https://github.com/Subterfugus/flint/releases/latest)
   (not the two "Source code" files).
2. Double-click **Check.Flint.image.cmd**. If Windows says it "protected your PC",
   click **More info**, then **Run anyway**. It checks the files, joins the parts into
   one `.img.zst` file and ends with a green line. On a Mac or Linux PC, open a
   terminal in that folder and run `bash check-flint-image.sh`.
3. Install [Raspberry Pi Imager](https://www.raspberrypi.com/software/) and unplug
   every other USB drive. Choose **Use custom** and the `.img.zst` file, choose the
   stick, and answer **No** to its customisation. Let it write and verify.
4. If Windows then asks to format the disk, click **Cancel**.

"Check Flint image", which comes with every release (`check-flint-image.sh` on a Mac
or Linux PC), tells you whether the download is genuine.

<!-- release-key-advice -->
- **If you still have the checker from an earlier release, use that one.** It is
  worth more than a new one: whoever changed a download could also have changed the
  checker next to it.
<!-- /release-key-advice -->
- At the end it shows the release date. **Check that this is the newest release.**
- It also shows a fingerprint. **Compare this fingerprint with the one on Flint's
  front page or your printed card.** If it is different, don't use the file.

---

## Bring my files from Windows

Flint leaves your PC's drives alone. To copy documents or photos across, use
a **separate USB drive** with enough space. The transfer drive may be readable
by anyone who picks it up. Keep the originals on the PC.

1. In Windows, plug in the transfer drive. Press **Windows + E**, find it
   under **This PC** and check the name. Cancel any request to format a drive.
2. Make a **From Windows** folder on that drive. Select the files you want on
   the PC, press **Ctrl + C**, open the new folder and press **Ctrl + V**.
   Download any online-only files first.
3. Wait for copying to finish and check a copy. Right-click the drive, choose
   **Eject** and wait until it is safe to remove. Start the PC from Flint.
4. At the Flint desktop, plug in the transfer drive. Open **Files** with
   **Windows + E**, select the drive on the left, select **From Windows** and
   press **Ctrl + C**. Choose **Home** and press **Ctrl + V**. If the folder
   already exists, give the new copy a different name.
5. When copying finishes, click **⏏** by the transfer drive, wait for the
   safe-to-remove message and unplug that drive. Leave Flint plugged in.
   Check the copies in **Home → From Windows**.

---

## Keep yourself safe

- **Use Flint on computers you trust.**
- **If someone may have tampered with your stick,** don't type your password
  into it: start from your spare.
- **If you lose your stick:** remove it from Signal's linked devices on your
  phone, sign out of other sessions in Proton's settings, and make a new spare
  from your remaining one. Your files on the lost stick stay locked without
  your password; these steps stop it from still being signed in to your
  accounts.

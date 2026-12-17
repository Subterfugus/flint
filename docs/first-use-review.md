# Flint through a new user's eyes

The 16 December 2026 review covered `174a891`, whose packages and tests matched
the first public image's build commit, `f6dac5e`. **The source now
includes fixes for all 16 findings, both update issues and the six features
below.** The published image and update source are unchanged.

## What changed

| Findings | Change | Regression coverage |
|---|---|---|
| 1, 4 | Formatting identifies the entire drive and all its volumes, refuses lookalikes and checks the name before erasure. | [Drive choices](../tools/test/test_format_drive.py) |
| 2, 5, 15 | Each spare tracks recovery key changes and a successful test start. An unfinished rescue resumes on a later day. | [Spare recovery](../tools/test/test_spare_recovery.py) |
| 3, 13 | Setup carries the country and accessibility choices through restart and warns about the physical keyboard. | [Fresh setup process](../tools/test/checks/18-setup-restart.py), [region](../tools/test/checks/17-setup-region.py) |
| 6 and both update questions | Flint reports failed Undo attempts, avoids a stale power-off after an interrupted start, and keeps unrelated prepared updates through maker updates. | [Update recovery](../tools/test/test_update_recovery.py), [live image check](../tools/test/checks/55-app-updates.py) |
| 7, 9, 16 | Notifications count as shown only after acknowledgement. Tomorrow reminders and the startup wording are fixed. | [Delivery](../tools/test/test_health_delivery.py), [notice rules](../tools/test/checks/65-health-notices.py) |
| 8, 14 | Check AppImages for incomplete downloads before replacement and find existing launchers before allocating a new name. | [Downloaded apps](../tools/test/test_install_download.py) |
| 10, 11, 12 | List refreshes wait on metered connections. Estimates cover remaining downloads. Removed apps stay removed until the person asks. | [App choices](../tools/test/test_first_apps_choices.py) |

### Where to find the new features

- [Welcome to Flint](../tools/test/test_welcome_ready.py) shows **Is my
  stick ready?** and what to do next. It can reopen the confirmation to
  install a removed app even after its temporary Start menu entry goes away.
- In **Back up Flint**, select a spare and choose [Get a file back](../tools/test/test_file_restore.py).
  Search across dates, preview a version and restore a separate copy.
  When asked for the other stick's password, **Use a recovery key instead**
  explains which paper key works. Lock repair still requires the password.
- [Make room](../tools/test/test_make_room.py) opens from Start or a
  low-space warning. It helps find things to review and measures freed space.
  It never deletes the person's files.
- [Check this PC](../tools/test/test_pc_checks.py) and [Bring my files from
  Windows](how-to-start-flint.md#bring-my-files-from-windows) open from
  Welcome or Start. The transfer guide is also available in offline Help.

### Verification of the fixes

All 15 Debian packages built locally. All 302 [unit tests](../tools/test/README.md#checks-without-a-vm)
passed under Debian in WSL with Qt offscreen. Seven checks against extracted
packages passed, covering setup flow, regions, a fresh process after the
password step, keyboard-only setup, password rules, the backup window and
notices. The restore check used different drafts with identical sizes and
timestamps and verified that the original stayed untouched.

With Debian's PackageKit 1.3.1 and apt 3.0.4 on a private bus in a disposable
filesystem, installing a test package removed an unrelated prepared update
after about three seconds. With Flint's change the unrelated update and its
date survived, and the other apt hook still ran. A separate private bus test
confirmed that Debian's notification tool returns the ID before a click.

No image was booted. Real restart and power-loss behavior, USB erasure,
encryption changes, speech, media devices and a live Plasma session remain
untested. The AppImage tests use synthetic files. If a startup-menu Undo
can't mount the filesystem at all, it can't leave a failure notice there.
The startup password still needs a physical keyboard and has no speech.

## Advice for users of image `20261216-020946`

- Before using **Format drive**, unplug other removable drives you could
  confuse with the one you want. Formatting erases every volume on that drive.
- After creating, replacing or removing a recovery key, **back up to each
  spare again**. Until then, each spare still uses the key, if any, from its
  last backup. Keep the previous paper key safe until the spares are updated.
- If you use speech or the on-screen keyboard, have a physical keyboard
  available for the startup password. That screen has neither aid. After the
  password test, recheck accessibility settings and the country and time zone.

## Findings

The original review follows. It covers 3 high, 10 medium and 3 low priority
findings. The line numbers, reproduction steps and proposed changes describe
the [reviewed revision](https://github.com/Subterfugus/flint/tree/174a8916725122a962bd901724f2519730059f98).

**Isolated test** means I ran the relevant program or function against
temporary data with the device, service or clock simulated where needed.
**Code trace** marks an end-to-end outcome inferred from the code.
**Failed check** refers to an existing repository test.

### 1. Two USB drives can look identical before erasure

**High · Isolated test.** Two 32 GB USB drives with different models and the
same label both appeared as **“BACKUP” (32 GB USB drive)**. The picker
preselects the first. The final warning repeats the same description.
Flint checks for a drive being swapped after selection, but a person can
select the wrong one in the first place.

There's a related risk when starting from the tray. The action appears on a
volume, resolves it to the whole disk and displays the first label it finds.
A drive with two volumes can lose both while the warning names only one.

**Change and test.** Show the model, capacity and all volume names in both
places. If two drives still look alike, ask the person to unplug the other
one. Test two matching labels and a tray action launched from a second volume.
No erase should be possible while the target is ambiguous.

[Drive descriptions, picker and erase warning][format] (258–282, 343–354,
387–390, 470–483, 542–545) · [Tray action][tray] (5–11)

### 2. A new recovery key can leave the spare behind without warning

**High · Isolated test.** I created a key after a simulated successful backup.
The internal flag for an outdated copy of the lock changed, but the entire
status file read by the app stayed identical. The visible warning compares
password versions. Replacing a recovery key leaves that version unchanged.

The Password app says the older key will stop working. On an offline spare
it can still work, and the new key won't. Someone who loses the main stick
and forgets the password could be left holding the wrong paper key.

**Change and test.** Track recovery key changes separately for each spare,
without storing the key in the status file. Explain this when making,
replacing or removing a key. With two spares, back up to only one and verify
the other still shows a warning. An interrupted backup must preserve the
warning until the new key is known to work.

[Password window][password] (493–499, 665–681) · [Key changes][keys]
(439–495) · [Spare status and key copying][backup] (221–242, 1829–1868,
2194–2201) · [Backup window][window] (384–385)

### 3. Setup forgets accessibility choices at the password restart

**High · Isolated test.** I selected the largest text and high contrast,
then started a fresh setup instance with the information the service restores.
Text size fell from 2 to 0 and contrast switched off. The final account
settings contained neither choice. The screen reader uses the same temporary
file. Its audio was not tested.

The file lives in memory. It survives reopening the setup window, but disappears
on the required reboot. The current keyboard walkthrough reuses the same
setup object, so it passes even when this breaks.

**Change and test.** Carry just the accessibility preferences across the
restart in setup's existing state and clear them on completion. Keep names
and passwords out of it. Test a new process with an empty runtime directory
and check both the first screen back and the new account. Put the warning
about speech and touch input **before** the first password restart.

[Setup session][session] (7–10) · [Setup UI][setup] (38–52, 189–218,
320–326, 617–626) · [Restart][engine] (155–159, 188–193) ·
[Account settings][steps] (1112–1137) · [Walkthrough][walk] (161–166) ·
[Expected behavior][spec] (428–430, 1254–1258)

### 4. A drive name can pass validation and fail after erasure begins

**Medium · Isolated test.** The exFAT window accepted `Photos📷2026`.
Flint counted 11 characters. The formatting library rejected it because
the camera takes two UTF-16 units. The library accepted `Photo📷2026`.
Flint replaces the partition table before asking the service to create the
named volume. A late rejection could leave the drive unusable until another
format. No physical drive was formatted.

**Change and test.** Validate against the formatting library's rules before
any disk writes. For the rejected example, keep the name box open, explain
how to shorten it and assert that no erase call was made.

[Formatting order, errors and name checks][format] (343–354, 406–415, 520–545)

### 5. An interrupted file rescue starts over the next day

**Medium · Isolated test.** With the same source identifier and an unfinished
copy, two attempts on 16 December used the same folder. A third on 17 December
created a new one. The partial copy still uses space, so a rescue that would
fit if resumed can now fail the space check.

**Change and test.** Look for an unfinished copy by source identity before
choosing a dated folder. Keep the checks against symbolic links. Advance the
clock overnight and verify reuse. A completed copy or another stick with the
same model must still get its own folder.

[Rescue folders and space calculation][rescue] (1222–1265, 1296–1310) ·
[Existing same-day test][powercuts] (1165–1190)

### 6. Undo can fail at startup without telling the person

**Medium · Code trace.** The startup screen says Undo is running. With a
missing copy, the swap helper returned 3 in a temporary directory. The
startup script treats that as success. Other failures can exit with errors,
but the desktop follow-up only runs after a successful swap. The existing
failure notice covers problems scheduling Undo before restart.

**Change and test.** Remember the requested copy and reconcile it with the
actual result at sign-in. Explain when the system stayed as it was. Test a
missing copy, a failed swap and an already completed Undo separately so the
last case never produces a false alarm.

[Startup script][undo-start] (15–39) · [Swap helper][swap] (30–40, 89–94) ·
[Sign-in follow-up][after] (11) · [Scheduling failure][undo] (48–55)

### 7. A notification that never appeared can be marked as seen

**Medium · Isolated test.** I forced the notification launcher to fail while
posting the Undo failure notice. The first poll tried once. The next poll
made zero attempts with the same event. Flint records delivery before
starting the sender and ignores both launch and delivery failures.

**Change and test.** Keep the event pending until the desktop accepts it.
Retry with a delay, prevent duplicate sends while waiting and verify one
successful delivery after the notification service recovers.

[Notice selection and delivery][health] (810–836, 903–925, 999–1006) ·
[Existing delivery confirmation in the apps notifier][notify] (166–181)

### 8. A broken AppImage can appear to install successfully

**Medium · Isolated test.** I used an incomplete 64-byte file with a
recognizable AppImage header. The operating system rejected it with
“Exec format error”. Flint still copied it, created a Start menu entry and
returned success to the window. Failure to run the app for extraction takes
the same path as missing optional artwork.

**Change and test.** Reject an invalid executable before replacing an existing
copy. A damaged download should show the existing “Download it again” message,
leave the old app intact and create no new launcher. Also test a working
AppImage with no icon.

[Downloaded app installer][download] (102–111, 138–168, 197–210, 369–376) ·
[Existing recognition test][downloads-test] (35–57)

### 9. “Remind me tomorrow” can wait three days

**Medium · Isolated test.** With a downloaded update pending and no competing
notices, I simulated four daily checks. The reminder appeared on days 0 and
3. The one-day snooze expires, but the event is still marked as seen until
the updater gives it a new date three days later.

**Change and test.** Requeue the specific reminder when the person asks for
it. Verify it returns the next day if the update is still waiting, disappears
if installed and follows the usual schedule after **OK**.

[Reminder and snooze][health] (252–261, 818–836, 981–990) ·
[Three-day schedule][daily] (170–184, 268–282)

### 10. The App Store can request a background refresh on a hotspot

**Medium · Isolated test.** With old app lists, a working connection marked
as metered and the first app installer idle, the first-login refresh asked
both PackageKit and Flatpak to fetch lists. It never queried the metered
setting. The separate regular refresh does check it. I intercepted the
requests, so actual data use by the two services is unknown.

**Change and test.** Apply the same metered check to the first-login refresh.
Verify no fetch is requested until an unmetered network is available, then
verify a successful refresh still happens.

[First-login refresh][lists] (38–42, 61–75) ·
[Regular refresh][regular] (52–57)

### 11. An app someone removed can promise to reinstall itself

**Medium · Isolated test.** I simulated Signal arriving and being removed
while other apps were still pending. Offline, its Start menu entry said
“Connect to the internet to install it.” The installer remembers it already
arrived and deliberately skips it. The separate “removed” message only
appears once all the initial apps have arrived.

**Change and test.** Show a removed state for each affected app, with a
deliberate reinstall action. Remove one app while another is still waiting,
then test offline, online and after a restart. Preserve the person's choice.

[Installer status and selection][apps] (237–244, 761–778, 864–889) ·
[Start menu message][wait] (59–71, 94–114, 147–160) ·
[Current tests][retries] (427–437)

### 12. The hotspot estimate can count apps that are already installed

**Medium · Isolated test.** I started two fresh rounds on a metered connection.
With six apps remaining the message estimated 0.6 GB. With only Signal
remaining it also estimated 0.6 GB. The installer exits before it calculates
the remaining size, so both the window and notification use a fixed fallback.

**Change and test.** Use local information about the missing apps only. When
the size is unknown, say how many apps remain and that data charges may
apply. Test a partially completed installation without making network requests.

[Metered check and size calculation][apps] (591–594, 609–615, 776–803) ·
[Window][wait] (115–121) · [Notification][notify] (167–171)

### 13. Setup can offer the wrong country and time zone after restart

**Medium · Isolated test.** English and the Netherlands produced
`en_US.UTF-8` and `us:intl`. From those settings a fresh setup guessed the
United States and offered New York first. The person can change this on the
location screen, but accepting the defaults can set the wrong clock.

**Change and test.** Keep the chosen country through the password test, or
ask for it again when the evidence is ambiguous. Test a person who uses
English in the Netherlands with the suggested keyboard.

[Country selection and restart][setup] (229–232, 425–430) ·
[Guessing the country][region] (114–139, 213–224, 303–314) ·
[Time zone selection][place] (9–29)

### 14. Updating an AppImage can leave two versions in Start

**Low · Isolated test.** Two different apps with similar filenames can occupy
`tool` and `tool-2`. After the first is removed, updating the second chooses
the now-free `tool` even when the launcher's app identifier still matches
`tool-2`. The search stops at the first free slot.

**Change and test.** Look for an existing identifier across all candidate
names before using a free name. Install two colliding names, remove the
first and update the second. Only one launcher for the second should remain.

[AppImage naming and placement][download] (113–119, 141–146, 171–195)

### 15. A tested spare can still say “Not yet tried”

**Low · Code trace.** Starting from the spare records success on that stick.
The main stick normally learns about it during the next backup. Even when
inspection reads the date, cancelling before the backup leaves **My spare**
showing the previous state. That makes a successful test look inconclusive.

**Change and test.** Use the verified date from inspection to refresh the
main stick's record without writing to the spare. Until verification,
say “Last checked at backup”. Start from the spare, return to the main
stick, inspect the spare and cancel the replacement prompt.

[Boot record][proven] (13–15, 101–109) · [Inspection and saved status][backup]
(230–237, 450–454, 1138–1140) · [Spare list][window] (310–312, 625–627)

### 16. The startup screen notice fails Flint's plain-language check

**Low · Failed check.** The U-22 notice names Debian. The test explicitly
rejects that term. It reports the same wording twice because the check
generates two versions of the notice list.

**Change and test.** Consider omitting a notice that asks for no action.
If it stays, “Flint is keeping the current startup screen. You don't need
to do anything.” conveys the decision. Rerun the notice check in both modes.

[Notice text][health] (342–345) · [Plain-language test][plain] (285–299)

## Two additional update scenarios from the review

Both were open questions at review time, excluded from the 16 findings.
The [results above](#verification-of-the-fixes) describe the subsequent checks.

- **Interrupted update shutdown.** The [documented shutdown][update-design]
  (152–176) restarts once for the disk password, installs updates and switches
  off. If power goes at the password prompt, the saved shutdown choice can
  survive until [preflight][preflight] (23–47). Check whether a later start
  for work unexpectedly switches off, including when a low battery postpones
  installation. [Finish logic][finish] (14–18, 31–35, 100–102)
- **Downloaded updates after an app update.** With the real PackageKit
  service running, download system updates, choose an ordinary restart,
  then let a maker's app update. Check that unrelated system updates remain
  available at restart. The [existing test][app-test] (131–142) seeds
  Flint's copy. It doesn't establish what happens to PackageKit's own list
  when [the app updater][app-updates] (221–260, 303–307) changes installed
  packages.

## Six features I'd build for a newcomer

1. **“Is my stick ready?” in Welcome.** The [existing tour][welcome] offers
   useful first steps. Add live progress and a single next action for each
   unfinished item. A person on hotel Wi-Fi might see “5 of 6 apps installed.
   Signal is waiting for you to sign in to Wi-Fi.” Offer **Open sign-in page**.
   Also show which spares are current and whether the recovery key has been
   checked. Keep that view available from Start after the tour closes.

2. **“Get a file back.”** [Back up Flint][window] already opens dated folders
   (916–921). Let someone search for a filename once across the available
   dates, preview the versions and **Restore a copy** next to the current
   file. Make it clear that **Undo update** changes the system. A person
   looking for yesterday's essay should never need to try Undo.

3. **“Make room.”** Open it from [low-space alerts][health] (134–142).
   Show the space needed, the largest downloads, Trash and removable apps
   with buttons to review them. Explain space reserved for recovery. Show
   how much was actually freed and leave deletion to the person.

4. **“Forgot your password?” when opening another stick.** The [rescue
   prompt][window] (1019) asks for the other stick's password. Offer a
   separate paper-key option that explains which stick and backup date the
   key must match. Accept the same spacing and capitalization as the
   [Password app][keys] (384–401). Leave ordinary passwords exactly as typed.

5. **“Check this PC.”** Give someone trying an unfamiliar laptop a short,
   offline way to play a sound, see the microphone level, preview the camera
   on request, check Wi-Fi and select the main display. Link each problem
   directly to its setting. Keep the [hardware report][help] (540–545)
   optional and local. Do not save audio or pictures.

6. **“Bring my files from Windows.”** Explain why the PC's internal drive
   is hidden. Walk through copying files to a separate external drive in
   Windows, opening that drive in Flint and copying into Home. Show where to
   find the result and how to eject the transfer drive. Keep the originals
   until the person opens the copies successfully.

## Original review verification and limits

- All 71 Python unit tests passed in Debian under WSL. Syntax checks found
  no parse errors in 143 Python files and 341 shell scripts.
- The [local update source check][source-check] verified the signature and
  all 15 packages. I extracted local packages and dependencies into a
  temporary directory and redirected resource paths there.
- Five of six selected standalone checks passed. They covered the setup
  flow, region choices, keyboard-only setup, password rules for 60 startup
  keyboards and the backup window. The [notification check][plain] failed
  on finding 16. The windows ran offscreen with simulated service responses.
- Thirteen findings were reproduced in isolation. Two are code traces and
  one comes from the failed check. The simulations establish the behavior
  described, without demonstrating actual data loss or a failed physical boot.
- No test VM, physical USB drive, live Plasma session or real encryption
  change was used. Full reboot, disk and live network behavior remain unverified.

[format]: ../packages/flint-desktop/root/usr/lib/flint/format-drive#L387
[tray]: ../packages/flint-desktop/root/usr/share/solid/actions/flint-format-drive.desktop#L5
[password]: ../packages/flint-unlock/root/usr/lib/flint/flint-password#L665
[keys]: ../packages/flint-unlock/root/usr/lib/flint/password_change.py#L439
[backup]: ../packages/flint-backup/root/usr/lib/flint/flint_backup.py#L221
[window]: ../packages/flint-backup/root/usr/bin/flint-backup
[session]: ../packages/flint-firstboot/ui/root/usr/lib/flint/flint-setup-session#L7
[setup]: ../packages/flint-firstboot/ui/root/usr/lib/flint/flint-setup-ui#L189
[engine]: ../packages/flint-firstboot/root/usr/lib/flint/flint-setupd#L155
[steps]: ../packages/flint-firstboot/root/usr/lib/flint/setup_steps.py#L1112
[walk]: ../tools/test/checks/18-setup-screens.py#L161
[spec]: ../SPEC.md#L428
[rescue]: ../packages/flint-backup/root/usr/lib/flint/flint_rescue.py#L1236
[powercuts]: ../tools/test/checks/47-backup-powercuts.py#L1165
[undo-start]: ../packages/flint-updates/root/usr/lib/dracut/modules.d/91flint-undo/flint-undo-start.sh#L15
[swap]: ../packages/flint-updates/root/usr/lib/flint/flint-undo-swap#L30
[after]: ../packages/flint-updates/root/usr/lib/systemd/system/flint-after-undo.service#L11
[undo]: ../packages/flint-updates/root/usr/lib/flint/undo_restart.py#L48
[health]: ../packages/flint-system/root/usr/lib/flint/flint-health
[notify]: ../packages/flint-apps/root/usr/lib/flint/first-apps-notify#L166
[download]: ../packages/flint-desktop/root/usr/lib/flint/install-download#L102
[downloads-test]: ../tools/test/checks/83-downloaded-apps.sh#L35
[daily]: ../packages/flint-updates/root/usr/lib/flint/flint-updates-daily#L170
[lists]: ../packages/flint-apps/root/usr/lib/flint/app-lists-refresh#L38
[regular]: ../packages/flint-desktop/root/usr/lib/flint/app-store-list#L52
[apps]: ../packages/flint-apps/root/usr/lib/flint/first-apps#L761
[wait]: ../packages/flint-apps/root/usr/lib/flint/first-apps-wait#L94
[retries]: ../tools/test/test_app_retries.py#L427
[region]: ../packages/flint-firstboot/ui/root/usr/lib/flint/setup_region.py#L213
[place]: ../packages/flint-firstboot/ui/root/usr/share/flint/setup-ui/PagePlace.qml#L9
[proven]: ../packages/flint-backup/root/usr/lib/flint/flint-backup-boot#L101
[plain]: ../tools/test/checks/65-health-notices.py#L285
[update-design]: design/updates-and-recovery.md#L152
[preflight]: ../packages/flint-updates/root/usr/lib/flint/update-preflight#L23
[finish]: ../packages/flint-updates/root/usr/lib/flint/update-finish#L100
[app-test]: ../tools/test/checks/55-app-updates.py#L131
[app-updates]: ../packages/flint-updates/root/usr/lib/flint/app-updates#L221
[welcome]: ../packages/flint-welcome/root/usr/lib/flint/flint-welcome#L30
[help]: ../packages/flint-desktop/root/usr/share/flint/help/page.html#L540
[source-check]: ../tools/repo/check-repo.sh

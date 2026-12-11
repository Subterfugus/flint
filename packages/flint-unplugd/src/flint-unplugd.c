/*
 * =============================================================================
 *  flint-unplugd: power the PC off the moment the Flint stick is pulled out.
 *
 *  Flint runs entirely from a USB stick. If the stick is pulled out while
 *  Flint is running, Linux does not stop by itself: the desktop stays on the
 *  screen with a filesystem that can never come back, and unsaved work and
 *  open documents stay visible to whoever sits down next. This small program
 *  notices the pull and switches the PC off straight away.
 *
 *  How it works, in plain words:
 *
 *   1. At start it works out WHICH USB device holds Flint's root filesystem.
 *      It follows the chain the kernel publishes in /sys:
 *        "/" (btrfs)  ->  the unlocked LUKS volume (device-mapper, dm-0)
 *                     ->  the stick's partition (sda4)
 *                     ->  the whole stick (sda)
 *                     ->  the USB device the stick is (for example 2-1)
 *      If "/" is not on a USB device (a virtual machine with a virtio disk,
 *      or an internal test install), there is nothing to watch: it says so
 *      and exits quietly. It never powers off in that case.
 *
 *   2. It listens to the kernel's own device announcements ("uevents"),
 *      which arrive on a netlink socket the instant something is added or
 *      removed. No polling, no timers.
 *
 *   3. It reacts ONLY to a "remove" announcement for the root's whole disk,
 *      or for a device that disk hangs from (its SCSI parts, its USB
 *      interface, the USB device itself, a hub above it). Everything else
 *      is ignored: other disks, other USB sticks (including a backup
 *      stick), partitions being re-read, "change" events, and so on.
 *
 *   4. Before acting it double-checks with the kernel that the root disk
 *      really is gone: its entry /sys/dev/block/MAJOR:MINOR must have
 *      disappeared. A fake or replayed "remove" announcement (for example
 *      "udevadm trigger --action=remove") leaves that entry in place and is
 *      therefore ignored.
 *
 *   5. Then it calls reboot(LINUX_REBOOT_CMD_POWER_OFF) at once. It does not
 *      "sync" first: the stick is gone, so there is nowhere to write to.
 *
 *  Why there is no delay ("debounce"): once the kernel deletes a disk, the
 *  filesystem on it can never be reattached, even if the same stick comes
 *  back a moment later (it would come back as a NEW disk). So waiting cannot
 *  save anything. The check in step 4 is the safety net instead. Brief USB
 *  hiccups that the kernel recovers from (a hub or port reset that succeeds)
 *  never delete the disk, so they never trigger this program.
 *
 *  Suspend and resume: nothing special is needed. If the stick survives the
 *  sleep, the kernel keeps the same disk and nothing happens. If the USB
 *  controller lost power and the stick had to be found again, the kernel
 *  deletes the old disk on resume; Flint's root is then dead anyway, and this
 *  program powers off (systemd syncs the disk before sleeping, so what was
 *  saved before the sleep is on the stick).
 *
 *  Nothing may be read from the stick after it is gone, because the program
 *  would hang forever waiting for it. So:
 *   - it is built as a static program (no shared libraries to load later),
 *   - it locks all of its memory into RAM (mlockall) and pre-touches its
 *     stack, so no part of it can be paged out to, or back in from, the stick,
 *   - everything it needs at that moment (the /sys folder, the kernel log)
 *     is opened at start, and both of those live in RAM anyway,
 *   - at that moment it logs only to the kernel log (/dev/kmsg, in RAM),
 *     never to the journal on disk.
 *
 *  Options:
 *    --dry-run   do everything, but instead of powering off, log
 *                "would power off" and exit. For testing.
 *    --check     only show what would be watched, then exit (exit code 0 if
 *                the root is on USB, 3 if it is not).
 *
 *  Kernel command line (type it at the boot menu with "e", or add it to the
 *  GRUB configuration):
 *    flint.unplugd=off       do not watch at all (exit at start)
 *    flint.unplugd=dry-run   same as --dry-run
 *
 *  Needs: root, with only two powers (capabilities): CAP_SYS_BOOT to power
 *  off and CAP_IPC_LOCK to lock its memory. Listening to kernel uevents needs
 *  no special power.
 * =============================================================================
 */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <linux/netlink.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/reboot.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <sys/uio.h>
#include <time.h>
#include <unistd.h>

/* Exit codes. */
#define EXIT_NOTHING_TO_WATCH 3   /* --check: the root is not on a USB device */

/* -------------------------------------------------------------------------
 *  What we watch. Filled in once at start (and again if the kernel moves the
 *  device to a new place in /sys, which is very rare).
 *  "devpath" is the kernel's name for a device's folder under /sys, without
 *  the "/sys" in front, e.g. "/devices/pci0000:00/.../block/sda". uevents
 *  name devices the same way.
 * ------------------------------------------------------------------------- */
static char disk_devpath[PATH_MAX];  /* the whole root disk, e.g. .../block/sda */
static char usb_devpath[PATH_MAX];   /* the USB device it belongs to, e.g. .../2-1 */
static char disk_numbers[32];        /* the disk's "MAJOR:MINOR", e.g. "8:0" */

static int dry_run;                  /* 1 = log instead of powering off */
static int sys_dev_block_fd = -1;    /* /sys/dev/block, opened at start */
static int kmsg_fd = -1;             /* /dev/kmsg (the kernel log), opened at start */

/* The buffer uevents are read into. Static, so it is part of the program's
 * memory from the start and gets locked into RAM with everything else. A
 * kernel uevent is at most a few KiB. */
static char event_buf[16384];

/* -------------------------------------------------------------------------
 *  Logging. Normal messages go to standard error, which systemd puts in the
 *  journal. The final "powering off" message goes to the kernel log only.
 * ------------------------------------------------------------------------- */
static void say(const char *fmt, ...)
{
    va_list ap;
    fputs("flint-unplugd: ", stderr);
    va_start(ap, fmt);
    vfprintf(stderr, fmt, ap);
    va_end(ap);
    fputc('\n', stderr);
}

/* Write one line to the kernel log (shown by "dmesg" and on the console).
 * The kernel keeps it in RAM, so this is safe after the stick is gone. */
static void kernel_log(const char *line)
{
    if (kmsg_fd >= 0) {
        ssize_t ignored = write(kmsg_fd, line, strlen(line));
        (void)ignored;
    }
}

/* -------------------------------------------------------------------------
 *  Small helpers for reading /sys.
 * ------------------------------------------------------------------------- */

/* dst = a + b, failing (instead of silently cutting it short) if too long. */
static int join(char *dst, size_t size, const char *a, const char *b)
{
    int n = snprintf(dst, size, "%s%s", a, b);
    return (n < 0 || (size_t)n >= size) ? -1 : 0;
}

/* Read a small text file (from /sys or /proc) into buf. Returns its length,
 * or -1 if it can't be read. */
static ssize_t read_small_file(const char *path, char *buf, size_t size)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0)
        return -1;
    ssize_t len = 0;
    while ((size_t)len < size - 1) {
        ssize_t n = read(fd, buf + len, size - 1 - len);
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0)
            break;
        len += n;
    }
    close(fd);
    buf[len] = '\0';
    return len;
}

/* Does the text contain this exact line? */
static int has_line(const char *text, const char *line)
{
    size_t n = strlen(line);
    for (const char *p = text; (p = strstr(p, line)) != NULL; p += n) {
        int starts_line = (p == text || p[-1] == '\n');
        int ends_line = (p[n] == '\n' || p[n] == '\0');
        if (starts_line && ends_line)
            return 1;
    }
    return 0;
}

/* Is "dev" the same device as "of", or a device "of" hangs from?
 * In /sys that means: "dev" is "of" itself or one of its parent folders.
 * (Comparing whole path parts, so ".../usb2/2-1" is not a parent of
 * ".../usb2/2-10".) */
static int is_self_or_parent(const char *dev, const char *of)
{
    size_t n = strlen(dev);
    return n > 0 && strncmp(dev, of, n) == 0 && (of[n] == '\0' || of[n] == '/');
}

/* -------------------------------------------------------------------------
 *  Step 1: find the USB device behind "/".
 * ------------------------------------------------------------------------- */

/* Which block device is "/" mounted from? (Its "source", e.g.
 * /dev/mapper/flint.) We can't just stat("/"): btrfs reports a made-up
 * device number for each subvolume, so we read the mount table instead. */
static int find_root_source(char *source, size_t size)
{
    FILE *f = fopen("/proc/self/mountinfo", "re");
    if (!f) {
        say("can't read /proc/self/mountinfo: %s", strerror(errno));
        return -1;
    }
    /* Each line looks like:
     *   ID PARENT-ID MAJ:MIN ROOT MOUNT-POINT OPTIONS ... - FSTYPE SOURCE ...
     * The last line for mount point "/" is the one in use. */
    char line[8192], mount_point[4096], src[4096];
    source[0] = '\0';
    while (fgets(line, sizeof line, f)) {
        if (sscanf(line, "%*s %*s %*s %*s %4095s", mount_point) != 1)
            continue;
        if (strcmp(mount_point, "/") != 0)
            continue;
        char *rest = strstr(line, " - ");
        if (!rest || sscanf(rest + 3, "%*s %4095s", src) != 1)
            continue;
        snprintf(source, size, "%s", src);
    }
    fclose(f);
    if (!source[0]) {
        say("can't find \"/\" in the mount table");
        return -1;
    }
    return 0;
}

/* From the root's block device, walk down to the whole disk and up to the
 * USB device. Fills disk_devpath, disk_numbers and usb_devpath.
 * Returns 0 if the root is on a USB device, 1 if it is not, -1 on error. */
static int find_usb_device(dev_t root_dev)
{
    char link[64], path[PATH_MAX], tmp[PATH_MAX];

    /* /sys/dev/block/MAJOR:MINOR points to the device's folder in /sys. */
    snprintf(link, sizeof link, "/sys/dev/block/%u:%u", major(root_dev), minor(root_dev));
    if (!realpath(link, path)) {
        say("can't follow %s: %s", link, strerror(errno));
        return -1;
    }

    /* Down through device-mapper (the unlocked LUKS volume, maybe LVM):
     * each such device lists what it sits on in its "slaves" folder. We
     * follow it while there is exactly one. */
    for (int depth = 0; depth < 16; depth++) {
        if (join(tmp, sizeof tmp, path, "/slaves") < 0)
            return -1;
        DIR *dir = opendir(tmp);
        if (!dir)
            break;                    /* not a stacked device: we're at the bottom */
        char only[NAME_MAX + 1] = "";
        int count = 0;
        struct dirent *e;
        while ((e = readdir(dir)) != NULL) {
            if (e->d_name[0] == '.')
                continue;
            count++;
            snprintf(only, sizeof only, "%s", e->d_name);
        }
        closedir(dir);
        if (count == 0)
            break;
        if (count > 1) {
            say("the root sits on %d devices at once (%s); that layout isn't supported", count, path);
            return 1;
        }
        char next[PATH_MAX];
        if (join(tmp, sizeof tmp, path, "/slaves/") < 0 || join(next, sizeof next, tmp, only) < 0)
            return -1;
        if (!realpath(next, path)) {
            say("can't follow %s: %s", next, strerror(errno));
            return -1;
        }
    }

    /* A partition (it has a "partition" file)? Its disk is the folder above. */
    struct stat st;
    if (join(tmp, sizeof tmp, path, "/partition") < 0)
        return -1;
    if (stat(tmp, &st) == 0)
        *strrchr(path, '/') = '\0';

    /* Remember the whole disk: its place in /sys and its MAJOR:MINOR. */
    if (strncmp(path, "/sys/", 5) != 0) {
        say("unexpected /sys path %s", path);
        return -1;
    }
    snprintf(disk_devpath, sizeof disk_devpath, "%s", path + 4);
    if (join(tmp, sizeof tmp, path, "/dev") < 0 ||
        read_small_file(tmp, disk_numbers, sizeof disk_numbers) <= 0) {
        say("can't read %s", tmp);
        return -1;
    }
    disk_numbers[strcspn(disk_numbers, "\n")] = '\0';

    /* Up from the disk to the first USB *device* (not a USB interface) it
     * hangs from. If there is none, the root is not on USB. */
    snprintf(tmp, sizeof tmp, "%s", path);
    char *slash;
    while ((slash = strrchr(tmp, '/')) != NULL && slash > tmp + strlen("/sys/devices")) {
        *slash = '\0';
        char uevent_path[PATH_MAX], text[4096];
        if (join(uevent_path, sizeof uevent_path, tmp, "/uevent") < 0)
            return -1;
        if (read_small_file(uevent_path, text, sizeof text) > 0 &&
            has_line(text, "DEVTYPE=usb_device")) {
            snprintf(usb_devpath, sizeof usb_devpath, "%s", tmp + 4);
            return 0;
        }
    }
    return 1;
}

/* Is the root disk gone? Its entry /sys/dev/block/MAJOR:MINOR disappears
 * when the kernel deletes the disk. A replayed "remove" announcement doesn't
 * remove it. (Uses the folder opened at start; never touches the stick.) */
static int root_disk_gone(void)
{
    struct stat st;
    return fstatat(sys_dev_block_fd, disk_numbers, &st, AT_SYMLINK_NOFOLLOW) != 0 &&
           errno == ENOENT;
}

/* Read one line of the USB device's description, e.g. its "product" name.
 * Empty if it has none. Only used for the start-up message. */
static void read_usb_attribute(const char *attribute, char *buf, size_t size)
{
    char path[PATH_MAX + 64];
    buf[0] = '\0';
    if (snprintf(path, sizeof path, "/sys%s/%s", usb_devpath, attribute) < (int)sizeof path &&
        read_small_file(path, buf, size) > 0)
        buf[strcspn(buf, "\n")] = '\0';
}

/* -------------------------------------------------------------------------
 *  Step 5: power off.
 * ------------------------------------------------------------------------- */
static void power_off(const char *why)
{
    if (dry_run) {
        kernel_log("<4>flint-unplugd: DRY RUN: the Flint stick is gone; would power off now\n");
        say("DRY RUN: the root disk is gone (event: remove %s); would power off now", why);
        exit(0);
    }
    kernel_log("<0>flint-unplugd: the Flint stick was pulled out; powering off now\n");
    reboot(RB_POWER_OFF);
    /* Only reached if the kernel refused (no CAP_SYS_BOOT?). */
    kernel_log("<0>flint-unplugd: power-off refused by the kernel\n");
    _exit(1);
}

static void sleep_ms(long ms)
{
    struct timespec t = { ms / 1000, (ms % 1000) * 1000000L };
    while (clock_nanosleep(CLOCK_MONOTONIC, 0, &t, &t) == EINTR) {
    }
}

/* A "remove" arrived for the root disk or a parent of it. The kernel
 * announces a removal just before it finishes deleting the device, so give
 * it up to one second to make the disk's entry disappear. */
static void confirm_and_power_off(const char *devpath)
{
    for (int i = 0; i < 200; i++) {
        if (root_disk_gone())
            power_off(devpath);
        sleep_ms(5);
    }
    say("ignored a \"remove\" for %s: the root disk is still there", devpath);
}

/* -------------------------------------------------------------------------
 *  Settings from the kernel command line.
 * ------------------------------------------------------------------------- */
/* Returns 1 if "flint.unplugd=off" (or =0) is on the kernel command line.
 * Sets dry_run for "flint.unplugd=dry-run". */
static int read_kernel_command_line(void)
{
    char cmdline[4096];
    if (read_small_file("/proc/cmdline", cmdline, sizeof cmdline) <= 0)
        return 0;
    int off = 0;
    for (char *word = strtok(cmdline, " \t\n"); word; word = strtok(NULL, " \t\n")) {
        if (strcmp(word, "flint.unplugd=off") == 0 || strcmp(word, "flint.unplugd=0") == 0)
            off = 1;
        else if (strcmp(word, "flint.unplugd=dry-run") == 0)
            dry_run = 1;
    }
    return off;
}

/* Touch 256 KiB of stack now, so the stack is already in RAM (and gets
 * locked) before anything can go wrong. */
static void prefault_stack(void)
{
    volatile char pad[256 * 1024];
    for (size_t i = 0; i < sizeof pad; i += 4096)
        pad[i] = 0;
}

/* -------------------------------------------------------------------------
 *  Main.
 * ------------------------------------------------------------------------- */
int main(int argc, char **argv)
{
    int check_only = 0;
    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--dry-run") == 0)
            dry_run = 1;
        else if (strcmp(argv[i], "--check") == 0)
            check_only = 1;
        else {
            fprintf(stderr, "usage: flint-unplugd [--dry-run] [--check]\n");
            return strcmp(argv[i], "--help") == 0 ? 0 : 2;
        }
    }

    if (read_kernel_command_line() && !check_only) {
        say("switched off on the kernel command line (flint.unplugd=off); not watching");
        return 0;
    }

    /* Start listening BEFORE looking at the devices, so a removal that
     * happens in between can't be missed. Group 1 = announcements straight
     * from the kernel (not udev's re-broadcasts). */
    int sock = socket(AF_NETLINK, SOCK_DGRAM | SOCK_CLOEXEC, NETLINK_KOBJECT_UEVENT);
    if (sock < 0) {
        say("can't open the kernel uevent socket: %s", strerror(errno));
        return 1;
    }
    struct sockaddr_nl addr = { .nl_family = AF_NETLINK, .nl_groups = 1 };
    if (bind(sock, (struct sockaddr *)&addr, sizeof addr) < 0) {
        say("can't listen to kernel uevents: %s", strerror(errno));
        return 1;
    }
    /* A big receive buffer, so a burst of events (many devices plugged in
     * at once) doesn't overflow it. If it overflows anyway, see ENOBUFS below. */
    int rcvbuf = 4 * 1024 * 1024;
    setsockopt(sock, SOL_SOCKET, SO_RCVBUF, &rcvbuf, sizeof rcvbuf);

    /* Find what to watch. */
    char source[4096];
    struct stat st;
    if (find_root_source(source, sizeof source) < 0)
        return 1;
    if (stat(source, &st) != 0 || !S_ISBLK(st.st_mode)) {
        say("the root filesystem comes from \"%s\", which is not a disk; nothing to watch", source);
        return check_only ? EXIT_NOTHING_TO_WATCH : 0;
    }
    int found = find_usb_device(st.st_rdev);
    if (found < 0)
        return 1;
    if (found > 0) {
        say("the root filesystem (%s) is not on a USB device; nothing to watch", source);
        return check_only ? EXIT_NOTHING_TO_WATCH : 0;
    }

    /* Tell the user what we found, including the stick's name if it has one. */
    char name[256], vid[16], pid[16];
    read_usb_attribute("product", name, sizeof name);
    read_usb_attribute("idVendor", vid, sizeof vid);
    read_usb_attribute("idProduct", pid, sizeof pid);
    say("root %s is on disk %s (%s), on USB device %s [%s:%s %s]",
        source, strrchr(disk_devpath, '/') + 1, disk_numbers, usb_devpath, vid, pid, name);
    say("disk: %s", disk_devpath);
    if (check_only)
        return 0;

    /* Open everything needed at the moment of the pull, now. */
    sys_dev_block_fd = open("/sys/dev/block", O_PATH | O_DIRECTORY | O_CLOEXEC);
    if (sys_dev_block_fd < 0) {
        say("can't open /sys/dev/block: %s", strerror(errno));
        return 1;
    }
    kmsg_fd = open("/dev/kmsg", O_WRONLY | O_CLOEXEC);
    if (kmsg_fd < 0)
        say("note: can't open the kernel log /dev/kmsg (%s); continuing without it", strerror(errno));

    /* Lock the whole program into RAM, now and for anything it uses later. */
    prefault_stack();
    if (mlockall(MCL_CURRENT | MCL_FUTURE) != 0) {
        say("can't lock myself into RAM (mlockall: %s); refusing to run, because "
            "I could hang reading from a stick that is gone", strerror(errno));
        return 1;
    }

    /* If the stick went away while we were starting up, act now. */
    if (root_disk_gone())
        power_off("(gone at start)");

    say("watching for the stick to be pulled out%s", dry_run ? " (DRY RUN: will not power off)" : "");

    /* Step 2 and 3: wait for kernel announcements, one at a time. */
    for (;;) {
        struct sockaddr_nl from;
        struct iovec iov = { event_buf, sizeof event_buf - 1 };
        struct msghdr msg = { .msg_name = &from, .msg_namelen = sizeof from,
                              .msg_iov = &iov, .msg_iovlen = 1 };
        ssize_t n = recvmsg(sock, &msg, 0);
        if (n < 0) {
            if (errno == EINTR)
                continue;
            if (errno == ENOBUFS) {
                /* Too many events at once: some were lost, maybe the one we
                 * want. Look at the disk directly instead. */
                if (root_disk_gone())
                    power_off("(events lost)");
                continue;
            }
            say("reading kernel uevents failed: %s", strerror(errno));
            return 1;
        }
        /* Only trust messages sent by the kernel itself (sender id 0). */
        if (from.nl_pid != 0 || (msg.msg_flags & MSG_TRUNC))
            continue;
        event_buf[n] = '\0';

        /* An event is "ACTION@DEVPATH" followed by KEY=VALUE strings, each
         * ending in a zero byte. Pick out the ones we need. */
        const char *action = NULL, *devpath = NULL, *devpath_old = NULL;
        for (char *p = event_buf; p < event_buf + n; p += strlen(p) + 1) {
            if (strncmp(p, "ACTION=", 7) == 0)
                action = p + 7;
            else if (strncmp(p, "DEVPATH=", 8) == 0)
                devpath = p + 8;
            else if (strncmp(p, "DEVPATH_OLD=", 12) == 0)
                devpath_old = p + 12;
        }
        if (!action || !devpath)
            continue;

        if (strcmp(action, "remove") == 0 && is_self_or_parent(devpath, disk_devpath)) {
            /* Step 4 and 5. */
            confirm_and_power_off(devpath);
        } else if (strcmp(action, "move") == 0 && devpath_old &&
                   is_self_or_parent(devpath_old, disk_devpath)) {
            /* The disk (or a parent) got a new place in /sys. Very rare.
             * Look the disk up again by its numbers, which don't change. */
            char link[64], path[PATH_MAX];
            snprintf(link, sizeof link, "/sys/dev/block/%s", disk_numbers);
            if (realpath(link, path) && strncmp(path, "/sys/", 5) == 0) {
                snprintf(disk_devpath, sizeof disk_devpath, "%s", path + 4);
                say("the root disk moved; now watching %s", disk_devpath);
            } else if (root_disk_gone()) {
                power_off(devpath_old);
            }
        }
    }
}

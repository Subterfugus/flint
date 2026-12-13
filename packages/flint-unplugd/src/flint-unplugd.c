/*
 * =============================================================================
 *  flint-unplugd: when the Flint stick is pulled out, clear the PC's memory,
 *  say so on the screen, and switch the PC off.
 *
 *  Flint runs entirely from a USB stick. If the stick is pulled out while
 *  Flint is running, Linux does not stop by itself: the desktop stays on the
 *  screen with a filesystem that can never come back, and unsaved work and
 *  open documents stay visible to whoever sits down next. This small program
 *  notices the pull, ends everything, clears what was in memory and switches
 *  the PC off. It takes a few seconds, and the screen shows each step.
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
 *      removed. Besides that it wakes up every 2 seconds for two quick looks
 *      in /sys and at the clock, all in RAM; nothing is read from the stick.
 *
 *   3. It acts in four cases:
 *
 *      A. PULLED OUT. A "remove" announcement for the root's whole disk, or
 *         for a device that disk hangs from (its SCSI parts, its USB
 *         interface, the USB device itself, a hub above it), and the disk's
 *         entry /sys/dev/block/MAJOR:MINOR really has disappeared. A fake or
 *         replayed "remove" announcement (for example "udevadm trigger
 *         --action=remove") leaves that entry in place and is ignored. So is
 *         everything else: other disks, other USB sticks (including a backup
 *         stick), partitions being re-read, "change" events, and so on.
 *
 *      B. GONE AFTER SLEEP. Each time the PC wakes up (and whenever
 *         announcements may have been lost), it looks at that entry itself.
 *
 *      C. DEAD. The stick is still plugged in, but the kernel has given up on
 *         it (its state in /sys is "offline") for 10 seconds in a row. The
 *         kernel does that only after its own repair attempts failed, and it
 *         never takes such a disk back by itself.
 *
 *      D. NOT OUR STICK ANY MORE, or not as we left it. While a PC sleeps,
 *         its USB ports may lose power. On waking, the kernel takes whatever
 *         stick it finds in the same port with the same model and serial
 *         number for the original and goes on writing to it. If that is
 *         another stick (many cheap ones have the same serial number, or
 *         none), it is ruined within seconds. The same goes for the right
 *         stick after another PC was started from it in the meantime: this
 *         PC's idea of the filesystem is then out of date, and one more write
 *         would wreck it. Both were seen in tests (W0.5). So the first thing
 *         this program does on waking is read two 4 KiB blocks from the stick:
 *         the filesystem's own header ("superblock") and the spare copy btrfs
 *         keeps of it, through the encryption.
 *          - Another stick: our key turns its data into garbage, so the
 *            header isn't there, or it names another filesystem.
 *          - Our stick, used elsewhere, or an older copy of it: the header's
 *            counter ("generation", +1 with every batch of writes) is ahead
 *            of, or further behind, the kernel's than it can ever be.
 *         Both blocks have to be right. If the PC fell asleep in the middle of
 *         a batch of writes, the kernel finishes it on waking, before this
 *         program runs, and that can put a perfectly good header on the wrong
 *         stick; the spare copy had already gone to the right one by then
 *         (seen in a test, check 52).
 *         This takes about 20 ms after waking.
 *
 *   4. What it then does, in this order. Every step has a time limit, so
 *      nothing that hangs can keep the PC on:
 *       a. FORGET THE STICK'S KEY. The kernel keeps the key that opens the
 *          stick for as long as Flint runs. It is wiped first, because it is
 *          the most valuable secret there is (it opens the stick for ever,
 *          whatever the password becomes) and it takes only milliseconds. The
 *          stick's place in the kernel is then taken by a device that answers
 *          everything with "error", so that nothing can wait for the stick,
 *          and nothing can be written to a stick that isn't ours (case D).
 *       b. CLOSE ALL PROGRAMS. systemd is stopped first (it can't be ended,
 *          only frozen), or it would start services again. Then every other
 *          process is killed. With init_on_free=1 on the kernel's command line
 *          (40-flint-unplugd.cfg) the kernel overwrites memory with zeros the
 *          moment a program gives it back. That does the actual clearing.
 *       c. TAKE OVER THE SCREEN, now that nobody else draws on it: plain text
 *          lines that say what is happening, on every screen of the PC.
 *       d. CLEAR MEMORY that belongs to no program: files kept in memory (/tmp,
 *          /run, /dev/shm), compressed memory (zram), keys of other encrypted
 *          drives, and the kernel's copies of files. Saved data that still
 *          waits for OTHER drives, such as a backup drive, is written first.
 *       e. SWITCH OFF: reboot(LINUX_REBOOT_CMD_POWER_OFF).
 *      What can't be cleared is in README.md (the graphics card's own memory,
 *      for one).
 *
 *   5. If switching off doesn't work, the PC is restarted instead, which also
 *      clears the screen. Three things see to that, each for what the one
 *      before can't catch:
 *       - the PC ignores the request (seen in W0.5 on a BIOS PC after sleep):
 *         the kernel gives up after about 10 seconds, and we restart the PC;
 *       - a driver hangs while the kernel switches its device off: a second
 *         thread restarts the PC after 15 seconds;
 *       - the whole kernel hangs: the PC's own watchdog, a clock in its chipset
 *         that resets the PC unless it hears from us every 30 seconds. Linux
 *         normally stops that clock before it switches off;
 *         watchdog.stop_on_reboot=0 on the kernel's command line prevents it.
 *
 *  Why there is no delay ("debounce") when the stick is pulled: once the
 *  kernel deletes a disk, the filesystem on it can never be reattached, even
 *  if the same stick comes back a moment later (it would come back as a NEW
 *  disk). So waiting cannot save anything. Brief USB hiccups that the kernel
 *  recovers from (a hub or port reset that succeeds) never delete the disk,
 *  so they never trigger this program.
 *
 *  How it notices that the PC woke up: a timer on the wall clock set for the
 *  year 2100 that the kernel cancels when the clock jumps, which it does on
 *  waking (timerfd, TFD_TIMER_CANCEL_ON_SET). Some PCs sleep without stopping
 *  the clock ("modern standby"), so it also counts as waking up when the
 *  2-second wait took more than 3. Setting the clock, or a very busy PC, looks
 *  the same: then the checks simply find that all is well.
 *
 *  Nothing may be read from the stick after it is gone, because the program
 *  would hang forever waiting for it. So:
 *   - it is built as a static program (no shared libraries to load later),
 *   - it locks all of its memory into RAM (mlockall) and pre-touches its
 *     stack, so no part of it can be paged out to, or back in from, the stick,
 *   - what it needs at that moment is opened at start, or lives in /proc,
 *     /sys or /dev, which are in RAM,
 *   - its threads are made at start, with their memory, and it runs no other
 *     program,
 *   - at that moment it logs only to the kernel log (/dev/kmsg, in RAM),
 *     never to the journal on disk.
 *  The one read from the stick (case D) happens only right after waking. If
 *  the stick is gone or dies meanwhile, the kernel ends the read with an error.
 *
 *  Options:
 *    --dry-run   do everything, but instead of powering off, log
 *                "would power off" and exit. For testing.
 *    --check     only show what would be watched, then exit (exit code 0 if
 *                the root is on USB, 3 if it is not). Also does the check of
 *                case D once and says what it found (exit code 4 if it fails),
 *                and what a pull would clear.
 *
 *  Kernel command line (type it at the boot menu with "e", or add it to the
 *  GRUB configuration):
 *    flint.unplugd=off       do not watch at all (exit at start)
 *    flint.unplugd=dry-run   same as --dry-run
 *
 *  Needs: root, with these powers (capabilities): CAP_SYS_BOOT to power off,
 *  CAP_IPC_LOCK to lock its memory, CAP_KILL to end all programs,
 *  CAP_SYS_ADMIN for the key, the files in memory and zram,
 *  CAP_SYS_TTY_CONFIG to take over the screen, CAP_DAC_OVERRIDE and CAP_FOWNER
 *  to delete everybody's files in memory. It must see the same mounts as the
 *  rest of the system (no mount sandbox in its unit).
 * =============================================================================
 */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <linux/dm-ioctl.h>
#include <linux/kd.h>
#include <linux/netlink.h>
#include <linux/vt.h>
#include <linux/watchdog.h>
#include <malloc.h>
#include <poll.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/shm.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/swap.h>
#include <sys/syscall.h>
#include <sys/sysmacros.h>
#include <sys/vfs.h>
#include <sys/timerfd.h>
#include <sys/uio.h>
#include <time.h>
#include <unistd.h>

/* Exit codes. */
#define EXIT_NOTHING_TO_WATCH 3   /* --check: the root is not on a USB device */
#define EXIT_NOT_OUR_STICK 4      /* --check: case D finds something wrong */

#define TICK_MS 2000              /* look at the disk's state this often */
#define OFFLINE_MS 10000          /* case C: dead for this long means dead */
#define WAKE_RETRIES 30           /* case D: if the stick can't be read, try again
                                   * on this many ticks (a minute) */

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
static int sysrq_fd = -1;            /* /proc/sysrq-trigger, opened at start */
static int state_fd = -1;            /* the disk's "device/state" in /sys, if it has one */
static int dm_fd = -1;               /* /dev/mapper/control: the kernel's encrypted volumes */
static int freeze_fd = -1;           /* the switch that freezes systemd */
static int drop_fd = -1;             /* /proc/sys/vm/drop_caches */
static int printk_fd = -1;           /* /proc/sys/kernel/printk */
static int memory_is_zeroed;         /* 1 = started with init_on_free=1 */
static dev_t root_device;            /* the device "/" is mounted from (dm-0) */

/* For case D. All of it stays at -1 / zero if "/" is not btrfs. */
static int root_fd = -1;             /* the root filesystem's device, read past the cache */
static int generation_fd = -1;       /* /sys/fs/btrfs/ID/generation: the kernel's counter */
static int spare_header;             /* 1 = the header's spare copy was good at the start */
static unsigned char root_fsid[16];  /* the filesystem's ID */
/* Reading past the cache (O_DIRECT) needs a buffer that starts on a 4 KiB line. */
static _Alignas(4096) unsigned char super_block[4096];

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

static int64_t clock_ms(clockid_t clock)
{
    struct timespec t;
    clock_gettime(clock, &t);
    return (int64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

static void sleep_ms(long ms)
{
    struct timespec t = { ms / 1000, (ms % 1000) * 1000000L };
    while (clock_nanosleep(CLOCK_MONOTONIC, 0, &t, &t) == EINTR) {
    }
}

/* -------------------------------------------------------------------------
 *  Step 4: the stick is gone. Clear everything, say so, switch off.
 *
 *  From here on nothing may wait for the stick, for systemd or for the
 *  journal, so no say() any more, only kernel_log().
 * ------------------------------------------------------------------------- */

/* Why we act: one line for the kernel log, one sentence for the screen. */
struct reason {
    const char *log;
    const char *screen;
    int other_stick;                /* 1 = what is plugged in may be somebody else's */
};
static const struct reason PULLED = {
    "the Flint stick was pulled out", "The Flint stick was removed.", 0 };
static const struct reason GONE = {
    "the Flint stick is gone after sleep", "The Flint stick was removed while this PC slept.", 0 };
static const struct reason DEAD = {
    "the Flint stick stopped working", "The Flint stick stopped working.", 0 };
static const struct reason OTHER_STICK = {
    "this is not the Flint stick the PC went to sleep with",
    "This is not the Flint stick this PC went to sleep with.", 1 };
static const struct reason CHANGED = {
    "the Flint stick was changed while the PC slept",
    "The Flint stick was used in another PC while this one slept.", 1 };

#define WATCHDOG_S 30               /* the PC's own watchdog resets it after this long */
#define SWITCH_OFF_MS 15000         /* switching off may take this long, then we restart */
#define EVERYTHING_MS 150000        /* ... and all of it together this long */
#define SHOW_MS 3000                /* leave the finished text up: a screen may need
                                     * a second or two to come back after the change */

/* --- Steps with a time limit ------------------------------------------------
 * A step runs in a helper thread while this one waits. If it doesn't finish in
 * time, it gets a signal, which ends some waits inside the kernel, and if that
 * doesn't help either it is left behind and the next step uses another helper.
 * The helpers are made at start: at the moment of a pull, memory may be full. */
#define HELPERS 14
#define HELPER_STACK (256 * 1024)

static struct helper {
    pthread_t thread;
    int (*job)(void);               /* what to do; NULL = free */
    int done, result;
} helpers[HELPERS];
static pthread_mutex_t helper_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t helper_work = PTHREAD_COND_INITIALIZER;
static pthread_cond_t helper_done;
static int watchdog_fd = -1;

static void wake_up(int signal_number)
{
    (void)signal_number;
}

static void *helper_main(void *arg)
{
    struct helper *me = arg;
    sigset_t set;
    sigemptyset(&set);
    sigaddset(&set, SIGUSR1);
    pthread_sigmask(SIG_UNBLOCK, &set, NULL);
    pthread_mutex_lock(&helper_lock);
    for (;;) {
        while (!me->job || me->done)
            pthread_cond_wait(&helper_work, &helper_lock);
        int (*job)(void) = me->job;
        pthread_mutex_unlock(&helper_lock);
        int result = job();
        pthread_mutex_lock(&helper_lock);
        me->result = result;
        me->done = 1;
        pthread_cond_broadcast(&helper_done);
    }
    return NULL;
}

static int start_threads(void)
{
    /* Signals are for the main thread; helpers only want SIGUSR1. */
    struct sigaction action = { .sa_handler = wake_up };     /* no SA_RESTART */
    sigset_t all, before;
    sigaction(SIGUSR1, &action, NULL);
    sigfillset(&all);
    pthread_sigmask(SIG_SETMASK, &all, &before);

    pthread_condattr_t monotonic;
    pthread_condattr_init(&monotonic);
    pthread_condattr_setclock(&monotonic, CLOCK_MONOTONIC);
    pthread_cond_init(&helper_done, &monotonic);

    mallopt(M_ARENA_MAX, 1);        /* one pool of memory is enough for all */
    pthread_attr_t attr;
    pthread_attr_init(&attr);
    int failed = pthread_attr_setstacksize(&attr, HELPER_STACK);
    for (int i = 0; i < HELPERS && !failed; i++)
        failed = pthread_create(&helpers[i].thread, &attr, helper_main, &helpers[i]);
    pthread_sigmask(SIG_SETMASK, &before, NULL);
    return failed ? -1 : 0;
}

/* Hand a job to a free helper. NULL if all of them are stuck. */
static struct helper *start_job(int (*job)(void))
{
    struct helper *helper = NULL;
    pthread_mutex_lock(&helper_lock);
    for (int i = 0; i < HELPERS && !helper; i++)
        if (!helpers[i].job)
            helper = &helpers[i];
    if (helper) {
        helper->done = 0;
        helper->job = job;
        pthread_cond_broadcast(&helper_work);
    }
    pthread_mutex_unlock(&helper_lock);
    return helper;
}

/* Wait until the job is done. 1 = done, 0 = not yet. */
static int wait_for(struct helper *helper, int64_t limit_ms)
{
    int64_t until = clock_ms(CLOCK_MONOTONIC) + limit_ms;
    struct timespec t = { until / 1000, (until % 1000) * 1000000 };
    pthread_mutex_lock(&helper_lock);
    while (!helper->done && pthread_cond_timedwait(&helper_done, &helper_lock, &t) == 0) {
    }
    int done = helper->done;
    pthread_mutex_unlock(&helper_lock);
    return done;
}

/* Do one step. Returns what it returned, or -1 if it didn't end in time. */
static int step(int (*job)(void), int64_t limit_ms)
{
    struct helper *helper = start_job(job);
    if (!helper)
        return -1;
    int done = 0;
    while (!done && limit_ms > 0) {
        /* We are alive: tell the watchdog. */
        if (watchdog_fd >= 0)
            ioctl(watchdog_fd, WDIOC_KEEPALIVE, 0);
        int64_t slice = limit_ms < 1000 ? limit_ms : 1000;
        done = wait_for(helper, slice);
        limit_ms -= slice;
    }
    if (!done) {
        pthread_kill(helper->thread, SIGUSR1);
        done = wait_for(helper, 300);
    }
    if (!done)
        return -1;                  /* stuck: never used again */
    int result = helper->result;
    pthread_mutex_lock(&helper_lock);
    helper->job = NULL;
    pthread_mutex_unlock(&helper_lock);
    return result;
}

/* --- Making sure the PC goes off -------------------------------------------- */

/* "b" in sysrq-trigger restarts at once, without syncing, without asking the
 * drivers, and without the lock a hanging reboot() keeps. */
static void restart_now(const char *why)
{
    kernel_log(why);
    if (sysrq_fd >= 0) {
        ssize_t ignored = write(sysrq_fd, "b", 1);
        (void)ignored;
    }
    kernel_log("<1>flint-unplugd: the restart was refused too\n");
}

/* The second thread: restarts the PC when the time is up. */
static _Atomic int64_t guard_until;

static int guard(void)
{
    /* Not on the first processor: the switching off happens there. */
    cpu_set_t others;
    CPU_ZERO(&others);
    for (int i = 1; i < CPU_SETSIZE; i++)
        CPU_SET(i, &others);
    sched_setaffinity(0, sizeof others, &others);
    while (clock_ms(CLOCK_MONOTONIC) < guard_until)
        sleep_ms(200);
    restart_now("<1>flint-unplugd: this takes too long; restarting the PC instead\n");
    return -1;
}

/* Start the PC's own watchdog, if it has one that Linux knows. Opening it
 * starts it. It is never closed properly, so it goes on if we end. */
static int start_watchdog(void)
{
    int fd = open("/dev/watchdog", O_WRONLY | O_CLOEXEC);
    if (fd < 0)
        return -1;
    int seconds = WATCHDOG_S;
    ioctl(fd, WDIOC_SETTIMEOUT, &seconds);
    ioctl(fd, WDIOC_KEEPALIVE, 0);
    watchdog_fd = fd;
    return 0;
}

static int pin_to_first_processor(void)
{
    cpu_set_t first;
    CPU_ZERO(&first);
    CPU_SET(0, &first);
    return sched_setaffinity(0, sizeof first, &first);
}

static int ask_to_power_off(void)
{
    pin_to_first_processor();
    reboot(RB_POWER_OFF);
    syscall(SYS_exit, 1);           /* the kernel refused: end only this thread */
    return -1;
}

static void __attribute__((noreturn)) switch_off(void)
{
    guard_until = clock_ms(CLOCK_MONOTONIC) + SWITCH_OFF_MS;
    if (watchdog_fd >= 0)
        ioctl(watchdog_fd, WDIOC_KEEPALIVE, 0);

    /* If the PC ignores the power-off, the kernel does not return from
     * reboot(): it ends the thread that asked, and keeps the lock that any
     * other reboot() call would need. By then it has also stopped every
     * processor but the first, and the clock interrupts. So a helper asks, and
     * this thread waits on the first processor for it to end, which needs no
     * timer. (If the kernel hangs before that point, the guard still runs.) */
    pin_to_first_processor();
    struct helper *helper = start_job(ask_to_power_off);
    if (helper)
        pthread_join(helper->thread, NULL);
    else
        reboot(RB_POWER_OFF);
    restart_now("<1>flint-unplugd: the PC did not switch off; restarting it instead\n");
    _exit(1);
}

/* --- a. Forgetting keys -------------------------------------------------------
 * An unlocked LUKS volume is a device-mapper device ("dm-0") of type "crypt"
 * on top of the partition. For each such device, from the top down:
 *   1. "suspend" it, without writing anything out first: the kernel only
 *      accepts step 2 then. Pending reads and writes end first; on a stick that
 *      is gone they fail at once.
 *   2. "key wipe": the kernel overwrites the key. (This is what
 *      "cryptsetup luksSuspend" does.)
 *   3. put a table of type "error" in its place, and let it run again: every
 *      read or write then fails at once, instead of waiting for ever. With the
 *      old table, what the kernel derived from the key is wiped too. */

struct dm_request {
    struct dm_ioctl head;
    _Alignas(8) char data[2048];
};

static int dm_call(struct dm_request *r, unsigned long command, dev_t dev, unsigned flags)
{
    r->head.version[0] = DM_VERSION_MAJOR;
    r->head.data_size = sizeof *r;
    r->head.data_start = offsetof(struct dm_request, data);
    r->head.dev = dev;
    r->head.flags = flags;
    return ioctl(dm_fd, command, r);
}

static int is_dm(dev_t dev)
{
    char path[64];
    snprintf(path, sizeof path, "/sys/dev/block/%u:%u/dm", major(dev), minor(dev));
    return access(path, F_OK) == 0;
}

/* The device-mapper devices that "dev" sits on ("slaves") or that sit on it
 * ("holders"). Returns how many. */
static int dm_neighbours(dev_t dev, const char *which, dev_t *found, int max)
{
    char path[64 + NAME_MAX + 16], text[32];
    snprintf(path, sizeof path, "/sys/dev/block/%u:%u/%s", major(dev), minor(dev), which);
    DIR *dir = opendir(path);
    if (!dir)
        return 0;
    int count = 0;
    struct dirent *e;
    while (count < max && (e = readdir(dir)) != NULL) {
        unsigned ma, mi;
        if (e->d_name[0] == '.')
            continue;
        snprintf(path, sizeof path, "/sys/dev/block/%u:%u/%s/%s/dev", major(dev), minor(dev), which, e->d_name);
        if (read_small_file(path, text, sizeof text) > 0 && sscanf(text, "%u:%u", &ma, &mi) == 2 &&
            is_dm(makedev(ma, mi)))
            found[count++] = makedev(ma, mi);
    }
    closedir(dir);
    return count;
}

/* Wipe the keys of one device. It must be suspended. Returns how many of its
 * keys are still there. */
static int wipe_keys(dev_t dev)
{
    struct dm_request status = { 0 };
    if (dm_call(&status, DM_TABLE_STATUS, dev, DM_NOFLUSH_FLAG) < 0)
        return 1;
    int left = 0;
    size_t at = 0;
    for (unsigned i = 0; i < status.head.target_count; i++) {
        struct dm_target_spec spec;
        if (at + sizeof spec > sizeof status.data)
            return left + 1;
        memcpy(&spec, status.data + at, sizeof spec);
        if (strncmp(spec.target_type, "crypt", sizeof spec.target_type) == 0) {
            struct dm_request message = { 0 };
            struct dm_target_msg where = { .sector = spec.sector_start };
            memcpy(message.data, &where, sizeof where);
            strcpy(message.data + offsetof(struct dm_target_msg, message), "key wipe");
            if (dm_call(&message, DM_TARGET_MSG, dev, 0) < 0)
                left++;
        }
        at = spec.next;
    }
    return left;
}

static int replace_with_error(dev_t dev)
{
    char path[64], text[32];
    snprintf(path, sizeof path, "/sys/dev/block/%u:%u/size", major(dev), minor(dev));
    if (read_small_file(path, text, sizeof text) <= 0)
        return -1;
    struct dm_request table = { 0 };
    struct dm_target_spec spec = { .length = strtoull(text, NULL, 10), .target_type = "error" };
    spec.next = sizeof spec + 8;
    memcpy(table.data, &spec, sizeof spec);
    table.head.target_count = 1;
    if (dm_call(&table, DM_TABLE_LOAD, dev, 0) < 0)
        return -1;
    struct dm_request resume = { 0 };
    return dm_call(&resume, DM_DEV_SUSPEND, dev, DM_NOFLUSH_FLAG | DM_SKIP_LOCKFS_FLAG);
}

/* Devices that are done. */
static dev_t cut[64];
static _Atomic int cut_count;

static int is_cut(dev_t dev)
{
    for (int i = 0; i < cut_count; i++)
        if (cut[i] == dev)
            return 1;
    return 0;
}

/* All of the above for a device and everything under it. Returns 0 if no key
 * is left. */
static int cut_off(dev_t dev, int depth)
{
    dev_t below[8];
    if (is_cut(dev))
        return 0;
    int count = depth < 8 ? dm_neighbours(dev, "slaves", below, 8) : 0;

    struct dm_request suspend = { 0 };
    if (dm_call(&suspend, DM_DEV_SUSPEND, dev,
                DM_SUSPEND_FLAG | DM_NOFLUSH_FLAG | DM_SKIP_LOCKFS_FLAG) < 0)
        return -1;
    int left = wipe_keys(dev);
    if (replace_with_error(dev) == 0)
        left = 0;
    if (left == 0 && cut_count < (int)(sizeof cut / sizeof cut[0]))
        cut[cut_count++] = dev;
    for (int i = 0; i < count; i++)
        left |= cut_off(below[i], depth + 1);
    return left ? -1 : 0;
}

static int forget_stick_key(void)
{
    return cut_off(root_device, 0);
}

/* Other encrypted drives that are open, and passwords systemd asked for (it
 * keeps them in the kernel for a few minutes). */
static int forget_other_keys(void)
{
    syscall(SYS_keyctl, 7 /* KEYCTL_CLEAR */, -4 /* root's own keys */);
    DIR *dir = opendir("/sys/dev/block");
    if (!dir)
        return -1;
    int result = 0;
    struct dirent *e;
    while ((e = readdir(dir)) != NULL) {
        unsigned ma, mi;
        dev_t above[1];
        if (sscanf(e->d_name, "%u:%u", &ma, &mi) != 2 || !is_dm(makedev(ma, mi)))
            continue;
        if (dm_neighbours(makedev(ma, mi), "holders", above, 1) == 0)    /* the top of a pile */
            result |= cut_off(makedev(ma, mi), 0);
    }
    closedir(dir);
    return result;
}

/* --- b. Closing all programs --------------------------------------------------- */

/* Stop systemd, or it starts services again as fast as we end them. */
static int freeze_systemd(void)
{
    return freeze_fd >= 0 && pwrite(freeze_fd, "1", 1, 0) == 1 ? 0 : -1;
}

/* How many programs still hold memory? Not counted: systemd, ourselves, the
 * kernel's own threads, and programs that have ended ("Z": nobody is left to
 * take note of that, but their memory is already given back). */
static int programs_left(void)
{
    DIR *dir = opendir("/proc");
    if (!dir)
        return -1;
    int count = 0;
    struct dirent *e;
    while ((e = readdir(dir)) != NULL) {
        char path[NAME_MAX + 16], text[512], state;
        unsigned flags;
        long pid = strtol(e->d_name, NULL, 10);
        if (pid <= 1 || pid == getpid())
            continue;
        snprintf(path, sizeof path, "/proc/%s/stat", e->d_name);
        if (read_small_file(path, text, sizeof text) <= 0)
            continue;
        /* "PID (NAME) STATE PARENT GROUP SESSION TTY TTY-GROUP FLAGS ..." */
        char *rest = strrchr(text, ')');
        if (rest && sscanf(rest + 1, " %c %*d %*d %*d %*d %*d %u", &state, &flags) == 2 &&
            state != 'Z' && state != 'X' && !(flags & 0x00200000 /* a kernel thread */))
            count++;
    }
    closedir(dir);
    return count;
}

static long free_memory_mib(void)
{
    char text[512];
    long kib = 0;
    if (read_small_file("/proc/meminfo", text, sizeof text) > 0) {
        char *line = strstr(text, "MemFree:");
        if (line)
            sscanf(line, "MemFree: %ld", &kib);
    }
    return kib / 1024;
}

/* kill(-1) means: every process but systemd and ourselves. Goes on until all
 * have ended, or until nothing has moved for 3 seconds (a program with many
 * gigabytes takes a while to give them back). */
static int end_programs(void)
{
    int fewest = INT_MAX;
    long most = 0;
    int64_t moved = clock_ms(CLOCK_MONOTONIC);
    for (;;) {
        kill(-1, SIGKILL);
        int left = programs_left();
        long free_mib = free_memory_mib();
        if (left <= 0)
            return left;
        if (left < fewest || free_mib > most + 16) {
            fewest = left < fewest ? left : fewest;
            most = free_mib > most ? free_mib : most;
            moved = clock_ms(CLOCK_MONOTONIC);
        }
        if (clock_ms(CLOCK_MONOTONIC) - moved > 3000)
            return left;
        sleep_ms(20);
    }
}

/* --- c. The screen ----------------------------------------------------------------
 * The kernel's own text console. /dev/tty0 is whichever of its screens is in
 * front, the one the desktop was on. */
static int screen_works;
static char screen_text[512];

static int write_screen(void)
{
    /* No controlling terminal, and opened anew each time: the end of the
     * desktop may hang up the one we had. */
    int fd = open("/dev/tty0", O_WRONLY | O_NOCTTY | O_CLOEXEC);
    if (fd < 0)
        return -1;
    size_t length = strlen(screen_text);
    ssize_t n = write(fd, screen_text, length);
    close(fd);
    return n == (ssize_t)length ? 0 : -1;
}

/* The desktop told the kernel to draw nothing, and to ask before switching.
 * It is gone now, so take both back. Switching to graphics and to text again
 * makes the kernel set every screen up anew, whatever the desktop left. */
static int open_screen(void)
{
    if (printk_fd >= 0) {           /* no kernel messages between our lines */
        ssize_t ignored = pwrite(printk_fd, "0\n", 2, 0);
        (void)ignored;
    }
    int fd = open("/dev/tty0", O_WRONLY | O_NOCTTY | O_CLOEXEC);
    if (fd < 0)
        return -1;
    struct vt_mode plain = { .mode = VT_AUTO };
    ioctl(fd, VT_SETMODE, &plain);
    ioctl(fd, KDSETMODE, KD_GRAPHICS);
    int result = ioctl(fd, KDSETMODE, KD_TEXT);
    close(fd);
    return result < 0 ? -1 : write_screen();
}

/* Show a piece of text. "job" is open_screen the first time. */
static void __attribute__((format(printf, 3, 4)))
show_with(int (*job)(void), int64_t limit_ms, const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(screen_text, sizeof screen_text, fmt, ap);
    va_end(ap);
    screen_works = step(job, limit_ms) == 0;
}
#define show(...) do { if (screen_works) show_with(write_screen, 1000, __VA_ARGS__); } while (0)

#define INDENT "    "
#define LINE INDENT "%-34s "         /* "Clearing memory               " */

/* Flint's colours: 0 is the dark background, 3 the ember, 7 the text. */
#define SCREEN_START \
    "\033c\033[?25l\033]P01b1816\033]P3e8743b\033]P7eae4dc\033[0m\033[2J\033[H" \
    "\r\n\r\n" INDENT "\033[33mFlint\033[0m\r\n\r\n" INDENT "%s\r\n\r\n"

/* --- d. Clearing memory that belongs to no program ---------------------------------- */

/* Delete everything in a folder on the in-memory disk "dev". Takes fd over. */
static void empty_folder(int fd, dev_t dev, int depth)
{
    DIR *dir = fdopendir(fd);
    if (!dir) {
        close(fd);
        return;
    }
    /* Deleting while reading the list may skip some: look again. */
    for (int again = 1, round = 0; again && round < 4; round++) {
        struct dirent *e;
        again = 0;
        rewinddir(dir);
        while ((e = readdir(dir)) != NULL) {
            if (strcmp(e->d_name, ".") == 0 || strcmp(e->d_name, "..") == 0)
                continue;
            if (unlinkat(dirfd(dir), e->d_name, 0) == 0) {
                again = 1;
                continue;
            }
            if (errno != EISDIR || depth >= 100)
                continue;
            int sub = openat(dirfd(dir), e->d_name, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
            struct stat st;
            if (sub < 0)
                continue;
            if (fstat(sub, &st) == 0 && st.st_dev == dev)
                empty_folder(sub, dev, depth + 1);
            else
                close(sub);
            if (unlinkat(dirfd(dir), e->d_name, AT_REMOVEDIR) == 0)
                again = 1;
        }
    }
    closedir(dir);
}

/* In the mount table, spaces and the like are written as \040. */
static void unescape(char *path)
{
    char *to = path;
    for (const char *from = path; *from; to++) {
        if (from[0] == '\\' && from[1] >= '0' && from[1] <= '3' && from[2] >= '0' && from[2] <= '7' &&
            from[3] >= '0' && from[3] <= '7') {
            *to = (char)((from[1] - '0') * 64 + (from[2] - '0') * 8 + (from[3] - '0'));
            from += 4;
        } else {
            *to = *from++;
        }
    }
    *to = '\0';
}

/* Files kept in memory: /tmp, /run, /dev/shm, a program's private ones. Delete
 * them and take the disk away. (/dev itself is of another type and stays.) */
static int empty_memory_disks(void)
{
    static char table[128 * 1024];
    if (read_small_file("/proc/self/mountinfo", table, sizeof table) <= 0)
        return -1;
    /* From the last line to the first: what was mounted later is on top. */
    for (char *line; (line = strrchr(table, '\n')) != NULL || *table; ) {
        char *text = line ? line + 1 : table;
        char path[4096], type[64];
        char *rest = strstr(text, " - ");
        if (rest && sscanf(text, "%*s %*s %*s %*s %4095s", path) == 1 &&
            sscanf(rest + 3, "%63s", type) == 1) {
            unescape(path);
            int in_memory = strcmp(type, "tmpfs") == 0 || strcmp(type, "ramfs") == 0;
            if (in_memory) {
                int fd = open(path, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
                struct statfs fs;
                struct stat st;
                /* Make sure twice that this is not a real disk. */
                if (fd >= 0 && fstatfs(fd, &fs) == 0 && fstat(fd, &st) == 0 &&
                    ((unsigned)fs.f_type == 0x01021994u || (unsigned)fs.f_type == 0x858458f6u))
                    empty_folder(fd, st.st_dev, 0);
                else if (fd >= 0)
                    close(fd);
            }
            if (in_memory || strncmp(type, "fuse", 4) == 0)
                umount2(path, MNT_DETACH | UMOUNT_NOFOLLOW);
        }
        *text = '\0';
        if (line)
            *line = '\0';
    }
    /* Memory that programs shared and that outlives them (System V). */
    struct shm_info info;
    struct shmid_ds segment;
    int last = shmctl(0, SHM_INFO, (struct shmid_ds *)(void *)&info);
    for (int i = 0; i <= last; i++) {
        int id = shmctl(i, SHM_STAT_ANY, &segment);
        if (id >= 0)
            shmctl(id, IPC_RMID, NULL);
    }
    return 0;
}

/* Memory that was compressed to make room (zram): switch it off and reset it.
 * What programs had there is already given back; this frees the rest. */
static int empty_zram(void)
{
    char text[4096], *save = NULL;
    if (read_small_file("/proc/swaps", text, sizeof text) <= 0)
        return -1;
    for (char *line = strtok_r(text, "\n", &save); line; line = strtok_r(NULL, "\n", &save)) {
        char device[64], path[128];
        if (sscanf(line, "/dev/%63s", device) != 1 || strncmp(device, "zram", 4) != 0)
            continue;
        snprintf(path, sizeof path, "/dev/%s", device);
        if (swapoff(path) != 0)
            continue;
        snprintf(path, sizeof path, "/sys/block/%s/reset", device);
        int fd = open(path, O_WRONLY | O_CLOEXEC);
        if (fd >= 0) {
            ssize_t ignored = write(fd, "1", 1);
            (void)ignored;
            close(fd);
        }
    }
    return 0;
}

/* Data that other drives still wait for. For the stick itself every write now
 * fails, and only then does the kernel let go of what it wanted to write. */
static int write_out(void)
{
    sync();
    return 0;
}

/* The kernel's copies of files, folders and names. Some become free only after
 * others, so a few rounds. */
static int drop_caches(void)
{
    if (drop_fd < 0)
        return -1;
    long before = free_memory_mib();
    for (int i = 0; i < 5; i++) {
        kill(-1, SIGKILL);          /* in case something did start again */
        if (pwrite(drop_fd, "3\n", 2, 0) != 2)
            return -1;
        sleep_ms(50);
        long now = free_memory_mib();
        if (i > 0 && now <= before + 8)
            break;
        before = now;
    }
    return 0;
}

/* --- All of it ------------------------------------------------------------------------ */

/* Open what act() needs, at start, and say what it will be able to do. */
static void prepare_clearing(void)
{
    if (is_dm(root_device)) {
        dm_fd = open("/dev/mapper/control", O_RDWR | O_CLOEXEC);
        if (dm_fd < 0)
            say("note: can't open /dev/mapper/control (%s); a pull won't wipe the stick's key", strerror(errno));
    }
    freeze_fd = open("/sys/fs/cgroup/init.scope/cgroup.freeze", O_WRONLY | O_CLOEXEC);
    drop_fd = open("/proc/sys/vm/drop_caches", O_WRONLY | O_CLOEXEC);
    printk_fd = open("/proc/sys/kernel/printk", O_WRONLY | O_CLOEXEC);
    if (freeze_fd < 0 || drop_fd < 0)
        say("note: can't open what I need to clear all memory (%s)", strerror(errno));
    if (!memory_is_zeroed)
        say("note: init_on_free=1 is not on the kernel command line; a pull won't clear memory");
    say("a pull forgets the stick's key: %s; clears memory: %s",
        dm_fd >= 0 ? "yes" : "no", memory_is_zeroed && drop_fd >= 0 ? "yes" : "no");
}

static void act(const struct reason *why)
{
    char line[256];
    if (dry_run) {
        snprintf(line, sizeof line, "<4>flint-unplugd: DRY RUN: %s; would power off now\n", why->log);
        kernel_log(line);
        say("DRY RUN: %s; would clear memory and power off now", why->log);
        exit(0);
    }
    snprintf(line, sizeof line, "<1>flint-unplugd: %s; clearing memory, then powering off now\n", why->log);
    kernel_log(line);

    /* Nobody may end us now, and writing to a dead journal must not either. */
    sigset_t all;
    sigfillset(&all);
    pthread_sigmask(SIG_SETMASK, &all, NULL);
    guard_until = clock_ms(CLOCK_MONOTONIC) + EVERYTHING_MS;
    start_job(guard);

    /* If this doesn't work at once, it will once the programs are gone. But
     * a stick that isn't ours must not be written to for a moment longer. */
    int key = dm_fd >= 0 ? step(forget_stick_key, 1500) : -1;
    if (why->other_stick && key != 0)
        switch_off();
    step(start_watchdog, 1000);
    step(freeze_systemd, 500);
    int programs = step(end_programs, 20000);

    show_with(open_screen, 5000, SCREEN_START, why->screen);
    show(LINE "%s\r\n", "Closing all programs", programs == 0 ? "done" : "not all would close");
    if (dm_fd >= 0) {
        if (key != 0)
            key = step(forget_stick_key, 2000);
        show(LINE "%s\r\n", "Forgetting the stick's key", key == 0 ? "done" : "didn't work");
    }

    show(LINE, "Clearing memory");
    step(empty_memory_disks, 15000);
    if (!why->other_stick)
        step(write_out, 4000);
    step(forget_other_keys, 3000);
    step(empty_zram, 5000);
    int memory = step(drop_caches, 20000);
    show("%s\r\n", !memory_is_zeroed ? "not possible" : memory == 0 && programs == 0 ? "done" : "not all of it");
    snprintf(line, sizeof line, "<1>flint-unplugd: key %s, %d programs left, memory %s, %ld MiB free\n",
             key == 0 ? "wiped" : "not wiped", programs, memory == 0 ? "cleared" : "not cleared",
             free_memory_mib());
    kernel_log(line);

    show(INDENT "Switching off\r\n\r\n" INDENT "To use Flint again, plug the stick in and start the PC.\r\n");
    if (screen_works)
        sleep_ms(SHOW_MS);
    switch_off();
}

/* A "remove" arrived for the root disk or a parent of it. The kernel
 * announces a removal just before it finishes deleting the device, so give
 * it up to one second to make the disk's entry disappear. */
static void confirm_and_act(const char *devpath)
{
    for (int i = 0; i < 200; i++) {
        if (root_disk_gone())
            act(&PULLED);
        sleep_ms(5);
    }
    say("ignored a \"remove\" for %s: the root disk is still there", devpath);
}

/* -------------------------------------------------------------------------
 *  Case C: plugged in but dead.
 * ------------------------------------------------------------------------- */

/* (Re)open the disk's state file. Not every kind of disk has one. */
static void open_state(void)
{
    char path[PATH_MAX + 32];
    if (state_fd >= 0)
        close(state_fd);
    snprintf(path, sizeof path, "/sys%s/device/state", disk_devpath);
    state_fd = open(path, O_RDONLY | O_CLOEXEC);
}

/* Has the kernel given up on the disk? ("offline" after its own repair
 * attempts failed; "transport-offline" when the connection to it is dead.)
 * An error means the disk is being removed: cases A and B deal with that. */
static int disk_is_offline(void)
{
    char state[32];
    ssize_t n = state_fd >= 0 ? pread(state_fd, state, sizeof state - 1, 0) : -1;
    if (n <= 0)
        return 0;
    state[n] = '\0';
    state[strcspn(state, "\n")] = '\0';
    return strcmp(state, "offline") == 0 || strcmp(state, "transport-offline") == 0;
}

static void look_at_state(void)
{
    static int64_t offline_since = -1;
    if (!disk_is_offline()) {
        if (offline_since >= 0)
            say("the stick works again");
        offline_since = -1;
        return;
    }
    int64_t now = clock_ms(CLOCK_MONOTONIC);
    if (offline_since < 0) {
        offline_since = now;
        kernel_log("<3>flint-unplugd: the Flint stick stopped working; "
                   "switching off in 10 seconds unless it recovers\n");
    } else if (now - offline_since >= OFFLINE_MS) {
        act(&DEAD);
    }
}

/* -------------------------------------------------------------------------
 *  Case D: is this still our stick, as we left it?
 *
 *  btrfs keeps its header ("superblock", 4 KiB) 64 KiB into the filesystem.
 *  In it, at byte 0x20 the filesystem's ID (16 bytes), at 0x40 the text
 *  "_BHRfS_M", at 0x48 the generation (8 bytes, lowest first). Every batch of
 *  writes ends with the header and then its spare copy, 64 MiB in.
 * ------------------------------------------------------------------------- */
#define SUPER_OFFSET 65536
#define SPARE_OFFSET (64 * 1024 * 1024)

enum stick { OURS, NOT_OURS, USED_ELSEWHERE, UNREADABLE };

static int read_super(off_t offset)
{
    ssize_t n;
    do
        n = pread(root_fd, super_block, sizeof super_block, offset);
    while (n < 0 && errno == EINTR);
    return n == (ssize_t)sizeof super_block ? 0 : -1;
}

static int super_is_btrfs(void)
{
    return memcmp(super_block + 0x40, "_BHRfS_M", 8) == 0;
}

/* Is the block just read the header of Flint's filesystem? */
static int super_is_ours(void)
{
    return super_is_btrfs() && memcmp(super_block + 0x20, root_fsid, sizeof root_fsid) == 0;
}

static uint64_t super_generation(void)
{
    uint64_t generation = 0;
    for (int i = 7; i >= 0; i--)
        generation = generation << 8 | super_block[0x48 + i];
    return generation;
}

/* Can the counter on the stick belong to what the kernel has in memory? */
static int counters_fit(uint64_t on_stick, uint64_t in_kernel)
{
    return on_stick <= in_kernel && on_stick + 2 >= in_kernel;
}

/* Compare what is on the stick with what the kernel thinks is on it.
 *
 * The kernel's counter is the batch of writes it is collecting (or the last
 * one, when there is nothing to write), so it is ahead of the stick's by 0 or
 * 1, and by 2 for a moment while one batch is being finished and the next has
 * begun. The stick is read first and the kernel's counter second: the kernel
 * only counts up, so the stick can never be ahead unless someone else wrote
 * to it.
 *
 * *on_stick is the header's counter, or the spare copy's if that is the one
 * that doesn't fit. A spare copy that can't be read says nothing. */
static enum stick look_at_stick(uint64_t *on_stick, uint64_t *in_kernel)
{
    *on_stick = *in_kernel = 0;
    if (read_super(SUPER_OFFSET) < 0)
        return UNREADABLE;
    if (!super_is_ours())
        return NOT_OURS;
    *on_stick = super_generation();

    uint64_t on_spare = *on_stick;
    if (spare_header && read_super(SPARE_OFFSET) == 0) {
        if (!super_is_ours())
            return NOT_OURS;
        on_spare = super_generation();
    }

    char text[32];
    ssize_t n = pread(generation_fd, text, sizeof text - 1, 0);
    if (n <= 0)
        return OURS;                /* can't compare the counters; the ID is right */
    text[n] = '\0';
    *in_kernel = strtoull(text, NULL, 10);
    if (!counters_fit(*on_stick, *in_kernel))
        return USED_ELSEWHERE;
    if (!counters_fit(on_spare, *in_kernel)) {
        *on_stick = on_spare;
        return USED_ELSEWHERE;
    }
    return OURS;
}

/* Get ready for case D: open the root filesystem's device and find its ID.
 * Without it (not btrfs, or no permission) the other cases still work. */
static void prepare_stick_check(const char *source)
{
    root_fd = open(source, O_RDONLY | O_DIRECT | O_CLOEXEC);
    if (root_fd < 0 || read_super(SUPER_OFFSET) < 0) {
        say("note: can't read %s directly (%s); after sleep I can't check that the stick is still the same one",
            source, strerror(errno));
    } else if (!super_is_btrfs()) {
        say("note: %s is not btrfs; after sleep I can't check that the stick is still the same one", source);
    } else {
        memcpy(root_fsid, super_block + 0x20, sizeof root_fsid);
        /* A worn stick may have lost the spare copy. Then it's left out, or
         * the PC would switch off every time it wakes up. */
        uint64_t generation = super_generation();
        spare_header = read_super(SPARE_OFFSET) == 0 && super_is_ours() &&
                       super_generation() + 2 >= generation;
        if (!spare_header)
            say("note: the filesystem's spare header is damaged; after sleep I only check the main one");
        char path[96];
        size_t at = (size_t)snprintf(path, sizeof path, "/sys/fs/btrfs/");
        for (int i = 0; i < 16; i++)
            at += (size_t)snprintf(path + at, sizeof path - at, "%s%02x",
                                   i == 4 || i == 6 || i == 8 || i == 10 ? "-" : "", root_fsid[i]);
        snprintf(path + at, sizeof path - at, "/generation");
        generation_fd = open(path, O_RDONLY | O_CLOEXEC);
        if (generation_fd >= 0)
            return;
        say("note: can't open %s (%s); after sleep I can't check that the stick is still the same one",
            path, strerror(errno));
    }
    if (root_fd >= 0)
        close(root_fd);
    root_fd = -1;
}

/* The PC just woke up (or may have). Returns 1 when done, 0 to be called
 * again at the next tick because the stick couldn't be read. */
static int check_after_wake(void)
{
    if (root_disk_gone())                              /* case B */
        act(&GONE);
    if (root_fd < 0)
        return 1;

    uint64_t on_stick, in_kernel;
    enum stick found = OURS;
    /* Powering off loses unsaved work, so a bad answer must come three times. */
    for (int i = 0; i < 3; i++) {
        if (i > 0)
            sleep_ms(5);
        found = look_at_stick(&on_stick, &in_kernel);
        if (found == OURS) {
            say("the PC woke up or its clock was set: still the same stick (counter %llu, here %llu)",
                (unsigned long long)on_stick, (unsigned long long)in_kernel);
            return 1;
        }
        if (found == UNREADABLE)
            break;
    }
    switch (found) {
    case NOT_OURS:
        act(&OTHER_STICK);
        break;
    case USED_ELSEWHERE:
        act(&CHANGED);
        break;
    default:
        if (root_disk_gone())
            act(&GONE);
        break;
    }
    return 0;
}

/* Set the timer that the kernel cancels when the PC wakes up. Returns 1 if
 * the clock jumped just while we did that. */
static int arm_wake_timer(int timer)
{
    struct itimerspec far = { .it_value.tv_sec = 4102444800 };    /* the year 2100 */
    int jumped = 0;
    for (int i = 0; i < 5; i++) {
        if (timerfd_settime(timer, TFD_TIMER_ABSTIME | TFD_TIMER_CANCEL_ON_SET, &far, NULL) == 0)
            break;
        if (errno != ECANCELED)
            break;
        jumped = 1;
    }
    return jumped;
}

/* -------------------------------------------------------------------------
 *  Case A: one kernel announcement, "n" bytes in event_buf.
 * ------------------------------------------------------------------------- */
static void handle_event(ssize_t n)
{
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
        return;

    if (strcmp(action, "remove") == 0 && is_self_or_parent(devpath, disk_devpath)) {
        confirm_and_act(devpath);
    } else if (strcmp(action, "move") == 0 && devpath_old &&
               is_self_or_parent(devpath_old, disk_devpath)) {
        /* The disk (or a parent) got a new place in /sys. Very rare.
         * Look the disk up again by its numbers, which don't change. */
        char link[64], path[PATH_MAX];
        snprintf(link, sizeof link, "/sys/dev/block/%s", disk_numbers);
        if (realpath(link, path) && strncmp(path, "/sys/", 5) == 0) {
            snprintf(disk_devpath, sizeof disk_devpath, "%s", path + 4);
            open_state();
            say("the root disk moved; now watching %s", disk_devpath);
        } else if (root_disk_gone()) {
            act(&PULLED);
        }
    }
}

/* -------------------------------------------------------------------------
 *  Settings from the kernel command line.
 * ------------------------------------------------------------------------- */
/* Returns 1 if "flint.unplugd=off" (or =0) is on the kernel command line.
 * Sets dry_run for "flint.unplugd=dry-run", and memory_is_zeroed. */
static int read_kernel_command_line(void)
{
    char cmdline[4096];
    if (read_small_file("/proc/cmdline", cmdline, sizeof cmdline) <= 0)
        return 0;
    int off = 0;
    for (char *word = strtok(cmdline, " \t\n"); word; word = strtok(NULL, " \t\n")) {
        if (strcmp(word, "init_on_free=1") == 0)
            memory_is_zeroed = 1;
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
    root_device = st.st_rdev;
    prepare_stick_check(source);
    prepare_clearing();
    if (check_only) {
        say("the PC's own watchdog: %s", access("/dev/watchdog", F_OK) == 0 ? "found" : "this PC has none");
        if (root_fd < 0)
            return 0;
        uint64_t on_stick, in_kernel;
        enum stick stick = look_at_stick(&on_stick, &in_kernel);
        say("check after sleep: %s (counter on the stick %llu, in the kernel %llu)",
            stick == OURS ? "this is the stick Flint runs from" :
            stick == UNREADABLE ? "can't read the stick" : "NOT the stick Flint runs from",
            (unsigned long long)on_stick, (unsigned long long)in_kernel);
        return stick == OURS ? 0 : EXIT_NOT_OUR_STICK;
    }

    /* Open everything needed at the moment of the pull, now. */
    sys_dev_block_fd = open("/sys/dev/block", O_PATH | O_DIRECTORY | O_CLOEXEC);
    if (sys_dev_block_fd < 0) {
        say("can't open /sys/dev/block: %s", strerror(errno));
        return 1;
    }
    kmsg_fd = open("/dev/kmsg", O_WRONLY | O_CLOEXEC);
    if (kmsg_fd < 0)
        say("note: can't open the kernel log /dev/kmsg (%s); continuing without it", strerror(errno));
    sysrq_fd = open("/proc/sysrq-trigger", O_WRONLY | O_CLOEXEC);
    if (sysrq_fd < 0)
        say("note: can't open /proc/sysrq-trigger (%s); if this PC ignores the power-off, I can't restart it",
            strerror(errno));
    open_state();
    int wake_timer = timerfd_create(CLOCK_REALTIME, TFD_NONBLOCK | TFD_CLOEXEC);
    if (wake_timer < 0)
        say("note: no wake-up timer (%s); I'll notice waking up within 2 seconds instead", strerror(errno));

    /* Lock the whole program into RAM, now and for anything it uses later. */
    prefault_stack();
    if (mlockall(MCL_CURRENT | MCL_FUTURE) != 0) {
        say("can't lock myself into RAM (mlockall: %s); refusing to run, because "
            "I could hang reading from a stick that is gone", strerror(errno));
        return 1;
    }
    if (start_threads() < 0) {
        say("can't make my threads; refusing to run, because I couldn't act on a pull");
        return 1;
    }

    /* If the stick went away while we were starting up, act now. */
    if (root_disk_gone())
        act(&PULLED);

    say("watching for the stick to be pulled out%s", dry_run ? " (DRY RUN: will not clear anything or power off)" : "");

    struct pollfd fds[2] = {
        { .fd = sock, .events = POLLIN },
        { .fd = wake_timer, .events = POLLIN },        /* poll() skips it if it is -1 */
    };
    int wake_checks = wake_timer >= 0 && arm_wake_timer(wake_timer) ? WAKE_RETRIES : 0;
    for (;;) {
        int64_t before = clock_ms(CLOCK_BOOTTIME);      /* goes on while the PC sleeps */
        if (poll(fds, 2, TICK_MS) < 0 && errno != EINTR) {
            say("waiting for events failed: %s", strerror(errno));
            return 1;
        }

        /* Did the PC sleep? This comes before everything else: if this is
         * another stick now, every moment counts. */
        if (clock_ms(CLOCK_BOOTTIME) - before > TICK_MS + 1000)
            wake_checks = WAKE_RETRIES;
        if (wake_timer >= 0 && fds[1].revents) {
            uint64_t expirations;
            if (read(wake_timer, &expirations, sizeof expirations) < 0 && errno == ECANCELED)
                wake_checks = WAKE_RETRIES;
            if (arm_wake_timer(wake_timer))
                wake_checks = WAKE_RETRIES;
        }
        if (wake_checks > 0) {
            wake_checks--;
            if (check_after_wake())
                wake_checks = 0;
            else if (wake_checks == 0)
                say("the stick couldn't be read for a minute after waking; "
                    "I can't tell whether it is still the same one");
        }

        look_at_state();

        /* Read all announcements that have arrived. */
        while (fds[0].revents) {
            struct sockaddr_nl from;
            struct iovec iov = { event_buf, sizeof event_buf - 1 };
            struct msghdr msg = { .msg_name = &from, .msg_namelen = sizeof from,
                                  .msg_iov = &iov, .msg_iovlen = 1 };
            ssize_t n = recvmsg(sock, &msg, MSG_DONTWAIT);
            if (n < 0) {
                if (errno == EINTR)
                    continue;
                if (errno == EAGAIN)
                    break;
                if (errno == ENOBUFS) {
                    /* Too many events at once: some were lost, maybe the one
                     * we want. Look at the disk directly instead. */
                    if (root_disk_gone())
                        act(&PULLED);
                    continue;
                }
                say("reading kernel uevents failed: %s", strerror(errno));
                return 1;
            }
            /* Only trust messages sent by the kernel itself (sender id 0). */
            if (from.nl_pid == 0 && !(msg.msg_flags & MSG_TRUNC))
                handle_event(n);
        }
    }
}

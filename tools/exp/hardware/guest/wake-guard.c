/* W0.5 prototype: "is this still OUR stick, as we left it?" right after waking.
 * For the builder of flint-unplugd triggers B and C (W1.7). Not shipped.
 *
 *   wake-guard PARTITION MAPPER FSID [--dry-run]
 *   e.g. wake-guard /dev/sda4 /dev/mapper/luks-... 204a0a6b-...
 *
 * How it learns of a wake: a CLOCK_REALTIME timer armed far in the future with
 * TFD_TIMER_CANCEL_ON_SET. The kernel cancels it on resume (timerfd_resume),
 * so read() returns ECANCELED at once. No polling. A clock step (NTP) also
 * cancels it: then the checks below just pass.
 * What it checks, reading the stick with O_DIRECT (past the page cache):
 *   1. the LUKS UUID on the partition is the one seen at start
 *      (else: a different stick that the kernel took for ours);
 *   2. the btrfs generation on disk is not NEWER than the kernel's own idea of
 *      it, /sys/fs/btrfs/FSID/generation (else: this stick was used in another
 *      PC while this one slept; one more commit from here would wreck it).
 * Any mismatch: power off at once, without sync. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/reboot.h>
#include <sys/timerfd.h>
#include <time.h>
#include <unistd.h>
static char *buf; static int kmsg, part, map, genfd, dry;
static void klog(const char *s) { ssize_t i = write(kmsg, s, strlen(s)); (void)i; }
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec / 1e9; }
static int luks_uuid(char *out) {
    if (pread(part, buf, 4096, 0) != 4096) return -errno;
    memcpy(out, buf + 0xA8, 40); out[39] = 0; return 0;
}
static int64_t disk_gen(void) {             /* btrfs superblock at 64 KiB, generation at +0x48 */
    if (pread(map, buf, 4096, 65536) != 4096) return -errno;
    if (memcmp(buf + 0x40, "_BHRfS_M", 8)) return -1000;
    uint64_t g; memcpy(&g, buf + 0x48, 8); return (int64_t)g;
}
static long long kernel_gen(void) { char b[32] = ""; pread(genfd, b, 31, 0); return atoll(b); }
int main(int c, char **v) {
    if (c < 4) return 2;
    dry = c > 4; char p[200], u0[40], u[40], m[400];
    buf = aligned_alloc(4096, 4096); memset(buf, 0, 4096);
    snprintf(p, sizeof p, "/sys/fs/btrfs/%s/generation", v[3]);
    kmsg = open("/dev/kmsg", O_WRONLY); part = open(v[1], O_RDONLY | O_DIRECT);
    map = open(v[2], O_RDONLY | O_DIRECT); genfd = open(p, O_RDONLY);
    if (part < 0 || map < 0 || genfd < 0 || luks_uuid(u0)) { perror("open"); return 1; }
    int t = timerfd_create(CLOCK_REALTIME, 0);
    mlockall(MCL_CURRENT | MCL_FUTURE);
    snprintf(m, sizeof m, "<5>wake-guard: start, luks %s, generation disk %lld kernel %lld\n", u0, (long long)disk_gen(), kernel_gen()); klog(m);
    for (;;) {
        struct itimerspec far = { .it_value.tv_sec = 4102444800 }; uint64_t x;
        timerfd_settime(t, TFD_TIMER_ABSTIME | TFD_TIMER_CANCEL_ON_SET, &far, 0);
        long long kb = kernel_gen();
        if (read(t, &x, 8) >= 0 || errno != ECANCELED) continue;
        double a = now(); long long kg = kernel_gen();
        int e = luks_uuid(u); int64_t g = e ? 0 : disk_gen(); double b = now();
        int bad = e == 0 && (strcmp(u, u0) || g == -1000 || (g >= 0 && g > kg));
        snprintf(m, sizeof m, "<%d>wake-guard: %s: read in %.1f ms (err %d), luks %s, generation disk %lld kernel %lld (at arming %lld)\n",
                 bad ? 0 : 5, bad ? "NOT OUR STICK AS WE LEFT IT" : "ok", (b - a) * 1000, e, strcmp(u, u0) ? "DIFFERENT" : "same", (long long)g, kg, kb);
        klog(m);
        if (bad && !dry) { klog("<0>wake-guard: powering off now\n"); reboot(RB_POWER_OFF); }
    }
}

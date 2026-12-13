/* Tries parts of flint-unplugd on made-up data, without a VM and without
 * ending anything: run by selftest.sh, which makes the data. It is the real
 * program, included whole; only main() is another one. */
#define main daemon_main
#include "../src/flint-unplugd.c"
#undef main
#include <assert.h>

static int quick(void) { return 7; }
static int slow_but_wakes(void)
{
    struct timespec t = { 30, 0 };
    return nanosleep(&t, NULL) < 0 && errno == EINTR ? 5 : 0;
}
static int stuck(void) { for (;;) sleep_ms(1000); }

/* Is a tmpfs or ramfs mounted anywhere but under this folder? */
static int foreign_memory_disk(const char *folder)
{
    static char text[128 * 1024];
    char *save = NULL, path[4096], type[64];
    read_small_file("/proc/self/mountinfo", text, sizeof text);
    for (char *line = strtok_r(text, "\n", &save); line; line = strtok_r(NULL, "\n", &save)) {
        char *rest = strstr(line, " - ");
        if (rest && sscanf(line, "%*s %*s %*s %*s %4095s", path) == 1 && sscanf(rest + 3, "%63s", type) == 1 &&
            (!strcmp(type, "tmpfs") || !strcmp(type, "ramfs") || !strncmp(type, "fuse", 4)) &&
            strncmp(path, folder, strlen(folder)) != 0) {
            fprintf(stderr, "still mounted: %s (%s)\n", path, type);
            return 1;
        }
    }
    return 0;
}

int main(int argc, char **argv)
{
    assert(argc == 3);
    assert(start_threads() == 0);
    if (strcmp(argv[1], "steps") == 0) {
        int64_t t = clock_ms(CLOCK_MONOTONIC);
        assert(step(quick, 1000) == 7);
        assert(step(slow_but_wakes, 200) == 5);        /* the signal ended its wait */
        assert(step(stuck, 200) == -1);                /* left behind */
        for (int i = 0; i < 50; i++)
            assert(step(quick, 1000) == 7);            /* helpers are used again */
        t = clock_ms(CLOCK_MONOTONIC) - t;
        assert(t > 600 && t < 2500);
        assert(programs_left() > 0 && free_memory_mib() > 0);
        puts("steps: ok");
    } else if (strcmp(argv[1], "cut") == 0) {          /* argv[2]: a device-mapper device */
        struct stat st;
        assert(stat(argv[2], &st) == 0 && S_ISBLK(st.st_mode) && is_dm(st.st_rdev));
        root_device = st.st_rdev;
        dm_fd = open("/dev/mapper/control", O_RDWR | O_CLOEXEC);
        assert(dm_fd >= 0);
        int64_t t = clock_ms(CLOCK_MONOTONIC);
        assert(step(forget_stick_key, 1500) == 0);
        printf("cut: ok, %d device(s) in %lld ms\n", cut_count, (long long)(clock_ms(CLOCK_MONOTONIC) - t));
        assert(step(forget_stick_key, 1500) == 0);     /* once more does nothing */
    } else if (strcmp(argv[1], "empty") == 0) {        /* argv[2]: the only folder with memory disks */
        assert(!foreign_memory_disk(argv[2]));
        assert(step(empty_memory_disks, 15000) == 0);
        puts("empty: ok");
    } else {
        return 2;
    }
    return 0;
}

/* Run against the packaged two-step plugin inside build-plymouth.sh.
 * Exercise plymouthd's callbacks with a memory display and dummy text. */
#include <assert.h>
#include <locale.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "ply-boot-splash-plugin.h"
#include "ply-pixel-buffer.h"
#include "ply-utils.h"

static const char ask[] = "Type your password to start Flint";
static const char f2[] = "\033[[B";
static const char sample[] = "Juniper!42";
static ply_pixel_buffer_t *surface;
static const ply_boot_splash_plugin_interface_t *api;
static ply_boot_splash_plugin_t *plugin;
static bool caps;

/* Replace only the renderer. Plymouth does the drawing and event dispatch. */
ply_pixel_buffer_t *ply_renderer_get_buffer_for_head(ply_renderer_t *r, ply_renderer_head_t *head)
{
    return surface;
}
void ply_renderer_flush_head(ply_renderer_t *r, ply_renderer_head_t *head) {}
bool ply_renderer_get_capslock_state(ply_renderer_t *r) { return caps; }
const char *ply_renderer_get_keymap(ply_renderer_t *r) { return "us"; }
extern const ply_boot_splash_plugin_interface_t *ply_boot_splash_plugin_get_interface(void);

static void edit(const char *entry)
{
    api->display_password(plugin, ask, ply_utf8_string_get_length(entry, strlen(entry)));
    api->display_prompt(plugin, ask, entry, true);
}

int main(int argc, char **argv)
{
    assert(argc == 5);
    alarm(20);
    setlocale(LC_ALL, "C.UTF-8");
    int w = atoi(argv[1]), h = atoi(argv[2]), scale = atoi(argv[3]);
    const char *test = argv[4];
    size_t bytes = (size_t)w * h * 4;
    ply_event_loop_t *loop = ply_event_loop_get_default();
    surface = ply_pixel_buffer_new(w, h);
    ply_pixel_buffer_set_device_scale(surface, scale);
    ply_pixel_display_t *display = ply_pixel_display_new(NULL, NULL);
    ply_key_file_t *config = ply_key_file_new("/usr/share/plymouth/themes/flint/flint.plymouth");
    assert(ply_key_file_load(config));
    api = ply_boot_splash_plugin_get_interface();
    plugin = api->create_plugin(config);
    api->add_pixel_display(plugin, display);
    assert(api->show_splash_screen(plugin, loop, ply_buffer_new(), PLY_BOOT_SPLASH_MODE_BOOT_UP));

    void *frame = ply_pixel_buffer_get_argb32_data(surface);
    void *masked = malloc(bytes);
    void *shown = malloc(bytes);
    edit("");
    edit(sample);
    memcpy(masked, frame, bytes);
    edit("0123456789");
    assert(!memcmp(frame, masked, bytes));
    if (!strcmp(test, "fallback")) {
        assert(api->validate_input(plugin, sample, f2));
        assert(!memcmp(frame, masked, bytes));
        return 0;
    }

    edit(sample);
    assert(!api->validate_input(plugin, sample, f2));
    memcpy(shown, frame, bytes);
    assert(memcmp(shown, masked, bytes));
    edit("0123456789");
    assert(memcmp(shown, frame, bytes)); /* The text actually changed. */
    edit(sample);
    assert(!memcmp(shown, frame, bytes));
    assert(!api->validate_input(plugin, sample, f2));
    assert(!memcmp(frame, masked, bytes));
    edit(sample);
    assert(!api->validate_input(plugin, sample, "\033[12~"));
    assert(!memcmp(frame, shown, bytes));
    assert(api->validate_input(plugin, sample, "\n"));
    assert(!memcmp(frame, masked, bytes));

    api->display_normal(plugin);
    edit(sample);
    assert(!memcmp(frame, masked, bytes));
    if (!strcmp(test, "timeout")) {
        assert(!api->validate_input(plugin, sample, f2));
        assert(!memcmp(frame, shown, bytes));
        double start = ply_get_timestamp();
        while (ply_get_timestamp() - start < 5.3)
            ply_event_loop_process_pending_events(loop);
        assert(!memcmp(frame, masked, bytes));
    }
    /* Dump a real masked frame for optional review, never the visible one. */
    if (!strcmp(test, "preview"))
        assert(fwrite(frame, 1, bytes, stdout) == bytes);

    caps = true;
    double deadline = ply_get_timestamp() + .5;
    while (!memcmp(frame, masked, bytes) && ply_get_timestamp() < deadline)
        ply_event_loop_process_pending_events(loop);
    assert(memcmp(frame, masked, bytes));
    api->display_message(plugin, "That password didn't work. Please try again.");
    assert(!api->validate_input(plugin, sample, f2));
    edit("Accent-\xc3\xa9");
    edit("This deliberately long example scrolls to its last character.");
    edit("");
    edit(sample);
    api->validate_input(plugin, sample, "\033"); /* Escape can open Plymouth's console. */
    api->display_password(plugin, "Another disk", 10);
    api->display_prompt(plugin, "Another disk", sample, true);
    assert(api->validate_input(plugin, sample, f2));
    api->display_normal(plugin);
    api->hide_splash_screen(plugin, loop);
    api->destroy_plugin(plugin);
    free(masked);
    free(shown);
    return 0;
}

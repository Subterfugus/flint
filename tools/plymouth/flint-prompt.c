/* SPDX-License-Identifier: GPL-3.0-or-later
 * Included by Plymouth's two-step plugin, for Flint's disk prompt only.
 * plymouthd owns the entry. Never keep a password pointer, make a second
 * password string, or send the text to a Plymouth label/log/console.
 */
#include <cairo-ft.h>
#include <math.h>

#define FLINT_ART "/usr/share/flint/startup/"
#define FLINT_FONTS "/usr/share/fonts/truetype/noto/"

#define FLINT_ASK "Type your password to start Flint"

typedef struct flint_panel {
        ply_pixel_display_t *display;
        ply_pixel_buffer_t *pixels;
        cairo_surface_t *wallpaper;
        cairo_t *cr;
        cairo_font_face_t *regular, *bold, *mono;
        int width, height, scale, bullets;
        double unit, x, y, until, last_toggle;
        bool lake, caps;
        char layout[64];
} flint_panel_t;

/* Cairo may cache a face after the context is gone. Tie the FreeType
 * resources to that face rather than to the lifetime of a password box. */
typedef struct {
        FT_Library library;
        FT_Face face;
} flint_font_t;

static void
flint_free_font (void *data)
{
        flint_font_t *font = data;
        if (font->face)
                FT_Done_Face (font->face);
        if (font->library)
                FT_Done_FreeType (font->library);
        free (font);
}

static cairo_font_face_t *
flint_font (const char *path)
{
        static cairo_user_data_key_t key;
        flint_font_t *font = calloc (1, sizeof *font);
        if (!font)
                return NULL;
        if (!FT_Init_FreeType (&font->library) && !FT_New_Face (font->library, path, 0, &font->face)) {
                cairo_font_face_t *face = cairo_ft_font_face_create_for_ft_face (font->face, 0);
                if (cairo_font_face_set_user_data (face, &key, font, flint_free_font) == CAIRO_STATUS_SUCCESS)
                        return face;
                cairo_font_face_destroy (face);
        }
        flint_free_font (font);
        return NULL;
}

static void
flint_ink (cairo_t *cr, unsigned rgb, double alpha)
{
        cairo_set_source_rgba (cr, (rgb >> 16) / 255., ((rgb >> 8) & 255) / 255.,
                               (rgb & 255) / 255., alpha);
}

static void
flint_box (cairo_t *cr, double x, double y, double w, double h, double r)
{
        cairo_new_sub_path (cr);
        cairo_arc (cr, x + w - r, y + r, r, -M_PI_2, 0);
        cairo_arc (cr, x + w - r, y + h - r, r, 0, M_PI_2);
        cairo_arc (cr, x + r, y + h - r, r, M_PI_2, M_PI);
        cairo_arc (cr, x + r, y + r, r, M_PI, 3 * M_PI_2);
        cairo_close_path (cr);
}

static void
flint_text (cairo_t *cr, cairo_font_face_t *font, double size, double x, double baseline,
            double align, const char *text)
{
        cairo_text_extents_t ext;
        cairo_set_font_face (cr, font);
        cairo_set_font_size (cr, size);
        cairo_text_extents (cr, text, &ext);
        cairo_move_to (cr, x - ext.x_advance * align, baseline);
        cairo_show_text (cr, text);
}

static void
flint_lock (cairo_t *cr, double x, double y, double size)
{
        cairo_save (cr);
        cairo_translate (cr, x, y);
        cairo_scale (cr, size / 24, size / 24);
        cairo_set_line_width (cr, 1.65);
        flint_box (cr, -7.5, -2, 15, 11.5, 2.8);
        cairo_move_to (cr, -4.5, -2);
        cairo_arc (cr, 0, -5, 4.5, M_PI, 2 * M_PI);
        cairo_line_to (cr, 4.5, -2);
        cairo_move_to (cr, 0, 2.5);
        cairo_line_to (cr, 0, 5);
        cairo_stroke (cr);
        cairo_restore (cr);
}

static void
flint_heading (flint_panel_t *p)
{
        cairo_t *cr = p->cr;
        if (p->lake) {
                cairo_arc (cr, 197, -129, 32, 0, 2 * M_PI);
                flint_ink (cr, 0xffffff, .12);
                cairo_fill_preserve (cr);
                flint_ink (cr, 0xffffff, .65);
                cairo_set_line_width (cr, 1.3);
                cairo_stroke (cr);
                flint_ink (cr, 0xffffff, 1);
                flint_lock (cr, 197, -129, 32);
                flint_text (cr, p->bold, 39, 197, -36, .5, "Unlock Flint");
        } else {
                /* Facets of the flint above the title. */
                cairo_move_to (cr, 0, -110);
                cairo_line_to (cr, 34, -146);
                cairo_line_to (cr, 23, -114);
                cairo_line_to (cr, 7, -94);
                flint_ink (cr, 0xff793d, 1);
                cairo_fill (cr);
                cairo_move_to (cr, 23, -114);
                cairo_line_to (cr, 34, -146);
                cairo_line_to (cr, 35, -130);
                flint_ink (cr, 0xffc388, 1);
                cairo_fill (cr);
                cairo_move_to (cr, 7, -94);
                cairo_line_to (cr, 23, -114);
                cairo_line_to (cr, 45, -130);
                cairo_line_to (cr, 36, -105);
                flint_ink (cr, 0xfa501e, 1);
                cairo_fill (cr);
                cairo_move_to (cr, 23, -114);
                cairo_line_to (cr, 7, -94);
                cairo_line_to (cr, 36, -105);
                flint_ink (cr, 0xff9553, 1);
                cairo_fill (cr);
                flint_ink (cr, 0xfffaf6, 1);
                flint_text (cr, p->bold, 45, -2, -36, 0, "Unlock Flint");
        }
}

static void
flint_key (flint_panel_t *p, int x, int width, const char *key, bool accent)
{
        cairo_t *cr = p->cr;
        flint_box (cr, x, 86, width, 26, 5);
        flint_ink (cr, accent ? 0xffa26a : 0xffffff, accent ? 1 : .08);
        cairo_fill_preserve (cr);
        flint_ink (cr, accent ? 0xffa26a : 0xffffff, accent ? 1 : .6);
        cairo_set_line_width (cr, 1.3);
        cairo_stroke (cr);
        flint_ink (cr, accent ? 0x241407 : 0xffffff, 1);
        flint_text (cr, p->bold, 15, x + width / 2., 104.5, .5, key);
}

/* Keep the tail of a long entry visible, one cell per UTF-8 character.
 * Even while visible, pass at most one character to the text renderer.
 * A malformed sequence must not poison the Cairo context. */
static void
flint_value (flint_panel_t *p, const char *entry)
{
        cairo_t *cr = p->cr;
        const bool visible = p->until != 0;
        const int pitch = visible ? 15 : 12;
        double x = p->lake ? 28 : 58;
        int limit = ((p->lake ? 270 : 330) - x) / pitch;
        int n = MIN (p->bullets, limit);

        flint_ink (cr, 0xffffff, 1);
        if (!p->bullets) {
                flint_ink (cr, 0xe4e6ed, .82);
                flint_text (cr, p->regular, 21, x + 6, 41, 0, "Password");
        }
        if (p->bullets > limit) {
                flint_text (cr, p->regular, 15, x - 2, 38, 0, "…");
                x += pitch;
                n--;
        }
        if (visible && entry && n > 0) {
                const char *end = entry + strlen (entry);
                const char *start = end;
                for (int i = 0; i < n && start > entry; i++) {
                        start--;
                        while (start > entry && (*start & 0xc0) == 0x80)
                                start--;
                        int len = end - start;
                        cairo_glyph_t one, *glyphs = &one;
                        int count = 1;
                        cairo_set_font_face (cr, p->mono);
                        cairo_set_font_size (cr, 23);
                        double pos = x + pitch * (n - 1 - i);
                        if (len <= 4 && ply_utf8_character_get_size (start) == len &&
                            cairo_scaled_font_text_to_glyphs (cairo_get_scaled_font (cr), pos, 41,
                                                             start, len, &glyphs, &count,
                                                             NULL, NULL, NULL) == CAIRO_STATUS_SUCCESS &&
                            count == 1 && glyphs->index)
                                cairo_show_glyphs (cr, glyphs, 1);
                        else
                                flint_text (cr, p->mono, 23, pos, 41, 0, "?");
                        if (glyphs != &one)
                                cairo_glyph_free (glyphs);
                        explicit_bzero (&one, sizeof one);
                        end = start;
                }
                x += pitch * n;
        } else {
                for (int i = 0; i < n; i++, x += pitch) {
                        cairo_arc (cr, x + 4, 33, 3.9, 0, 2 * M_PI);
                        cairo_fill (cr);
                }
        }
        flint_ink (cr, p->lake ? 0xffffff : 0xff925c, 1);
        cairo_rectangle (cr, x, 20, 1.8, 26);
        cairo_fill (cr);
}

static void
flint_field (flint_panel_t *p, const char *entry)
{
        cairo_t *cr = p->cr;
        bool shown = p->until != 0;
        unsigned accent = p->lake ? 0xffffff : 0xff925c;
        flint_box (cr, 0, 0, 394, 66, p->lake ? 33 : 12);
        flint_ink (cr, p->lake ? 0x0e1831 : 0x1c1a1a, p->lake ? .82 : .98);
        cairo_fill_preserve (cr);
        flint_ink (cr, accent, .97);
        cairo_set_line_width (cr, 2);
        cairo_stroke (cr);
        if (p->lake) {
                cairo_arc (cr, 361, 33, 24, 0, 2 * M_PI);
                cairo_fill (cr);
                flint_ink (cr, 0x10213b, 1);
                cairo_set_line_width (cr, 2.6);
                cairo_move_to (cr, 352, 33);
                cairo_line_to (cr, 370, 33);
                cairo_move_to (cr, 362, 25);
                cairo_line_to (cr, 370, 33);
                cairo_line_to (cr, 362, 41);
                cairo_stroke (cr);
        } else {
                flint_ink (cr, 0xc8c4c1, 1);
                flint_lock (cr, 31, 33, 26);
        }
        flint_value (p, entry);
        /* The eye is a status indicator. There is no pointer at this stage. */
        double x = p->lake ? 307 : 364;
        flint_ink (cr, shown ? accent : 0xffffff, .96);
        cairo_set_line_width (cr, 1.85);
        cairo_move_to (cr, x - 11, 33);
        cairo_curve_to (cr, x - 5, 23, x + 5, 23, x + 11, 33);
        cairo_curve_to (cr, x + 5, 43, x - 5, 43, x - 11, 33);
        cairo_stroke (cr);
        cairo_arc (cr, x, 33, 3.25, 0, 2 * M_PI);
        if (shown) {
                cairo_move_to (cr, x - 10, 23);
                cairo_line_to (cr, x + 10, 43);
        }
        cairo_stroke (cr);
        int left = p->lake ? 30 : 1;
        flint_key (p, left, 35, "F2", false);
        flint_text (cr, p->regular, 18, left + 44, 105, 0, shown ? "Hide password" : "Show password");
        if (p->lake) {
                flint_key (p, 237, 54, "Enter", false);
                flint_text (cr, p->regular, 18, 300, 105, 0, "Unlock");
        } else {
                flint_text (cr, p->regular, 18, 330, 105, 1, "Unlock");
                flint_key (p, 339, 54, "Enter", true);
        }
}

static void
flint_status (flint_panel_t *p, const char *hint)
{
        cairo_t *cr = p->cr;
        double edge = (p->width - p->x) / p->unit - 18;
        double bottom = (p->height - p->y) / p->unit;
        double x = p->lake ? edge - 160 : 0;
        double y = MAX (bottom - 48, 219.);
        /* Lay out the real keyboard name independently of the password.
         * Cover long layout names and hints on small screens. */
        flint_box (cr, x - 10, y - 8, 168, 35, 10);
        flint_ink (cr, 0x090b12, p->lake ? .48 : .25);
        cairo_fill (cr);
        flint_ink (cr, 0xf5f3f2, .94);
        cairo_set_line_width (cr, 1.65);
        flint_box (cr, x, y + 2, 23, 15, 3);
        cairo_stroke (cr);
        for (int k = 0; k < 4; k++) {
                cairo_rectangle (cr, x + 4 + k * 4.5, y + 5, 1.7, 1.7);
                cairo_rectangle (cr, x + 4 + k * 4.5, y + 8.5, 1.7, 1.7);
        }
        cairo_rectangle (cr, x + 7, y + 12, 9, 1.6);
        cairo_fill (cr);
        cairo_text_extents_t ext;
        cairo_set_font_face (cr, p->regular);
        cairo_set_font_size (cr, 17);
        cairo_text_extents (cr, p->layout, &ext);
        flint_text (cr, p->regular, 17 * MIN (1., 124 / MAX (1., ext.x_advance)), x + 32, y + 15, 0, p->layout);
        if (p->caps) {
                double dx = p->lake ? x - 174 : x + 174;
                flint_box (cr, dx, y - 8, 160, 35, 8);
                flint_ink (cr, 0xffc178, 1);
                cairo_fill (cr);
                flint_ink (cr, 0x27170a, 1);
                flint_text (cr, p->bold, 17, dx + 80, y + 15, .5, "Caps Lock is on");
        }
        if (!hint || !*hint)
                return;

        /* Wrap Flint's password, setup and recovery messages at word boundaries. */
        double width = MIN (edge - 8, p->lake ? 630 : 600);
        if (p->lake)
                width = MIN (630., p->width / p->unit - 48);
        double start = p->lake ? 197 - width / 2 : 0;
        char lines[3][512] = {{0}};
        int line = 0;
        const char *word = hint;
        cairo_set_font_face (cr, p->regular);
        cairo_set_font_size (cr, 17);
        while (*word && line < 3) {
                size_t n = strcspn (word, " \n");
                size_t used = strlen (lines[line]);
                if (used + n + 2 > sizeof lines[0])
                        break;
                snprintf (lines[line] + used, sizeof lines[0] - used, "%s%.*s", used ? " " : "", (int)n, word);
                cairo_text_extents (cr, lines[line], &ext);
                if (ext.x_advance > width - 24 && used) {
                        lines[line++][used] = 0;
                        continue;
                }
                word += n;
                if (*word == '\n')
                        line++;
                if (*word)
                        word++;
        }
        int rows = line < 3 ? line + 1 : 3;
        flint_box (cr, start, 126, width, rows * 22 + 14, 9);
        flint_ink (cr, 0x090a10, .86);
        cairo_fill (cr);
        flint_ink (cr, 0xffdeab, 1);
        for (int i = 0; i < rows; i++)
                flint_text (cr, p->regular, 17, p->lake ? 197 : start + 12, 149 + i * 22,
                            p->lake ? .5 : 0, lines[i]);
}

/* Repaint only the area that changed. The panel owns an upright buffer.
 * Plymouth still handles device scale, rotation, clipping and flushing. */
enum flint_part { FLINT_ALL, FLINT_FIELD, FLINT_STATUS };

static void
flint_paint (ply_boot_splash_plugin_t *plugin, enum flint_part part, const char *entry)
{
        flint_panel_t *p = plugin->flint;
        cairo_t *cr = p->cr;
        int x = 0, y = 0, w = p->width, h = p->height;
        if (part == FLINT_FIELD) {
                x = p->x - 5 * p->unit;
                y = p->y - 5 * p->unit;
                w = ceil (405 * p->unit);
                h = ceil (123 * p->unit);
        } else if (part == FLINT_STATUS) {
                y = p->y + 120 * p->unit;
                h -= y;
        }
        cairo_save (cr);
        cairo_rectangle (cr, x, y, w, h);
        cairo_clip (cr);
        /* Keep the lit edge of the stone to the right on narrow screens. */
        double sw = cairo_image_surface_get_width (p->wallpaper);
        double sh = cairo_image_surface_get_height (p->wallpaper);
        double zoom = MAX (p->width / sw, p->height / sh);
        cairo_save (cr);
        cairo_translate (cr, (p->width - sw * zoom) * (p->lake ? .50 : .18), (p->height - sh * zoom) * .50);
        cairo_scale (cr, zoom, zoom);
        cairo_set_source_surface (cr, p->wallpaper, 0, 0);
        cairo_pattern_set_extend (cairo_get_source (cr), CAIRO_EXTEND_PAD);
        cairo_paint (cr);
        cairo_restore (cr);
        if (p->lake) {
                cairo_pattern_t *shade = cairo_pattern_create_radial (p->width * .5, p->height * .5, 0,
                                                                      p->width * .5, p->height * .5, 450 * p->unit);
                cairo_pattern_add_color_stop_rgba (shade, 0, .02, .05, .12, .65);
                cairo_pattern_add_color_stop_rgba (shade, 1, .02, .05, .12, 0);
                cairo_set_source (cr, shade);
                cairo_paint (cr);
                cairo_pattern_destroy (shade);
        }
        cairo_translate (cr, p->x, p->y);
        cairo_scale (cr, p->unit, p->unit);
        if (part == FLINT_ALL)
                flint_heading (p);
        if (part != FLINT_STATUS)
                flint_field (p, entry);
        if (part != FLINT_FIELD)
                flint_status (p, plugin->flint_hint);
        cairo_restore (cr);
        cairo_surface_flush (cairo_get_target (cr));
        ply_pixel_display_draw_area (p->display, x, y, w, h);
}

static void
flint_poll (void *data, ply_event_loop_t *loop)
{
        ply_boot_splash_plugin_t *plugin = data;
        flint_panel_t *p = plugin->flint;
        if (!p)
                return;
        if (p->until && ply_get_timestamp () >= p->until) {
                p->until = 0;
                flint_paint (plugin, FLINT_FIELD, NULL);
        }
        bool caps = ply_renderer_get_capslock_state (ply_pixel_display_get_renderer (p->display));
        if (p->caps != caps) {
                p->caps = caps;
                flint_paint (plugin, FLINT_STATUS, NULL);
        }
        ply_event_loop_watch_for_timeout (loop, .10, flint_poll, plugin);
}

static void
flint_free (flint_panel_t *p)
{
        if (p->cr)
                cairo_destroy (p->cr);
        if (p->pixels) {
                explicit_bzero (ply_pixel_buffer_get_argb32_data (p->pixels),
                                (size_t)p->width * p->height * p->scale * p->scale * 4);
                ply_pixel_buffer_free (p->pixels);
        }
        cairo_surface_destroy (p->wallpaper);
        cairo_font_face_destroy (p->regular);
        cairo_font_face_destroy (p->bold);
        cairo_font_face_destroy (p->mono);
        free (p);
}

static void
flint_stop (ply_boot_splash_plugin_t *plugin)
{
        flint_panel_t *p = plugin->flint;
        if (!p)
                return;
        if (plugin->loop)
                ply_event_loop_stop_watching_for_timeout (plugin->loop, flint_poll, plugin);
        if (p->until) {
                p->until = 0;
                flint_paint (plugin, FLINT_FIELD, NULL);
        }
        plugin->flint = NULL;
        flint_free (p);
}

static flint_panel_t *
flint_new (ply_pixel_display_t *display)
{
        int w = ply_pixel_display_get_width (display);
        int h = ply_pixel_display_get_height (display);
        int scale = ply_pixel_display_get_device_scale (display);
        if (scale < 1 || scale > 4 || w < 420 || h < 320 || w > 8192 || h > 8192 ||
            (size_t)w * h * scale * scale > 16777216)
                return NULL;
        flint_panel_t *p = calloc (1, sizeof *p);
        if (!p)
                return NULL;
        p->display = display;
        p->width = w;
        p->height = h;
        p->scale = scale;
        /* dracut installs exactly one wallpaper. No personal data on /boot. */
        p->lake = ply_file_exists (FLINT_ART "afterglow.png");
        p->wallpaper = cairo_image_surface_create_from_png (p->lake ? FLINT_ART "afterglow.png" :
                                                           FLINT_ART "obsidian.png");
        p->regular = flint_font (FLINT_FONTS "NotoSans-Regular.ttf");
        p->bold = flint_font (FLINT_FONTS "NotoSans-Bold.ttf");
        p->mono = flint_font (FLINT_FONTS "NotoSansMono-Regular.ttf");
        if (!p->regular || !p->bold || !p->mono || cairo_surface_status (p->wallpaper) != CAIRO_STATUS_SUCCESS)
                goto fail;
        p->pixels = ply_pixel_buffer_new (w * scale, h * scale);
        ply_pixel_buffer_set_device_scale (p->pixels, scale);
        ply_pixel_buffer_set_opaque (p->pixels, true);
        cairo_surface_t *surface = cairo_image_surface_create_for_data (
                (unsigned char *)ply_pixel_buffer_get_argb32_data (p->pixels),
                CAIRO_FORMAT_ARGB32, w * scale, h * scale, w * scale * 4);
        p->cr = cairo_create (surface);
        cairo_surface_destroy (surface);
        if (cairo_status (p->cr) != CAIRO_STATUS_SUCCESS)
                goto fail;
        cairo_scale (p->cr, scale, scale);
        cairo_set_line_cap (p->cr, CAIRO_LINE_CAP_ROUND);
        cairo_set_line_join (p->cr, CAIRO_LINE_JOIN_ROUND);
        p->unit = MIN (MIN (h / 560., w / 500.), MAX (1., w / 1000.));
        p->x = p->lake ? w * .5 - 197 * p->unit : w * .0765;
        p->y = h * .5 + (p->lake ? 30 : 12) * p->unit;
        ply_renderer_t *renderer = ply_pixel_display_get_renderer (display);
        p->caps = ply_renderer_get_capslock_state (renderer);
        FILE *keyboard = fopen ("/run/flint-boot-keyboard", "re");
        if (keyboard) {
                if (fscanf (keyboard, "%63[a-zA-Z0-9:_-]", p->layout) != 1)
                        p->layout[0] = 0;
                fclose (keyboard);
        }
        if (!*p->layout) {
                const char *layout = ply_renderer_get_keymap (renderer);
                snprintf (p->layout, sizeof p->layout, "%s", layout ? layout : "Keyboard");
        }
        if (strcmp (p->layout, "us") == 0)
                strcpy (p->layout, "English (US)");
        return p;
fail:
        flint_free (p);
        return NULL;
}

/* Debian's plymouthd calls display_password (count) then display_prompt
 * (borrowed text) on each edit, including Backspace. Other prompts and
 * multiple displays retain the stock, always-masked behaviour. */
static bool
flint_begin (ply_boot_splash_plugin_t *plugin, const char *prompt, int bullets)
{
        ply_list_node_t *first = ply_list_get_first_node (plugin->views);
        if (!plugin->flint_enabled || plugin->mode != PLY_BOOT_SPLASH_MODE_BOOT_UP ||
            !prompt || strcmp (prompt, FLINT_ASK) || !first || ply_list_get_next_node (plugin->views, first) ||
            plugin->should_show_console_messages) {
                flint_stop (plugin);
                return false;
        }
        if (!plugin->flint) {
                view_t *view = ply_list_node_get_data (first);
                flint_panel_t *p = flint_new (view->display);
                if (!p) {
                        plugin->flint_enabled = false;
                        return false;
                }
                if (plugin->state == PLY_BOOT_SPLASH_DISPLAY_NORMAL)
                        stop_animation (plugin);
                plugin->state = PLY_BOOT_SPLASH_DISPLAY_PASSWORD_ENTRY;
                p->bullets = bullets;
                plugin->flint = p;
                flint_paint (plugin, FLINT_ALL, NULL);
                if (cairo_status (p->cr) != CAIRO_STATUS_SUCCESS) {
                        flint_stop (plugin);
                        plugin->flint_enabled = false;
                        return false;
                }
                ply_event_loop_watch_for_timeout (plugin->loop, .10, flint_poll, plugin);
        }
        plugin->flint->bullets = bullets;
        return true;
}

static void
flint_edit (ply_boot_splash_plugin_t *plugin, const char *prompt, const char *text, bool secret)
{
        flint_panel_t *p = plugin->flint;
        if (!p || !secret || !prompt || strcmp (prompt, FLINT_ASK))
                return;
        double now = ply_get_timestamp ();
        p->until = p->until > now ? now + 5 : 0;
        p->last_toggle = 0;
        flint_paint (plugin, FLINT_FIELD, p->until ? text : NULL);
}

static bool
flint_keypress (ply_boot_splash_plugin_t *plugin, const char *entry, const char *key)
{
        flint_panel_t *p = plugin->flint;
        if (!p || plugin->should_show_console_messages)
                return false;
        if (!strncmp (key, "\033[[B", 4) || !strncmp (key, "\033[12~", 5)) {
                double now = ply_get_timestamp ();
                /* Always allow an immediate hide. A held key must not keep
                 * revealing the password on every keyboard repeat. */
                if (p->until || !p->last_toggle || now - p->last_toggle > .15) {
                        p->until = p->until ? 0 : now + 5;
                        flint_paint (plugin, FLINT_FIELD, p->until ? entry : NULL);
                }
                p->last_toggle = now;
                return true;
        }
        if (p->until && (*key == '\n' || *key == '\033' || *key == '\003' || *key == '\004')) {
                p->until = 0;
                flint_paint (plugin, FLINT_FIELD, NULL);
        }
        return false;
}

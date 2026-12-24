#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdlib.h>
#include <string.h>

static void enable_frame_dispatch(void *view);

/* WebKitGTK 2.54.1 can recursively repaint overlapping backdrop-filter layers.
 * Scope the user stylesheet to web views in processes launched with this shim.
 * Resolve GTK/WebKit dynamically so this does not preload a second GTK stack.
 */
void *webkit_web_view_get_settings(void *view) {
    static void *(*original)(void *);
    if (!original)
        original = dlsym(RTLD_NEXT, "webkit_web_view_get_settings");
    if (!original)
        return 0;
    void *settings = original(view);
    unsigned (*major)(void) = dlsym(RTLD_NEXT, "webkit_get_major_version");
    unsigned (*minor)(void) = dlsym(RTLD_NEXT, "webkit_get_minor_version");
    unsigned (*micro)(void) = dlsym(RTLD_NEXT, "webkit_get_micro_version");
    const char *fast = getenv("END4_WEBKIT_FAST_FRAMES");
    if (fast && strcmp(fast, "1") == 0 && settings)
        enable_frame_dispatch(view);
    /* Insight Book also needs this on newer builds at fractional 4K scale. */
    const char *opt = getenv("END4_WEBKIT_NO_BACKDROP");
    int requested = opt && strcmp(opt, "1") == 0;
    if (!requested && (!major || !minor || !micro || major() != 2 || minor() != 54 || micro() != 1))
        return settings;
    void *(*get_data)(void *, const char *) = dlsym(RTLD_NEXT, "g_object_get_data");
    void (*set_data)(void *, const char *, void *) = dlsym(RTLD_NEXT, "g_object_set_data");
    void *(*get_manager)(void *) = dlsym(RTLD_NEXT, "webkit_web_view_get_user_content_manager");
    void *(*new_sheet)(const char *, int, int, const char *const *, const char *const *) = dlsym(RTLD_NEXT, "webkit_user_style_sheet_new");
    void (*add_sheet)(void *, void *) = dlsym(RTLD_NEXT, "webkit_user_content_manager_add_style_sheet");
    void (*unref_sheet)(void *) = dlsym(RTLD_NEXT, "webkit_user_style_sheet_unref");
    if (!get_data || !set_data || !get_manager || !new_sheet || !add_sheet || !unref_sheet)
        return settings;
    if (get_data(view, "end4-no-backdrop"))
        return settings;
    void *manager = get_manager(view);
    if (!manager)
        return settings;
    /* INJECT_ALL_FRAMES=0 and USER_STYLE_LEVEL_USER=0 are stable public enums. */
    void *sheet = new_sheet("*, *::before, *::after { -webkit-backdrop-filter: none !important; backdrop-filter: none !important; }", 0, 0, 0, 0);
    if (sheet) {
        add_sheet(manager, sheet);
        unref_sheet(sheet);
        set_data(view, "end4-no-backdrop", (void *)1);
    }
    return settings;
}

/* WebKitGTK 2.54 on GTK 3 calls gtk_widget_queue_draw once its GPU fence
 * signals. Waiting for the default GTK frame clock here can cap output at
 * 60 Hz. Flush only pending updates, once per ready frame, after GTK's
 * normal redraw priority. Never poll, and leave other applications alone.
 * Use dynamic symbols to avoid bringing GTK 3 into child processes. */
static void *(*get_data_for_frame)(void *, const char *);
static void (*set_frame_data)(void *, const char *, void *);
static void *(*ref_widget)(void *);
static void (*unref_widget)(void *);
static int (*is_mapped)(void *);
static void *(*toplevel)(void *);
static void *(*window_for)(void *);
static unsigned (*window_state)(void *);
static void (*process_updates)(void *, int);
static unsigned (*add_idle)(int, int (*)(void *), void *, void (*)(void *));
static int frame_dispatch_enabled;

static void enable_frame_dispatch(void *view) {
    if (!frame_dispatch_enabled) {
        get_data_for_frame = dlsym(RTLD_NEXT, "g_object_get_data");
        set_frame_data = dlsym(RTLD_NEXT, "g_object_set_data");
        ref_widget = dlsym(RTLD_NEXT, "g_object_ref");
        unref_widget = dlsym(RTLD_NEXT, "g_object_unref");
        is_mapped = dlsym(RTLD_NEXT, "gtk_widget_get_mapped");
        toplevel = dlsym(RTLD_NEXT, "gtk_widget_get_toplevel");
        window_for = dlsym(RTLD_NEXT, "gtk_widget_get_window");
        window_state = dlsym(RTLD_NEXT, "gdk_window_get_state");
        process_updates = dlsym(RTLD_NEXT, "gdk_window_process_updates");
        add_idle = dlsym(RTLD_NEXT, "g_idle_add_full");
        if (!get_data_for_frame || !set_frame_data || !ref_widget || !unref_widget ||
            !is_mapped || !toplevel || !window_for || !window_state || !process_updates || !add_idle)
            return;
        frame_dispatch_enabled = 1;
    }
    set_frame_data(view, "end4-fast-view", view);
}

static int present_frame(void *view) {
    if (is_mapped(view)) {
        void *window = window_for(toplevel(view));
        /* GDK_WINDOW_STATE_WITHDRAWN | GDK_WINDOW_STATE_ICONIFIED */
        if (window && !(window_state(window) & 3u))
            process_updates(window, 1);
    }
    set_frame_data(view, "end4-frame-pending", NULL);
    return 0;
}

void gtk_widget_queue_draw(void *widget) {
    static void (*original)(void *);
    if (!original)
        original = dlsym(RTLD_NEXT, "gtk_widget_queue_draw");
    if (!original)
        return;
    original(widget);
    if (!frame_dispatch_enabled || !widget || !get_data_for_frame(widget, "end4-fast-view") ||
        !is_mapped(widget) || get_data_for_frame(widget, "end4-frame-pending"))
        return;
    set_frame_data(widget, "end4-frame-pending", widget);
    /* GDK_PRIORITY_REDRAW + 1 */
    add_idle(121, present_frame, ref_widget(widget), unref_widget);
}

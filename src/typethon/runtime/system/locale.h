#include <langinfo.h>
#include <locale.h>

static tt_str tt_fs_locale_name(const char *name, int line) {
    return name ? tt_outside_cstr(name, line) : tt_no_str();
}

static char *tt_fs_locale_held(int category) {
    const char *now = setlocale(category, NULL);
    if (!now) return NULL;
    size_t size = strlen(now) + 1;
    return memcpy(tt_alloc(size), now, size);
}

static tt_str tt_fs_locale_set(int category, tt_str *name, int line) {
    char *wanted = tt_text_cstr(name, line);
    if (!wanted) return tt_no_str();
    tt_outside_hold(true);
    char *before = tt_fs_locale_held(category);
    tt_str chosen = tt_fs_locale_name(before ? setlocale(category, wanted) : NULL, line);
    if (before) setlocale(category, before);
    tt_outside_hold(false);
    tt_free(before);
    tt_free(wanted);
    return chosen;
}

static tt_str tt_fs_locale_codeset(int line) {
    tt_outside_hold(true);
    char *before = tt_fs_locale_held(LC_CTYPE);
    const char *now = setlocale(LC_CTYPE, "");
    bool plain = !now || !strcmp(now, "C") || !strcmp(now, "POSIX");
    const char *named = plain ? "" : nl_langinfo(CODESET);
    tt_str codeset = tt_fs_locale_name(*named ? named : "utf-8", line);
    if (before) setlocale(LC_CTYPE, before);
    tt_outside_hold(false);
    tt_free(before);
    return codeset;
}

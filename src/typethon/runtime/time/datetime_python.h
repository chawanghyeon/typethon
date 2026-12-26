#include <datetime.h>

#define TT_PY_ZONES 64

static bool tt_py_dates(void) {
    if (!PyDateTimeAPI) {
        PyDateTime_IMPORT;
    }
    return PyDateTimeAPI != NULL;
}

static bool tt_py_is_date(PyObject *o) { return tt_py_dates() && PyDate_Check(o) && !PyDateTime_Check(o); }

static PyObject *tt_py_zone_class(void) {
    static PyObject *cls;
    if (!cls) cls = tt_py_twin("zoneinfo", "ZoneInfo");
    return cls;
}

static bool tt_py_named_zone(int64_t us, PyObject *name, tt_N_tzinfo *zone) {
    Py_ssize_t n = 0;
    const char *text = PyUnicode_IS_ASCII(name) ? PyUnicode_AsUTF8AndSize(name, &n) : NULL;
    if (!text || n >= TT_ZI_ABBR || strlen(text) != (size_t)n || us % TT_DT_US_SEC != 0) return false;
    *zone = (tt_N_tzinfo){2, tt_zi_fixed(us / TT_DT_US_SEC, text)};
    return true;
}

static bool tt_py_fixed_zone(PyObject *tz, tt_N_tzinfo *zone) {
    PyObject *given = PyObject_CallMethod(tz, "__getinitargs__", NULL);
    if (!given) return false;
    PyObject *offset = PyTuple_GET_ITEM(given, 0);
    int64_t seconds = (int64_t)PyDateTime_DELTA_GET_DAYS(offset) * TT_ZI_DAY + PyDateTime_DELTA_GET_SECONDS(offset);
    int64_t us = seconds * TT_DT_US_SEC + PyDateTime_DELTA_GET_MICROSECONDS(offset);
    bool held = true;
    if (PyTuple_GET_SIZE(given) > 1) held = tt_py_named_zone(us, PyTuple_GET_ITEM(given, 1), zone);
    else *zone = (tt_N_tzinfo){1, us};
    Py_DECREF(given);
    return held;
}

static bool tt_py_took_folders(PyObject *folders) {
    PyObject *colon = PyUnicode_FromString(":"), *joined = colon ? PyUnicode_Join(colon, folders) : NULL;
    const char *path = joined ? PyUnicode_AsUTF8(joined) : NULL;
    bool same = path && strcmp(path, tt_zi_folders()) == 0, read = false;
    for (int64_t i = 0; i < tt_zi_count; i++) read = read || !tt_zi_local(tt_zi_zones[i]);
    if (path && !same && !read) same = (tt_zi_path = strdup(path)) != NULL;
    Py_XDECREF(colon);
    Py_XDECREF(joined);
    return same;
}

static bool tt_py_same_folders(void) {
    static PyObject *seen;
    PyObject *module = PyImport_ImportModule("zoneinfo");
    PyObject *folders = module ? PyObject_GetAttrString(module, "TZPATH") : NULL;
    bool same = folders && (folders == seen || tt_py_took_folders(folders));
    if (same) Py_XSETREF(seen, Py_NewRef(folders));
    Py_XDECREF(folders);
    Py_XDECREF(module);
    return same;
}

static int64_t tt_py_read_zone(PyObject *tz) {
    PyObject *again = PyObject_CallMethod(tz, "__reduce__", NULL), *key = PyObject_GetAttrString(tz, "key");
    Py_ssize_t n = 0;
    const char *text = again && key && PyUnicode_Check(key) ? PyUnicode_AsUTF8AndSize(key, &n) : NULL;
    tt_str view = tt_str_view(text, n);
    int64_t number = text ? tt_zi_open(&view, 0) : 0;
    if (tt_unwinding) tt_drop_raised();
    Py_XDECREF(again);
    Py_XDECREF(key);
    return number;
}

static bool tt_py_key_zone(PyObject *tz, tt_N_tzinfo *zone) {
    static PyObject *read;
    if (!tt_py_same_folders() || (!read && !(read = PyDict_New()))) return false;
    PyObject *had = PyDict_GetItemWithError(read, tz);
    *zone = (tt_N_tzinfo){2, had ? PyLong_AsLongLong(had) : tt_py_read_zone(tz)};
    if (had || zone->f1 == 0) return zone->f1 != 0;
    if (PyDict_GET_SIZE(read) >= TT_PY_ZONES) PyDict_Clear(read);
    PyObject *number = PyLong_FromLongLong(zone->f1);
    if (number) (void)PyDict_SetItem(read, tz, number);
    Py_XDECREF(number);
    return true;
}

static bool tt_py_zone(PyObject *tz, tt_N_tzinfo *zone) {
    *zone = (tt_N_tzinfo){0, 0};
    if (tz == Py_None) return true;
    bool fixed = Py_IS_TYPE(tz, Py_TYPE(PyDateTime_TimeZone_UTC));
    bool keyed = !fixed && Py_IS_TYPE(tz, (PyTypeObject *)tt_py_zone_class());
    bool held = fixed ? tt_py_fixed_zone(tz, zone) : keyed && tt_py_key_zone(tz, zone);
    PyErr_Clear();
    return held;
}

static PyObject *tt_py_zone_of(int64_t kind, int64_t value) {
    if (!tt_py_dates()) return NULL;
    if (!kind) return Py_NewRef(Py_None);
    const tt_zone *z = kind == 2 ? tt_zi_zone(value) : NULL;
    if (z && !tt_zi_local(z)) {
        PyObject *cls = tt_py_zone_class();
        return cls ? PyObject_CallFunction(cls, "s#", z->key, (Py_ssize_t)z->key_len) : NULL;
    }
    int64_t us = z ? z->after.std.utcoff * TT_DT_US_SEC : value, days = tt_floordiv(us, TT_DT_US_DAY);
    us -= days * TT_DT_US_DAY;
    PyObject *offset = PyDelta_FromDSU((int)days, (int)(us / TT_DT_US_SEC), (int)(us % TT_DT_US_SEC));
    PyObject *name = z ? PyUnicode_FromString(z->after.std.abbr) : NULL, *made = NULL;
    if (offset && name) made = PyTimeZone_FromOffsetAndName(offset, name);
    else if (offset && !z) made = PyTimeZone_FromOffset(offset);
    Py_XDECREF(name);
    Py_XDECREF(offset);
    return made;
}

static int tt_py_twin_into_N_date(const tt_py_at *at, PyObject *o, PyObject *cls, tt_N_date *out) {
    *out = (tt_N_date){PyDateTime_GET_YEAR(o), PyDateTime_GET_MONTH(o), PyDateTime_GET_DAY(o)};
    return 1;
}

static PyObject *tt_py_twin_of_N_date(tt_N_date *v, PyObject *cls) {
    return tt_py_dates() ? PyDate_FromDate((int)v->f0, (int)v->f1, (int)v->f2) : NULL;
}

static int tt_py_twin_into_N_time(const tt_py_at *at, PyObject *o, PyObject *cls, tt_N_time *out) {
    tt_N_tzinfo zone;
    if (!tt_py_dates()) return 0;
    if (!tt_py_zone(PyDateTime_TIME_GET_TZINFO(o), &zone) || zone.f0 == 2)
        return tt_py_unlike(at, "time", o, "whose tzinfo is not a timezone without a name");
    int64_t hour = PyDateTime_TIME_GET_HOUR(o), minute = PyDateTime_TIME_GET_MINUTE(o);
    int64_t second = PyDateTime_TIME_GET_SECOND(o), us = PyDateTime_TIME_GET_MICROSECOND(o);
    *out = (tt_N_time){hour, minute, second, us, PyDateTime_TIME_GET_FOLD(o), zone.f0, zone.f1};
    return 1;
}

static PyObject *tt_py_twin_of_N_time(tt_N_time *v, PyObject *cls) {
    PyObject *zone = tt_py_zone_of(v->f5, v->f6);
    if (!zone) return NULL;
    PyObject *made = PyDateTimeAPI->Time_FromTimeAndFold((int)v->f0, (int)v->f1, (int)v->f2, (int)v->f3, zone,
                                                         (int)v->f4, PyDateTimeAPI->TimeType);
    Py_DECREF(zone);
    return made;
}

static int tt_py_twin_into_N_datetime(const tt_py_at *at, PyObject *o, PyObject *cls, tt_N_datetime *out) {
    tt_N_tzinfo zone;
    if (!tt_py_dates()) return 0;
    if (!tt_py_zone(PyDateTime_DATE_GET_TZINFO(o), &zone))
        return tt_py_unlike(at, "datetime", o, "whose tzinfo is neither a timezone nor a ZoneInfo of the system's zone files");
    int64_t hour = PyDateTime_DATE_GET_HOUR(o), minute = PyDateTime_DATE_GET_MINUTE(o);
    int64_t second = PyDateTime_DATE_GET_SECOND(o), us = PyDateTime_DATE_GET_MICROSECOND(o);
    tt_N_datetime made = {PyDateTime_GET_YEAR(o), PyDateTime_GET_MONTH(o), PyDateTime_GET_DAY(o), hour, minute, second,
                          us, PyDateTime_DATE_GET_FOLD(o), zone.f0 != 0, 0, 0};
    if (zone.f0 == 1) made.f9 = zone.f1;
    if (zone.f0 == 2) made.f10 = zone.f1;
    *out = tt_dt_settled(made);
    return 1;
}

static PyObject *tt_py_twin_of_N_datetime(tt_N_datetime *v, PyObject *cls) {
    PyObject *zone = v->f10 ? tt_py_zone_of(2, v->f10) : tt_py_zone_of(v->f8, v->f9);
    if (!zone) return NULL;
    PyObject *made = PyDateTimeAPI->DateTime_FromDateAndTimeAndFold(
        (int)v->f0, (int)v->f1, (int)v->f2, (int)v->f3, (int)v->f4, (int)v->f5, (int)v->f6, zone, (int)v->f7,
        PyDateTimeAPI->DateTimeType);
    Py_DECREF(zone);
    return made;
}

static int tt_py_twin_into_N_timedelta(const tt_py_at *at, PyObject *o, PyObject *cls, tt_N_timedelta *out) {
    out->f0 = PyDateTime_DELTA_GET_DAYS(o);
    out->f1 = PyDateTime_DELTA_GET_SECONDS(o);
    out->f2 = PyDateTime_DELTA_GET_MICROSECONDS(o);
    return 1;
}

static PyObject *tt_py_twin_of_N_timedelta(tt_N_timedelta *v, PyObject *cls) {
    return tt_py_dates() ? PyDelta_FromDSU((int)v->f0, (int)v->f1, (int)v->f2) : NULL;
}

static int tt_py_twin_into_N_timezone(const tt_py_at *at, PyObject *o, PyObject *cls, tt_N_timezone *out) {
    tt_N_tzinfo zone;
    if (!tt_py_dates()) return 0;
    if (!tt_py_zone(o, &zone) || zone.f0 != 1) return tt_py_unlike(at, "timezone", o, "with a name");
    out->f0 = zone.f1;
    return 1;
}

static PyObject *tt_py_twin_of_N_timezone(tt_N_timezone *v, PyObject *cls) { return tt_py_zone_of(1, v->f0); }

static int tt_py_twin_into_N_ZoneInfo(const tt_py_at *at, PyObject *o, PyObject *cls, tt_N_ZoneInfo *out) {
    tt_N_tzinfo zone;
    if (!tt_py_dates()) return 0;
    if (!tt_py_zone(o, &zone)) return tt_py_unlike(at, "ZoneInfo", o, "that is not of the system's zone files");
    out->f0 = zone.f1;
    return 1;
}

static PyObject *tt_py_twin_of_N_ZoneInfo(tt_N_ZoneInfo *v, PyObject *cls) { return tt_py_zone_of(2, v->f0); }

static int tt_py_twin_into_N_tzinfo(const tt_py_at *at, PyObject *o, PyObject *cls, tt_N_tzinfo *out) {
    if (!tt_py_dates()) return 0;
    if (tt_py_zone(o, out)) return 1;
    return tt_py_unlike(at, "tzinfo", o, "that is neither a timezone nor a ZoneInfo of the system's zone files");
}

static PyObject *tt_py_twin_of_N_tzinfo(tt_N_tzinfo *v, PyObject *cls) { return tt_py_zone_of(v->f0, v->f1); }

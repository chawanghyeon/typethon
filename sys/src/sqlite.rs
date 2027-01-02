use std::ffi::{CStr, CString, c_char, c_int, c_void};

use crate::loaded::{Pointer, first, named};
use crate::processes::{shown, small};
use crate::state::{State, Str, Text};
use crate::strings::{signed, size};

#[cfg(target_os = "macos")]
const LIBRARIES: [&CStr; 1] = [c"/usr/lib/libsqlite3.dylib"];
#[cfg(not(target_os = "macos"))]
const LIBRARIES: [&CStr; 2] = [c"libsqlite3.so.0", c"libsqlite3.so"];

const TEXT: c_int = 3;
const BROKEN: i64 = 6;
const COPIED: isize = -1;
const DONE: c_int = 101;

type Number = unsafe extern "C" fn(Pointer) -> c_int;
type Column<T> = unsafe extern "C" fn(Pointer, c_int) -> T;
type Filled = unsafe extern "C" fn(Pointer, c_int, *const u8, c_int, isize) -> c_int;

#[derive(Clone, Copy)]
struct Calls {
    open: unsafe extern "C" fn(*const c_char, *mut Pointer, c_int, *const c_char) -> c_int,
    close: Number,
    patience: unsafe extern "C" fn(Pointer, c_int) -> c_int,
    version: unsafe extern "C" fn() -> *const c_char,
    numbers: [Number; 5],
    last_row: unsafe extern "C" fn(Pointer) -> i64,
    said: unsafe extern "C" fn(Pointer) -> *const c_char,
    prepare: unsafe extern "C" fn(Pointer, *const u8, c_int, *mut Pointer, *mut *const u8) -> c_int,
    shape: [Number; 3],
    bind_int: unsafe extern "C" fn(Pointer, c_int, i64) -> c_int,
    bind_float: unsafe extern "C" fn(Pointer, c_int, f64) -> c_int,
    bind_text: Filled,
    bind_blob: Filled,
    bind_none: Column<c_int>,
    bound_name: Column<*const c_char>,
    step: Number,
    reset: Number,
    finish: Number,
    kind: Column<c_int>,
    int: Column<i64>,
    float: Column<f64>,
    blob: Column<*const c_void>,
    long: Column<c_int>,
    name: Column<*const c_char>,
    copy_start: unsafe extern "C" fn(Pointer, *const c_char, Pointer, *const c_char) -> Pointer,
    copy_step: Column<c_int>,
    copy_end: Number,
}

impl Calls {
    unsafe fn of(library: Pointer) -> Option<Self> {
        unsafe {
            Some(Self {
                open: named(library, c"sqlite3_open_v2")?,
                close: named(library, c"sqlite3_close_v2")?,
                patience: named(library, c"sqlite3_busy_timeout")?,
                version: named(library, c"sqlite3_libversion")?,
                numbers: [
                    named(library, c"sqlite3_errcode")?,
                    named(library, c"sqlite3_extended_errcode")?,
                    named(library, c"sqlite3_get_autocommit")?,
                    named(library, c"sqlite3_total_changes")?,
                    named(library, c"sqlite3_changes")?,
                ],
                last_row: named(library, c"sqlite3_last_insert_rowid")?,
                said: named(library, c"sqlite3_errmsg")?,
                prepare: named(library, c"sqlite3_prepare_v2")?,
                shape: [
                    named(library, c"sqlite3_column_count")?,
                    named(library, c"sqlite3_bind_parameter_count")?,
                    named(library, c"sqlite3_stmt_readonly")?,
                ],
                bind_int: named(library, c"sqlite3_bind_int64")?,
                bind_float: named(library, c"sqlite3_bind_double")?,
                bind_text: named(library, c"sqlite3_bind_text")?,
                bind_blob: named(library, c"sqlite3_bind_blob")?,
                bind_none: named(library, c"sqlite3_bind_null")?,
                bound_name: named(library, c"sqlite3_bind_parameter_name")?,
                step: named(library, c"sqlite3_step")?,
                reset: named(library, c"sqlite3_reset")?,
                finish: named(library, c"sqlite3_finalize")?,
                kind: named(library, c"sqlite3_column_type")?,
                int: named(library, c"sqlite3_column_int64")?,
                float: named(library, c"sqlite3_column_double")?,
                blob: named(library, c"sqlite3_column_blob")?,
                long: named(library, c"sqlite3_column_bytes")?,
                name: named(library, c"sqlite3_column_name")?,
                copy_start: named(library, c"sqlite3_backup_init")?,
                copy_step: named(library, c"sqlite3_backup_step")?,
                copy_end: named(library, c"sqlite3_backup_finish")?,
            })
        }
    }
}

struct Base {
    calls: Calls,
    at: Pointer,
}

struct Statement {
    calls: Calls,
    at: Pointer,
    tail: usize,
}

unsafe fn base_at<'b>(base: i64) -> &'b Base {
    unsafe { &*std::ptr::with_exposed_provenance::<Base>(size(base)) }
}

unsafe fn statement_at<'s>(statement: i64) -> &'s Statement {
    unsafe { &*std::ptr::with_exposed_provenance::<Statement>(size(statement)) }
}

impl Statement {
    unsafe fn bytes(&self, column: i64) -> &[u8] {
        unsafe {
            let start = (self.calls.blob)(self.at, small(column));
            let long = size(i64::from((self.calls.long)(self.at, small(column))));
            if start.is_null() { &[] } else { std::slice::from_raw_parts(start.cast(), long) }
        }
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sqlite_told_version(state: &mut State) -> Str {
    let found = first(&LIBRARIES, |library| unsafe { Calls::of(library) });
    match found {
        Some(calls) => unsafe { shown(state, (calls.version)()) },
        None => Str::new(state, ""),
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sqlite_open(_state: &mut State, path: Text, flags: i64, patience: i64) -> i64 {
    let Some(calls) = first(&LIBRARIES, |library| unsafe { Calls::of(library) }) else { return 0 };
    let Ok(path) = CString::new(path.bytes()) else { return 0 };
    let mut at = std::ptr::null_mut();
    unsafe {
        (calls.open)(path.as_ptr(), &raw mut at, small(flags), std::ptr::null());
        (calls.patience)(at, small(patience));
    }
    signed(Box::into_raw(Box::new(Base { calls, at })).addr())
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sqlite_close(_state: &mut State, base: i64) -> bool {
    unsafe {
        let base = Box::from_raw(std::ptr::with_exposed_provenance_mut::<Base>(size(base)));
        (base.calls.close)(base.at);
    }
    false
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sqlite_number(_state: &mut State, base: i64, which: i64) -> i64 {
    unsafe {
        let base = base_at(base);
        match base.calls.numbers.get(size(which)) {
            Some(number) => i64::from(number(base.at)),
            None => (base.calls.last_row)(base.at),
        }
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sqlite_said(state: &mut State, base: i64) -> Str {
    unsafe {
        let base = base_at(base);
        shown(state, (base.calls.said)(base.at))
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sqlite_prepare(_state: &mut State, base: i64, sql: Text, from: i64) -> i64 {
    unsafe {
        let Base { calls, at: base } = *base_at(base);
        let (mut at, mut tail) = (std::ptr::null_mut(), std::ptr::null());
        let Some(rest) = sql.bytes().get(size(from)..) else { return 0 };
        let long = small(signed(rest.len()));
        if (calls.prepare)(base, rest.as_ptr(), long, &raw mut at, &raw mut tail) != 0 {
            return 0;
        }
        let tail = if tail.is_null() { sql.long } else { tail.addr() - sql.start.addr() };
        signed(Box::into_raw(Box::new(Statement { calls, at, tail })).addr())
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sqlite_shape(_state: &mut State, statement: i64, which: i64) -> i64 {
    unsafe {
        let statement = statement_at(statement);
        match statement.calls.shape.get(size(which)) {
            Some(_) if statement.at.is_null() => -1,
            Some(number) => i64::from(number(statement.at)),
            None => signed(statement.tail),
        }
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sqlite_bind_int(_state: &mut State, statement: i64, at: i64, value: i64) -> i64 {
    unsafe {
        let statement = statement_at(statement);
        i64::from((statement.calls.bind_int)(statement.at, small(at), value))
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sqlite_bind_float(_state: &mut State, statement: i64, at: i64, value: f64) -> i64 {
    unsafe {
        let statement = statement_at(statement);
        i64::from((statement.calls.bind_float)(statement.at, small(at), value))
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sqlite_bind_text(
    _state: &mut State,
    statement: i64,
    at: i64,
    value: Text,
    is_text: bool,
) -> i64 {
    unsafe {
        let Statement { calls, at: statement, .. } = statement_at(statement);
        let fill = if is_text { calls.bind_text } else { calls.bind_blob };
        let start = if value.long == 0 { c"".as_ptr().cast() } else { value.start };
        i64::from(fill(*statement, small(at), start, small(signed(value.long)), COPIED))
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sqlite_bind_none(_state: &mut State, statement: i64, at: i64) -> i64 {
    unsafe {
        let statement = statement_at(statement);
        i64::from((statement.calls.bind_none)(statement.at, small(at)))
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sqlite_bound_name(state: &mut State, statement: i64, at: i64) -> Str {
    unsafe {
        let statement = statement_at(statement);
        shown(state, (statement.calls.bound_name)(statement.at, small(at)))
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sqlite_step(_state: &mut State, statement: i64) -> i64 {
    unsafe {
        let statement = statement_at(statement);
        i64::from((statement.calls.step)(statement.at))
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sqlite_reset(_state: &mut State, statement: i64) -> bool {
    unsafe {
        let statement = statement_at(statement);
        (statement.calls.reset)(statement.at);
    }
    false
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sqlite_end(_state: &mut State, statement: i64) -> bool {
    unsafe {
        let statement = Box::from_raw(std::ptr::with_exposed_provenance_mut::<Statement>(size(statement)));
        (statement.calls.finish)(statement.at);
    }
    false
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sqlite_kind(_state: &mut State, statement: i64, column: i64) -> i64 {
    unsafe {
        let statement = statement_at(statement);
        let kind = (statement.calls.kind)(statement.at, small(column));
        let is_broken = kind == TEXT && std::str::from_utf8(statement.bytes(column)).is_err();
        if is_broken { BROKEN } else { i64::from(kind) }
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sqlite_int(_state: &mut State, statement: i64, column: i64) -> i64 {
    unsafe {
        let statement = statement_at(statement);
        (statement.calls.int)(statement.at, small(column))
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sqlite_float(_state: &mut State, statement: i64, column: i64) -> f64 {
    unsafe {
        let statement = statement_at(statement);
        (statement.calls.float)(statement.at, small(column))
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sqlite_text(state: &mut State, statement: i64, column: i64) -> Str {
    unsafe { Str::new(state, &String::from_utf8_lossy(statement_at(statement).bytes(column))) }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sqlite_bytes(state: &mut State, statement: i64, column: i64) -> Str {
    unsafe { Str::held(state, statement_at(statement).bytes(column)) }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sqlite_name(state: &mut State, statement: i64, column: i64) -> Str {
    unsafe {
        let statement = statement_at(statement);
        shown(state, (statement.calls.name)(statement.at, small(column)))
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sqlite_copy(_state: &mut State, from: i64, into: i64) -> bool {
    unsafe {
        let (from, into) = (base_at(from), base_at(into));
        let main = c"main".as_ptr();
        let copy = (from.calls.copy_start)(into.at, main, from.at, main);
        if copy.is_null() {
            return false;
        }
        let stepped = (from.calls.copy_step)(copy, -1);
        (from.calls.copy_end)(copy);
        stepped == DONE
    }
}
